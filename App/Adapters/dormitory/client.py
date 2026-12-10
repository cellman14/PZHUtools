"""APIFactory 批量 JSON 客户端。

上游一次 POST 可以带多条查询（数组元素各有一个 ``ReqName``），响应按
``ReqName`` 放回 ``items``。这里只负责传输与信封校验，字段解析在
``parse.py``。不重试、不熔断：刷新失败由 ``RefreshWorker`` 统一退避。
"""
from __future__ import annotations

from typing import Any

import requests

from .specs import API_URL

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/126.0 Safari/537.36 PZHUtools/1.0"
)


class DormitoryFetchError(RuntimeError):
    """网络、HTTP 状态或上游错误码失败。"""


class DormitoryParseError(DormitoryFetchError):
    """响应不是 JSON，或缺少数查询对应的栏目对象。"""


class DormitoryClient:
    """串行调用 APIFactory 的客户端。"""

    def __init__(
        self,
        *,
        timeout: float = 20.0,
        session: requests.Session | None = None,
    ) -> None:
        self.timeout = max(1.0, float(timeout))
        self._session = session or requests.Session()
        self._session.headers.update(
            {
                "User-Agent": DEFAULT_USER_AGENT,
                "Accept": "application/json, text/plain, */*",
                "Content-Type": "application/json;charset=UTF-8",
            }
        )

    def post_batch(self, calls: list[dict[str, Any]]) -> dict[str, dict]:
        """发送一批查询，返回 ``{ReqName: 栏目对象}``。

        参数：
            calls: 每项至少含 ``APIName`` / ``ReqName`` / ``NodeNum``。
        异常：
            DormitoryFetchError: 连接失败、HTTP 错误或 ``errorCode != 1``。
            DormitoryParseError: 响应坏形，或缺少某个 ``ReqName``。
        """
        if not calls:
            return {}
        try:
            response = self._session.post(
                API_URL,
                json=calls,
                timeout=(5.0, self.timeout),
            )
        except requests.RequestException as exc:
            raise DormitoryFetchError(f"请求失败：{API_URL}：{exc}") from exc
        if response.status_code >= 400:
            raise DormitoryFetchError(f"HTTP {response.status_code}：{API_URL}")
        try:
            payload = response.json()
        except ValueError as exc:
            raise DormitoryParseError("响应不是 JSON") from exc
        if not isinstance(payload, dict):
            raise DormitoryParseError("响应顶层不是对象")
        if payload.get("errorCode") != 1:
            message = str(payload.get("errorMsg") or "errorCode != 1")
            raise DormitoryFetchError(f"接口返回失败：{message}")
        items = payload.get("items")
        if not isinstance(items, dict):
            raise DormitoryParseError("响应缺少 items")

        result: dict[str, dict] = {}
        for call in calls:
            name = str(call.get("ReqName") or "")
            node = items.get(name)
            if not isinstance(node, dict):
                raise DormitoryParseError(f"响应缺少栏目：{name}")
            result[name] = node
        return result

    def close(self) -> None:
        """关闭底层会话。"""
        self._session.close()


__all__ = [
    "DEFAULT_USER_AGENT",
    "DormitoryClient",
    "DormitoryFetchError",
    "DormitoryParseError",
]
