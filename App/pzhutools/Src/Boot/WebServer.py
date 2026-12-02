"""
本地 Web 看板（PZHUtools）：学习通待办与消息、课表聚合（智行+教务）、校园公告。

监听 127.0.0.1:8768。学习通 Cookie 失效时可扫码（/api/qr/start + /api/qr/poll）
或账号密码（POST /api/login/password）更新；教务走可见浏览器登录与课表同步；
校园公告由后台 NewsRefresher 定时抓取 board.pzhu.cn 与 www.pzhu.cn。
"""

from __future__ import annotations

import base64
import atexit
import json
import os
import secrets
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

_WEB_DIR = Path(__file__).resolve().parent  # App/pzhutools/Src/Boot
if not getattr(sys, "frozen", False):
    _SRC = _WEB_DIR.parent  # App/pzhutools/Src
    _PROJECT = _SRC.parent.parent.parent  # 项目根（Src→pzhutools→App→根）
    for _p in (_SRC, _PROJECT / "Library", _PROJECT / "App" / "pzhutools" / "Data"):
        if str(_p) not in sys.path:
            sys.path.insert(0, str(_p))

from flask import Flask, Response, request, send_from_directory

from Application.Usecase.FeedPoller import FeedPoller, PollError
from Application.Usecase.NewsRefresher import NewsRefresher
from Boot.ScheduleService import (
    cached_semester,
    empty_items as empty_schedule_items,
    jwci_cache_summary,
    query_schedule,
    suggest_semester,
    sync_jwci,
)
from Config.Boot.Program.ServerConfig import (
    COOKIES_FILE_NAME,
    FEED_FLUSH_INTERVAL,
    HOST,
    INBOX_POLL_SEC,
    JWCI_CACHE_FILE_NAME,
    JWCI_COOKIES_FILE_NAME,
    JWCI_CREDENTIALS_FILE_NAME,
    JWCI_LOGIN_TTL,
    JWCI_PROFILE_DIR_NAME,
    NEWS_REFRESH_SEC,
    PORT,
    QR_SESSION_TTL,
    TODO_POLL_SEC,
    ZX_COOKIES_FILE_NAME,
    ZX_TOKEN_FILE_NAME,
)
from Domain.Service.FeedEventLog import FeedEventLog
from Domain.Service.FeedSourceRegistry import MODE_PULL, FeedSourceRegistry
from Domain.Service.FeedStore import FeedStore
from Domain.Service.NewsStore import NewsStore
from Domain.Value.FeedLifecycle import SCOPES
from Domain.Value.WallClock import now_stamp
from Import.ChaoxingImport import fetch_course_module_links
from Import.ChaoxingSessionImport import (
    SessionError,
    app_data_dir,
    check_session,
    fetch_messages,
    fetch_pending_exams,
    fetch_pending_works,
    is_qr_login_ok,
    load_session_from_cookies_file,
    login_with_password,
    parse_examnotes_datetime,
    parse_remaining_to_deadline,
    poll_qr_login_once,
    prepare_qr_login,
    save_session_to_cookies_file,
    web_static_dir,
)
from Import.JwciImport import (
    JwciBrowserLoginError,
    JwciCredentialError,
    JwciImportError,
    credentials_exist,
    delete_credentials,
    is_authenticated_page,
    launch_login_browser,
    load_credentials,
    save_browser_cookies,
    save_credentials,
    submit_saved_credentials,
)
from Import.PzhuNewsImport import (
    channel_specs,
    crawl as crawl_news,
    make_client as make_news_client,
)

PROJECT_ROOT = app_data_dir()
COOKIES_DEFAULT = str(PROJECT_ROOT / COOKIES_FILE_NAME)
JWCI_COOKIES_DEFAULT = str(PROJECT_ROOT / JWCI_COOKIES_FILE_NAME)
JWCI_CREDENTIALS_DEFAULT = str(PROJECT_ROOT / JWCI_CREDENTIALS_FILE_NAME)
JWCI_BROWSER_PROFILE = str(PROJECT_ROOT / JWCI_PROFILE_DIR_NAME)
ZX_TOKEN_DEFAULT = str(PROJECT_ROOT / ZX_TOKEN_FILE_NAME)
ZX_COOKIES_DEFAULT = str(PROJECT_ROOT / ZX_COOKIES_FILE_NAME)

# ── 统一数据层（Feed）───────────────────────────────────────────────────
# 渠道无关的条目存档 + 源注册表 + 拉取调度。核心对象不含任何渠道名；
# 渠道知识在适配器里（Import/FeedChaoxing*），注册进 _feed_registry 即接入。
_FEED_DIR = PROJECT_ROOT / "feed"
# 写合并 0.5s：高频 ingest 不必每条都重写整月文件。
# Feed 是可重建投影（学习通侧可重拉），进程崩溃最多丢最后半秒。
_feed_store = FeedStore(_FEED_DIR, flush_interval=FEED_FLUSH_INTERVAL)
_feed_event_log = FeedEventLog(_FEED_DIR)
_feed_registry = FeedSourceRegistry(_FEED_DIR / "sources_state.json")


def _feed_config() -> dict:
    """数据层运行配置（Data/feed/sources_config.json）。坏/缺配置按默认。"""
    try:
        payload = json.loads((_FEED_DIR / "sources_config.json").read_text(encoding="utf-8"))
        return payload if isinstance(payload, dict) else {}
    except (OSError, ValueError):
        return {}


def _register_feed_sources() -> None:
    overrides = _feed_config().get("poll_interval") or {}

    def interval(key: str, default: int) -> int:
        try:
            return int(overrides.get(key) or default)
        except (TypeError, ValueError):
            return default

    from Import.FeedChaoxingInbox import make_source as make_inbox_source
    from Import.FeedChaoxingTodo import make_source as make_todo_source

    _feed_registry.register(make_inbox_source(
        COOKIES_DEFAULT, poll_interval_sec=interval("chaoxing:message", INBOX_POLL_SEC)))
    _feed_registry.register(make_todo_source(
        COOKIES_DEFAULT, poll_interval_sec=interval("chaoxing:todo", TODO_POLL_SEC)))


_register_feed_sources()

_feed_poller = FeedPoller(
    _feed_registry,
    _feed_store,
    _feed_event_log,
    retention_provider=lambda: int(_feed_config().get("retention_months") or 0),
    trash_dir=_FEED_DIR / "trash",
)


def start_feed_poller() -> None:
    """启动 Feed 拉取线程；由 Main.main() 在 app.run() 前显式调用。

    刻意不在 import 期启动：测试导入本模块或启动失败重试时，
    不应该凭空跑起计时器。
    """
    _feed_poller.start()


def stop_feed_poller() -> None:
    _feed_poller.stop()
    _feed_store.flush()   # 停机前把合并窗口里的条目落盘


def _reset_feed_backoff() -> None:
    """登录成功后重置拉取源退避，让自动拉取立即恢复。

    next_due 置为当前时刻（poller 下个 tick 即拉取）；
    last_pull 的短暂偏差会在首次真实拉取后被覆盖。
    """
    now = time.time()
    for spec in _feed_registry.list_specs():
        if spec.mode == MODE_PULL:
            _feed_registry.mark_success(spec.key, now - spec.poll_interval_sec)


# ── 校园公告（News）─────────────────────────────────────────────────────
# 频道与解析在 Library/pzhunews；这里只做装配：归档目录、抓取线程与路由。
_NEWS_DIR = PROJECT_ROOT / "news"
_news_store = NewsStore(_NEWS_DIR)
_news_client = make_news_client()


def _crawl_news_channel(key: str, known_ids: set[str], max_pages: int) -> dict:
    return crawl_news(_news_client, key, known_ids=known_ids, max_pages=max_pages)


_news_refresher = NewsRefresher(
    _news_store,
    channel_specs,
    _crawl_news_channel,
    interval_sec=NEWS_REFRESH_SEC,
    max_pages=2,
)


def start_news_refresher() -> None:
    """启动公告后台刷新；由 Main.main() 在 app.run() 前显式调用。"""
    _news_refresher.start()


def stop_news_refresher() -> None:
    _news_refresher.stop()


# ── 教务浏览器登录会话 ──────────────────────────────────────────────────
_jwci_login_lock = threading.Lock()
_jwci_login_sessions: dict[str, dict] = {}


def _close_jwci_driver(context: dict) -> None:
    driver = context.get("driver")
    if driver is not None:
        try:
            driver.quit()
        except Exception:
            pass


def _close_all_jwci_drivers() -> None:
    with _jwci_login_lock:
        contexts = list(_jwci_login_sessions.values())
        _jwci_login_sessions.clear()
    for context in contexts:
        _close_jwci_driver(context)


atexit.register(_close_all_jwci_drivers)


def _resolve_cookie_path(arg: str) -> str:
    p = Path(arg)
    if not p.is_absolute():
        p = app_data_dir() / p
    return str(p)


def _drop_past_deadlines(items: list[dict]) -> list[dict]:
    """不返回已截止、已结束或近似截止时间已过的条目。"""
    out: list[dict] = []
    for it in items:
        if bool(it.get("expired")):
            continue
        status = str(it.get("status") or "").strip().lower()
        if any(marker in status for marker in ("已截止", "已结束", "已过期", "过期", "逾期")):
            continue
        iso = it.get("deadline_approx")
        if not iso:
            out.append(it)
            continue
        try:
            dt = datetime.fromisoformat(iso)
        except (TypeError, ValueError):
            out.append(it)
            continue
        # 外部解析器当前返回本地 naive 时间；只有带时区值才转 UTC，避免混比。
        if dt.tzinfo is not None:
            dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
        if dt < datetime.now():
            continue
        out.append(it)
    return out


app = Flask(
    __name__,
    static_folder=str(web_static_dir()),
    static_url_path="/static",
)

_qr_lock = threading.Lock()
_qr_sessions: dict[str, dict] = {}

atexit.register(_feed_store.flush)


# ── 跨站防护与 CORS ──────────────────────────────────────────────────────
# 服务仅绑定 127.0.0.1，前端由本服务同源提供：只放行本机来源，
# 拒绝其它站点调用登录等接口（无 Origin 的本机 curl/脚本不受影响）。
_LOCAL_HOSTS = ("127.0.0.1", "localhost", "::1")


def _origin_allowed(origin: str) -> bool:
    if not origin:
        return True
    host = (urlparse(origin).hostname or "").lower()
    return host in _LOCAL_HOSTS


@app.before_request
def _api_origin_guard() -> Response | None:
    if not request.path.startswith("/api/"):
        return None
    if _origin_allowed(request.headers.get("Origin") or ""):
        return None
    return _json_response({"ok": False, "error": "跨站请求被拒绝：本服务只允许本机页面调用"}), 403


@app.before_request
def _api_cors_preflight() -> Response | None:
    if request.method == "OPTIONS" and request.path.startswith("/api/"):
        origin = request.headers.get("Origin") or ""
        return Response(
            status=204,
            headers={
                "Access-Control-Allow-Origin": origin or "*",
                "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
                "Access-Control-Allow-Headers": "Accept, Content-Type",
                "Access-Control-Max-Age": "86400",
            },
        )
    return None


@app.after_request
def _api_cors_headers(response: Response) -> Response:
    if request.path.startswith("/api/"):
        origin = request.headers.get("Origin") or ""
        if origin and _origin_allowed(origin):
            response.headers["Access-Control-Allow-Origin"] = origin
    return response


def _json_response(data: object) -> Response:
    return Response(
        json.dumps(data, ensure_ascii=False, indent=2),
        mimetype="application/json; charset=utf-8",
    )


# ── /api/* 的错误一律返回 JSON ────────────────────────────────────────────
# 起因：前端 fetch 到 Flask 默认的 HTML 404 页面时会抛 "Unexpected token '<'"
# 这种报错完全看不出是「接口不存在」，排查成本高。这里统一转成结构化 JSON。
@app.errorhandler(404)
def _handle_404(err):
    if request.path.startswith("/api/"):
        return _json_response({
            "ok": False,
            "error": f"接口不存在：{request.path}",
            "hint": "如果是新加的接口，请重启本服务让代码生效",
        }), 404
    return err


@app.errorhandler(405)
def _handle_405(err):
    if request.path.startswith("/api/"):
        return _json_response({
            "ok": False,
            "error": f"请求方法不允许：{request.method} {request.path}",
        }), 405
    return err


@app.errorhandler(500)
def _handle_500(err):
    if request.path.startswith("/api/"):
        return _json_response({"ok": False, "error": f"服务内部错误：{err}"}), 500
    return err


# ── 时间 API ─────────────────────────────────────────────────────────────
@app.route("/api/time", methods=["GET"])
def api_time():
    """服务器本地时间（面板顶栏时钟以它为准）。

    返回 ts（秒）供前端校正浏览器与服务器的时钟偏移，并给出日期/时分秒/星期/时区。
    """
    return _json_response({"ok": True, **now_stamp()})


# ── 统一数据层（Feed）API ────────────────────────────────────────────────
@app.route("/api/feed/sources", methods=["GET"])
def api_feed_sources():
    """已注册数据源 + 健康态 + 条目数。新渠道注册后自动出现在这里与前端。"""
    counts = _feed_store.counts()
    items = []
    for spec in _feed_registry.list_specs():
        status = _feed_registry.status(spec.key)
        items.append({
            "key": spec.key,
            "channel": spec.channel,
            "kind": spec.kind,
            "mode": spec.mode,
            "label": spec.label,
            "poll_interval_sec": spec.poll_interval_sec,
            "last_pull": status.get("last_pull") or 0,
            "next_due": status.get("next_due") or 0,
            "last_error": status.get("last_error") or "",
            "failures": status.get("failures") or 0,
            "items": counts.get(spec.key, 0),
        })
    return _json_response({
        "ok": True,
        "items": items,
        "retention_months": int(_feed_config().get("retention_months") or 0),
    })


@app.route("/api/feed/items", methods=["GET"])
def api_feed_items():
    """统一条目查询。scope 默认 active（生命周期过滤），all 可搜历史。"""
    scope = request.args.get("scope", "active")
    if scope not in SCOPES:
        return _json_response({"ok": False, "error": f"scope 必须是 {'/'.join(SCOPES)}",
                               "items": []}), 400
    try:
        limit = max(1, min(int(request.args.get("limit", "100")), 500))
        offset = max(0, int(request.args.get("offset", "0")))
    except ValueError:
        limit, offset = 100, 0

    def _ms_arg(name: str) -> int | None:
        raw = request.args.get(name, "")
        if not raw:
            return None
        try:
            return int(raw)
        except ValueError:
            return None

    rows = _feed_store.query(
        channel=request.args.get("channel") or None,
        kind=request.args.get("kind") or None,
        chat_key=request.args.get("chat") or None,
        since_ms=_ms_arg("since"),
        until_ms=_ms_arg("until"),
        scope=scope,
        limit=limit,
        offset=offset,
    )
    return _json_response({"ok": True, "items": rows, "count": len(rows)})


@app.route("/api/feed/events", methods=["GET"])
def api_feed_events():
    """最近检测事件（事件是通知信号：读取侧按事件生命周期过滤）。"""
    try:
        limit = max(1, min(int(request.args.get("limit", "50")), 200))
    except ValueError:
        limit = 50
    rows = _feed_event_log.recent(limit=limit, retention_days=30)
    return _json_response({"ok": True, "items": rows, "count": len(rows)})


@app.route("/api/feed/sources/<path:source_key>/pull", methods=["POST"])
def api_feed_source_pull(source_key):
    """手动立即拉取一个数据源（正在执行/不存在/推送源返回 400 与原因）。"""
    try:
        result = _feed_poller.pull_now(source_key)
        if not result.get("ok"):
            result["error"] = _feed_registry.status(source_key).get("last_error") or "拉取失败"
        return _json_response({"ok": True, **result})
    except PollError as exc:
        return _json_response({"ok": False, "error": str(exc)}), 400


# ── 待办与收件箱 API ─────────────────────────────────────────────────────
@app.route("/api/pending", methods=["GET"])
def api_pending():
    cookies = _resolve_cookie_path(request.args.get("cookies", COOKIES_DEFAULT))
    try:
        session = load_session_from_cookies_file(cookies)
        check_session(session)
    except SessionError as e:
        return (
            _json_response(
                {
                    "ok": False,
                    "error": str(e),
                    "items": [],
                    "need_qr_refresh": True,
                }
            ),
            401,
        )

    try:
        works = fetch_pending_works(session)
        exams = fetch_pending_exams(
            session,
            hide_expired=True,
            enrich_examnotes=True,
        )
    except SessionError as e:
        return _json_response({"ok": False, "error": str(e), "items": []}), 502

    # Resolve browser navigation only after mobile detail enrichment has finished.
    course_links = fetch_course_module_links(session) if works or exams else {}
    items: list[dict] = []
    for w in works:
        dl = None
        sk = None
        if w.deadline_iso:
            try:
                dl = datetime.fromisoformat(w.deadline_iso)
                sk = dl.timestamp()
            except ValueError:
                dl = None
        if dl is None:
            dl, sk = parse_remaining_to_deadline(w.left_time, expired=False)
        items.append(
            {
                "type": "work",
                "title": w.title,
                "status": w.status,
                "course": w.course,
                "url": course_links.get((w.course_id.strip(), w.clazz_id.strip()), {}).get("work", ""),
                "left_raw": w.left_time,
                "deadline_approx": dl.isoformat(timespec="seconds") if dl else None,
                "sort_key": sk,
            }
        )
    for e in exams:
        end_dt = parse_examnotes_datetime(e.exam_end)
        dl, sk = parse_remaining_to_deadline(e.time_left, expired=e.expired)
        if end_dt:
            deadline_iso = end_dt.isoformat(timespec="seconds")
            sk = end_dt.timestamp()
        elif dl:
            deadline_iso = dl.isoformat(timespec="seconds")
        else:
            deadline_iso = None
        items.append(
            {
                "type": "exam",
                "title": e.title,
                "status": e.status,
                "course": e.course_name or "",
                "expired": e.expired,
                "url": course_links.get((e.course_id.strip(), e.class_id.strip()), {}).get("exam", ""),
                "left_raw": e.time_left,
                "exam_start": e.exam_start or None,
                "exam_end": e.exam_end or None,
                "deadline_approx": deadline_iso,
                "sort_key": sk,
            }
        )

    items.sort(key=lambda x: (x.get("sort_key") is None, x.get("sort_key") if x.get("sort_key") is not None else float("inf")))
    items = _drop_past_deadlines(items)
    return _json_response({"ok": True, "error": None, "items": items})


@app.route("/api/messages", methods=["GET"])
def api_messages():
    """Return received Chaoxing messages without changing their read state."""
    cookies = _resolve_cookie_path(request.args.get("cookies", COOKIES_DEFAULT))
    try:
        limit = int(request.args.get("limit", "50"))
    except ValueError:
        limit = 50
    limit = max(1, min(limit, 100))
    try:
        session = load_session_from_cookies_file(cookies)
        check_session(session)
    except SessionError as e:
        return (
            _json_response(
                {
                    "ok": False,
                    "error": str(e),
                    "items": [],
                    "need_qr_refresh": True,
                }
            ),
            401,
        )

    try:
        messages = fetch_messages(session, limit=limit)
    except SessionError as e:
        return _json_response(
            {
                "ok": False,
                "error": str(e),
                "items": [],
                "source_unavailable": True,
            }
        ), 502
    return _json_response(
        {
            "ok": True,
            "error": None,
            "items": [message.to_json_dict() for message in messages],
        }
    )


# ── 课表聚合 API ─────────────────────────────────────────────────────────
@app.route("/api/schedule", methods=["GET"])
def api_schedule():
    """智行实时课表；失败时回退智行缓存，再回退教务缓存（source=jwci 只看教务）。"""
    source = request.args.get("source", "").strip().lower()
    if source not in ("", "zx", "jwci"):
        return (
            _json_response(
                {
                    "ok": False,
                    "error": "source 只支持 zx / jwci",
                    "items": empty_schedule_items(),
                }
            ),
            400,
        )
    refresh = request.args.get("refresh", "").strip().lower() in {"1", "true", "yes"}
    payload, status = query_schedule(
        PROJECT_ROOT,
        zx_token_path=ZX_TOKEN_DEFAULT,
        source=source,
        refresh=refresh,
    )
    return _json_response(payload), status


# ── 教务登录与同步 API ───────────────────────────────────────────────────
@app.route("/api/jwci/status", methods=["GET"])
def api_jwci_status():
    """登录与缓存概况；suggested_semester 供同步表单预填。"""
    return _json_response(
        {
            "ok": True,
            "cookies_saved": os.path.exists(JWCI_COOKIES_DEFAULT),
            "credentials_configured": credentials_exist(JWCI_CREDENTIALS_DEFAULT),
            "cache": jwci_cache_summary(PROJECT_ROOT),
            "suggested_semester": cached_semester(PROJECT_ROOT)
            or suggest_semester(ZX_TOKEN_DEFAULT),
        }
    )


@app.route("/api/jwci/login/start", methods=["POST"])
def api_jwci_login_start():
    """打开教务登录浏览器；有本地凭据时自动填表，验证码留给用户。"""
    body = request.get_json(silent=True)
    body = body if isinstance(body, dict) else {}
    username = str(body.get("username") or "").strip()
    password = str(body.get("password") or "")
    if bool(username) != bool(password):
        return _json_response({"ok": False, "error": "账号和密码必须同时填写"}), 400
    auto_login = bool(username and password)
    if auto_login:
        try:
            save_credentials(username, password, JWCI_CREDENTIALS_DEFAULT)
        except JwciCredentialError as exc:
            return _json_response({"ok": False, "error": str(exc)}), 400
    else:
        try:
            username, password = load_credentials(JWCI_CREDENTIALS_DEFAULT)
            auto_login = True
        except JwciCredentialError:
            username = password = ""

    with _jwci_login_lock:
        if _jwci_login_sessions:
            token = next(iter(_jwci_login_sessions))
            return _json_response(
                {
                    "ok": True,
                    "token": token,
                    "message": "教务登录窗口已打开，请在窗口中完成登录。",
                }
            )
        try:
            driver = launch_login_browser(JWCI_BROWSER_PROFILE)
        except JwciBrowserLoginError as exc:
            return _json_response({"ok": False, "error": str(exc)}), 500
        # 先登记窗口再填表：填表崩溃也不会泄漏未跟踪的浏览器，
        # 且轮询接口在填表期间不被锁阻塞。
        token = secrets.token_urlsafe(24)
        context = {
            "driver": driver,
            "started_at": time.monotonic(),
            "completing": False,
        }
        _jwci_login_sessions[token] = context

    warning = None
    if auto_login:
        try:
            submit_saved_credentials(driver, username, password)
        except JwciBrowserLoginError as exc:
            # 保留可见窗口：用户仍可手动登录，轮询会照常保存 Cookie。
            auto_login = False
            warning = str(exc)
        except Exception as exc:  # 驱动崩溃/窗口被关闭
            with _jwci_login_lock:
                _jwci_login_sessions.pop(token, None)
            _close_jwci_driver(context)
            detail = str(exc).splitlines()[0] if str(exc).strip() else "无详细信息"
            return (
                _json_response(
                    {"ok": False, "error": f"教务登录窗口不可用（{type(exc).__name__}）: {detail}"}
                ),
                502,
            )
    message = "教务登录窗口已打开，请在窗口中完成登录。"
    if warning:
        message = f"自动登录失败：{warning}。请在已打开的教务窗口中手动完成登录。"
    return _json_response(
        {
            "ok": True,
            "token": token,
            "message": message,
            "auto_login": auto_login,
            "warning": warning,
        }
    )


@app.route("/api/jwci/login/poll", methods=["GET"])
def api_jwci_login_poll():
    """检查登录窗口；成功进入教务后保存 Cookie。"""
    token = request.args.get("token", "").strip()
    if not token:
        return _json_response({"ok": False, "error": "缺少 token"}), 400
    with _jwci_login_lock:
        context = _jwci_login_sessions.get(token)
    if context is None:
        return _json_response({"ok": False, "error": "教务登录会话不存在或已结束"}), 400
    if time.monotonic() - context["started_at"] > JWCI_LOGIN_TTL:
        with _jwci_login_lock:
            _jwci_login_sessions.pop(token, None)
        _close_jwci_driver(context)
        return (
            _json_response({"ok": False, "expired": True, "message": "教务登录等待已过期"}),
            400,
        )

    driver = context["driver"]
    try:
        url = driver.current_url
        title = driver.title
        html = driver.page_source
    except Exception as exc:
        with _jwci_login_lock:
            _jwci_login_sessions.pop(token, None)
        _close_jwci_driver(context)
        return _json_response({"ok": False, "error": f"读取登录窗口失败: {exc}"}), 502

    if not is_authenticated_page(url, title, html):
        return _json_response(
            {
                "ok": True,
                "done": False,
                "message": "请在教务登录窗口中输入账号和密码并完成登录。",
            }
        )

    with _jwci_login_lock:
        current = _jwci_login_sessions.get(token)
        if current is None:
            return _json_response({"ok": False, "error": "教务登录会话已结束"}), 400
        if current.get("completing"):
            return _json_response(
                {"ok": True, "done": False, "message": "正在保存教务登录状态。"}
            )
        current["completing"] = True

    try:
        count = save_browser_cookies(driver, JWCI_COOKIES_DEFAULT)
    except JwciBrowserLoginError as exc:
        with _jwci_login_lock:
            current = _jwci_login_sessions.get(token)
            if current is not None:
                current["completing"] = False
        return _json_response({"ok": False, "error": str(exc)}), 502
    with _jwci_login_lock:
        _jwci_login_sessions.pop(token, None)
    _close_jwci_driver(context)
    return _json_response(
        {
            "ok": True,
            "done": True,
            "cookie_count": count,
            "message": "教务登录成功，Cookie 已保存，可以同步课表了。",
        }
    )


@app.route("/api/jwci/credentials", methods=["DELETE"])
def api_jwci_credentials_delete():
    """删除本地加密保存的教务账密，不影响 Cookie。"""
    delete_credentials(JWCI_CREDENTIALS_DEFAULT)
    return _json_response({"ok": True, "configured": False})


@app.route("/api/jwci/sync", methods=["POST"])
def api_jwci_sync():
    """实时拉取教务课表并写缓存。JSON: {semester?, week1_monday?}"""
    body = request.get_json(silent=True)
    body = body if isinstance(body, dict) else {}
    semester = str(body.get("semester") or "").strip()
    week1_monday = str(body.get("week1_monday") or "").strip()
    try:
        result = sync_jwci(
            PROJECT_ROOT,
            JWCI_COOKIES_DEFAULT,
            semester=semester,
            week1_monday=week1_monday,
        )
    except ValueError as exc:
        return _json_response({"ok": False, "error": str(exc)}), 400
    except JwciImportError as exc:
        return _json_response({"ok": False, "error": str(exc)}), 502
    return _json_response(result)


# ── 校园公告 API ─────────────────────────────────────────────────────────
_NEWS_SNIPPET_LEN = 300


def _news_public(row: dict) -> dict:
    content = str(row.get("content_text") or "")
    snippet = content[:_NEWS_SNIPPET_LEN] + ("…" if len(content) > _NEWS_SNIPPET_LEN else "")
    return {
        "channel": row.get("channel") or "",
        "site": row.get("site") or "",
        "native_id": row.get("native_id") or "",
        "title": row.get("title") or "",
        "url": row.get("url") or "",
        "published_at": row.get("published_at") or "",
        "published_ts": row.get("published_ts") or 0,
        "department": row.get("department") or "",
        "source": row.get("source") or "",
        "summary": row.get("summary") or "",
        "snippet": snippet,
        "status": row.get("status") or "",
        "attachments": row.get("attachments") or [],
        "pdf_url": row.get("pdf_url") or "",
    }


@app.route("/api/news/sources", methods=["GET"])
def api_news_sources():
    """公告频道健康态 + 刷新线程状态。"""
    status = _news_refresher.status()
    return _json_response(
        {
            "ok": True,
            "items": status["channels"],
            "refresher": {
                "running": status["running"],
                "last_run": status["last_run"],
                "last_error": status["last_error"],
                "interval_sec": status["interval_sec"],
            },
        }
    )


@app.route("/api/news", methods=["GET"])
def api_news():
    """公告条目（新→旧）。channel 缺省时合并三频道。"""
    channel = request.args.get("channel", "").strip()
    try:
        limit = max(1, min(int(request.args.get("limit", "30")), 200))
    except ValueError:
        limit = 30
    keys = [channel] if channel else [spec["key"] for spec in channel_specs()]
    rows: list[dict] = []
    for key in keys:
        rows.extend(_news_public(row) for row in _news_store.items(key, limit=limit))
    rows.sort(key=lambda row: row.get("published_ts") or 0, reverse=True)
    rows = rows[:limit]
    return _json_response({"ok": True, "items": rows, "count": len(rows)})


@app.route("/api/news/refresh", methods=["POST"])
def api_news_refresh():
    """异步触发公告刷新；执行中返回 started=False。JSON: {channel?, max_pages?}"""
    body = request.get_json(silent=True)
    body = body if isinstance(body, dict) else {}
    channel = str(body.get("channel") or "").strip()
    try:
        pages = int(body.get("max_pages") or 2)
    except (TypeError, ValueError):
        pages = 2
    result = _news_refresher.trigger(
        keys=[channel] if channel else None,
        max_pages=max(1, min(pages, 5)),
    )
    return _json_response({"ok": True, **result})


# ── 页面与登录 API ───────────────────────────────────────────────────────
@app.route("/", methods=["GET"])
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.route("/api/login/password", methods=["POST"])
def api_login_password():
    """JSON: {\"username\": \"…\", \"password\": \"…\"}，成功后写入 cookies 文件并返回 ok。"""
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return _json_response({"ok": False, "error": "请求体须为 JSON 对象"}), 400
    username = str(body.get("username") or "").strip()
    password = str(body.get("password") or "")
    if not username or not password:
        return _json_response({"ok": False, "error": "请填写账号与密码"}), 400
    cookie_path = _resolve_cookie_path(
        request.args.get("cookies", COOKIES_DEFAULT)
    )
    try:
        session = login_with_password(username, password)
        save_session_to_cookies_file(session, cookie_path)
    except SessionError as e:
        return _json_response({"ok": False, "error": str(e)}), 401
    except Exception as e:
        return _json_response(
            {"ok": False, "error": f"登录异常: {type(e).__name__}: {e}"}
        ), 500
    _reset_feed_backoff()
    return _json_response({"ok": True, "error": None})


@app.route("/api/qr/start", methods=["POST"])
def api_qr_start():
    """生成扫码图；轮询请用 GET /api/qr/poll?token=…"""
    try:
        session, uuid, enc, png = prepare_qr_login()
    except SessionError as e:
        return _json_response({"ok": False, "error": str(e)}), 500
    except Exception as e:
        return _json_response(
            {"ok": False, "error": f"获取二维码失败: {type(e).__name__}: {e}"}
        ), 500
    token = secrets.token_urlsafe(24)
    with _qr_lock:
        _qr_sessions[token] = {
            "session": session,
            "uuid": uuid,
            "enc": enc,
            "t": time.monotonic(),
        }
    b64 = base64.b64encode(png).decode("ascii")
    return _json_response(
        {
            "ok": True,
            "token": token,
            "qr_png": f"data:image/png;base64,{b64}",
        }
    )


@app.route("/api/qr/poll", methods=["GET"])
def api_qr_poll():
    token = request.args.get("token", "").strip()
    if not token:
        return _json_response({"ok": False, "error": "缺少 token"}), 400
    with _qr_lock:
        ctx = _qr_sessions.get(token)
    if not ctx:
        return (
            _json_response(
                {
                    "ok": False,
                    "error": "无效或已过期的扫码会话，请点击重新获取二维码",
                }
            ),
            400,
        )
    if time.monotonic() - ctx["t"] > QR_SESSION_TTL:
        with _qr_lock:
            _qr_sessions.pop(token, None)
        return (
            _json_response({"ok": False, "error": "扫码会话已过期，请重新获取二维码"}),
            400,
        )
    session = ctx["session"]
    uuid = ctx["uuid"]
    enc = ctx["enc"]
    try:
        data = poll_qr_login_once(session, uuid, enc)
    except Exception as e:
        return _json_response({"ok": False, "error": str(e)}), 502

    if is_qr_login_ok(data):
        try:
            check_session(session)
        except SessionError as e:
            return _json_response({"ok": False, "error": str(e)}), 502
        cookie_path = _resolve_cookie_path(
            request.args.get("cookies", COOKIES_DEFAULT)
        )
        try:
            save_session_to_cookies_file(session, cookie_path)
        except OSError as e:
            return _json_response({"ok": False, "error": str(e)}), 500
        with _qr_lock:
            _qr_sessions.pop(token, None)
        _reset_feed_backoff()
        return _json_response({"ok": True, "done": True})

    mes = str(data.get("mes") or "")
    typ = str(data.get("type") or "")
    if "失效" in mes or typ == "2":
        with _qr_lock:
            _qr_sessions.pop(token, None)
        return _json_response({"ok": False, "expired": True, "message": mes})
    if typ == "6" or "取消" in mes:
        with _qr_lock:
            _qr_sessions.pop(token, None)
        return _json_response({"ok": False, "cancelled": True, "message": mes})
    return _json_response(
        {
            "ok": True,
            "done": False,
            "message": mes,
            "type": typ,
        }
    )


if __name__ == "__main__":
    print(f"打开浏览器访问 http://{HOST}:{PORT}/ （仅本机）")
    start_feed_poller()
    start_news_refresher()
    app.run(host=HOST, port=PORT, debug=False)