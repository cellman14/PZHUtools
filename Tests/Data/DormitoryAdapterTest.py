"""dormitory 适配器：APIFactory 批响应 → 公告列表字段。

夹具是合成 JSON，字段名与真实接口一致，不含真实抓包内容。这里钉死
「响应 → 行」的映射与错误码处理，网络层用假 Session，不访问上游。
"""
from __future__ import annotations

import base64
import json
import sys
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "App"
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

from Adapters.dormitory.Src.Boot.DormitoryBoot import (  # noqa: E402
    CHANNEL_SPECS,
    DormitoryClient,
    DormitoryFetchError,
    DormitoryParseError,
    channel_spec,
    fetch_list_page,
)

FIXTURES = Path(__file__).resolve().parents[1] / "Fixtures"


def fixture(name: str) -> dict:
    return json.loads((FIXTURES / "dormitory" / name).read_text(encoding="utf-8"))


class FakeResponse:
    def __init__(self, payload, status_code: int = 200) -> None:
        self._payload = payload
        self.status_code = status_code

    def json(self):
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload


class FakeSession:
    def __init__(self, payload) -> None:
        self.headers: dict[str, str] = {}
        self.payload = payload
        self.calls: list[dict] = []

    def post(self, url, *, json=None, timeout=None):
        self.calls.append({"url": url, "json": json, "timeout": timeout})
        return FakeResponse(self.payload)

    def close(self) -> None:
        pass


class FakeClient:
    """只返回一个栏目对象的假客户端。"""

    def __init__(self, nodes: dict) -> None:
        self.nodes = nodes
        self.calls: list[list[dict]] = []

    def post_batch(self, calls):
        self.calls.append(calls)
        return self.nodes


class ClientTest(unittest.TestCase):
    def test_success_unwraps_each_request_name(self):
        payload = fixture("list_page.json")
        session = FakeSession(payload)
        client = DormitoryClient(session=session)

        result = client.post_batch(
            [
                {
                    "APIName": "GetNewsList",
                    "ReqName": "dorm-notice",
                    "NodeNum": "00980901",
                }
            ]
        )

        self.assertEqual(set(result), {"dorm-notice"})
        self.assertEqual(result["dorm-notice"]["TotalItems"], 134)
        call = session.calls[0]
        self.assertTrue(call["url"].endswith("/api/publicfun/APIFactory"))
        self.assertEqual(call["json"][0]["NodeNum"], "00980901")
        self.assertIn("User-Agent", session.headers)

    def test_error_code_raises_fetch_error(self):
        session = FakeSession({"errorCode": 0, "errorMsg": "维护中", "items": {}})
        client = DormitoryClient(session=session)
        with self.assertRaises(DormitoryFetchError) as caught:
            client.post_batch(
                [{"APIName": "GetNewsList", "ReqName": "x", "NodeNum": "00980901"}]
            )
        self.assertIn("维护中", str(caught.exception))

    def test_non_json_raises_parse_error(self):
        client = DormitoryClient(session=FakeSession(ValueError("not json")))
        with self.assertRaises(DormitoryParseError):
            client.post_batch(
                [{"APIName": "GetNewsList", "ReqName": "x", "NodeNum": "00980901"}]
            )

    def test_missing_request_name_raises_parse_error(self):
        client = DormitoryClient(session=FakeSession({"errorCode": 1, "items": {}}))
        with self.assertRaises(DormitoryParseError):
            client.post_batch(
                [{"APIName": "GetNewsList", "ReqName": "x", "NodeNum": "00980901"}]
            )


class ListParseTest(unittest.TestCase):
    def _node(self) -> dict:
        payload = fixture("list_page.json")
        return payload["items"]["dorm-notice"]

    def test_maps_list_fields_and_drops_bad_rows(self):
        client = FakeClient({"dorm-notice": self._node()})
        rows, total_pages = fetch_list_page(client, "dorm-notice", 1)

        self.assertEqual(total_pages, 7)
        self.assertEqual(len(rows), 2)

        first = rows[0]
        self.assertEqual(first["channel"], "dorm-notice")
        self.assertEqual(first["native_id"], "9001")
        self.assertEqual(first["title"], "合成社区通知")
        self.assertEqual(first["published_at"], "2026-12-08")
        self.assertEqual(first["department"], "陈红")
        self.assertEqual(first["summary"], "第一段 2026 年 12 月 9 日检查。")
        self.assertEqual(first["list_page"], 1)
        token = first["url"].split("newsDetail.html?", 1)[1]
        self.assertEqual(
            base64.b64decode(token).decode("utf-8"),
            "PNodeNum=00980901&Id=9001",
        )

        second = rows[1]
        self.assertEqual(second["title"], "关于 & 卫生检查的通知")
        self.assertEqual(second["department"], "李老师")
        self.assertEqual(second["published_at"], "")
        self.assertNotIn("alert", second["summary"])
        self.assertNotIn("color", second["summary"])

    def test_request_uses_page_index_and_page_size(self):
        client = FakeClient({"dorm-notice": self._node()})
        fetch_list_page(client, "dorm-notice", 3)

        call = client.calls[0][0]
        self.assertEqual(call["APIName"], "GetNewsList")
        self.assertEqual(call["NodeNum"], "00980901")
        self.assertEqual(call["PageIndex"], "3")
        self.assertEqual(call["PageSize"], "20")

    def test_incomplete_node_raises_parse_error(self):
        client = FakeClient({"dorm-notice": {"NodeName": "通知公告"}})
        with self.assertRaises(DormitoryParseError):
            fetch_list_page(client, "dorm-notice", 1)

    def test_unknown_channel_raises_value_error(self):
        with self.assertRaises(ValueError):
            fetch_list_page(FakeClient({}), "unknown", 1)

    def test_channel_specs_are_unique_and_prefixed(self):
        keys = [spec["key"] for spec in CHANNEL_SPECS]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertTrue(all(key.startswith("dorm-") for key in keys))
        self.assertEqual(channel_spec("dorm-notice")["node"], "00980901")


if __name__ == "__main__":
    unittest.main()
