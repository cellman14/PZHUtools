"""``ctx.http``：工具唯一的网络出口。

四道闸门：

1. **域名白名单**：主机名必须逐字出现在 ``tool.toml`` 的 ``requires.http``；
2. **协议限制**：只允许 HTTPS，明文 HTTP 仅限 ``127.0.0.1`` / ``localhost``；
3. **敏感数据扫描**：请求头、请求体、响应体命中 L1 / L2 模式即拒绝；
4. **审计**：每次请求写一行 ``audit_log``（域名、状态码、耗时、请求体哈希），
   审计写失败只记日志，不影响请求本身。

不自动携带任何 Cookie，也不复用宿主会话；重定向不跟随，避免跳到未声明域名。
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

import requests

from Capabilities.Errors import DomainNotAllowed, SensitivePayload
from Kernel import Clock, Paths, Sqlite
from Kernel.Log import get_logger

#: 响应体上限 2 MB；超出截断并标记，不让工具一次读爆内存。
MAX_RESPONSE_BYTES = 2 * 1024 * 1024
_LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
_SENSITIVE_KEYS = frozenset({
    "authorization",
    "cookie",
    "cookies",
    "credential",
    "credentials",
    "password",
    "passwd",
    "secret",
    "client_secret",
    "set-cookie",
    "token",
    "access_token",
    "refresh_token",
})
_ID_CARD = re.compile(r"(?<![0-9A-Za-z])\d{17}[\dXx](?![0-9A-Za-z])")
_PHONE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
_BEARER = re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{8,}")
_COOKIE_PAIR = re.compile(r"(?i)\b(?:sessionid|jsessionid|phpsessid)\s*=")

_log = get_logger("capabilities.http")


@dataclass(frozen=True)
class HttpResponse:
    """一次工具请求的只读结果。``truncated`` 为真表示响应体被 2 MB 上限截断。"""

    status: int
    headers: dict[str, str]
    text: str
    url: str
    truncated: bool = False

    def json(self) -> dict | list:
        """把 ``text`` 解析成 JSON；内容不是 JSON 时抛 ``ValueError``。"""
        return json.loads(self.text)


def scan_sensitive(value: object) -> str | None:
    """扫描 L1 / L2 模式，返回命中的级别与类别描述；未命中返回 ``None``。

    返回值只描述「命中了什么」，永远不包含命中的值本身——审计和异常文本
    都不能成为泄露渠道。
    """
    result: list[str] = []

    def walk(node: object) -> None:
        if result:
            return
        if isinstance(node, dict):
            for key, item in node.items():
                text = str(key).lower()
                if text in _SENSITIVE_KEYS:
                    result.append(f"L2:字段 {text}")
                    return
                walk(item)
        elif isinstance(node, (list, tuple)):
            for item in node:
                walk(item)
        elif isinstance(node, str):
            if _BEARER.search(node) or _COOKIE_PAIR.search(node):
                result.append("L2:会话凭据")
            elif _ID_CARD.search(node):
                result.append("L1:身份证号")
            elif _PHONE.search(node):
                result.append("L1:手机号")

    walk(value)
    return result[0] if result else None


def _body_for_scan(body: object) -> object:
    if body is None or isinstance(body, (dict, list, str, bytes)):
        if isinstance(body, bytes):
            return body.decode("utf-8", errors="replace")
        return body
    return str(body)


class Http:
    """``ctx.http`` 的实现；一个工具一个实例，白名单来自清单。"""

    def __init__(
        self,
        tool_id: str,
        domains: tuple[str, ...],
        *,
        db_path: str | Path | None = None,
    ) -> None:
        if not tool_id:
            raise ValueError("tool_id 必须是非空字符串")
        self._tool_id = tool_id
        self._domains = frozenset(str(item).lower().rstrip(".") for item in domains)
        self._db_path = Path(db_path) if db_path is not None else Paths.db_path()

    # ── 公开方法（2） ────────────────────────────────────────────
    def get(
        self,
        url: str,
        *,
        params: dict | None = None,
        headers: dict | None = None,
        timeout: float = 10,
    ) -> HttpResponse:
        """GET 一个白名单内的地址；参数与超时语义同 ``requests``。"""
        return self._request("GET", url, params=params, headers=headers, timeout=timeout)

    def post(
        self,
        url: str,
        *,
        json: object = None,
        data: object = None,
        headers: dict | None = None,
        timeout: float = 10,
    ) -> HttpResponse:
        """POST 一个白名单内的地址；``json`` 与 ``data`` 二选一。"""
        return self._request(
            "POST", url, json_body=json, data=data, headers=headers, timeout=timeout
        )

    # ── 实现 ─────────────────────────────────────────────────────
    def _request(
        self,
        method: str,
        url: str,
        *,
        params: dict | None = None,
        headers: dict | None = None,
        timeout: float = 10,
        json_body: object = None,
        data: object = None,
    ) -> HttpResponse:
        parts, host = self._validate_url(url)
        self._validate_headers(headers)
        for label, body in (("请求体", json_body), ("请求体", data)):
            hit = scan_sensitive(_body_for_scan(body))
            if hit:
                raise SensitivePayload(
                    f"工具 {self._tool_id} 的{label}命中敏感数据（{hit}），已拒绝出站"
                )
        seconds = max(0.1, min(float(timeout), 30.0))
        payload_hash = hashlib.sha256(
            json.dumps(
                {"params": params, "json": _body_for_scan(json_body), "data": _body_for_scan(data)},
                ensure_ascii=False,
                default=str,
                sort_keys=True,
            ).encode("utf-8")
        ).hexdigest()[:16]

        started = time.perf_counter()
        status = 0
        try:
            response = requests.request(
                method,
                url,
                params=params,
                headers=headers,
                json=json_body,
                data=data,
                timeout=seconds,
                allow_redirects=False,
                stream=True,
            )
            status = int(response.status_code)
            text, truncated = _read_capped(response)
        except SensitivePayload:
            raise
        except Exception as exc:
            self._audit(method, host, parts.path, status, started, payload_hash, 0, False,
                        type(exc).__name__)
            raise
        finally:
            elapsed = round((time.perf_counter() - started) * 1000, 1)
            if status:
                _log.info(
                    "tool_http",
                    tool_id=self._tool_id,
                    method=method,
                    host=host,
                    status=status,
                    ms=elapsed,
                )
        hit = scan_sensitive(text)
        if hit:
            self._audit(method, host, parts.path, status, started, payload_hash,
                        len(text), truncated, f"sensitive:{hit}")
            raise SensitivePayload(
                f"工具 {self._tool_id} 的响应命中敏感数据（{hit}），已丢弃"
            )
        self._audit(method, host, parts.path, status, started, payload_hash,
                    len(text), truncated, "")
        return HttpResponse(
            status=status,
            headers=dict(response.headers),
            text=text,
            url=str(response.url or url),
            truncated=truncated,
        )

    def _validate_url(self, url: str):
        if not isinstance(url, str) or not url:
            raise DomainNotAllowed("URL 必须是非空字符串")
        parts = urlsplit(url)
        if parts.scheme not in ("https", "http"):
            raise DomainNotAllowed(f"不支持的协议：{parts.scheme!r}（只允许 https）")
        if parts.username or parts.password:
            raise DomainNotAllowed("URL 不允许携带用户名或密码")
        host = (parts.hostname or "").lower().rstrip(".")
        if not host or host not in self._domains:
            raise DomainNotAllowed(
                f"工具 {self._tool_id} 未声明域名 {host or url!r}；"
                "请在 tool.toml 的 [requires].http 中补充"
            )
        if parts.scheme == "http" and host not in _LOCAL_HOSTS:
            raise DomainNotAllowed("明文 HTTP 只允许本机地址；校外请求必须使用 HTTPS")
        if parts.scheme == "https" and parts.port not in (None, 443):
            raise DomainNotAllowed("HTTPS 请求不允许自定义端口")
        return parts, host

    @staticmethod
    def _validate_headers(headers: dict | None) -> None:
        if headers is None:
            return
        if not isinstance(headers, dict):
            raise SensitivePayload("请求头必须是字典")
        for name, value in headers.items():
            if str(name).lower() in _SENSITIVE_KEYS:
                raise SensitivePayload(f"请求头 {name!s} 属于敏感字段，已拒绝出站")
            hit = scan_sensitive(str(value))
            if hit:
                raise SensitivePayload(f"请求头 {name!s} 命中敏感数据（{hit}）")

    def _audit(
        self,
        method: str,
        host: str,
        path: str,
        status: int,
        started: float,
        payload_hash: str,
        size: int,
        truncated: bool,
        error: str,
    ) -> None:
        detail = {
            "method": method,
            "host": host,
            "path": (path or "/")[:200],
            "status": status,
            "ms": round((time.perf_counter() - started) * 1000, 1),
            "request_sha256": payload_hash,
            "bytes": size,
            "truncated": truncated,
        }
        if error:
            detail["error"] = error
        conn = None
        try:
            conn = Sqlite.connect(self._db_path)
            with Sqlite.transaction(conn):
                conn.execute(
                    "INSERT INTO audit_log (tool_id, action, target, detail, created_at) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (
                        self._tool_id,
                        f"http.{method.lower()}",
                        f"{host}{path or '/'}"[:300],
                        json.dumps(detail, ensure_ascii=False),
                        Clock.now_iso(),
                    ),
                )
        except (sqlite3.Error, OSError) as exc:
            _log.warning(
                "tool_http_audit_failed",
                tool_id=self._tool_id,
                error_type=type(exc).__name__,
            )
        finally:
            if conn is not None:
                conn.close()


def _read_capped(response: requests.Response) -> tuple[str, bool]:
    chunks: list[bytes] = []
    total = 0
    truncated = False
    try:
        for chunk in response.iter_content(chunk_size=64 * 1024):
            if not chunk:
                continue
            remaining = MAX_RESPONSE_BYTES - total
            if len(chunk) > remaining:
                chunks.append(chunk[:remaining])
                total = MAX_RESPONSE_BYTES
                truncated = True
                break
            chunks.append(chunk)
            total += len(chunk)
    finally:
        response.close()
    encoding = response.encoding or "utf-8"
    try:
        text = b"".join(chunks).decode(encoding, errors="replace")
    except LookupError:
        text = b"".join(chunks).decode("utf-8", errors="replace")
    return text, truncated


__all__ = ["Http", "HttpResponse", "MAX_RESPONSE_BYTES", "scan_sensitive"]
