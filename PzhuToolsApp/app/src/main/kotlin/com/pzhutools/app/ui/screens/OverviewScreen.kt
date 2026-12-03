package com.pzhutools.app.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.pzhutools.app.data.DashboardData
import com.pzhutools.app.data.dayLabel
import com.pzhutools.app.data.greeting
import com.pzhutools.app.data.prettyDeadline
import com.pzhutools.app.ui.AppIcons
import com.pzhutools.app.ui.AppScaffold
import com.pzhutools.app.ui.LoginHintCard
import com.pzhutools.app.ui.MainTab
import com.pzhutools.app.ui.NewsCompactRow
import com.pzhutools.app.ui.OfflineBanner
import com.pzhutools.app.ui.QuickActionCard
import com.pzhutools.app.ui.SectionHeader
import com.pzhutools.app.ui.StatCard
import com.pzhutools.app.ui.StatusChip
import com.pzhutools.app.ui.TaskCompactRow
import top.yukonga.miuix.kmp.basic.Card
import top.yukonga.miuix.kmp.basic.CardDefaults
import top.yukonga.miuix.kmp.basic.HorizontalDivider
import top.yukonga.miuix.kmp.basic.Icon
import top.yukonga.miuix.kmp.basic.Text
import top.yukonga.miuix.kmp.basic.TextButton
import top.yukonga.miuix.kmp.theme.MiuixTheme
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import java.util.Locale

@Composable
fun OverviewScreen(
    data: DashboardData,
    loading: Boolean,
    onRefresh: () -> Unit,
    onTabSelected: (Int) -> Unit,
    onOpenMessages: () -> Unit,
    onOpenWeb: () -> Unit,
    onOpenUrl: (String) -> Unit,
) {
    val today = LocalDate.now()
    val dateText = today.format(
        DateTimeFormatter.ofPattern("M月d日 EEEE", Locale.SIMPLIFIED_CHINESE),
    )

    AppScaffold(
        title = "总览",
        largeTitle = greeting(),
        subtitle = "$dateText · ${data.weekLabel}",
        selectedTab = MainTab.OVERVIEW.ordinal,
        unread = data.unreadMessages,
        loading = loading,
        onRefresh = onRefresh,
        onTabSelected = onTabSelected,
    ) { padding, modifier ->
        LazyColumn(
            modifier = modifier.fillMaxSize(),
            contentPadding = PaddingValues(
                top = padding.calculateTopPadding() + 8.dp,
                bottom = padding.calculateBottomPadding() + 28.dp,
            ),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            when {
                !data.online -> item {
                    OfflineBanner(
                        demo = data.tasks.isNotEmpty() || data.news.isNotEmpty(),
                        message = data.error,
                        onRetry = onRefresh,
                    )
                }

                data.needLogin -> item {
                    LoginHintCard(onOpenWeb = onOpenWeb)
                }

                data.error != null -> item {
                    PartialWarningCard(message = data.error, onRetry = onRefresh)
                }
            }

            item { HeroCard(data) }
            item {
                StatsRow(
                    data = data,
                    onTabSelected = onTabSelected,
                    onOpenMessages = onOpenMessages,
                )
            }

            item {
                SectionHeader("今日课程", "全部课表") {
                    onTabSelected(MainTab.SCHEDULE.ordinal)
                }
            }
            item { TodayCoursesCard(data) { onTabSelected(MainTab.SCHEDULE.ordinal) } }

            item {
                SectionHeader("即将截止", "全部待办") {
                    onTabSelected(MainTab.TASKS.ordinal)
                }
            }
            item {
                UpcomingTasksCard(
                    data = data,
                    onOpenTask = { task ->
                        if (task.url.isNotBlank()) onOpenUrl(task.url) else onTabSelected(MainTab.TASKS.ordinal)
                    },
                )
            }

            item {
                SectionHeader("校园公告", "更多") {
                    onTabSelected(MainTab.NEWS.ordinal)
                }
            }
            item {
                NewsCard(
                    data = data,
                    onOpenNews = { news ->
                        if (news.url.isNotBlank()) onOpenUrl(news.url) else onTabSelected(MainTab.NEWS.ordinal)
                    },
                )
            }

            item {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 16.dp, vertical = 4.dp),
                    horizontalArrangement = Arrangement.spacedBy(10.dp),
                ) {
                    QuickActionCard(
                        icon = AppIcons.Refresh,
                        title = "刷新数据",
                        subtitle = if (loading) "正在同步…" else "同步待办、课表与公告",
                        modifier = Modifier.weight(1f),
                        onClick = onRefresh,
                    )
                    QuickActionCard(
                        icon = AppIcons.Link,
                        title = "网页版",
                        subtitle = "连接管理与登录",
                        modifier = Modifier.weight(1f),
                        onClick = onOpenWeb,
                    )
                }
            }
        }
    }
}

@Composable
private fun HeroCard(data: DashboardData) {
    val next = data.todayCourses.firstOrNull()
    Card(
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 16.dp),
        colors = CardDefaults.defaultColors(
            color = MiuixTheme.colorScheme.primaryContainer,
        ),
    ) {
        Row(
            modifier = Modifier.padding(horizontal = 18.dp, vertical = 18.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = "${data.weekLabel} · ${dayLabel(data.todayDayIndex)}",
                    style = MiuixTheme.textStyles.footnote1,
                    color = MiuixTheme.colorScheme.onPrimaryContainer.copy(alpha = 0.68f),
                )
                Spacer(Modifier.height(5.dp))
                Text(
                    text = if (data.todayCourses.isEmpty()) {
                        "今天没有课"
                    } else {
                        "今天有 ${data.todayCourses.size} 节课"
                    },
                    style = MiuixTheme.textStyles.title1,
                    color = MiuixTheme.colorScheme.onPrimaryContainer,
                    fontWeight = FontWeight.SemiBold,
                )
                Spacer(Modifier.height(5.dp))
                Text(
                    text = next?.let {
                        "${it.time.take(5)} · ${it.course} · ${it.room.ifBlank { "教室待定" }}"
                    } ?: "可以安排自习，或处理一下待办事项",
                    style = MiuixTheme.textStyles.body2,
                    color = MiuixTheme.colorScheme.onPrimaryContainer.copy(alpha = 0.78f),
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis,
                )
            }
            Spacer(Modifier.width(14.dp))
            Column(
                modifier = Modifier
                    .size(68.dp)
                    .background(
                        MiuixTheme.colorScheme.onPrimaryContainer.copy(alpha = 0.08f),
                        CircleShape,
                    ),
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.Center,
            ) {
                Text(
                    text = "第",
                    style = MiuixTheme.textStyles.footnote2,
                    color = MiuixTheme.colorScheme.onPrimaryContainer.copy(alpha = 0.65f),
                )
                Text(
                    text = data.weekShort,
                    style = MiuixTheme.textStyles.title1,
                    color = MiuixTheme.colorScheme.onPrimaryContainer,
                    fontWeight = FontWeight.Bold,
                )
                Text(
                    text = "周",
                    style = MiuixTheme.textStyles.footnote2,
                    color = MiuixTheme.colorScheme.onPrimaryContainer.copy(alpha = 0.65f),
                )
            }
        }
    }
}

@Composable
private fun StatsRow(
    data: DashboardData,
    onTabSelected: (Int) -> Unit,
    onOpenMessages: () -> Unit,
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 16.dp),
        horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        StatCard(
            value = data.tasks.size.toString(),
            label = "待办",
            modifier = Modifier.weight(1f),
            accent = MiuixTheme.colorScheme.primary,
            onClick = { onTabSelected(MainTab.TASKS.ordinal) },
        )
        StatCard(
            value = data.unreadMessages.toString(),
            label = "未读",
            modifier = Modifier.weight(1f),
            accent = MiuixTheme.colorScheme.error,
            onClick = onOpenMessages,
        )
        StatCard(
            value = data.news.size.toString(),
            label = "公告",
            modifier = Modifier.weight(1f),
            accent = MiuixTheme.colorScheme.onSurfaceContainer,
            onClick = { onTabSelected(MainTab.NEWS.ordinal) },
        )
        StatCard(
            value = data.todayCourses.size.toString(),
            label = "今日课",
            modifier = Modifier.weight(1f),
            accent = MiuixTheme.colorScheme.primary,
            onClick = { onTabSelected(MainTab.SCHEDULE.ordinal) },
        )
    }
}

@Composable
private fun TodayCoursesCard(data: DashboardData, onClick: () -> Unit) {
    Card(
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 16.dp),
        colors = CardDefaults.defaultColors(color = MiuixTheme.colorScheme.surfaceContainer),
    ) {
        if (data.todayCourses.isEmpty()) {
            Text(
                text = if (data.online) {
                    "今天没有课程安排，给自己留一点自由时间。"
                } else {
                    "连接服务后，这里会显示今天的课程。"
                },
                modifier = Modifier.padding(16.dp),
                style = MiuixTheme.textStyles.body2,
                color = MiuixTheme.colorScheme.onSurfaceContainerVariant,
            )
        } else {
            data.todayCourses.take(4).forEachIndexed { index, course ->
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clickable(onClick = onClick)
                        .padding(horizontal = 16.dp, vertical = 12.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Column(modifier = Modifier.width(62.dp)) {
                        Text(
                            text = course.period,
                            style = MiuixTheme.textStyles.title3,
                            color = MiuixTheme.colorScheme.primary,
                        )
                        Text(
                            text = course.time.substringBefore("-"),
                            style = MiuixTheme.textStyles.footnote2,
                            color = MiuixTheme.colorScheme.onSurfaceContainerVariant,
                        )
                    }
                    Column(modifier = Modifier.weight(1f)) {
                        Text(
                            text = course.course,
                            style = MiuixTheme.textStyles.body1,
                            color = MiuixTheme.colorScheme.onSurfaceContainer,
                            fontWeight = FontWeight.Medium,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                        )
                        Text(
                            text = listOf(course.room, course.teacher)
                                .filter { it.isNotBlank() }
                                .joinToString(" · "),
                            style = MiuixTheme.textStyles.footnote2,
                            color = MiuixTheme.colorScheme.onSurfaceContainerVariant,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                        )
                    }
                    if (course.isExperiment) {
                        Spacer(Modifier.width(8.dp))
                        StatusChip("实验", MiuixTheme.colorScheme.secondary)
                    }
                }
                if (index != data.todayCourses.take(4).lastIndex) {
                    HorizontalDivider(
                        modifier = Modifier.padding(start = 16.dp),
                        color = MiuixTheme.colorScheme.dividerLine,
                    )
                }
            }
        }
    }
}

@Composable
private fun UpcomingTasksCard(
    data: DashboardData,
    onOpenTask: (com.pzhutools.app.data.TaskItem) -> Unit,
) {
    val tasks = data.urgentTasks.take(3)
    Card(
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 16.dp),
        colors = CardDefaults.defaultColors(color = MiuixTheme.colorScheme.surfaceContainer),
    ) {
        if (tasks.isEmpty()) {
            Text(
                text = "暂无待办，保持这个节奏。",
                modifier = Modifier.padding(16.dp),
                style = MiuixTheme.textStyles.body2,
                color = MiuixTheme.colorScheme.onSurfaceContainerVariant,
            )
        } else {
            tasks.forEachIndexed { index, task ->
                TaskCompactRow(
                    task = task,
                    onClick = { onOpenTask(task) },
                    showDivider = index != tasks.lastIndex,
                )
            }
        }
    }
}

@Composable
private fun NewsCard(
    data: DashboardData,
    onOpenNews: (com.pzhutools.app.data.NewsItem) -> Unit,
) {
    val news = data.news.take(3)
    Card(
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 16.dp),
        colors = CardDefaults.defaultColors(color = MiuixTheme.colorScheme.surfaceContainer),
    ) {
        if (news.isEmpty()) {
            Text(
                text = "公告还在路上，稍后刷新看看。",
                modifier = Modifier.padding(16.dp),
                style = MiuixTheme.textStyles.body2,
                color = MiuixTheme.colorScheme.onSurfaceContainerVariant,
            )
        } else {
            news.forEachIndexed { index, item ->
                NewsCompactRow(
                    news = item,
                    onClick = { onOpenNews(item) },
                    showDivider = index != news.lastIndex,
                )
            }
        }
    }
}

@Composable
private fun PartialWarningCard(message: String, onRetry: () -> Unit) {
    Card(
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 16.dp),
        colors = CardDefaults.defaultColors(color = MiuixTheme.colorScheme.surfaceContainerHigh),
    ) {
        Row(
            modifier = Modifier.padding(start = 16.dp, top = 12.dp, bottom = 12.dp, end = 8.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Icon(
                imageVector = AppIcons.Info,
                contentDescription = null,
                modifier = Modifier.size(20.dp),
                tint = MiuixTheme.colorScheme.onSurfaceVariantSummary,
            )
            Spacer(Modifier.width(10.dp))
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = "部分数据未同步",
                    style = MiuixTheme.textStyles.body2,
                    color = MiuixTheme.colorScheme.onSurfaceContainer,
                )
                Text(
                    text = message,
                    style = MiuixTheme.textStyles.footnote2,
                    color = MiuixTheme.colorScheme.onSurfaceContainerVariant,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis,
                )
            }
            TextButton(
                text = "重试",
                onClick = onRetry,
                colors = top.yukonga.miuix.kmp.basic.ButtonDefaults.textButtonColors(
                    color = Color.Transparent,
                    textColor = MiuixTheme.colorScheme.primary,
                ),
            )
        }
    }
}
