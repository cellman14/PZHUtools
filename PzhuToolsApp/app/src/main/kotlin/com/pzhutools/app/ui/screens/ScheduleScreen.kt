package com.pzhutools.app.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.pzhutools.app.data.CourseItem
import com.pzhutools.app.data.DashboardData
import com.pzhutools.app.data.dayLabel
import com.pzhutools.app.data.dayShortLabel
import com.pzhutools.app.data.prettyDateTime
import com.pzhutools.app.ui.AppIcons
import com.pzhutools.app.ui.AppScaffold
import com.pzhutools.app.ui.EmptyState
import com.pzhutools.app.ui.MainTab
import com.pzhutools.app.ui.SectionHeader
import com.pzhutools.app.ui.StatusChip
import top.yukonga.miuix.kmp.basic.Card
import top.yukonga.miuix.kmp.basic.CardDefaults
import top.yukonga.miuix.kmp.basic.HorizontalDivider
import top.yukonga.miuix.kmp.basic.Icon
import top.yukonga.miuix.kmp.basic.TabRow
import top.yukonga.miuix.kmp.basic.Text
import top.yukonga.miuix.kmp.theme.MiuixTheme
import java.time.LocalDate

@Composable
fun ScheduleScreen(
    data: DashboardData,
    loading: Boolean,
    onRefresh: () -> Unit,
    onTabSelected: (Int) -> Unit,
) {
    var selectedDay by rememberSaveable {
        mutableIntStateOf(LocalDate.now().dayOfWeek.value.coerceIn(1, 7))
    }
    val courses = data.courses
        .filter { it.dayIndex == selectedDay }
        .sortedBy { it.periodStart }
    val sourceText = when (data.scheduleSource) {
        "zx" -> "智行校园"
        "jwci" -> "教务系统"
        "demo" -> "示例数据"
        "" -> if (data.online) "未同步" else "示例数据"
        else -> data.scheduleSource
    }

    AppScaffold(
        title = "课表",
        largeTitle = "本周课表",
        subtitle = "${data.semester.ifBlank { "学期未同步" }} · ${data.weekLabel}",
        selectedTab = MainTab.SCHEDULE.ordinal,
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
            item { WeekSummaryCard(data, sourceText) }
            item {
                Box(modifier = Modifier.padding(horizontal = 16.dp)) {
                    TabRow(
                        tabs = (1..7).map { dayShortLabel(it) },
                        selectedTabIndex = selectedDay - 1,
                        onTabSelected = { selectedDay = it + 1 },
                        minWidth = 40.dp,
                        maxWidth = 44.dp,
                        itemSpacing = 4.dp,
                    )
                }
            }

            item {
                SectionHeader(title = "${dayLabel(selectedDay)} · ${courses.size} 节")
            }

            if (courses.isEmpty()) {
                item {
                    EmptyState(
                        icon = AppIcons.Schedule,
                        title = "这天没有课程",
                        subtitle = if (data.online) {
                            "可以安排自习，或者去处理一下待办。"
                        } else {
                            "连接本地服务后会自动同步智行 / 教务课表。"
                        },
                        actionText = "刷新课表",
                        onAction = onRefresh,
                    )
                }
            } else {
                items(courses.size) { index ->
                    CourseCard(courses[index])
                }
            }

            item {
                Text(
                    text = "数据来源：$sourceText" + data.scheduleUpdatedAt
                        .takeIf { it.isNotBlank() }
                        ?.let { " · 更新于 ${prettyDateTime(it)}" }
                        .orEmpty(),
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(top = 8.dp),
                    style = MiuixTheme.textStyles.footnote2,
                    color = MiuixTheme.colorScheme.onBackgroundVariant,
                    textAlign = TextAlign.Center,
                )
            }
        }
    }
}

@Composable
private fun WeekSummaryCard(data: DashboardData, sourceText: String) {
    Card(
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 16.dp),
        colors = CardDefaults.defaultColors(color = MiuixTheme.colorScheme.surfaceContainer),
    ) {
        Row(
            modifier = Modifier.padding(horizontal = 8.dp, vertical = 16.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            SummaryMetric("本周课程", data.courses.size.toString(), Modifier.weight(1f))
            VerticalRule()
            SummaryMetric("今日课程", data.todayCourses.size.toString(), Modifier.weight(1f))
            VerticalRule()
            SummaryMetric("课表来源", sourceText, Modifier.weight(1f), compact = true)
        }
    }
}

@Composable
private fun SummaryMetric(
    label: String,
    value: String,
    modifier: Modifier = Modifier,
    compact: Boolean = false,
) {
    Column(
        modifier = modifier,
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Text(
            text = value,
            style = if (compact) MiuixTheme.textStyles.title3 else MiuixTheme.textStyles.title1,
            color = MiuixTheme.colorScheme.primary,
            fontWeight = FontWeight.SemiBold,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
        )
        Text(
            text = label,
            style = MiuixTheme.textStyles.footnote2,
            color = MiuixTheme.colorScheme.onSurfaceContainerVariant,
        )
    }
}

@Composable
private fun VerticalRule() {
    Box(
        modifier = Modifier
            .width(1.dp)
            .height(30.dp)
            .background(MiuixTheme.colorScheme.dividerLine),
    )
}

@Composable
private fun CourseCard(course: CourseItem) {
    Card(
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 16.dp),
        colors = CardDefaults.defaultColors(color = MiuixTheme.colorScheme.surfaceContainer),
    ) {
        Row(modifier = Modifier.height(IntrinsicSize.Min)) {
            Column(
                modifier = Modifier
                    .width(80.dp)
                    .fillMaxHeight()
                    .background(MiuixTheme.colorScheme.surfaceContainerHighest)
                    .padding(vertical = 14.dp, horizontal = 8.dp),
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.Center,
            ) {
                Text(
                    text = course.period,
                    style = MiuixTheme.textStyles.title3,
                    color = MiuixTheme.colorScheme.primary,
                    fontWeight = FontWeight.SemiBold,
                )
                Spacer(Modifier.height(3.dp))
                Text(
                    text = course.time.replace("-", "\n"),
                    style = MiuixTheme.textStyles.footnote2,
                    color = MiuixTheme.colorScheme.onSurfaceContainerVariant,
                    textAlign = TextAlign.Center,
                )
            }
            Column(
                modifier = Modifier
                    .weight(1f)
                    .padding(horizontal = 14.dp, vertical = 13.dp),
            ) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(
                        text = course.course,
                        modifier = Modifier.weight(1f),
                        style = MiuixTheme.textStyles.title3,
                        color = MiuixTheme.colorScheme.onSurfaceContainer,
                        fontWeight = FontWeight.Medium,
                        maxLines = 2,
                        overflow = TextOverflow.Ellipsis,
                    )
                    if (course.isExperiment) {
                        Spacer(Modifier.width(8.dp))
                        StatusChip("实验", MiuixTheme.colorScheme.secondary)
                    }
                }
                Spacer(Modifier.height(6.dp))
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Icon(
                        imageVector = AppIcons.Location,
                        contentDescription = null,
                        modifier = Modifier.size(15.dp),
                        tint = MiuixTheme.colorScheme.onSurfaceContainerVariant,
                    )
                    Spacer(Modifier.width(4.dp))
                    Text(
                        text = course.room.ifBlank { "教室待定" },
                        style = MiuixTheme.textStyles.footnote1,
                        color = MiuixTheme.colorScheme.onSurfaceContainerVariant,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                    )
                    if (course.teacher.isNotBlank()) {
                        Spacer(Modifier.width(10.dp))
                        Text(
                            text = course.teacher,
                            style = MiuixTheme.textStyles.footnote1,
                            color = MiuixTheme.colorScheme.onSurfaceContainerVariant,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                        )
                    }
                }
                if (course.weeks.isNotBlank()) {
                    Spacer(Modifier.height(4.dp))
                    Text(
                        text = course.weeks,
                        style = MiuixTheme.textStyles.footnote2,
                        color = MiuixTheme.colorScheme.onSurfaceVariantSummary,
                    )
                }
            }
        }
    }
}
