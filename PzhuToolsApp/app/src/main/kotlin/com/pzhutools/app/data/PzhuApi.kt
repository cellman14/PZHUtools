package com.pzhutools.app.data

import org.json.JSONArray
import org.json.JSONObject
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.time.LocalDate
import java.time.temporal.ChronoUnit

class ApiException(val statusCode: Int, val detail: String) : IOException(detail)

class PzhuApi(baseUrl: String) {

    private val root = baseUrl.trim().trimEnd('/')

    fun pending(): List<TaskItem> {
        val obj = request("/api/pending")
        if (!obj.optBoolean("ok", true)) {
            throw ApiException(401, obj.str("error").ifBlank { "学习通未登录" })
        }
        return obj.optJSONArray("items").objects().mapNotNull { row ->
            val title = row.str("title").clean()
            if (title.isBlank()) return@mapNotNull null
            val kind = row.str("type").ifBlank { "work" }
            TaskItem(
                id = "$kind-${row.str("course")}-$title",
                kind = kind,
                title = title,
                status = row.str("status").clean(),
                course = row.str("course").clean(),
                deadline = parseServerInstant(row.str("deadline_approx")),
                leftRaw = row.str("left_raw"),
                url = row.str("url"),
            )
        }
    }

    fun messages(): List<MessageItem> {
        val obj = request("/api/messages")
        if (!obj.optBoolean("ok", true)) {
            throw ApiException(401, obj.str("error").ifBlank { "学习通未登录" })
        }
        return obj.optJSONArray("items").objects().mapNotNull { row ->
            val content = row.str("content").clean()
            val title = row.str("title").clean().ifBlank { content.take(24) }
            if (title.isBlank() && content.isBlank()) return@mapNotNull null
            MessageItem(
                id = row.str("message_id").ifBlank { "$title-${row.str("sent_at")}" },
                title = title,
                content = content,
                sender = row.str("sender").clean(),
                sentAt = row.str("sent_at"),
                unread = row.optBoolean("unread", false),
                url = row.str("url"),
            )
        }
    }

    fun news(): List<NewsItem> {
        val obj = request("/api/news?limit=60")
        if (!obj.optBoolean("ok", true)) {
            throw ApiException(502, obj.str("error").ifBlank { "公告加载失败" })
        }
        return obj.optJSONArray("items").objects().mapNotNull { row ->
            val title = row.str("title").clean()
            if (title.isBlank()) return@mapNotNull null
            NewsItem(
                id = row.str("native_id").ifBlank { row.str("url").ifBlank { title } },
                title = title,
                url = row.str("url"),
                publishedAt = row.str("published_at"),
                department = row.str("department").clean().ifBlank { row.str("source").clean() },
                channel = row.str("channel"),
                snippet = row.str("snippet").ifBlank { row.str("summary") }.clean(),
            )
        }
    }

    fun schedule(): ScheduleSnapshot {
        val obj = request("/api/schedule")
        if (!obj.optBoolean("ok", true)) {
            throw ApiException(502, obj.str("error").ifBlank { "课表加载失败" })
        }
        val items = obj.optJSONObject("items") ?: JSONObject()
        val week1 = obj.str("week1_monday").take(10)
            .let { runCatching { LocalDate.parse(it) }.getOrNull() }
        val week = week1?.let {
            (ChronoUnit.DAYS.between(it, LocalDate.now()) / 7).toInt().coerceAtLeast(0) + 1
        } ?: obj.optInt("week", 0)

        val weekly = items.optJSONArray("weekly").objects()
        val current = weekly.filter { row ->
            val rowWeek = row.optInt("week", week)
            week <= 0 || rowWeek == week
        }
        val rows = if (current.isNotEmpty()) {
            current
        } else {
            items.optJSONArray("daily").objects().filter { it.str("date") == LocalDate.now().toString() }
        }

        return ScheduleSnapshot(
            courses = rows.mapNotNull { courseFrom(it, week) },
            semester = obj.str("semester"),
            week1Monday = week1,
            source = obj.str("source"),
            updatedAt = obj.str("updated_at"),
        )
    }

    fun sources(): List<SourceItem> {
        val obj = request("/api/feed/sources")
        if (!obj.optBoolean("ok", true)) {
            throw ApiException(502, obj.str("error").ifBlank { "数据源加载失败" })
        }
        return obj.optJSONArray("items").objects().map { row ->
            SourceItem(
                key = row.str("key"),
                label = row.str("label"),
                channel = row.str("channel"),
                kind = row.str("kind"),
                failures = row.optInt("failures", 0),
                lastError = row.str("last_error"),
                count = row.optInt("items", 0),
            )
        }
    }

    private fun courseFrom(row: JSONObject, week: Int): CourseItem? {
        val course = row.str("course").clean().ifBlank { row.str("title").clean() }
        if (course.isBlank()) return null
        val dayIndex = row.optInt("day_index", 1)
        val period = row.str("period").clean().ifBlank { "其他" }
        return CourseItem(
            id = "$course-$dayIndex-$period-${row.str("time")}-$week",
            course = course,
            teacher = row.str("teacher").clean(),
            room = row.str("room").clean(),
            dayIndex = dayIndex,
            period = period,
            time = row.str("time").clean(),
            weeks = row.str("weeks").clean().ifBlank { if (week > 0) "${week}周" else "" },
            source = row.str("source"),
            experiment = row.str("experiment").clean(),
        )
    }

    private fun request(path: String): JSONObject {
        val connection = (URL(root + path).openConnection() as HttpURLConnection).apply {
            requestMethod = "GET"
            connectTimeout = 3500
            readTimeout = 9000
            setRequestProperty("Accept", "application/json")
            setRequestProperty("User-Agent", "PzhuToolsApp/1.0 (Android)")
        }
        try {
            val code = connection.responseCode
            val stream = if (code in 200..299) connection.inputStream else connection.errorStream
            val text = stream?.bufferedReader(Charsets.UTF_8)?.use { it.readText() }.orEmpty()
            if (code !in 200..299) {
                val detail = runCatching { JSONObject(text).str("error") }.getOrNull()
                    ?.takeIf { it.isNotBlank() } ?: "HTTP $code"
                throw ApiException(code, detail)
            }
            return JSONObject(text)
        } finally {
            connection.disconnect()
        }
    }
}

private fun JSONObject.str(key: String): String =
    if (isNull(key)) "" else optString(key).trim()

private fun String.clean(): String = replace(Regex("\\s+"), " ").trim()

private fun JSONArray?.objects(): List<JSONObject> {
    if (this == null) return emptyList()
    return buildList {
        for (index in 0 until length()) {
            optJSONObject(index)?.let(::add)
        }
    }
}
