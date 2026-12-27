"""跨层数据模型：能力层返回给工具与 Shell 的唯一数据形状。

每个模型都带 ``level`` 标记（见 ``Docs/Design/总体设计.md`` 第 4 节）：

- ``L0`` 公开：公告、校历，可出站；
- ``L1`` 个人：待办、消息、课表、课程，只读、只发往配对设备；
- ``L2`` 凭据：没有模型。凭据不进能力层，工具永远拿不到。

时间统一是 ISO 8601 字符串（带时区或明确本机时区），缺失时为 ``None``。
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Literal

Level = Literal["L0", "L1"]


@dataclass(frozen=True)
class ProviderInfo:
    """``accounts.providers()`` 的一行：只描述登录来源，不含任何凭据。"""

    id: str
    label: str
    auth: str


@dataclass(frozen=True)
class Todo:
    """一条待办（作业或考试）。"""

    id: str
    title: str
    course: str
    kind: Literal["work", "exam"]
    status: str
    deadline: str | None
    url: str | None
    level: Level = "L1"


@dataclass(frozen=True)
class Exam:
    """教务系统里的一场学生考试安排。"""

    id: str
    course: str
    date: str
    start: str
    end: str
    room: str
    seat: str
    level: Level = "L1"


@dataclass(frozen=True)
class Grade:
    """教务系统里的一条课程成绩；``score`` 保留上游文本（百分制或「良 / 优」）。"""

    id: str
    semester: str
    course_code: str
    course: str
    score: str
    credits: float
    gpa: float
    hours: float = 0.0
    score_flag: str = ""
    retake_semester: str = ""
    assessment: str = ""
    exam_type: str = ""
    attribute: str = ""
    category: str = ""
    level: Level = "L1"


@dataclass(frozen=True)
class Message:
    """收件箱里的一条消息。"""

    id: str
    title: str
    sender: str
    sent_at: str | None
    unread: bool
    summary: str
    url: str | None
    level: Level = "L1"


@dataclass(frozen=True)
class News:
    """校园公告/要闻条目；正文、附件与 PDF 来自本机归档的详情抓取结果。"""

    id: str
    channel: str
    title: str
    url: str
    published_at: str | None
    department: str | None
    summary: str
    content_text: str = ""
    attachments: list[dict] = field(default_factory=list)
    images: list[str] = field(default_factory=list)
    pdf_url: str = ""
    level: Level = "L0"


@dataclass(frozen=True)
class Course:
    """一门已选课程；``weekday`` / ``periods`` / ``weeks`` 上游没给时为 ``None``。"""

    id: str
    name: str
    teacher: str | None
    room: str | None
    weekday: int | None
    periods: str | None
    weeks: str | None
    level: Level = "L1"


@dataclass(frozen=True)
class Schedule:
    """一份课表。

    ``weekly`` 按（周次, 星期, 时间）排序，``daily`` 按（日期, 时间）排序，
    两者是同一批事件的两个视图。``reason`` 非空表示这次结果来自缓存或不可用，
    原因写在这里，调用方不必解析异常。
    """

    semester: str | None
    week1_monday: str | None
    weekly: list[dict]
    daily: list[dict]
    reason: str | None = None
    level: Level = "L1"


@dataclass(frozen=True)
class Term:
    """校历里的一个学期。"""

    name: str
    start: str | None
    end: str | None
    level: Level = "L0"


@dataclass(frozen=True)
class StudySummary:
    """一门课的学习统计摘要（学习通官方统计，次日更新）。"""

    course_id: str
    class_id: str
    name: str
    task_total: int
    task_done: int
    task_percent: float
    task_rank: int | None
    class_size: int | None
    sign_total: int
    sign_attended: int
    sign_absent: int
    sign_percent: float
    work_total: int
    work_done: int
    work_score: float | None
    scanned_at: str
    #: 课程已开启结课模式；旧快照没有该字段时按未结课处理。
    ended: bool = False
    level: Level = "L1"


@dataclass(frozen=True)
class StudyOverview:
    """全部课程的学习统计摘要；``scanned_at`` 为空表示还没有快照。"""

    scanned_at: str | None
    items: list[StudySummary]
    level: Level = "L1"


@dataclass(frozen=True)
class StudyCandidate:
    """选课阶段展示的一门候选课程；``status`` 为 active/completed/ended/unknown。"""

    course_id: str
    class_id: str
    name: str
    teacher: str
    ended: bool
    status: str
    scanned_at: str = ""
    task_total: int = 0
    task_done: int = 0
    task_percent: float = 0.0
    task_rank: int | None = None
    class_size: int | None = None
    sign_total: int = 0
    sign_attended: int = 0
    sign_percent: float = 0.0
    work_total: int = 0
    work_done: int = 0
    work_score: float | None = None
    #: 是否匹配到本学期课表或待办，用于在选课面板里先展示当前在学课程。
    in_term: bool = False
    level: Level = "L1"


@dataclass(frozen=True)
class StudySignRecord:
    """一次签到的记录，``status`` 已翻译成「已签 / 缺勤 / 代签 …」。"""

    active_id: str
    name: str
    teacher: str
    started_at: str
    status: str
    #: 签到类型：二维码签到 / 手势签到 / 位置签到 / 签到；旧数据为空。
    sign_type: str = ""
    #: 相对课表的签到时机：课前 / 课中 / 课后 / 未匹配课表。
    timing_phase: str = ""
    #: 距上课开始或结束的分钟数：课前为提前、课中为已进行、课后为延后。
    timing_minutes: int | None = None
    level: Level = "L1"


@dataclass(frozen=True)
class StudyTaskPoint:
    """一个任务点及其完成状态。"""

    chapter: str
    label: str
    name: str
    kind: str
    status: str
    duration: str
    watched: str
    complete_time: str
    level: Level = "L1"


@dataclass(frozen=True)
class StudyTeacherHabit:
    """一位老师在已跟踪课程里的签到习惯汇总。"""

    teacher: str
    total: int
    courses: list[str]
    methods: list[dict]
    statuses: list[dict]
    phases: list[dict]
    typical_before_minutes: int | None
    typical_during_minutes: int | None
    typical_after_minutes: int | None
    common_starts: list[dict]
    weekdays: list[dict]
    periods: list[dict]
    last: str | None
    average_gap_days: float | None
    recent: list[dict] = field(default_factory=list)
    level: Level = "L1"


@dataclass(frozen=True)
class StudyTeacherOverview:
    """按老师聚合的签到习惯；``unmatched`` 是没匹配上课表的签到次数。"""

    habits: list[StudyTeacherHabit]
    courses: int
    sign_total: int
    unmatched: int
    level: Level = "L1"


@dataclass(frozen=True)
class StudyDetail:
    """单门课的统计详情：摘要 + 签到记录 + 任务点 + 老师习惯。

    ``warnings`` 说明部分数据来自快照或实时拉取失败，前端据此提示用户。
    """

    summary: StudySummary
    sign_records: list[StudySignRecord]
    task_points: list[StudyTaskPoint]
    warnings: list[str] = field(default_factory=list)
    habits: list[StudyTeacherHabit] = field(default_factory=list)
    level: Level = "L1"


def to_dict(model: object) -> dict:
    """模型 → 可 JSON 序列化的字典；``level`` 一并保留，出站检查依赖它。"""
    return asdict(model)


__all__ = [
    "Course",
    "Exam",
    "Grade",
    "Level",
    "Message",
    "News",
    "ProviderInfo",
    "Schedule",
    "StudyDetail",
    "StudyCandidate",
    "StudyOverview",
    "StudySignRecord",
    "StudySummary",
    "StudyTeacherHabit",
    "StudyTeacherOverview",
    "StudyTaskPoint",
    "Term",
    "Todo",
    "to_dict",
]
