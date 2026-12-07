from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

import requests
import requests.utils

DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


class SessionError(RuntimeError):
    """Cookie invalid, network error, or unexpected API response."""


def load_session_from_cookies_file(path: str | Path) -> requests.Session:
    """Build a :class:`requests.Session` from a JSON file with shape ``{\"cookies\": {...}}``."""
    p = Path(path)
    if not p.is_file():
        raise SessionError(f"Cookie file not found: {p.resolve()}")
    try:
        raw: dict[str, Any] = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise SessionError(f"Invalid JSON in {p}: {e}") from e
    cookies = raw.get("cookies")
    if not isinstance(cookies, dict):
        raise SessionError(f"Missing or invalid 'cookies' object in {p}")
    session = requests.Session()
    session.headers.update(
        {
            "User-Agent": DEFAULT_UA,
            "Accept": "text/html,application/json;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        }
    )
    for name, value in cookies.items():
        if value is None:
            continue
        session.cookies.set(name, str(value), domain=".chaoxing.com")
    return session


def save_session_to_cookies_file(session: requests.Session, path: str | Path) -> None:
    """Write ``session`` cookies to JSON in the same shape as :func:`load_session_from_cookies_file`."""
    p = Path(path)
    jar = session.cookies
    ck = requests.utils.dict_from_cookiejar(jar)
    uid = ck.get("UID") or ck.get("_uid") or ""
    payload = {
        "cookies": ck,
        "uid": str(uid),
        "saved_time": datetime.now().isoformat(),
    }
    p.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def check_session(session: requests.Session) -> None:
    """Lightweight auth check via course list API."""
    url = "https://mooc1-api.chaoxing.com/mycourse/backclazzdata"
    try:
        r = session.get(url, timeout=30)
    except requests.RequestException as e:
        raise SessionError(f"Network error calling {url}: {e}") from e
    if r.status_code != 200:
        raise SessionError(
            f"HTTP {r.status_code} from {url}；Cookie 可能已失效，请运行 python refresh_cookies.py 扫码更新。"
        )
    try:
        data = r.json()
    except json.JSONDecodeError:
        raise SessionError(
            f"Non-JSON response from {url} (len={len(r.text)}). Check login or cookie export."
        )
    if data.get("result") != 1:
        raise SessionError(
            f"Course API returned result={data.get('result')!r}: {data.get('msg', '')!r}. "
            "Cookie 可能已失效：请运行 python refresh_cookies.py 或 python main.py --qr-login 扫码重新保存。"
        )
