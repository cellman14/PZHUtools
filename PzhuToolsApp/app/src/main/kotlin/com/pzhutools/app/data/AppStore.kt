package com.pzhutools.app.data

import android.content.Context
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.withContext
import java.time.Instant

class SettingsStore(context: Context) {

    private val prefs = context.getSharedPreferences("pzhu_tools_settings", Context.MODE_PRIVATE)

    var baseUrl by mutableStateOf(
        prefs.getString(KEY_BASE_URL, DEFAULT_BASE_URL) ?: DEFAULT_BASE_URL,
    )
        private set

    var themeMode by mutableIntStateOf(prefs.getInt(KEY_THEME, THEME_SYSTEM))
        private set

    var demoFallback by mutableStateOf(prefs.getBoolean(KEY_DEMO, true))
        private set

    fun updateBaseUrl(raw: String) {
        val value = normalize(raw)
        baseUrl = value
        prefs.edit().putString(KEY_BASE_URL, value).apply()
    }

    fun updateThemeMode(mode: Int) {
        themeMode = mode.coerceIn(THEME_SYSTEM, THEME_MONET)
        prefs.edit().putInt(KEY_THEME, themeMode).apply()
    }

    fun updateDemoFallback(enabled: Boolean) {
        demoFallback = enabled
        prefs.edit().putBoolean(KEY_DEMO, enabled).apply()
    }

    companion object {
        const val DEFAULT_BASE_URL = "http://10.0.2.2:8768"
        const val THEME_SYSTEM = 0
        const val THEME_LIGHT = 1
        const val THEME_DARK = 2
        const val THEME_MONET = 3

        private const val KEY_BASE_URL = "base_url"
        private const val KEY_THEME = "theme_mode"
        private const val KEY_DEMO = "demo_fallback"

        fun normalize(raw: String): String {
            var value = raw.trim()
            if (value.isEmpty()) return DEFAULT_BASE_URL
            if (!value.startsWith("http://", ignoreCase = true) &&
                !value.startsWith("https://", ignoreCase = true)
            ) {
                value = "http://$value"
            }
            return value.trimEnd('/')
        }
    }
}

class AppStore(context: Context) {

    val settings = SettingsStore(context)

    var data by mutableStateOf(DemoData.dashboard())
        private set

    var loading by mutableStateOf(false)
        private set

    var notice by mutableStateOf<String?>(null)

    suspend fun refresh() {
        if (loading) return
        loading = true
        try {
            val snapshot = loadAll(settings.baseUrl)
            data = merge(snapshot)
            notice = data.error
        } finally {
            loading = false
        }
    }

    suspend fun testConnection(raw: String): String = withContext(Dispatchers.IO) {
        runCatching {
            val sources = PzhuApi(SettingsStore.normalize(raw)).sources()
            "连接成功 · 发现 ${sources.size} 个数据源"
        }.getOrElse { error ->
            "连接失败 · ${error.message ?: error.javaClass.simpleName}"
        }
    }

    private suspend fun loadAll(baseUrl: String): Snapshot = coroutineScope {
        val api = PzhuApi(baseUrl)
        val tasks = async(Dispatchers.IO) { fetch { api.pending() } }
        val messages = async(Dispatchers.IO) { fetch { api.messages() } }
        val news = async(Dispatchers.IO) { fetch { api.news() } }
        val schedule = async(Dispatchers.IO) { fetch { api.schedule() } }
        val sources = async(Dispatchers.IO) { fetch { api.sources() } }
        Snapshot(
            tasks = tasks.await(),
            messages = messages.await(),
            news = news.await(),
            schedule = schedule.await(),
            sources = sources.await(),
        )
    }

    private suspend fun <T> fetch(block: suspend () -> T): Fetch<T> = try {
        Fetch(value = block())
    } catch (error: CancellationException) {
        throw error
    } catch (error: Exception) {
        Fetch(error = error)
    }

    private fun merge(snapshot: Snapshot): DashboardData {
        val results = listOf(
            snapshot.tasks,
            snapshot.messages,
            snapshot.news,
            snapshot.schedule,
            snapshot.sources,
        )
        val anyOnline = results.any { it.ok }
        val errors = results.mapNotNull { it.error?.message?.takeIf(String::isNotBlank) }

        if (!anyOnline) {
            val message = errors.firstOrNull() ?: "无法连接本地服务"
            return if (settings.demoFallback) {
                DemoData.dashboard().copy(
                    online = false,
                    lastSync = Instant.now(),
                    error = message,
                )
            } else {
                DashboardData(
                    online = false,
                    lastSync = Instant.now(),
                    error = message,
                )
            }
        }

        val schedule = snapshot.schedule.value
        val needLogin = listOf(snapshot.tasks, snapshot.messages).any {
            (it.error as? ApiException)?.statusCode == 401
        }

        return DashboardData(
            tasks = snapshot.tasks.value.orEmpty(),
            messages = snapshot.messages.value.orEmpty(),
            news = snapshot.news.value.orEmpty(),
            courses = schedule?.courses.orEmpty(),
            sources = snapshot.sources.value.orEmpty(),
            semester = schedule?.semester.orEmpty(),
            week1Monday = schedule?.week1Monday,
            scheduleSource = schedule?.source.orEmpty(),
            scheduleUpdatedAt = schedule?.updatedAt.orEmpty(),
            online = true,
            lastSync = Instant.now(),
            error = errors.firstOrNull(),
            needLogin = needLogin,
        )
    }

    private data class Snapshot(
        val tasks: Fetch<List<TaskItem>>,
        val messages: Fetch<List<MessageItem>>,
        val news: Fetch<List<NewsItem>>,
        val schedule: Fetch<ScheduleSnapshot>,
        val sources: Fetch<List<SourceItem>>,
    )

    private data class Fetch<T>(
        val value: T? = null,
        val error: Throwable? = null,
    ) {
        val ok: Boolean get() = value != null
    }
}
