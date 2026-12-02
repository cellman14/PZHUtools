"""chaoxing（学习通）导入封装：待办与收件箱查询。

Import 层：封装 chaoxing library 调用，使上层不直接 import 库内部模块；
唯一入站表面为 Library/chaoxing/Src/Boot/ChaoxingBoot.py。
"""
from __future__ import annotations

from datetime import datetime

from requests import RequestException

from chaoxing.Src.Boot.ChaoxingBoot import (
    SessionError,
    check_session,
    course_module_url,
    fetch_courses,
    fetch_messages,
    fetch_pending_exams,
    fetch_pending_works,
    load_session_from_cookies_file,
    parse_examnotes_datetime,
    parse_remaining_to_deadline,
)


class ChaoxingImportError(Exception):
    """chaoxing 调用失败（登录失效/查询异常）。"""


def fetch_course_module_links(session) -> dict[tuple[str, str], dict[str, str]]:
    """Resolve desktop links by exact course/class, independently of task scraping.

    A course-list failure disables links only. Duplicate conflicting identities
    are excluded instead of picking a class/student identity by name or cpi.
    """
    try:
        courses = fetch_courses(session)
    except (SessionError, RequestException):
        return {}
    links: dict[tuple[str, str], dict[str, str]] = {}
    ambiguous: set[tuple[str, str]] = set()
    for course in courses:
        pair = (course.course_id.strip(), course.class_id.strip())
        urls = {kind: course_module_url(course, kind) for kind in ("work", "exam")}
        if pair in links and links[pair] != urls:
            ambiguous.add(pair)
        links[pair] = urls
    return {pair: urls for pair, urls in links.items() if pair not in ambiguous}


def _open_session(cookies_path: str):
    try:
        session = load_session_from_cookies_file(cookies_path)
        check_session(session)
        return session
    except SessionError as exc:
        raise ChaoxingImportError(f"学习通登录失效：{exc}") from exc
    except FileNotFoundError:
        raise ChaoxingImportError("学习通未登录，请先在面板扫码或账号密码登录") from None
    except Exception as exc:  # noqa: BLE001 - Import 层兜底
        raise ChaoxingImportError(f"学习通连接失败：{exc}") from exc


def _humanize_remaining(dt: datetime | None) -> str:
    """把截止时间说成人话：已截止 / 还剩 3 天 5 小时。"""
    if dt is None:
        return ""
    delta = dt - datetime.now()
    if delta.total_seconds() < 0:
        return "已截止"
    total_minutes = int(delta.total_seconds() // 60)
    days, rem = divmod(total_minutes, 60 * 24)
    hours, minutes = divmod(rem, 60)
    if days:
        return f"还剩 {days} 天 {hours} 小时"
    if hours:
        return f"还剩 {hours} 小时 {minutes} 分钟"
    return f"还剩 {minutes} 分钟"


def _deadline_of_work(work) -> datetime | None:
    if getattr(work, "deadline_iso", ""):
        try:
            return datetime.fromisoformat(str(work.deadline_iso))
        except ValueError:
            pass
    parsed, _ = parse_remaining_to_deadline(getattr(work, "left_time", ""), expired=False)
    return parsed


def _deadline_of_exam(exam) -> datetime | None:
    end_dt = parse_examnotes_datetime(getattr(exam, "exam_end", ""))
    if end_dt:
        return end_dt
    parsed, _ = parse_remaining_to_deadline(getattr(exam, "time_left", ""), expired=getattr(exam, "expired", False))
    return parsed


def fetch_pending_todo(cookies_path: str) -> tuple[int, int]:
    """查询学习通待办。返回 (作业数, 考试数)。

    登录失效抛 ChaoxingImportError（含 SessionError 信息）。
    """
    try:
        session = _open_session(cookies_path)
        works = fetch_pending_works(session) or []
        exams = fetch_pending_exams(session) or []
        return len(works), len(exams)
    except ChaoxingImportError:
        raise
    except SessionError as exc:
        raise ChaoxingImportError(f"学习通登录失效：{exc}") from exc
    except Exception as exc:  # noqa: BLE001 - Import 层兜底
        raise ChaoxingImportError(f"学习通查询失败：{exc}") from exc


def fetch_todo_items(
    cookies_path: str,
    *,
    kind: str = "all",
    limit: int = 20,
) -> dict:
    """查询学习通未完成作业与考试，含标题、课程、截止时间。

    kind: all | work | exam。按截止时间升序，最近到期的在最前。
    返回 {"作业": [...], "考试": [...], "作业数": n, "考试数": n}。
    """
    want_work = kind in ("all", "work", "", None)
    want_exam = kind in ("all", "exam", "", None)
    limit = max(1, min(int(limit or 20), 50))
    session = _open_session(cookies_path)
    try:
        works = (fetch_pending_works(session) or []) if want_work else []
        exams = (
            fetch_pending_exams(session, hide_expired=True, enrich_examnotes=True) or []
            if want_exam
            else []
        )
    except SessionError as exc:
        raise ChaoxingImportError(f"学习通登录失效：{exc}") from exc
    except Exception as exc:  # noqa: BLE001 - Import 层兜底
        raise ChaoxingImportError(f"学习通查询失败：{exc}") from exc

    work_rows: list[dict] = []
    for w in works:
        dl = _deadline_of_work(w)
        work_rows.append({
            "标题": getattr(w, "title", ""),
            "课程": getattr(w, "course", ""),
            "状态": getattr(w, "status", ""),
            "截止时间": dl.strftime("%Y-%m-%d %H:%M") if dl else "未提供截止时间",
            "剩余": _humanize_remaining(dl),
            "_sort": dl.timestamp() if dl else float("inf"),
        })

    exam_rows: list[dict] = []
    for e in exams:
        dl = _deadline_of_exam(e)
        exam_rows.append({
            "标题": getattr(e, "title", ""),
            "课程": getattr(e, "course_name", "") or "",
            "状态": getattr(e, "status", ""),
            "考试结束": getattr(e, "exam_end", "") or (dl.strftime("%Y-%m-%d %H:%M") if dl else "未提供截止时间"),
            "剩余": _humanize_remaining(dl),
            "_sort": dl.timestamp() if dl else float("inf"),
        })

    work_rows.sort(key=lambda x: x["_sort"])
    exam_rows.sort(key=lambda x: x["_sort"])
    for row in work_rows + exam_rows:
        row.pop("_sort", None)

    return {
        "作业数": len(work_rows),
        "考试数": len(exam_rows),
        "作业": work_rows[:limit],
        "考试": exam_rows[:limit],
    }


def fetch_inbox(cookies_path: str, *, limit: int = 15, unread_only: bool = False) -> dict:
    """查询学习通收件箱最近消息。返回 {"消息数": n, "未读数": n, "消息": [...]}。"""
    limit = max(1, min(int(limit or 15), 50))
    session = _open_session(cookies_path)
    try:
        rows = fetch_messages(session, limit=limit) or []
    except SessionError as exc:
        raise ChaoxingImportError(f"学习通登录失效：{exc}") from exc
    except Exception as exc:  # noqa: BLE001 - Import 层兜底
        raise ChaoxingImportError(f"学习通查询失败：{exc}") from exc

    items: list[dict] = []
    for m in rows:
        unread = bool(getattr(m, "unread", False))
        if unread_only and not unread:
            continue
        content = str(getattr(m, "content", "") or "")
        items.append({
            "标题": getattr(m, "title", ""),
            "发件人": getattr(m, "sender", ""),
            "时间": getattr(m, "sent_at", ""),
            "未读": unread,
            "内容": content[:200] + ("…" if len(content) > 200 else ""),
        })
    return {
        "消息数": len(items),
        "未读数": sum(1 for i in items if i["未读"]),
        "消息": items[:limit],
    }


def open_session(cookies_path: str):
    """公共会话入口：供 feed 拉取源等复用同一套登录失效语义。"""
    return _open_session(cookies_path)


def fetch_todo_snapshot(cookies_path: str) -> list[dict]:
    """待办快照（含已完成项），保留原始身份字段，供 feed 待办源做状态机 diff。

    与 fetch_todo_items 的差异：
    - 不丢弃已完成/已截止条目（补"只有未完成视角"的欠账，待办历史由此而来）；
    - 保留 course_id / class_id / taskref 身份与毫秒截止时间（近似值会随抓取漂移，
      由待办源按阈值吸收，见 FeedChaoxingTodo）。
    登录失效抛 ChaoxingImportError（源健康态记录，不外溢）。
    """
    session = _open_session(cookies_path)
    try:
        works = fetch_pending_works(session, include_done=True) or []
        exams = fetch_pending_exams(
            session, hide_expired=False, enrich_examnotes=True, include_done=True
        ) or []
    except SessionError as exc:
        raise ChaoxingImportError(f"学习通登录失效：{exc}") from exc
    except Exception as exc:  # noqa: BLE001 - Import 层兜底
        raise ChaoxingImportError(f"学习通查询失败：{exc}") from exc

    rows: list[dict] = []
    for w in works:
        dl = _deadline_of_work(w)
        rows.append({
            "type": "work",
            "native_id": f"{w.course_id}:{w.clazz_id}:{w.taskref_id}",
            "title": str(w.title or ""),
            "course": str(w.course or ""),
            "status": str(w.status or ""),
            "course_id": str(w.course_id or ""),
            "class_id": str(w.clazz_id or ""),
            "deadline": int(dl.timestamp() * 1000) if dl else None,
            "url": str(w.url or ""),
        })
    for e in exams:
        dl = _deadline_of_exam(e)
        rows.append({
            "type": "exam",
            "native_id": f"{e.course_id}:{e.class_id}:{e.taskref_id}",
            "title": str(e.title or ""),
            "course": str(e.course_name or ""),
            "status": str(e.status or ""),
            "course_id": str(e.course_id or ""),
            "class_id": str(e.class_id or ""),
            "deadline": int(dl.timestamp() * 1000) if dl else None,
            "url": str(e.url or ""),
        })
    return rows
