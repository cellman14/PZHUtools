package com.pzhutools.app.data

import java.time.Instant
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.OffsetDateTime
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.time.temporal.ChronoUnit

data class TaskItem(
    val id: String,
    val kind: String,
    val title: String,
    val status: String,
    val course: String,
    val deadline: Instant?,
    val leftRaw: String,
    val url: String,
) {
    val isExam: Boolean get() = kind == "exam"
    val isUrgent: Boolean
        get() = deadline?.let { it.isBefore(Instant.now().plus(24, ChronoUnit.HOURS)) } == true
}

data class MessageItem(
    val id: String,
    val title: String,
    val content: String,
    val sender: String,
    val sentAt: String,
    val unread: Boolean,
    val url: String,
)

data class NewsItem(
    val id: String,
    val title: String,
    val url: String,
    val publishedAt: String,
    val department: String,
    val channel: String,
    val snippet: String,
)

data class CourseItem(
    val id: String,
    val course: String,
    val teacher: String,
    val room: String,
    val dayIndex: Int,
    val period: String,
    val time: String,
    val weeks: String,
    val source: String,
    val experiment: String,
) {
    val isExperiment: Boolean get() = source == "experimental" || experiment.isNotBlank()
    val periodStart: Int
        get() = period.substringBefore('-').toIntOrNull() ?: 99
}

data class SourceItem(
    val key: String,
    val label: String,
    val channel: String,
    val kind: String,
    val failures: Int,
    val lastError: String,
    val count: Int,
)

data class ScheduleSnapshot(
    val courses: List<CourseItem>,
    val semester: String,
    val week1Monday: LocalDate?,
    val source: String,
    val updatedAt: String,
)

data class DashboardData(
    val tasks: List<TaskItem> = emptyList(),
    val messages: List<MessageItem> = emptyList(),
    val news: List<NewsItem> = emptyList(),
    val courses: List<CourseItem> = emptyList(),
    val sources: List<SourceItem> = emptyList(),
    val semester: String = "",
    val week1Monday: LocalDate? = null,
    val scheduleSource: String = "",
    val scheduleUpdatedAt: String = "",
    val online: Boolean = false,
    val lastSync: Instant? = null,
    val error: String? = null,
    val needLogin: Boolean = false,
) {
    val currentWeek: Int
        get() {
            val monday = week1Monday ?: return 0
            val days = ChronoUnit.DAYS.between(monday, LocalDate.now())
            return (days / 7).toInt().coerceAtLeast(0) + 1
        }

    val weekLabel: String
        get() = if (currentWeek > 0) "第 $currentWeek 周" else "周次未同步"

    val weekShort: String
        get() = if (currentWeek > 0) currentWeek.toString() else "—"

    val todayDayIndex: Int
        get() = LocalDate.now().dayOfWeek.value

    val todayCourses: List<CourseItem>
        get() = courses.filter { it.dayIndex == todayDayIndex }.sortedBy { it.periodStart }

    val unreadMessages: Int
        get() = messages.count { it.unread }

    val urgentTasks: List<TaskItem>
        get() = tasks.sortedWith(
            compareBy<TaskItem> { it.deadline == null }
                .thenBy { it.deadline ?: Instant.MAX },
        )

}

fun parseServerInstant(raw: String): Instant? {
    val text = raw.trim()
    if (text.isEmpty() || text == "null") return null
    return runCatching { OffsetDateTime.parse(text).toInstant() }
        .recoverCatching {
            LocalDateTime.parse(text).atZone(ZoneId.systemDefault()).toInstant()
        }
        .recoverCatching { Instant.parse(text) }
        .getOrNull()
}

fun prettyDateTime(raw: String): String {
    val text = raw.trim()
    if (text.isEmpty()) return ""
    val date = runCatching { OffsetDateTime.parse(text).toLocalDateTime() }
        .recoverCatching { LocalDateTime.parse(text) }
        .getOrNull()
    if (date != null) {
        return date.format(DateTimeFormatter.ofPattern("MM-dd HH:mm"))
    }
    val localDate = runCatching { LocalDate.parse(text) }.getOrNull()
    if (localDate != null) {
        return localDate.format(DateTimeFormatter.ofPattern("MM-dd"))
    }
    return text.take(16)
}

fun prettyDeadline(deadline: Instant?, fallback: String): String {
    if (deadline == null) return fallback.ifBlank { "暂无截止时间" }
    val dateTime = deadline.atZone(ZoneId.systemDefault())
    val today = LocalDate.now()
    val date = dateTime.toLocalDate()
    val time = dateTime.format(DateTimeFormatter.ofPattern("HH:mm"))
    return when {
        date == today -> "今天 $time"
        date == today.plusDays(1) -> "明天 $time"
        date.isBefore(today) -> "已截止"
        else -> "${date.monthValue}月${date.dayOfMonth}日 $time"
    }
}

fun remainingText(deadline: Instant?): String? {
    if (deadline == null) return null
    val duration = java.time.Duration.between(Instant.now(), deadline)
    if (duration.isNegative) return "已截止"
    val days = duration.toDays()
    val hours = duration.toHours() % 24
    val minutes = duration.toMinutes() % 60
    return when {
        days > 0 -> "剩余 $days 天 $hours 小时"
        hours > 0 -> "剩余 $hours 小时 $minutes 分"
        else -> "剩余 $minutes 分钟"
    }
}

fun channelLabel(channel: String): String = when (channel) {
    "pdyw" -> "攀大要闻"
    "tzgg" -> "通知公告"
    "board" -> "公告栏"
    else -> "校园公告"
}

fun dayLabel(index: Int): String = when (index) {
    1 -> "周一"
    2 -> "周二"
    3 -> "周三"
    4 -> "周四"
    5 -> "周五"
    6 -> "周六"
    else -> "周日"
}

fun dayShortLabel(index: Int): String = when (index) {
    1 -> "一"
    2 -> "二"
    3 -> "三"
    4 -> "四"
    5 -> "五"
    6 -> "六"
    else -> "日"
}

fun greeting(): String {
    val hour = LocalDateTime.now().hour
    return when (hour) {
        in 5..8 -> "早上好，攀大人"
        in 9..11 -> "上午好，攀大人"
        in 12..13 -> "中午好，攀大人"
        in 14..17 -> "下午好，攀大人"
        in 18..22 -> "晚上好，攀大人"
        else -> "夜深了，早点休息"
    }
}
