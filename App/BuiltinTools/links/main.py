"""校内导航：分类浏览校方公开入口，支持自定义、筛选、置顶与隐藏。

内置条目只收录 `Docs/Reference/校方站点清单.md` 中的公开域名与公开教务入口；
内网地址与认证入口不随工具分发。用户自己的条目存于工具独占的 kv 空间。
"""
from __future__ import annotations

from dataclasses import dataclass
from uuid import uuid4

MAX_CUSTOM = 100
MAX_NAME = 60
MAX_URL = 500
MAX_NOTE = 120
GROUPS = ("常用", "教务", "职能部门", "学院与平台")

KEY_CUSTOM = "links.custom"
KEY_HIDDEN = "links.hidden"
KEY_PINNED = "links.pinned"
KEY_FILTER = "links.filter"


@dataclass(frozen=True)
class Link:
    """一个内置入口。"""

    id: str
    title: str
    url: str
    note: str


BUILTIN: dict[str, tuple[Link, ...]] = {
    "常用": (
        Link("chaoxing", "学习通课程空间", "https://mooc1.chaoxing.com/", "课程、作业与考试入口，需登录"),
        Link("jwci", "教务系统", "http://jwci.pzhu.cn/jsxsd/", "选课、成绩与考试，需登录"),
        Link("zx", "智行校园", "http://zx.pzhu.cn", "课表与校园服务，企业微信扫码登录"),
        Link("mail", "校园邮箱", "https://mail.pzhu.edu.cn", "浏览器可能提示证书域名不匹配"),
        Link("lib", "图书馆", "https://lib.pzhu.edu.cn", "图书馆、档案馆与图情信息中心"),
        Link("news", "学校官网", "https://www.pzhu.cn", "攀大要闻与通知公告"),
        Link("board", "公告栏", "https://board.pzhu.cn", "校内公告列表"),
        Link("main", "学校主站", "https://www.pzhu.edu.cn", "学校主站首页"),
    ),
    "教务": (
        Link("grade", "课程成绩查询", "http://jwci.pzhu.cn/jsxsd/kscj/cjcx_frm", "需登录教务系统"),
        Link("grade-level", "等级考试成绩", "http://jwci.pzhu.cn/jsxsd/kscj/djkscj_list", "四六级等考试成绩"),
        Link("timetable", "学期理论课表", "http://jwci.pzhu.cn/jsxsd/xskb/xskb_list.do", "学期课表，需登录"),
        Link("course-result", "选课结果查询", "http://jwci.pzhu.cn/jsxsd/xkgl/xsxkjgcx", "需登录教务系统"),
        Link("course-center", "学生选课中心", "http://jwci.pzhu.cn/jsxsd/xsxk/xklc_list", "选课轮次列表"),
        Link("exam", "考试安排查询", "http://jwci.pzhu.cn/jsxsd/xsks/xsksap_query", "需登录教务系统"),
        Link("week", "教学周历查看", "http://jwci.pzhu.cn/jsxsd/jxzl/jxzl_query", "校历与教学周次"),
        Link("profile", "学籍卡片", "http://jwci.pzhu.cn/jsxsd/grxx/xsxx", "个人学籍信息"),
        Link("plan", "培养方案及完成情况", "http://jwci.pzhu.cn/jsxsd/pyfa/topyfamx", "需登录教务系统"),
        Link("credit", "创新学分查询", "http://jwci.pzhu.cn/jsxsd/pyfa/cxxf_query", "需登录教务系统"),
        Link("notice", "教务消息通知", "http://jwci.pzhu.cn/jsxsd/ggly/xxtz_query", "站内消息与公告"),
        Link("social-exam", "社会考试报名", "http://jwci.pzhu.cn/jsxsd/xsdjks/xsdjks_list", "报名入口，需登录"),
    ),
    "职能部门": (
        Link("rsc", "人事处", "https://rsc.pzhu.cn", "人事处网站"),
        Link("job", "就业网", "https://job.pzhu.cn", "招聘与就业信息"),
        Link("zsw", "招生网", "https://zsw.pzhu.cn", "招生信息"),
        Link("szjy", "素质教育中心", "https://szjy.pzhu.cn", "学工部与心理中心共用域"),
        Link("gh", "工会", "https://gh.pzhu.cn", "校工会网站"),
        Link("metc", "网络与计算中心", "https://metc.pzhu.edu.cn", "校园网络服务"),
        Link("jjy", "继续教育学院", "https://jjy.pzhu.cn", "继续教育学院网站"),
        Link("kjc", "科研处", "https://kjc.pzhu.edu.cn", "科研处网站"),
        Link("tzb", "统战部", "https://tzb.pzhu.edu.cn", "党委统战部"),
        Link("zcjy", "资产经营公司", "https://zcjy.pzhu.edu.cn", "资产经营公司网站"),
    ),
    "学院与平台": (
        Link("ftxy", "钒钛学院", "https://ftxy.pzhu.cn", "二级学院"),
        Link("dxxy", "电气信息工程学院", "https://dxxy.pzhu.cn", "二级学院"),
        Link("yxx", "基础医学院", "https://yxx.pzhu.cn", "二级学院"),
        Link("jsj", "数学与计算机学院", "https://jsj.pzhu.cn", "大数据学院"),
        Link("shx", "生物与化学工程学院", "https://shx.pzhu.cn", "农学院"),
        Link("tmxy", "土木与建筑工程学院", "https://tmxy.pzhu.cn", "二级学院"),
        Link("kyxy", "康养学院", "https://kyxy.pzhu.cn", "二级学院"),
        Link("law", "法学院", "https://law.pzhu.cn", "二级学院"),
        Link("wgyxy", "外国语学院", "https://wgyxy.pzhu.cn", "二级学院"),
        Link("ysxy", "艺术学院", "https://ysxy.pzhu.cn", "二级学院"),
        Link("wxy", "文学院", "https://wxy.pzhu.cn", "二级学院"),
        Link("znzz", "智能制造学院", "https://znzz.pzhu.cn", "二级学院"),
        Link("ztxy", "马克思主义学院", "https://ztxy.pzhu.cn", "二级学院"),
        Link("jiw", "纪检监察学院", "https://jiw.pzhu.cn", "二级学院"),
        Link("tyb", "体育部", "https://tyb.pzhu.cn", "教学单位"),
        Link("bim", "工程中心", "https://bim.pzhu.cn", "科研平台"),
        Link("pxky", "攀西康养产业研究中心", "https://pxky.pzhu.cn", "科研平台"),
        Link("scpzh", "钒钛战略资源重点实验室", "https://scpzh.pzhu.cn", "科研平台"),
    ),
}

BUILTIN_BY_ID = {link.id: link for links in BUILTIN.values() for link in links}
GROUP_OF = {link.id: group for group, links in BUILTIN.items() for link in links}


def _custom(ctx) -> list[dict]:
    value = ctx.storage.kv.get(KEY_CUSTOM, [])
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def _ids(ctx, key: str) -> list[str]:
    value = ctx.storage.kv.get(key, [])
    return [item for item in value if isinstance(item, str)] if isinstance(value, list) else []


def _keyword(ctx) -> str:
    return str(ctx.storage.kv.get(KEY_FILTER, "")).strip()[:60]


def _custom_label(entry: dict) -> str:
    return f"{entry.get('title', '')} · {entry.get('group', '')} (#{str(entry.get('id', ''))[-4:]})"


def _builtin_label(link: Link) -> str:
    return f"{link.title} · {GROUP_OF[link.id]}"


def _valid_url(value: str) -> bool:
    if not value or len(value) > MAX_URL or "@" in value:
        return False
    if any(char.isspace() for char in value):
        return False
    for scheme in ("https://", "http://"):
        if value.startswith(scheme):
            host = value[len(scheme):].split("/", 1)[0].split("?", 1)[0].split("#", 1)[0]
            return bool(host)
    return False


def _visible(ctx, group: str) -> list[dict]:
    hidden = set(_ids(ctx, KEY_HIDDEN))
    pinned = set(_ids(ctx, KEY_PINNED))
    rows: list[tuple[str, dict, int]] = []
    order = 0
    for link in BUILTIN[group]:
        if link.id in hidden:
            continue
        rows.append((link.id, {
            "title": link.title,
            "subtitle": link.note,
            "meta": "内置 · 置顶" if link.id in pinned else "内置",
            "url": link.url,
            "level": "L0",
        }, order))
        order += 1
    for entry in _custom(ctx):
        if entry.get("group") != group:
            continue
        entry_id = str(entry.get("id", ""))
        rows.append((entry_id, {
            "title": str(entry.get("title", "")),
            "subtitle": str(entry.get("note", "")),
            "meta": "自定义 · 置顶" if entry_id in pinned else "自定义",
            "url": str(entry.get("url", "")),
            "level": "L0",
        }, order))
        order += 1
    rows.sort(key=lambda row: (row[0] not in pinned, row[2]))
    keyword = _keyword(ctx).lower()
    if keyword:
        rows = [
            row for row in rows
            if keyword in f"{row[1]['title']} {row[1].get('subtitle', '')}".lower()
        ]
    return [item for _, item, _ in rows]


def _filter_form(ctx) -> dict:
    return ctx.ui.form(
        fields=[{
            "name": "keyword",
            "label": "筛选入口（名称或说明）",
            "type": "text",
            "default": _keyword(ctx),
        }],
        submit_label="筛选",
        on_submit=_set_filter,
    )


def _make_page(group: str, intro: str):
    def render(ctx) -> dict:
        items = _visible(ctx, group)
        blocks = [
            ctx.ui.heading(group),
            ctx.ui.text(intro),
            ctx.ui.stat("当前入口", str(len(items))),
            ctx.ui.stat("自定义", str(len(_custom(ctx)))),
            _filter_form(ctx),
        ]
        if _keyword(ctx):
            blocks.append(ctx.ui.button("清除筛选", _clear_filter))
        if items:
            blocks.append(ctx.ui.list(items))
        else:
            blocks.append(ctx.ui.text("没有匹配的入口。可以清除筛选，或在「自定义管理」页添加。"))
        blocks.append(ctx.ui.text("其他分类、自定义管理：从工具卡片进入对应页面。"))
        return ctx.ui.page(blocks)

    render.__name__ = f"render_{group}"
    return render


def _render_manage(ctx) -> dict:
    custom = _custom(ctx)
    blocks = [
        ctx.ui.heading("自定义管理"),
        ctx.ui.text("自定义入口保存在本工具存储中，跨设备同步。请勿填写账号、密码或令牌。"),
        ctx.ui.form(
            fields=[
                {"name": "name", "label": "名称", "type": "text", "required": True},
                {"name": "url", "label": "网址（http 或 https）", "type": "text", "required": True},
                {"name": "group", "label": "所属分类", "type": "select", "options": list(GROUPS)},
                {"name": "note", "label": "说明（可选）", "type": "text"},
            ],
            submit_label="添加入口",
            on_submit=_add_custom,
        ),
        ctx.ui.divider(),
        ctx.ui.heading("我的入口", 2),
    ]
    if custom:
        blocks.append(ctx.ui.list([
            {
                "title": str(entry.get("title", "")),
                "subtitle": str(entry.get("note", "")),
                "meta": str(entry.get("group", "")),
                "url": str(entry.get("url", "")),
                "level": "L0",
            }
            for entry in custom
        ]))
        blocks.append(ctx.ui.form(
            fields=[
                {
                    "name": "target",
                    "label": "选择我的入口",
                    "type": "select",
                    "options": [_custom_label(entry) for entry in custom],
                },
                {
                    "name": "operation",
                    "label": "操作",
                    "type": "select",
                    "options": ["置顶", "取消置顶", "删除"],
                },
            ],
            submit_label="执行",
            on_submit=_manage_custom,
        ))
    else:
        blocks.append(ctx.ui.text("还没有自定义入口。"))
    blocks.append(ctx.ui.divider())
    blocks.append(ctx.ui.heading("内置入口显示", 2))
    blocks.append(ctx.ui.form(
        fields=[
            {
                "name": "target",
                "label": "选择内置入口",
                "type": "select",
                "options": [_builtin_label(link) for link in BUILTIN_BY_ID.values()],
            },
            {
                "name": "operation",
                "label": "操作",
                "type": "select",
                "options": ["隐藏", "恢复显示"],
            },
        ],
        submit_label="执行",
        on_submit=_manage_builtin,
    ))
    blocks.append(ctx.ui.button("恢复全部内置入口", _reset_builtin))
    return ctx.ui.page(blocks)


def setup(ctx) -> None:
    """注册校内导航的分类页与自定义管理页。"""
    ctx.ui.register_page("index", title="常用", render=_make_page("常用", "学习、教务与资讯的高频入口，点击整行即可在新标签页打开。"))
    ctx.ui.register_page("academic", title="教务", render=_make_page("教务", "教务系统中的常用功能入口，大多需要登录后才能查看。"))
    ctx.ui.register_page("departments", title="职能部门", render=_make_page("职能部门", "学校职能部门与直属单位网站，地址来自校方站点清单。"))
    ctx.ui.register_page("colleges", title="学院与平台", render=_make_page("学院与平台", "二级学院与科研平台网站，便于快速发现和访问。"))
    ctx.ui.register_page("manage", title="自定义管理", render=_render_manage)


def _set_filter(ctx, values: dict) -> dict:
    keyword = str(values.get("keyword", "")).strip()[:MAX_NAME]
    ctx.storage.kv.set(KEY_FILTER, keyword)
    return {"reload": True, "message": f"已筛选：{keyword}" if keyword else "已清除筛选"}


def _clear_filter(ctx) -> dict:
    ctx.storage.kv.delete(KEY_FILTER)
    return {"reload": True}


def _add_custom(ctx, values: dict) -> dict:
    title = str(values.get("name", "")).strip()
    url = str(values.get("url", "")).strip()
    note = str(values.get("note", "")).strip()
    group = str(values.get("group", "常用"))
    if group not in GROUPS:
        group = "常用"
    if not title or len(title) > MAX_NAME:
        return {"message": f"名称需为 1–{MAX_NAME} 个字符"}
    if not _valid_url(url):
        return {"message": "网址需是以 http:// 或 https:// 开头的合法地址"}
    if len(note) > MAX_NOTE:
        return {"message": f"说明请控制在 {MAX_NOTE} 字以内"}
    custom = _custom(ctx)
    if len(custom) >= MAX_CUSTOM:
        return {"message": f"最多添加 {MAX_CUSTOM} 个入口"}
    custom.append({
        "id": f"u-{uuid4().hex[:8]}",
        "title": title,
        "url": url,
        "note": note,
        "group": group,
    })
    ctx.storage.kv.set(KEY_CUSTOM, custom)
    return {"reload": True, "message": f"已添加「{title}」"}


def _manage_custom(ctx, values: dict) -> dict:
    target = str(values.get("target", ""))
    operation = str(values.get("operation", ""))
    custom = _custom(ctx)
    entry = next((item for item in custom if _custom_label(item) == target), None)
    if entry is None:
        return {"message": "没有找到该入口"}
    pins = _ids(ctx, KEY_PINNED)
    if operation == "删除":
        custom.remove(entry)
        pins = [item for item in pins if item != entry.get("id")]
        message = f"已删除「{entry.get('title', '')}」"
    elif operation == "置顶":
        if entry.get("id") not in pins:
            pins.append(str(entry.get("id", "")))
        message = "已置顶"
    elif operation == "取消置顶":
        pins = [item for item in pins if item != entry.get("id")]
        message = "已取消置顶"
    else:
        return {"message": "未知操作"}
    ctx.storage.kv.set(KEY_CUSTOM, custom)
    ctx.storage.kv.set(KEY_PINNED, pins)
    return {"reload": True, "message": message}


def _manage_builtin(ctx, values: dict) -> dict:
    target = str(values.get("target", ""))
    operation = str(values.get("operation", ""))
    link = next((item for item in BUILTIN_BY_ID.values() if _builtin_label(item) == target), None)
    if link is None:
        return {"message": "没有找到该内置入口"}
    hidden = set(_ids(ctx, KEY_HIDDEN))
    if operation == "隐藏":
        hidden.add(link.id)
        message = f"已隐藏「{link.title}」"
    elif operation == "恢复显示":
        hidden.discard(link.id)
        message = f"已恢复「{link.title}」"
    else:
        return {"message": "未知操作"}
    ctx.storage.kv.set(KEY_HIDDEN, sorted(hidden))
    return {"reload": True, "message": message}


def _reset_builtin(ctx) -> dict:
    ctx.storage.kv.delete(KEY_HIDDEN)
    return {"reload": True, "message": "已恢复全部内置入口"}


__all__ = ["setup"]
