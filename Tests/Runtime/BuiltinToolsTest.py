"""六个内置工具与 hello 示例：全部经 Toolbox 加载、只依赖 Context。"""
from __future__ import annotations

import ast
import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "App"
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

from Models import Grade, Message, News, Schedule, Todo  # noqa: E402
from Runtime.Toolbox import build_toolbox  # noqa: E402

FORBIDDEN_IMPORTS = {
    "App", "Runtime", "Capabilities", "Kernel", "Shell", "Tools",
    "requests", "urllib", "http", "socket", "sqlite3", "flask",
}


class FakeAccounts:
    def status(self, provider: str) -> str:
        return "logged-in"

    def providers(self) -> list:
        return []


def _today():
    return datetime.now().astimezone().date()


class FakeData:
    def __init__(self) -> None:
        today = _today()
        self._todos = [
            Todo(
                id="t1",
                title="交高数作业",
                course="高等数学",
                kind="work",
                status="未开始",
                deadline=(today + timedelta(days=3)).isoformat(),
                url="https://example.test/todo/1",
            ),
            Todo(
                id="t2",
                title="复习线代",
                course="线性代数",
                kind="exam",
                status="未开始",
                deadline=(today - timedelta(days=2)).isoformat(),
                url=None,
            ),
        ]
        self._messages = [
            Message(
                id="m1",
                title="选课通知",
                sender="教务",
                sent_at="2026-12-08T08:00:00+08:00",
                unread=True,
                summary="请及时确认选课结果",
                url=None,
            ),
            Message(
                id="m2",
                title="讲座预告",
                sender="学院",
                sent_at=None,
                unread=False,
                summary="周五下午有讲座",
                url=None,
            ),
        ]
        self._grades = [
            Grade(
                id="jwci:grade:2025-2026-1:201900016:84",
                semester="2025-2026-1",
                course_code="201900016",
                course="数据结构",
                score="84",
                credits=3.5,
                gpa=3.2,
                category="学科基础",
            ),
            Grade(
                id="jwci:grade:2025-2026-2:201900057:良",
                semester="2025-2026-2",
                course_code="201900057",
                course="综合实训",
                score="良",
                credits=1.0,
                gpa=0.0,
                category="集中性实践环节课",
            ),
        ]
        self._news = [
            News(
                id="n1",
                channel="讲座",
                title="学术讲座：图论",
                url="https://example.test/news/1",
                published_at="2026-12-07",
                department="数学院",
                summary="周五 14:00 图书馆报告厅",
            ),
            News(
                id="n2",
                channel="通知",
                title="关于期末考试安排",
                url="https://example.test/news/2",
                published_at="2026-12-06",
                department="教务处",
                summary="考试周安排已发布",
            ),
        ]
        week1 = today - timedelta(days=8)
        self._schedule = Schedule(
            semester="2026-2027-1",
            week1_monday=week1.isoformat(),
            weekly=[
                {
                    "week": 2,
                    "day_index": today.isoweekday(),
                    "time": "08:00-09:40",
                    "course": "高等数学",
                    "room": "A101",
                },
            ],
            daily=[],
            reason=None,
        )

    def todos(self, include_done: bool = False) -> list:
        return list(self._todos)

    def messages(self, since: str | None = None, limit: int = 50) -> list:
        return list(self._messages)[:limit]

    def news(self, channel: str | None = None, limit: int = 50) -> list:
        items = [item for item in self._news if channel is None or item.channel == channel]
        return items[:limit]

    def schedule(self, week: int | None = None) -> Schedule:
        return self._schedule

    def courses(self) -> list:
        return []

    def grades(self, semester: str | None = None) -> list:
        return [
            item for item in self._grades
            if not semester or item.semester == semester
        ]

    def calendar(self) -> list:
        return []


class BuiltinToolsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        patcher = mock.patch.dict(
            "os.environ", {"PZHUTOOLS_DATA_DIR": str(self.tmp / "data")}
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self._purge)
        self.toolbox = build_toolbox(
            {"accounts": FakeAccounts(), "data": FakeData()},
            roots=APP / "BuiltinTools",
        )
        self.toolbox.runtime.load_all()

    @staticmethod
    def _purge() -> None:
        for name in [n for n in sys.modules if n.startswith("pzhutools_tool_")]:
            sys.modules.pop(name, None)

    def test_all_six_builtins_are_enabled(self):
        states = {item["id"]: item["state"] for item in self.toolbox.runtime.report()}
        self.assertEqual(states, {
            "pzhutools/grades": "enabled",
            "pzhutools/inbox": "enabled",
            "pzhutools/links": "enabled",
            "pzhutools/news": "enabled",
            "pzhutools/tasks": "enabled",
            "pzhutools/timetable": "enabled",
        })

    def test_grades_page_filters_and_stats(self):
        tool_id = "pzhutools/grades"
        page = self.toolbox.runtime.invoke_page(tool_id, "index")
        stats = {b["label"]: b["value"] for b in page["blocks"] if b["type"] == "stat"}
        self.assertEqual(stats["课程数"], "2")
        self.assertEqual(stats["总学分"], "4.5")
        self.assertEqual(stats["加权平均分"], "84.00")
        self.assertEqual(stats["加权绩点"], "3.20")
        form = next(b for b in page["blocks"] if b["type"] == "form")
        self.assertEqual(form["fields"][0]["options"], ["全部", "2025-2026-2", "2025-2026-1"])
        self.assertEqual(
            self.toolbox.runtime.invoke_action(tool_id, form["action"], {"semester": "2025-2026-1"}),
            {"reload": True},
        )
        filtered = self.toolbox.runtime.invoke_page(tool_id, "index")
        stats = {b["label"]: b["value"] for b in filtered["blocks"] if b["type"] == "stat"}
        self.assertEqual(stats["课程数"], "1")
        table = next(b for b in filtered["blocks"] if b["type"] == "table")
        self.assertEqual(table["rows"][0][0], "数据结构")
        self.assertEqual(table["rows"][0][1], "84")
        form = next(b for b in filtered["blocks"] if b["type"] == "form")
        self.toolbox.runtime.invoke_action(tool_id, form["action"], {"semester": "全部"})

    def test_timetable_page(self):
        page = self.toolbox.runtime.invoke_page("pzhutools/timetable", "index")
        kinds = [block["type"] for block in page["blocks"]]
        self.assertIn("table", kinds)
        self.assertIn("form", kinds)
        stat = next(b for b in page["blocks"] if b["type"] == "stat")
        self.assertEqual(stat["label"], "当前周次")
        self.assertEqual(stat["value"], "第 2 周")
        course_list = next(b for b in page["blocks"] if b["type"] == "list")
        self.assertEqual(course_list["items"][0]["title"], "高等数学")
        table = next(b for b in page["blocks"] if b["type"] == "table")
        self.assertEqual(len(table["columns"]), 5)
        self.assertEqual(table["rows"][0][3], "高等数学")

    def test_tasks_page_counts_and_countdown(self):
        page = self.toolbox.runtime.invoke_page("pzhutools/tasks", "index")
        stats = {b["label"]: b["value"] for b in page["blocks"] if b["type"] == "stat"}
        self.assertEqual(stats["未完成"], "2")
        self.assertEqual(stats["已逾期"], "1")
        items = next(b for b in page["blocks"] if b["type"] == "list")["items"]
        self.assertEqual(items[0]["meta"], "剩余 3 天")
        self.assertEqual(items[1]["meta"], "已逾期 2 天")

    def test_inbox_page_unread(self):
        page = self.toolbox.runtime.invoke_page("pzhutools/inbox", "index")
        stats = {b["label"]: b["value"] for b in page["blocks"] if b["type"] == "stat"}
        self.assertEqual(stats, {"未读": "1", "消息总数": "2"})
        items = next(b for b in page["blocks"] if b["type"] == "list")["items"]
        self.assertEqual(items[0]["title"], "● 选课通知")
        self.assertEqual(items[1]["title"], "讲座预告")

    def test_news_channel_filter_and_refresh(self):
        tool_id = "pzhutools/news"
        page = self.toolbox.runtime.invoke_page(tool_id, "index")
        form = next(b for b in page["blocks"] if b["type"] == "form")
        self.assertEqual(form["fields"][0]["options"], ["全部", "讲座", "通知"])
        self.assertEqual(
            self.toolbox.runtime.invoke_action(tool_id, form["action"], {"channel": "讲座"}),
            {"reload": True},
        )
        filtered = self.toolbox.runtime.invoke_page(tool_id, "index")
        stats = {b["label"]: b["value"] for b in filtered["blocks"] if b["type"] == "stat"}
        self.assertEqual(stats["当前频道"], "讲座")
        self.assertEqual(stats["条目"], "1")
        titles = next(b for b in filtered["blocks"] if b["type"] == "list")["items"]
        self.assertEqual([item["title"] for item in titles], ["学术讲座：图论"])
        button = next(b for b in filtered["blocks"] if b["type"] == "button")
        result = self.toolbox.runtime.invoke_action(tool_id, button["action"])
        self.assertTrue(result["reload"])
        self.assertIn("message", result)
        self.toolbox.runtime.invoke_action(tool_id, form["action"], {"channel": "全部"})
        again = self.toolbox.runtime.invoke_page(tool_id, "index")
        stats = {b["label"]: b["value"] for b in again["blocks"] if b["type"] == "stat"}
        self.assertEqual(stats["条目"], "2")

    def test_links_pages_keep_author_order(self):
        report = {item["id"]: item for item in self.toolbox.runtime.report()}
        pages = report["pzhutools/links"]["pages"]
        self.assertEqual(
            [page["name"] for page in pages],
            ["index", "academic", "departments", "colleges", "manage"],
        )
        self.assertEqual(pages[0]["title"], "常用")

    def test_links_never_ships_internal_addresses(self):
        tool_id = "pzhutools/links"
        urls: list[str] = []
        for page_name in ("index", "academic", "departments", "colleges"):
            page = self.toolbox.runtime.invoke_page(tool_id, page_name)
            for block in page["blocks"]:
                if block["type"] == "list":
                    urls.extend(item["url"] for item in block["items"])
        self.assertGreater(len(urls), 30)
        for url in urls:
            self.assertRegex(url, r"^https?://")
            self.assertNotIn("172.31.", url)
            self.assertNotIn("10.51.", url)
            self.assertNotIn("webauth", url)

    def test_links_custom_filter_pin_and_hide(self):
        tool_id = "pzhutools/links"
        manage = self.toolbox.runtime.invoke_page(tool_id, "manage")
        add_form = next(b for b in manage["blocks"] if b["type"] == "form")
        bad = self.toolbox.runtime.invoke_action(tool_id, add_form["action"], {
            "name": "危险链接", "url": "javascript:alert(1)", "group": "常用", "note": "",
        })
        self.assertFalse(bad.get("reload"))
        self.assertIn("网址", bad["message"])

        added = self.toolbox.runtime.invoke_action(tool_id, add_form["action"], {
            "name": "我的入口", "url": "https://example.test/home", "group": "常用", "note": "测试",
        })
        self.assertTrue(added["reload"])
        index = self.toolbox.runtime.invoke_page(tool_id, "index")
        titles = [
            item["title"] for block in index["blocks"]
            if block["type"] == "list" for item in block["items"]
        ]
        self.assertIn("我的入口", titles)

        filter_form = next(b for b in index["blocks"] if b["type"] == "form")
        self.toolbox.runtime.invoke_action(tool_id, filter_form["action"], {"keyword": "我的入口"})
        filtered = self.toolbox.runtime.invoke_page(tool_id, "index")
        filtered_titles = [
            item["title"] for block in filtered["blocks"]
            if block["type"] == "list" for item in block["items"]
        ]
        self.assertEqual(filtered_titles, ["我的入口"])
        clear_button = next(b for b in filtered["blocks"] if b["type"] == "button")
        self.toolbox.runtime.invoke_action(tool_id, clear_button["action"])

        manage = self.toolbox.runtime.invoke_page(tool_id, "manage")
        forms = [b for b in manage["blocks"] if b["type"] == "form"]
        self.assertEqual(len(forms), 3)
        custom_form = forms[1]
        custom_target = custom_form["fields"][0]["options"][0]
        self.toolbox.runtime.invoke_action(tool_id, custom_form["action"], {
            "target": custom_target, "operation": "置顶",
        })
        builtin_form = forms[2]
        self.toolbox.runtime.invoke_action(tool_id, builtin_form["action"], {
            "target": "教务系统 · 常用", "operation": "隐藏",
        })
        index = self.toolbox.runtime.invoke_page(tool_id, "index")
        items = [
            item for block in index["blocks"]
            if block["type"] == "list" for item in block["items"]
        ]
        titles = [item["title"] for item in items]
        self.assertNotIn("教务系统", titles)
        self.assertEqual(titles[0], "我的入口")
        self.assertIn("置顶", items[0]["meta"])

    def test_hello_example_reads_todos(self):
        toolbox = build_toolbox(
            {"accounts": FakeAccounts(), "data": FakeData()},
            roots=ROOT / "Examples",
            include=("hello",),
        )
        toolbox.runtime.load_all()
        self.assertEqual(toolbox.runtime.get("pzhutools/hello").state, "enabled")
        page = toolbox.runtime.invoke_page("pzhutools/hello", "index")
        items = next(b for b in page["blocks"] if b["type"] == "list")["items"]
        self.assertEqual([item["title"] for item in items], ["交高数作业", "复习线代"])
        toolbox.runtime.teardown_all()

    def test_tools_teardown_clears_registry(self):
        self.toolbox.runtime.teardown_all()
        for tool_id in ("pzhutools/tasks", "pzhutools/news"):
            self.assertEqual(self.toolbox.ui.items(tool_id), [])


class ImportAuditTest(unittest.TestCase):
    """六个内置工具与 hello 只允许标准库导入，不碰宿主私有模块。"""

    def test_no_forbidden_imports(self):
        sources = [path for path in (APP / "BuiltinTools").rglob("*.py")]
        sources += list((ROOT / "Examples" / "hello").rglob("*.py"))
        sources = [path for path in sources if "__pycache__" not in path.parts]
        self.assertGreaterEqual(len(sources), 5)
        for path in sources:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    names = [alias.name.split(".")[0] for alias in node.names]
                elif isinstance(node, ast.ImportFrom):
                    self.assertEqual(node.level, 0, f"{path} 不允许相对导入")
                    names = [(node.module or "").split(".")[0]]
                else:
                    continue
                for name in names:
                    self.assertNotIn(name, FORBIDDEN_IMPORTS, f"{path} 导入了 {name}")


class ToolboxExampleTest(unittest.TestCase):
    """社区工具示例：声明 iframe 并自带静态页面，不作为内置工具分发。"""

    def setUp(self):
        self.toolbox = build_toolbox(
            {"accounts": FakeAccounts(), "data": FakeData()},
            roots=ROOT / "Examples",
            include=("toolbox",),
        )
        self.toolbox.runtime.load_all()
        self.addCleanup(self.toolbox.runtime.teardown_all)

        def purge():
            for name in [n for n in sys.modules if n.startswith("pzhutools_tool_")]:
                sys.modules.pop(name, None)

        self.addCleanup(purge)

    def test_example_is_an_iframe_tool(self):
        record = self.toolbox.runtime.get("pzhutools/toolbox")
        self.assertIsNotNone(record)
        self.assertEqual(record.state, "enabled")
        self.assertIn("iframe", record.manifest.requires.ui)
        self.assertEqual(
            self.toolbox.runtime.iframe_root("pzhutools/toolbox"),
            ROOT / "Examples" / "toolbox" / "static",
        )

    def test_example_ships_entry_and_shim(self):
        root = self.toolbox.runtime.iframe_root("pzhutools/toolbox")
        self.assertTrue((root / "index.html").is_file())
        self.assertTrue((root / "scripts" / "toolbox" / "ui.js").is_file())
        shim = (root / "scripts" / "shim.js").read_text(encoding="utf-8")
        for declared in (
            "function $(",
            "function escapeHtml(",
            "function escapeAttr(",
            "function showToast(",
        ):
            self.assertIn(declared, shim)

    def test_mdtoword_output_name_and_embedded_images(self):
        """格式转换：输出名默认与输入同名且可改；通用模板也把本地图片嵌进 docx。"""
        root = self.toolbox.runtime.iframe_root("pzhutools/toolbox")
        page = (root / "tools" / "mdtoword" / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="output-name"', page)
        self.assertIn('id="save-as-button"', page)
        self.assertIn('id="save-hint"', page)

        app_js = (root / "tools" / "mdtoword" / "src" / "app.js").read_text(encoding="utf-8")
        self.assertIn("sanitizeDocxName", app_js)
        self.assertIn("defaultOutputName", app_js)
        self.assertIn("showSaveFilePicker", app_js)
        # 沙箱 iframe（不透明源）里必须隐藏「保存到…」并提示改用下载
        self.assertIn('!== "null"', app_js)
        self.assertIn("setupSaveTarget()", app_js)

        converter = (root / "tools" / "mdtoword" / "src" / "converter.js").read_text(encoding="utf-8")
        self.assertIn("ImageRun", converter)
        self.assertIn("imagesEmbedded", converter)
        self.assertIn("imageRegistry", converter)

    def test_pdf_tool_uses_vendored_pdfjs_and_embedded_data(self):
        """格式转换：PDF 工具懒加载本地 PDF.js，CMap 与标准字体内嵌以适配沙箱。"""
        root = self.toolbox.runtime.iframe_root("pzhutools/toolbox")
        index = (root / "index.html").read_text(encoding="utf-8")
        self.assertIn("tool-pdf-to-markdown.js", index)
        self.assertIn('id="icon-pdf"', index)

        tool_js = (root / "scripts" / "toolbox" / "tool-pdf-to-markdown.js").read_text(encoding="utf-8")
        self.assertIn('id: "pdf-to-markdown"', tool_js)
        self.assertIn('tbxLoadVendor(["pdfjsWorker", "pdfjs", "pdfjsCmaps", "pdfjsFonts"])', tool_js)
        self.assertIn("TBX_PDF_CMAPS", tool_js)
        self.assertIn("TBX_PDF_STANDARD_FONTS", tool_js)
        self.assertIn("CMapReaderFactory", tool_js)
        self.assertIn("StandardFontDataFactory", tool_js)
        self.assertIn("PasswordException", tool_js)
        self.assertIn("tesseractChiSim", tool_js)
        self.assertIn("createWorker", tool_js)
        self.assertIn("ocrParagraphStart", tool_js)
        self.assertIn("tbxPdfOcrCodeLike", tool_js)
        self.assertIn("ocrTableCandidate", tool_js)

        vendor = root / "vendor" / "toolbox"
        for name in (
            "pdfjs-3.11.174.min.js",
            "pdf.worker-3.11.174.min.js",
            "pdfjs-cmaps-3.11.174.js",
            "pdfjs-standard-fonts-3.11.174.js",
            "tesseract-5.1.1.min.js",
            "tesseract-worker-5.1.1.js",
            "tesseract-chi_sim-4.0.0.js",
            "licenses/pdfjs.txt",
            "licenses/pdfjs-cmaps.txt",
            "licenses/tesseract.txt",
            "licenses/tesseract-core.txt",
            "licenses/tesseract-chi_sim.txt",
        ):
            self.assertTrue((vendor / name).is_file(), f"缺少 {name}")

        vendor_js = (root / "scripts" / "toolbox" / "vendor.js").read_text(encoding="utf-8")
        for key in ("pdfjsWorker", "pdfjs", "pdfjsCmaps", "pdfjsFonts", "tesseract", "tesseractWorker", "tesseractChiSim"):
            self.assertIn(f"{key}:", vendor_js)

        manifest = (root.parent / "tool.toml").read_text(encoding="utf-8")
        self.assertIn("PDF", manifest)


if __name__ == "__main__":
    unittest.main()
