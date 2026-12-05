"""智行校园课表接口传输层：Bearer token、禁重定向请求与进程内 TTL 缓存。

zx.pzhu.cn 的日历接口只认 ``Authorization: Bearer <token>``。token 由
``qr_login.py`` 的企业微信扫码流程签发；本模块只负责「读 token → 请求 → 缓存」，
token 文件路径由调用方传入，库内不含任何 App 路径常量。
"""
from __future__ import annotations

import http.client
import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

_API_BASE = "http://zx.pzhu.cn"
_EVENTS_PATH = "/api/Sch/GetMyEvents"
_WEEKS_PATH = "/api/Sch/GetTeachingWeeks"
_TIMEOUT = 10.0
_EVENT_TTL = 60.0
_WEEKS_TTL = 3600.0


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """拒绝重定向：Authorization 头不能随 30x 转发到其他主机。"""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)

_cache_lock = threading.Lock()
_events_cache: dict[tuple[str, int, int], tuple[float, list[dict]]] = {}
_weeks_cache: dict[tuple[str, int], tuple[float, list[dict]]] = {}


class ZxScheduleError(Exception):
    """智行校园课表获取失败（token 缺失/过期、网络或响应异常）。"""


class ZxAuthError(ZxScheduleError):
    """token 缺失、格式异常或已被上游拒绝（401/403），需重新扫码登录。"""


def _load_token(token_path: str | Path) -> str:
    try:
        payload = json.loads(Path(token_path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ZxAuthError(
            "还没有保存智行校园 token，请先扫码登录获取并写入 zx_token.json"
        ) from None
    except (OSError, json.JSONDecodeError) as exc:
        raise ZxAuthError(f"智行校园 token 读取失败：{exc}") from exc
    token = str(payload.get("access_token") or "").strip() if isinstance(payload, dict) else ""
    if not token:
        raise ZxAuthError("智行校园 token 文件里没有 access_token")
    if not token.isascii() or any(ch.isspace() or not ch.isprintable() for ch in token):
        raise ZxAuthError("智行校园 token 格式异常，请重新抓包更新 zx_token.json")
    return token


def _get_json(
    token: str,
    path: str,
    query: dict,
    *,
    timeout: float = _TIMEOUT,
) -> object:
    url = _API_BASE + path + "?" + urllib.parse.urlencode(query)
    try:
        request = urllib.request.Request(
            url,
            headers={"Authorization": "Bearer " + token, "Accept": "application/json"},
        )
    except ValueError:
        raise ZxAuthError("智行校园 token 格式异常，无法发起请求") from None
    try:
        with _OPENER.open(request, timeout=timeout) as response:
            raw = response.read()
    except urllib.error.HTTPError as exc:
        code = exc.code
        exc.close()
        if code in (401, 403):
            raise ZxAuthError(
                f"智行校园登录已过期（HTTP {code}），需要重新扫码登录更新 zx_token.json"
            ) from None
        raise ZxScheduleError(f"智行校园接口返回 HTTP {code}") from None
    except urllib.error.URLError as exc:
        raise ZxScheduleError(f"连不上智行校园：{exc.reason}") from exc
    except http.client.HTTPException as exc:
        raise ZxScheduleError(f"智行校园响应中断：{type(exc).__name__}") from exc
    except ValueError:
        raise ZxScheduleError("智行校园请求参数异常") from None
    except OSError as exc:
        raise ZxScheduleError(f"智行校园请求失败：{exc}") from exc
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ZxScheduleError("智行校园返回的不是有效 JSON，可能需要重新抓包登录") from exc


def fetch_month(
    token_path: str | Path,
    year: int,
    month: int,
    *,
    ttl: float = _EVENT_TTL,
    timeout: float = _TIMEOUT,
) -> list[dict]:
    """拉取某个月的日历事件；同一进程内按 TTL 缓存。"""
    key = (str(Path(token_path)), int(year), int(month))
    now = time.monotonic()
    with _cache_lock:
        hit = _events_cache.get(key)
    if hit is not None and hit[0] > now:
        return [dict(row) for row in hit[1]]

    token = _load_token(token_path)
    payload = _get_json(
        token,
        _EVENTS_PATH,
        {"year": int(year), "month": int(month), "showRejectEvent": "false"},
        timeout=timeout,
    )
    if not isinstance(payload, list):
        raise ZxScheduleError("智行校园课表返回格式异常（不是事件列表）")
    rows = [row for row in payload if isinstance(row, dict)]
    with _cache_lock:
        _events_cache[key] = (time.monotonic() + max(1.0, float(ttl)), rows)
    return [dict(row) for row in rows]


def fetch_teaching_weeks(
    token_path: str | Path,
    year: int,
    *,
    ttl: float = _WEEKS_TTL,
    timeout: float = _TIMEOUT,
) -> list[dict]:
    """拉取教学周区间（学期起止日期）；学期日期很少变，缓存 1 小时。"""
    key = (str(Path(token_path)), int(year))
    now = time.monotonic()
    with _cache_lock:
        hit = _weeks_cache.get(key)
    if hit is not None and hit[0] > now:
        return [dict(row) for row in hit[1]]

    token = _load_token(token_path)
    payload = _get_json(token, _WEEKS_PATH, {"year": int(year)}, timeout=timeout)
    if not isinstance(payload, list):
        raise ZxScheduleError("智行校园教学周返回格式异常")
    rows = [row for row in payload if isinstance(row, dict)]
    with _cache_lock:
        _weeks_cache[key] = (time.monotonic() + max(1.0, float(ttl)), rows)
    return [dict(row) for row in rows]


def verify_token(token_path: str | Path, *, timeout: float = _TIMEOUT) -> bool:
    """用教学周接口验证 token 是否仍被上游接受（绕过 TTL 缓存）。

    成功返回 True；token 缺失/格式异常/被拒时抛 ``ZxAuthError``；
    网络或响应异常抛 ``ZxScheduleError``。
    """
    token = _load_token(token_path)
    payload = _get_json(token, _WEEKS_PATH, {"year": date.today().year}, timeout=timeout)
    if not isinstance(payload, list):
        raise ZxScheduleError("智行校园教学周返回格式异常")
    return True


def clear_cache(token_path: str | Path | None = None) -> None:
    """清空实时缓存；指定 token 路径时只清该凭据的条目。"""
    with _cache_lock:
        if token_path is None:
            _events_cache.clear()
            _weeks_cache.clear()
            return
        prefix = str(Path(token_path))
        for key in [key for key in _events_cache if key[0] == prefix]:
            _events_cache.pop(key, None)
        for key in [key for key in _weeks_cache if key[0] == prefix]:
            _weeks_cache.pop(key, None)
