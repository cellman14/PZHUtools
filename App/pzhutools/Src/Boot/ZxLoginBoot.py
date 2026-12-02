"""
企业微信扫码登录 zx.pzhu.cn（真实浏览器版），保存 Cookie 与课表 API 的 Bearer token。

用本机 Chrome/Edge 打开企业微信官方扫码页，扫码后由浏览器完成学校回调，
脚本通过 CDP 读取浏览器 Cookie 和页面 localStorage.accessToken，保存并验证。

用法（在 App/pzhutools 下）:
  python Main.py zx-login
  python Main.py zx-login --browser edge
  python Main.py zx-login --cookies my.json
  python Main.py zx-login --token my_token.json
  python Main.py zx-login --probe
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode, urlsplit

import requests
import websocket

_MODULE_DIR = Path(__file__).resolve().parents[2]  # App/pzhutools
if not getattr(sys, "frozen", False):
    _ROOT = _MODULE_DIR.parents[1]  # 项目根
    for _p in (_MODULE_DIR / "Src", _ROOT / "Library", _MODULE_DIR / "Data"):
        if str(_p) not in sys.path:
            sys.path.insert(0, str(_p))

from Config.Boot.Program.ServerConfig import (  # noqa: E402
    ZX_COOKIES_FILE_NAME,
    ZX_TOKEN_FILE_NAME,
)

_DATA_DIR = Path(os.environ.get("PZHUTOOLS_DATA_DIR") or (_MODULE_DIR / "Data"))
DEFAULT_COOKIES = _DATA_DIR / ZX_COOKIES_FILE_NAME
DEFAULT_TOKEN = _DATA_DIR / ZX_TOKEN_FILE_NAME

LOGIN_URL = "https://login.work.weixin.qq.com/wwlogin/sso/login"
ZX_BASE = "http://zx.pzhu.cn"
REDIRECT_URI = ZX_BASE + "/Login/WeiXinLoginCallback"
TARGET_URL = ZX_BASE + "/Schedule/Schedule/MyCalendar"
STATE = "Schedule|"
APPID = "ww89f81303664ac006"
AGENTID = "1000079"

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"
)

WECOM_UA = (
    "Mozilla/5.0 (Linux; Android 10; VOG-AL10 Build/HUAWEIVOG-AL10; wv) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 "
    "Chrome/86.0.4240.99 Mobile Safari/537.36 "
    "wxwork/3.1.20 MicroMessenger/7.0.1 NetType/WIFI Language/zh"
)

CHROME_PATHS = [
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
    Path.home() / "AppData" / "Local" / "Google" / "Chrome" / "Application" / "chrome.exe",
]
EDGE_PATHS = [
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
    Path.home() / "AppData" / "Local" / "Microsoft" / "Edge" / "Application" / "msedge.exe",
]

PAGE_STATE_JS = r"""(() => {
  const nav = performance.getEntriesByType('navigation')[0];
  return {
    href: location.href,
    title: document.title,
    status: nav && typeof nav.responseStatus === 'number' ? nav.responseStatus : null,
    ready: document.readyState,
    text: document.body ? (document.body.innerText || '').replace(/\s+/g, ' ').slice(0, 160) : ''
  };
})()"""


class ZxLoginError(RuntimeError):
    """企业微信扫码或学校登录失败。"""


class CdpError(RuntimeError):
    """浏览器调试连接异常。"""


class Cdp:
    def __init__(self, ws_url: str, ua_override: str = "") -> None:
        self._ws = websocket.create_connection(ws_url, timeout=10, suppress_origin=True)
        self._next = 0
        self.events: list[dict] = []
        self._ua_override = ua_override
        self._ua_seen: set[str] = set()

    def _send_raw(self, method: str, params: dict) -> None:
        self._next += 1
        self._ws.send(
            json.dumps({"id": self._next, "method": method, "params": params})
        )

    def _handle_fetch_paused(self, params: dict) -> None:
        request_id = params.get("requestId")
        if not request_id:
            return
        request = params.get("request", {}) or {}
        url = str(request.get("url", ""))
        continue_params: dict = {"requestId": request_id}
        if self._ua_override and _is_zx_page(url):
            host = _url_host(url)
            if host and host not in self._ua_seen:
                self._ua_seen.add(host)
                print(f"企业微信 UA 已应用于：{_redact_url(url)[:120]}")
            headers = request.get("headers", {}) or {}
            new_headers = [
                {"name": str(name), "value": str(value)}
                for name, value in headers.items()
                if str(name).lower() != "user-agent"
            ]
            new_headers.append({"name": "User-Agent", "value": self._ua_override})
            continue_params["headers"] = new_headers
        self._send_raw("Fetch.continueRequest", continue_params)

    def call(self, method: str, params: dict | None = None, timeout: float = 15.0):
        self._next += 1
        message_id = self._next
        self._ws.send(
            json.dumps({"id": message_id, "method": method, "params": params or {}})
        )
        deadline = time.time() + timeout
        self._ws.settimeout(0.25)
        while time.time() < deadline:
            try:
                raw = self._ws.recv()
            except websocket.WebSocketTimeoutException:
                continue
            except websocket.WebSocketConnectionClosedException as exc:
                raise CdpError("浏览器调试连接已断开") from exc
            if not raw:
                raise CdpError("浏览器调试连接已断开")
            message = json.loads(raw)
            if message.get("id") == message_id:
                if "error" in message:
                    error = message["error"]
                    raise CdpError(f"{method} 失败：{error.get('message', error)}")
                return message.get("result", {})
            if message.get("method"):
                if message["method"] == "Fetch.requestPaused":
                    self._handle_fetch_paused(message.get("params", {}))
                else:
                    self.events.append(message)
        raise CdpError(f"{method} 超时")

    def evaluate(self, expression: str):
        result = self.call(
            "Runtime.evaluate",
            {"expression": expression, "returnByValue": True, "awaitPromise": True},
        )
        if result.get("exceptionDetails"):
            return None
        return result.get("result", {}).get("value")

    def close(self) -> None:
        try:
            self._ws.close()
        except Exception:
            pass


def _configure_console() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", line_buffering=True)
            except (OSError, ValueError):
                pass


def _url_host(url: str) -> str:
    try:
        return (urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""


def _url_path(url: str) -> str:
    try:
        return urlsplit(url).path or "/"
    except ValueError:
        return "/"


def _is_zx_page(url: str) -> bool:
    host = _url_host(url)
    return host == "zx.pzhu.cn" or host.endswith(".pzhu.cn")


def _is_login_work_page(url: str) -> bool:
    return _url_host(url) == "login.work.weixin.qq.com"


def _redact_url(url: str) -> str:
    return re.sub(r"(?i)(userId|code|state)=([^&]+)", r"\1=***", url)


def _set_cookie_names(header_value: str) -> str:
    names: list[str] = []
    for segment in header_value.split("\n"):
        first = segment.split(";", 1)[0].strip()
        if "=" in first:
            names.append(first.split("=", 1)[0].strip())
    return ", ".join(names) or "(未解析)"


def _build_login_url() -> str:
    query = urlencode(
        {
            "login_type": "CorpApp",
            "appid": APPID,
            "agentid": AGENTID,
            "redirect_uri": REDIRECT_URI,
            "state": STATE,
        }
    )
    return f"{LOGIN_URL}?{query}"


def _find_browser(preferred: str) -> Path:
    if preferred == "chrome":
        candidates = CHROME_PATHS
    elif preferred == "edge":
        candidates = EDGE_PATHS
    else:
        candidates = CHROME_PATHS + EDGE_PATHS
    for path in candidates:
        if path.is_file():
            return path
    raise ZxLoginError("未找到 Chrome 或 Edge，请用 --browser 指定")


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _wait_devtools(port: int, proc: subprocess.Popen, timeout: float = 25.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if proc.poll() is not None:
            raise ZxLoginError(f"浏览器启动失败，退出码 {proc.returncode}")
        try:
            response = requests.get(
                f"http://127.0.0.1:{port}/json/version", timeout=1
            )
            if response.ok:
                return response.json()
        except requests.RequestException:
            pass
        time.sleep(0.2)
    raise ZxLoginError("浏览器调试端口未就绪")


def _list_page_targets(port: int) -> list[dict]:
    try:
        response = requests.get(f"http://127.0.0.1:{port}/json/list", timeout=2)
        response.raise_for_status()
        targets = response.json()
    except (requests.RequestException, ValueError):
        return []
    return [item for item in targets if item.get("type") == "page"]


def _wait_page_target(port: int, proc: subprocess.Popen, want: str, timeout: float) -> str:
    deadline = time.time() + timeout
    fallback = ""
    while time.time() < deadline:
        if proc.poll() is not None:
            raise ZxLoginError(f"浏览器已退出，退出码 {proc.returncode}")
        pages = _list_page_targets(port)
        for page in pages:
            url = page.get("url", "")
            if want and want in url:
                return page.get("webSocketDebuggerUrl", "")
            if not fallback:
                fallback = page.get("webSocketDebuggerUrl", "")
        time.sleep(0.25)
    if fallback:
        return fallback
    raise ZxLoginError("没有找到浏览器页面")


def _close_browser(browser_ws: str) -> None:
    if not browser_ws:
        return
    try:
        ws = websocket.create_connection(browser_ws, timeout=5, suppress_origin=True)
        ws.send(json.dumps({"id": 1, "method": "Browser.close"}))
        ws.close()
    except Exception:
        pass


def _page_state(cdp: Cdp) -> dict:
    state = cdp.evaluate(PAGE_STATE_JS)
    return state if isinstance(state, dict) else {}


def _wait_state(cdp: Cdp, predicate, timeout: float) -> dict:
    deadline = time.time() + timeout
    last: dict = {}
    while time.time() < deadline:
        try:
            last = _page_state(cdp)
        except CdpError:
            last = {}
        if last and predicate(last):
            return last
        time.sleep(0.3)
    return last


def _all_cookies(cdp: Cdp) -> list[dict]:
    result = cdp.call("Network.getAllCookies", timeout=10)
    cookies = result.get("cookies")
    return cookies if isinstance(cookies, list) else []


def _pzhu_cookies(cdp: Cdp) -> list[dict]:
    return [
        cookie
        for cookie in _all_cookies(cdp)
        if "pzhu.cn" in str(cookie.get("domain", ""))
    ]


def _meaningful_cookies(cookies: list[dict]) -> list[dict]:
    return [
        cookie
        for cookie in cookies
        if str(cookie.get("name", "")) not in ("AspxAutoDetectCookieSupport",)
    ]


def _has_auth_cookie(cookies: list[dict]) -> bool:
    return any(
        "ASPXAUTH" in str(cookie.get("name", "")).upper() for cookie in cookies
    )


class NetworkLog:
    """记录主文档响应状态和 Set-Cookie，便于定位回调失败原因。"""

    def __init__(self) -> None:
        self._seen: set = set()
        self._urls: dict[str, str] = {}

    def consume(self, cdp: Cdp) -> None:
        for event in cdp.events:
            method = event.get("method")
            params = event.get("params", {})
            if method == "Network.responseReceived":
                if params.get("type") != "Document":
                    continue
                response = params.get("response", {}) or {}
                url = str(response.get("url", ""))
                request_id = str(params.get("requestId", ""))
                if request_id:
                    self._urls[request_id] = url
                if not _is_zx_page(url):
                    continue
                key = ("doc", request_id, response.get("status"), url)
                if key in self._seen:
                    continue
                self._seen.add(key)
                status = response.get("status")
                print(f"文档响应：HTTP {status} {_redact_url(url)[:140]}")
                if isinstance(status, int) and status >= 400 and request_id:
                    try:
                        body = cdp.call(
                            "Network.getResponseBody", {"requestId": request_id}, timeout=5
                        )
                        text = str(body.get("body", ""))
                        if body.get("base64Encoded"):
                            text = base64.b64decode(text).decode("utf-8", "replace")
                        snippet = re.sub(r"\s+", " ", text)[:300]
                        if snippet:
                            print(f"  错误页内容：{snippet}")
                    except (CdpError, ValueError):
                        pass
            elif method == "Network.responseReceivedExtraInfo":
                request_id = str(params.get("requestId", ""))
                url = self._urls.get(request_id, "")
                headers = params.get("headers") or {}
                cookie_header = ""
                for name, value in headers.items():
                    if str(name).lower() == "set-cookie":
                        cookie_header = str(value)
                        break
                if not cookie_header:
                    continue
                if not _is_zx_page(url) and "pzhu" not in cookie_header.lower():
                    continue
                key = ("cookie", request_id, cookie_header)
                if key in self._seen:
                    continue
                self._seen.add(key)
                print(f"响应 Set-Cookie：{_set_cookie_names(cookie_header)}")
        cdp.events.clear()


def _write_cookies(cookies: list[dict], path: Path) -> int:
    simple: dict[str, str] = {}
    details: list[dict] = []
    for cookie in cookies:
        name = str(cookie.get("name", ""))
        if not name:
            continue
        value = str(cookie.get("value", ""))
        simple[name] = value
        details.append(
            {
                "domain": str(cookie.get("domain", "")),
                "httpOnly": bool(cookie.get("httpOnly")),
                "name": name,
                "path": str(cookie.get("path", "/")),
                "sameSite": str(cookie.get("sameSite", "")),
                "secure": bool(cookie.get("secure")),
                "value": value,
            }
        )
    payload = {
        "cookies": simple,
        "cookie_details": details,
        "saved_time": datetime.now().astimezone().isoformat(timespec="seconds"),
        "source": "wecom_qr_login_browser",
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return len(simple)


def _verify(cookies: list[dict]) -> tuple[bool, str]:
    session = requests.Session()
    session.headers.update({"User-Agent": WECOM_UA, "Accept-Language": "zh-CN,zh;q=0.9"})
    for cookie in cookies:
        name = str(cookie.get("name", ""))
        if not name:
            continue
        session.cookies.set(
            name,
            str(cookie.get("value", "")),
            domain=str(cookie.get("domain", "")) or "zx.pzhu.cn",
            path=str(cookie.get("path", "/")) or "/",
        )
    response = session.get(TARGET_URL, timeout=30, allow_redirects=True)
    final_url = response.url
    if response.status_code != 200:
        return False, f"HTTP {response.status_code}（{final_url}）"
    if "/Login/" in final_url or "WeiXinLogin" in final_url:
        return False, f"仍被重定向到登录页（{final_url}）"
    if "请在企业微信中打开" in response.text:
        return False, "返回“请在企业微信中打开”提示，企业微信 UA 未被接受"
    match = re.search(r"<title[^>]*>(.*?)</title>", response.text, re.S | re.I)
    title = re.sub(r"\s+", " ", match.group(1)).strip() if match else ""
    if "error" in title.lower() or "404" in title:
        return False, f"返回错误页：{title}（{final_url}）"
    return True, f"HTTP 200, {len(response.content)} bytes, title={title or '(无)'}, url={final_url}"


def _write_token(token: str, path: Path) -> None:
    payload = {
        "access_token": token,
        "saved_time": datetime.now().astimezone().isoformat(timespec="seconds"),
        "source": "wecom_qr_login_browser",
        "note": "Authorization: Bearer <access_token>; cookie not required",
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _verify_token(token: str) -> tuple[bool, str]:
    try:
        response = requests.get(
            ZX_BASE + "/api/Sch/GetTeachingWeeks",
            params={"year": datetime.now().year},
            headers={"Authorization": "Bearer " + token, "Accept": "application/json"},
            timeout=30,
        )
    except requests.RequestException as exc:
        return False, f"请求失败：{exc}"
    if response.status_code in (401, 403):
        return False, f"HTTP {response.status_code}，token 未被接受"
    if response.status_code != 200:
        return False, f"HTTP {response.status_code}"
    try:
        data = response.json()
    except ValueError:
        return False, "响应不是 JSON"
    if not isinstance(data, list) or not data:
        return False, "学期列表为空或结构异常"
    return True, f"GetTeachingWeeks 返回 {len(data)} 个学期"


def _probe(cdp: Cdp) -> int:
    state = _wait_state(
        cdp,
        lambda s: _is_login_work_page(s.get("href", ""))
        and s.get("ready") == "complete",
        30,
    )
    print(f"扫码页：{state.get('href') or '(未知)'}")
    print(f"标题：{state.get('title') or '(无标题)'}")
    print(f"HTTP：{state.get('status')} ready={state.get('ready')}")
    text = (state.get("text") or "").strip()
    print(f"页面文本：{text[:120] or '(空)'}")

    cdp.call("Page.navigate", {"url": ZX_BASE + "/"})
    school = _wait_state(
        cdp,
        lambda s: not _is_login_work_page(s.get("href", ""))
        and s.get("ready") == "complete",
        20,
    )
    print(
        f"学校首页：{school.get('href')} 标题={school.get('title') or '(无)'} "
        f"HTTP={school.get('status')}"
    )

    all_cookies = _all_cookies(cdp)
    pzhu = [c for c in all_cookies if "pzhu.cn" in str(c.get("domain", ""))]
    print(f"CDP 读取 Cookie：全部 {len(all_cookies)} 个，pzhu.cn {len(pzhu)} 个")
    for cookie in pzhu:
        print(
            f"  {cookie.get('name')} domain={cookie.get('domain')} "
            f"path={cookie.get('path')} httpOnly={cookie.get('httpOnly')}"
        )

    probe_path = Path(tempfile.gettempdir()) / f"zx_cookie_probe_{time.time_ns()}.json"
    _write_cookies(all_cookies, probe_path)
    loaded = json.loads(probe_path.read_text(encoding="utf-8"))
    expected = {
        str(c.get("name")): str(c.get("value"))
        for c in all_cookies
        if c.get("name")
    }
    print(
        f"保存回读：{'通过' if loaded.get('cookies') == expected else '不一致'}"
        f"（{probe_path}，{len(expected)} 个）"
    )
    if pzhu:
        ok, detail = _verify(pzhu)
        print(f"验证逻辑自检（未登录状态应判定失败）：ok={ok} {detail}")
    else:
        print("验证逻辑自检：跳过（学校首页未下发 pzhu.cn Cookie）")
    return 0


def main(argv: list[str] | None = None) -> int:
    _configure_console()
    parser = argparse.ArgumentParser(
        prog="Main.py zx-login",
        description="企业微信扫码获取 zx.pzhu.cn Cookie 与课表 Bearer token（浏览器版）",
    )
    parser.add_argument(
        "--cookies",
        default=str(DEFAULT_COOKIES),
        help=f"保存路径（默认 {DEFAULT_COOKIES}）",
    )
    parser.add_argument(
        "--token",
        default=str(DEFAULT_TOKEN),
        help=f"token 保存路径（默认 {DEFAULT_TOKEN}）",
    )
    parser.add_argument(
        "--browser",
        choices=["auto", "chrome", "edge"],
        default="auto",
        help="使用哪个浏览器（默认 auto）",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=420,
        help="等待扫码的秒数（默认 420）",
    )
    parser.add_argument(
        "--probe",
        action="store_true",
        help="只检查浏览器、扫码页和 Cookie 读取，不等待扫码",
    )
    parser.add_argument(
        "--keep-open",
        action="store_true",
        help="结束后不关闭浏览器（保留临时配置目录）",
    )
    args = parser.parse_args(argv)

    exe = _find_browser(args.browser)
    port = _free_port()
    profile = Path(tempfile.mkdtemp(prefix="zx-browser-profile-"))
    login_url = _build_login_url()
    print(f"浏览器：{exe}")
    print(f"配置目录：{profile}")

    proc = subprocess.Popen(
        [
            str(exe),
            f"--remote-debugging-port={port}",
            "--remote-allow-origins=*",
            f"--user-data-dir={profile}",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-session-crashed-bubble",
            "--hide-crash-restore-bubble",
            login_url,
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    cdp: Cdp | None = None
    browser_ws = ""
    try:
        version = _wait_devtools(port, proc)
        browser_ws = str(version.get("webSocketDebuggerUrl", ""))
        page_ws = _wait_page_target(port, proc, "login.work.weixin.qq.com", 25)
        cdp = Cdp(page_ws, ua_override=WECOM_UA)
        cdp.call("Network.enable")
        cdp.call("Page.enable")
        cdp.call(
            "Fetch.enable",
            {"patterns": [{"urlPattern": "*zx.pzhu.cn*", "requestStage": "Request"}]},
        )

        current = cdp.evaluate("location.href") or ""
        if not _is_login_work_page(str(current)):
            cdp.call("Page.navigate", {"url": login_url})

        if args.probe:
            return _probe(cdp)

        state = _wait_state(
            cdp,
            lambda s: _is_login_work_page(s.get("href", ""))
            and s.get("ready") == "complete",
            30,
        )
        print(f"扫码页已打开：{state.get('title') or '(无标题)'}")
        print("=" * 56)
        print("请用企业微信扫描浏览器窗口里的二维码，并在手机上确认。")
        print("二维码过期就按 F5 刷新浏览器页面，不用重跑脚本。")
        print("=" * 56)

        deadline = time.time() + max(30, args.timeout)
        last_note = time.time()
        zx_since: float | None = None
        cookies: list[dict] = []
        netlog = NetworkLog()
        while time.time() < deadline:
            try:
                state = _page_state(cdp)
            except CdpError as exc:
                raise ZxLoginError(str(exc)) from exc
            netlog.consume(cdp)
            href = str(state.get("href", ""))
            status = state.get("status")

            if _is_zx_page(href):
                if zx_since is None:
                    zx_since = time.time()
                    print(f"已进入学校页面：{_redact_url(href)[:160]}")
                found = _pzhu_cookies(cdp)
                if _has_auth_cookie(found):
                    cookies = found
                    count = _write_cookies(cookies, Path(args.cookies))
                    print(
                        f"已捕获登录 Cookie 并保存：{args.cookies}（{count} 个）"
                    )
                    break
                if isinstance(status, int) and status >= 400:
                    if time.time() - zx_since > 10:
                        raise ZxLoginError(
                            f"学校页面返回 HTTP {status}，未捕获登录 Cookie"
                            f"（{state.get('title') or '无标题'}）"
                        )
                landed = (
                    not _url_path(href).startswith("/Login/")
                    and state.get("ready") == "complete"
                )
                if landed:
                    if _meaningful_cookies(found):
                        settle = time.time() + 3
                        while time.time() < settle:
                            time.sleep(0.5)
                            netlog.consume(cdp)
                            found = _pzhu_cookies(cdp)
                            if _has_auth_cookie(found):
                                break
                        cookies = found
                        count = _write_cookies(cookies, Path(args.cookies))
                        print(
                            f"已捕获 Cookie 并保存：{args.cookies}（{count} 个）"
                        )
                        break
                    if time.time() - zx_since > 10:
                        raise ZxLoginError(
                            "学校页面已打开，但没有下发登录 Cookie："
                            + (", ".join(str(c.get("name")) for c in found) or "(无)")
                        )
                elif (
                    _url_path(href).startswith("/Login/WeiXinLogin")
                    and time.time() - zx_since > 8
                ):
                    raise ZxLoginError("学校登录未生效：被重定向回登录页")

            if time.time() - last_note >= 10:
                print(f"等待扫码... 当前：{_redact_url(href)[:110] or '(未知)'}")
                last_note = time.time()
            time.sleep(1.5)
        else:
            netlog.consume(cdp)
            raise TimeoutError("等待扫码超时")

        netlog.consume(cdp)
        print(f"已获取 pzhu.cn Cookie {len(cookies)} 个：")
        for cookie in cookies:
            print(
                f"  {cookie.get('name')} domain={cookie.get('domain')} "
                f"path={cookie.get('path')} httpOnly={cookie.get('httpOnly')}"
            )

        print("正在用浏览器确认课表页...")
        cdp.call("Page.navigate", {"url": TARGET_URL})
        final = _wait_state(
            cdp,
            lambda s: _is_zx_page(s.get("href", ""))
            and (
                _url_path(s.get("href", "")) == "/Schedule/Schedule/MyCalendar"
                or _url_path(s.get("href", "")).startswith("/Login/")
            )
            and s.get("ready") == "complete",
            25,
        )
        final_href = str(final.get("href", ""))
        final_status = final.get("status")
        netlog.consume(cdp)
        if isinstance(final_status, int) and final_status >= 400:
            raise ZxLoginError(
                f"课表页返回 HTTP {final_status}"
                f"（{final.get('title') or '无标题'}）："
                f"{(final.get('text') or '')[:120]}"
            )
        if _url_path(final_href).startswith("/Login/"):
            raise ZxLoginError(
                f"登录后仍被重定向到登录页（{_redact_url(final_href)}）"
            )
        refreshed = _pzhu_cookies(cdp)
        if refreshed:
            cookies = refreshed
            _write_cookies(cookies, Path(args.cookies))
        print(
            f"浏览器访问课表页：{_redact_url(final_href)} "
            f"标题={final.get('title') or '(无)'}"
        )
        count = _write_cookies(cookies, Path(args.cookies))
        print(f"已保存 {count} 个 Cookie：{args.cookies}")

        ok, detail = _verify(cookies)
        print(("Cookie 验证通过：" if ok else "Cookie 验证未通过：") + detail)

        token = str(
            cdp.evaluate("localStorage.getItem('accessToken') || ''") or ""
        ).strip()
        if not token:
            print("未能在页面 localStorage 中找到 accessToken", file=sys.stderr)
            return 1
        token_ok, token_detail = _verify_token(token)
        print(
            ("Token 验证通过：" if token_ok else "Token 验证未通过：") + token_detail
        )
        if token_ok:
            _write_token(token, Path(args.token))
            print(
                f"已保存 accessToken：{args.token}"
                f"（{token[:6]}…{token[-4:]}，共 {len(token)} 字符）"
            )
        return 0 if (ok and token_ok) else 1
    except (ZxLoginError, CdpError, TimeoutError, ValueError, OSError) as exc:
        print(f"失败：{exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\n已取消。", file=sys.stderr)
        return 130
    finally:
        if cdp is not None:
            cdp.close()
        if not args.keep_open:
            _close_browser(browser_ws)
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
            shutil.rmtree(profile, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
