"""限速、重试、解码的 HTTP 客户端。

默认串行请求，不并发；请求间隔按上一次响应结束时间计算，避免把校园站
打成压力测试。429/5xx 由 urllib3 Retry 退避，尊重 Retry-After（上限 60 秒）。
"""
from __future__ import annotations

import random
import time

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from .html_content import decode_html

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/126.0 Safari/537.36 PzhuScraper/1.0"
)

# 连续连接失败或 429/5xx 达到该数量后，本次运行不再发请求。站点持续拒绝
# 或持续报错时，继续逐条重试只会延长封禁并制造无意义的错误。
CIRCUIT_THRESHOLD = 12
MAX_RETRY_AFTER = 60.0
RETRY_STATUSES = frozenset({429, *range(500, 600)})


class _CappedRetry(Retry):
    def get_retry_after(self, response):
        seconds = super().get_retry_after(response)
        if seconds is None:
            return None
        return min(float(seconds), MAX_RETRY_AFTER)


class PzhuFetchError(RuntimeError):
    """网络、HTTP 状态或响应读取失败。"""


class PzhuConnectionError(PzhuFetchError):
    """连接层失败（拒绝连接、超时、DNS 等），用于熔断计数。"""


class HttpClient:
    def __init__(
        self,
        *,
        delay: float = 0.5,
        jitter: float = 0.2,
        timeout: float = 25.0,
        retries: int = 3,
        user_agent: str = DEFAULT_USER_AGENT,
        session: requests.Session | None = None,
        circuit_threshold: int = CIRCUIT_THRESHOLD,
    ) -> None:
        self.delay = max(0.0, float(delay))
        self.jitter = max(0.0, float(jitter))
        self.timeout = max(1.0, float(timeout))
        self.circuit_threshold = max(1, int(circuit_threshold))
        self._last_end = 0.0
        self._consecutive_failures = 0
        self._circuit_open = False
        self._session = session or requests.Session()
        retry = _CappedRetry(
            total=max(0, int(retries)),
            connect=max(0, int(retries)),
            read=max(0, int(retries)),
            status=max(0, int(retries)),
            backoff_factor=0.8,
            status_forcelist=RETRY_STATUSES,
            allowed_methods=frozenset({"GET"}),
            respect_retry_after_header=True,
            raise_on_status=False,
        )
        adapter = HTTPAdapter(max_retries=retry, pool_connections=4, pool_maxsize=4)
        self._session.mount("http://", adapter)
        self._session.mount("https://", adapter)
        self._session.headers.update({
            "User-Agent": user_agent,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.6",
            "Connection": "keep-alive",
        })
        self.stats = {
            "requests": 0, "bytes": 0, "errors": 0,
            "consecutive_failures": 0, "circuit_open": False,
        }

    def get(self, url: str, *, referer: str = "") -> requests.Response:
        if self._circuit_open:
            raise PzhuConnectionError(
                "连续请求失败，本次运行已熔断；请稍后重新运行以续抓"
            )
        self._throttle()
        headers = {"Referer": referer} if referer else None
        try:
            response = self._session.get(
                url,
                timeout=(min(10.0, self.timeout), self.timeout),
                headers=headers,
                allow_redirects=True,
            )
        except requests.RequestException as exc:
            self.stats["errors"] += 1
            self._consecutive_failures += 1
            self.stats["consecutive_failures"] = self._consecutive_failures
            if self._consecutive_failures >= self.circuit_threshold:
                self._circuit_open = True
                self.stats["circuit_open"] = True
            raise PzhuConnectionError(f"请求失败：{url}：{exc}") from exc
        finally:
            self._last_end = time.monotonic()

        if response.status_code >= 400:
            self.stats["errors"] += 1
            if response.status_code == 429 or response.status_code >= 500:
                self._consecutive_failures += 1
                self.stats["consecutive_failures"] = self._consecutive_failures
                if self._consecutive_failures >= self.circuit_threshold:
                    self._circuit_open = True
                    self.stats["circuit_open"] = True
            else:
                self._consecutive_failures = 0
                self.stats["consecutive_failures"] = 0
            raise PzhuFetchError(f"HTTP {response.status_code}：{url}")
        self._consecutive_failures = 0
        self.stats["consecutive_failures"] = 0
        body = response.content or b""
        self.stats["requests"] += 1
        self.stats["bytes"] += len(body)
        return response

    def get_text(self, url: str, *, referer: str = "") -> str:
        return decode_html(self.get(url, referer=referer).content)

    @property
    def circuit_open(self) -> bool:
        return self._circuit_open

    def _throttle(self) -> None:
        if self._last_end and self.delay:
            wait = self.delay - (time.monotonic() - self._last_end)
            if wait > 0:
                time.sleep(wait)
        if self.jitter:
            time.sleep(random.uniform(0.0, self.jitter))

    def close(self) -> None:
        self._session.close()
