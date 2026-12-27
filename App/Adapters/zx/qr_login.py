"""企业微信扫码登录 zx.pzhu.cn：纯 HTTP 二维码、状态、回调链与免扫码刷新。

登录页、二维码、状态轮询与学校回调全部由 requests 直连。扫码成功后同一
会话跟随回调链（容忍回调先下发 Cookie 再返回错误页），从 MyCalendar 页面
隐藏域 accessToken 解析 token，并用 GetTeachingWeeks 验证。已保存 Cookie 未
失效时，refresh_login 可经门户 SSO（RedirectWithUserInfo → SsoUrl）免扫码
换发新 token 并滚动保存 Cookie。所有保存路径由调用方传入，库内不含任何
App 路径常量。
"""
from __future__ import annotations

import base64
import html as html_lib
import json
import random
import re
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

import requests

LOGIN_URL = "https://login.work.weixin.qq.com/wwlogin/sso/login"
ZX_BASE = "http://zx.pzhu.cn"
REDIRECT_URI = ZX_BASE + "/Login/WeiXinLoginCallback"
TARGET_URL = ZX_BASE + "/Schedule/Schedule/MyCalendar"
STATE = "Schedule|"
APPID = "ww89f81303664ac006"
AGENTID = "1000079"

WECOM_UA = (
    "Mozilla/5.0 (Linux; Android 10; VOG-AL10 Build/HUAWEIVOG-AL10; wv) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 "
    "Chrome/86.0.4240.99 Mobile Safari/537.36 "
    "wxwork/3.1.20 MicroMessenger/7.0.1 NetType/WIFI Language/zh"
)


class ZxLoginError(RuntimeError):
    """企业微信扫码或学校登录失败。"""


class ZxSessionExpired(ZxLoginError):
    """已保存的智行 Cookie 被上游拒绝，需要重新扫码登录。"""


STATUS_URL = (
    "https://login.work.weixin.qq.com/wwlogin/monoApi/sso/login/getWebQrCodeStatus"
)
QR_HOST = "https://login.work.weixin.qq.com"

_STATUS_NAMES = {
    "QRCODE_SCAN_NEVER": 0,
    "QRCODE_SCAN_ING": 1,
    "QRCODE_SCAN_SUCC": 2,
    "QRCODE_SCAN_FAIL": 3,
    "QRCODE_SCAN_PC_BIND": 4,
    "QRCODE_SCAN_ERR": 100,
}

_STATE_MESSAGES = {
    "waiting": "请用企业微信扫码…",
    "scanned": "已扫码，请在手机上确认…",
    "confirmed": "已扫码，请在企业微信中确认登录…",
    "success": "扫码成功，正在获取登录凭据…",
    "expired": "二维码已失效，请重新获取。",
    "error": "扫码状态异常，请重新获取二维码。",
}

_SSO_KEY = "this_is_a_32bytes_long_key_1234567890!"
_SSO_PLAIN = (
    f"{ZX_BASE}//Login/SsoUrl?url={ZX_BASE}//Schedule/Schedule/MyCalendar"
    "&userInfo=@userInfo"
)
_SSO_TRIGGER = f"{ZX_BASE}/DataCenter/Portal/RedirectWithUserInfo?url="
_INPUT_PATTERN = re.compile(r'id="accessToken"[^>]*value="([^"]+)"', re.I)


def prepare_qr_login() -> tuple[dict, bytes]:
    """获取登录页并下载二维码，返回 (会话上下文, PNG 字节)。"""
    session = requests.Session()
    session.headers.update(
        {"User-Agent": WECOM_UA, "Accept-Language": "zh-CN,zh;q=0.9"}
    )
    params = {
        "login_type": "CorpApp",
        "appid": APPID,
        "agentid": AGENTID,
        "redirect_uri": REDIRECT_URI,
        "state": STATE,
    }
    try:
        response = session.get(LOGIN_URL, params=params, timeout=30)
        response.raise_for_status()
    except requests.RequestException as exc:
        raise ZxLoginError(f"连不上企业微信登录页：{exc}") from exc

    fields = _parse_login_page(response.text)
    qr_url = _absolute_qr_url(fields["qr_url"], fields["web_key"])
    try:
        qr = session.get(qr_url, headers={"Referer": response.url}, timeout=30)
        qr.raise_for_status()
    except requests.RequestException as exc:
        raise ZxLoginError(f"获取企业微信二维码失败：{exc}") from exc
    content_type = qr.headers.get("Content-Type", "")
    if not content_type.startswith("image/") or not qr.content:
        raise ZxLoginError(
            f"二维码下载失败：HTTP {qr.status_code}, {content_type or '未知类型'}"
        )

    context = {
        "session": session,
        "web_key": fields["web_key"],
        "signature": fields["signature"],
        "referer": response.url,
        "redirect_uri": fields["redirect_uri"],
        "state": fields["state"],
        "last_status": 0,
    }
    return context, qr.content


def poll_qr_login_once(context: dict) -> dict:
    """轮询一次扫码状态。

    返回 ``{"status": int, "state": str, "auth_code": str, "message": str}``；
    ``state`` 为 waiting/scanned/confirmed/success/expired/error 之一。
    """
    session = context["session"]
    params = {
        "lang": "zh_CN",
        "ajax": "1",
        "f": "json",
        "random": str(random.randint(1, 2**31 - 1)),
    }
    headers = {
        "Authorization": context["signature"],
        "Content-Type": "application/json",
        "Origin": "https://login.work.weixin.qq.com",
        "Referer": context["referer"],
    }
    try:
        response = session.post(
            STATUS_URL,
            params=params,
            json={"webKey": context["web_key"], "lastStatus": context["last_status"]},
            headers=headers,
            timeout=45,
        )
    except requests.RequestException as exc:
        raise ZxLoginError(f"扫码状态请求失败：{exc}") from exc
    if response.status_code != 200:
        raise ZxLoginError(f"扫码状态接口返回 HTTP {response.status_code}")
    try:
        payload = response.json()
    except ValueError as exc:
        raise ZxLoginError("扫码状态接口返回的不是 JSON") from exc
    if not isinstance(payload, dict):
        raise ZxLoginError("扫码状态接口返回格式异常")

    data = payload.get("data")
    if not isinstance(data, dict):
        result = payload.get("result")
        if isinstance(result, dict):
            raise ZxLoginError(
                f"扫码状态接口错误 {result.get('errCode')}: "
                f"{result.get('humanMessage', '')}"
            )
        raise ZxLoginError("扫码状态接口返回格式异常")
    if data.get("errCode"):
        raise ZxLoginError(
            f"扫码状态接口错误 {data.get('errCode')}: {data.get('errMsg', '')}"
        )

    status = _status_number(data)
    if status >= 0:
        context["last_status"] = status
    state = _state_name(status)
    return {
        "status": status,
        "state": state,
        "auth_code": _auth_code(data),
        "message": _STATE_MESSAGES.get(state, ""),
    }


def complete_login(
    context: dict,
    *,
    cookies_path: str | Path,
    token_path: str | Path,
) -> dict:
    """扫码确认后：纯 HTTP 跟随学校回调链，从 HTML 提取 accessToken 并保存。"""
    session = context["session"]
    auth_code = str(context.get("auth_code") or "")
    if not auth_code:
        raise ZxLoginError("扫码已确认，但企业微信没有返回授权码，请重新扫码。")

    callback_url = _with_code(
        str(context["redirect_uri"]), auth_code, str(context["state"])
    )
    hops = _follow_login(session, callback_url)
    cookies = _pzhu_cookies(session)
    if not _has_auth_cookie(cookies):
        names = sorted(
            {str(cookie.get("name") or "") for cookie in cookies if cookie.get("name")}
        )
        detail = "、".join(names) if names else "无"
        raise ZxLoginError(
            f"学校登录回调未下发登录 Cookie（{_chain_detail(hops)}；"
            f"pzhu Cookie：{detail}），请重新扫码。"
        )
    try:
        _write_cookies(cookies, Path(cookies_path), source="wecom_qr_login_web")
    except OSError as exc:
        raise ZxLoginError(f"Cookie 保存失败：{exc}") from exc

    for hop in hops:
        if not _is_pzhu_url(str(hop.get("url") or "")):
            continue
        token = _first_valid_token(str(hop.get("text") or ""))
        if token:
            _save_token(token, Path(token_path))
            return {
                "token_saved": True,
                "method": "html",
                "cookie_count": len(cookies),
            }

    page = _open_schedule_page(session)
    token = _first_valid_token(page.text)
    if not token:
        raise ZxLoginError(
            "登录 Cookie 已保存，但回调链 HTML 中没有 accessToken"
            f"（{_chain_detail(hops)}）；请重新扫码。"
        )
    _save_token(token, Path(token_path))
    return {"token_saved": True, "method": "html", "cookie_count": len(cookies)}


def refresh_login(
    *,
    cookies_path: str | Path,
    token_path: str | Path,
) -> dict:
    """用已保存的登录 Cookie 经门户 SSO 免扫码换发新 token。

    链路：RedirectWithUserInfo 携带旧 Cookie → 302 到 SsoUrl（服务器把
    userInfo 占位替换为当前身份）→ 全新会话跟随 → MyCalendar 隐藏域
    accessToken。成功时滚动保存新 Cookie。
    """
    cookies = _load_cookies(Path(cookies_path))
    if not _has_auth_cookie(cookies):
        raise ZxSessionExpired("登录 Cookie 中没有 ASPXAUTH，请扫码更新。")

    session = requests.Session()
    session.headers.update(
        {"User-Agent": WECOM_UA, "Accept-Language": "zh-CN,zh;q=0.9"}
    )
    for cookie in cookies:
        session.cookies.set(
            str(cookie.get("name") or ""),
            str(cookie.get("value") or ""),
            domain=str(cookie.get("domain") or "zx.pzhu.cn"),
            path=str(cookie.get("path") or "/"),
        )

    try:
        response = session.get(
            _SSO_TRIGGER + _sso_encrypt(_SSO_PLAIN),
            timeout=30,
            allow_redirects=False,
        )
    except requests.RequestException as exc:
        raise ZxLoginError(f"SSO 刷新请求失败：{exc}") from exc
    location = response.headers.get("Location", "")
    if response.status_code not in (301, 302, 303, 307) or "SsoUrl" not in location:
        raise ZxSessionExpired("登录会话已失效，无法免扫码刷新，请扫码更新。")
    user_info = _user_info_of(location)
    if not user_info or "@userInfo" in user_info:
        raise ZxSessionExpired("SSO 网关没有识别当前登录身份，请扫码更新。")

    fresh = requests.Session()
    fresh.headers.update(
        {"User-Agent": WECOM_UA, "Accept-Language": "zh-CN,zh;q=0.9"}
    )
    hops = _follow_login(fresh, urljoin(ZX_BASE + "/", location), max_hops=4)
    token = ""
    for hop in hops:
        token = _first_valid_token(str(hop.get("text") or ""))
        if token:
            break
    if not token:
        page = _open_schedule_page(fresh)
        token = _first_valid_token(page.text)
    if not token:
        raise ZxSessionExpired("SSO 换发完成但页面中没有 accessToken，请扫码更新。")
    _save_token(token, Path(token_path), source="wecom_sso_refresh")

    fresh_cookies = _pzhu_cookies(fresh)
    cookie_refreshed = _has_auth_cookie(fresh_cookies)
    if cookie_refreshed:
        try:
            _write_cookies(
                fresh_cookies, Path(cookies_path), source="wecom_sso_refresh"
            )
        except OSError:
            cookie_refreshed = False
    return {
        "token_saved": True,
        "cookie_refreshed": cookie_refreshed,
        "cookie_count": len(fresh_cookies),
        "method": "sso",
    }


def _first_valid_token(html: str) -> str:
    token = _token_from_hidden_input(html)
    if token and _verify_token(token)[0]:
        return token
    return ""


def _save_token(
    token: str, path: Path, *, source: str = "wecom_qr_login_web"
) -> None:
    try:
        _write_token(token, path, source=source)
    except OSError as exc:
        raise ZxLoginError(f"Token 保存失败：{exc}") from exc


def _chain_detail(hops: list[dict]) -> str:
    parts = []
    for hop in hops:
        path = urlsplit(str(hop.get("url") or "")).path or "/"
        parts.append(f"HTTP {hop.get('status')} {path}")
    return " → ".join(parts) or "(无响应)"


def _sso_encrypt(plain: str) -> str:
    """复刻页面 encryptString：XOR 循环密钥后 base64url（去填充）。"""
    raw = plain.encode("utf-8")
    key = _SSO_KEY.encode("ascii")
    masked = bytes(byte ^ key[index % len(key)] for index, byte in enumerate(raw))
    return base64.urlsafe_b64encode(masked).decode("ascii").rstrip("=")


def _user_info_of(location: str) -> str:
    for key, value in parse_qsl(urlsplit(location).query, keep_blank_values=True):
        if key == "userInfo":
            return value
    return ""


def _load_cookies(path: Path) -> list[dict]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ZxSessionExpired("还没有保存过登录 Cookie，请先扫码更新。") from exc
    except (OSError, ValueError) as exc:
        raise ZxLoginError(f"登录 Cookie 读取失败：{exc}") from exc
    details = payload.get("cookie_details") if isinstance(payload, dict) else None
    if isinstance(details, list) and details:
        found = [
            item for item in details if isinstance(item, dict) and item.get("name")
        ]
        if found:
            return found
    simple = payload.get("cookies") if isinstance(payload, dict) else None
    if isinstance(simple, dict) and simple:
        return [
            {"name": name, "value": value, "domain": "zx.pzhu.cn", "path": "/"}
            for name, value in simple.items()
        ]
    raise ZxSessionExpired("登录 Cookie 文件格式异常，请重新扫码。")


def _extract_nuxt(html: str) -> dict:
    marker = "window.__NUXT__="
    start = html.find(marker)
    if start < 0:
        raise ZxLoginError("企业微信登录页结构变化：未找到 __NUXT__ 数据")
    brace = html.find("{", start + len(marker))
    if brace < 0:
        raise ZxLoginError("企业微信登录页结构变化：__NUXT__ 没有对象")
    depth = 0
    in_string = False
    escaped = False
    for index in range(brace, len(html)):
        char = html[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(html[brace : index + 1])
                except json.JSONDecodeError:
                    fields = _parse_page_regex(html)
                    if fields:
                        return {
                            "data": [fields],
                            "sessionSignature": fields.get("signature", ""),
                        }
                    raise ZxLoginError(
                        "企业微信登录页结构变化：__NUXT__ 不是有效 JSON"
                    ) from None
    raise ZxLoginError("企业微信登录页结构变化：__NUXT__ 不完整")


def _parse_page_regex(html: str) -> dict | None:
    def grab(name: str) -> str:
        match = re.search(rf'"{name}"\s*:\s*"([^"]*)"', html)
        return match.group(1) if match else ""

    web_key = grab("web_key")
    signature = grab("sessionSignature")
    if not web_key or not signature:
        return None
    return {
        "web_key": web_key,
        "qr_url": grab("qrUrl"),
        "signature": signature,
        "redirect_uri": grab("redirect_uri"),
        "state": grab("state"),
    }


def _parse_login_page(html: str) -> dict:
    nuxt = _extract_nuxt(html)
    items = nuxt.get("data") or []
    item = items[0] if items and isinstance(items[0], dict) else {}
    settings = item.get("settings") if isinstance(item.get("settings"), dict) else {}
    error = item.get("errCode") or settings.get("errCode")
    if error:
        message = item.get("errMsg") or settings.get("errMsg") or "未知错误"
        raise ZxLoginError(f"企业微信登录页返回错误 {error}: {message}")

    web_key = str(item.get("web_key") or settings.get("web_key") or "")
    qr_url = str(item.get("qrUrl") or settings.get("qrUrl") or "")
    signature = str(nuxt.get("sessionSignature") or "")
    if not web_key or not signature:
        raise ZxLoginError("企业微信登录页结构变化：缺少 web_key 或 sessionSignature")
    return {
        "web_key": web_key,
        "qr_url": qr_url,
        "signature": signature,
        "redirect_uri": str(item.get("redirect_uri") or REDIRECT_URI),
        "state": str(item.get("state") or STATE),
    }


def _absolute_qr_url(qr_url: str, web_key: str) -> str:
    if qr_url.startswith("//"):
        qr_url = "https:" + qr_url
    elif qr_url.startswith("/"):
        qr_url = QR_HOST + qr_url
    if not qr_url or "key=undefined" in qr_url:
        qr_url = f"{QR_HOST}/wwlogin/sso/qrcode?key={web_key}"
    return qr_url


def _status_number(data: dict) -> int:
    raw = data.get("status")
    if isinstance(raw, int):
        return raw
    return _STATUS_NAMES.get(str(raw), -1)


def _state_name(status: int) -> str:
    if status == 0:
        return "waiting"
    if status == 1:
        return "scanned"
    if status == 4:
        return "confirmed"
    if status == 2:
        return "success"
    if status == 3:
        return "expired"
    return "error"


def _auth_code(data: dict) -> str:
    for key in ("auth_code", "authCode", "code"):
        value = data.get(key)
        if value:
            return str(value)
    return ""


def _with_code(redirect_uri: str, code: str, state: str) -> str:
    parts = urlsplit(redirect_uri)
    query = parse_qsl(parts.query, keep_blank_values=True)
    query.extend([("code", code), ("state", state)])
    return urlunsplit(
        (parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment)
    )


def _follow_login(
    session: requests.Session, callback_url: str, max_hops: int = 6
) -> list[dict]:
    """跟随回调链，返回每一跳的 ``{url, status, text}``。

    学校可能先下发 Cookie 再返回 4xx/5xx，因此不在状态码上中断；
    是否登录成功由 Cookie 与 token 提取结果判定。
    """
    hops: list[dict] = []
    current = callback_url
    for _ in range(max_hops):
        try:
            response = session.get(current, timeout=30, allow_redirects=False)
        except requests.RequestException as exc:
            raise ZxLoginError(f"学校登录回调请求失败：{exc}") from exc
        hops.append(
            {
                "url": str(response.url),
                "status": response.status_code,
                "text": response.text,
            }
        )
        location = response.headers.get("Location", "")
        if 300 <= response.status_code < 400 and location:
            current = urljoin(current, location)
            continue
        break
    if not hops:
        raise ZxLoginError("学校登录回调没有响应")
    return hops


def _is_pzhu_url(url: str) -> bool:
    host = (urlsplit(url).hostname or "").lower()
    return host == "zx.pzhu.cn" or host.endswith(".pzhu.cn")


def _pzhu_cookies(session: requests.Session) -> list[dict]:
    cookies: list[dict] = []
    for cookie in session.cookies:
        domain = cookie.domain or ""
        if "pzhu.cn" not in domain:
            continue
        rest = getattr(cookie, "_rest", {}) or {}
        cookies.append(
            {
                "domain": domain,
                "httpOnly": bool(rest.get("HttpOnly") or rest.get("httponly")),
                "name": cookie.name,
                "path": cookie.path or "/",
                "sameSite": rest.get("SameSite") or rest.get("sameSite") or "",
                "secure": bool(cookie.secure),
                "value": cookie.value,
            }
        )
    return cookies


def _open_schedule_page(session: requests.Session) -> requests.Response:
    try:
        response = session.get(TARGET_URL, timeout=30, allow_redirects=True)
    except requests.RequestException as exc:
        raise ZxLoginError(f"课表页请求失败：{exc}") from exc
    final_url = response.url
    final_host = (urlsplit(final_url).hostname or "").lower()
    if response.status_code != 200:
        raise ZxLoginError(f"课表页返回 HTTP {response.status_code}（{final_url}）")
    if not (final_host == "zx.pzhu.cn" or final_host.endswith(".pzhu.cn")):
        raise ZxSessionExpired(
            f"登录后跳转到了校外页面（{final_url}），Cookie 可能无效，请重新扫码。"
        )
    if "/Login/" in (urlsplit(final_url).path or "/") or "WeiXinLogin" in final_url:
        raise ZxSessionExpired("登录后仍被重定向到登录页，Cookie 可能无效，请重新扫码。")
    if "请在企业微信中打开" in response.text:
        raise ZxSessionExpired("课表页要求在企业微信中打开，请重新扫码。")
    match = re.search(r"<title[^>]*>(.*?)</title>", response.text, re.S | re.I)
    title = re.sub(r"\s+", " ", match.group(1)).strip() if match else ""
    if "error" in title.lower() or "404" in title:
        raise ZxLoginError(f"课表页返回错误页：{title}（{final_url}）")
    return response


def _token_from_hidden_input(html: str) -> str:
    match = _INPUT_PATTERN.search(html)
    if not match:
        return ""
    try:
        payload = json.loads(html_lib.unescape(match.group(1)))
    except ValueError:
        return ""
    if not isinstance(payload, dict):
        return ""
    token = payload.get("access_token")
    return str(token).strip() if token else ""


def _has_auth_cookie(cookies: list[dict]) -> bool:
    return any(
        "ASPXAUTH" in str(cookie.get("name", "")).upper() for cookie in cookies
    )


def _write_cookies(
    cookies: list[dict], path: Path, *, source: str = "wecom_qr_login_web"
) -> int:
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
        "source": source,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return len(simple)


def _write_token(
    token: str, path: Path, *, source: str = "wecom_qr_login_web"
) -> None:
    payload = {
        "access_token": token,
        "saved_time": datetime.now().astimezone().isoformat(timespec="seconds"),
        "source": source,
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

