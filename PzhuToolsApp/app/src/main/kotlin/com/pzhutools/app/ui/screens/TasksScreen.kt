package com.pzhutools.app.ui.screens

import androidx.compose.foundation.layout.Arrangement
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
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.pzhutools.app.data.DashboardData
import com.pzhutools.app.data.TaskItem
import com.pzhutools.app.data.prettyDeadline
import com.pzhutools.app.data.remainingText
import com.pzhutools.app.ui.AppIcons
import com.pzhutools.app.ui.AppScaffold
import com.pzhutools.app.ui.EmptyState
import com.pzhutools.app.ui.LoginHintCard
import com.pzhutools.app.ui.MainTab
import com.pzhutools.app.ui.StatusChip
import com.pzhutools.app.ui.taskStatusColor
import top.yukonga.miuix.kmp.basic.Card
import top.yukonga.miuix.kmp.basic.CardDefaults
import top.yukonga.miuix.kmp.basic.Icon
import top.yukonga.miuix.kmp.basic.TabRow
import top.yukonga.miuix.kmp.basic.Text
import top.yukonga.miuix.kmp.theme.MiuixTheme

@Composable
fun TasksScreen(
    data: DashboardData,
    loading: Boolean,
    onRefresh: () -> Unit,
    onOpenUrl: (String) -> Unit,
    onOpenWeb: () -> Unit,
    onTabSelected: (Int) -> Unit,
) {
    var filter by rememberSaveable { mutableIntStateOf(0) }
    val works = data.tasks.filter { !it.isExam }
    val exams = data.tasks.filter { it.isExam }
    val visible = when (filter) {
        1 -> works
        2 -> exams
        else -> data.tasks
    }
    val urgent = data.tasks.count { it.isUrgent }

    AppScaffold(
        title = "待办",
        largeTitle = "作业与考试",
        subtitle = "共 ${data.tasks.size} 项" + if (urgent > 0) " · $urgent 项临近截止" else "",
        selectedTab = MainTab.TASKS.ordinal,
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
            item {
                TabRow(
                    tabs = listOf(
                        "全部 ${data.tasks.size}",
                        "作业 ${works.size}",
                        "考试 ${exams.size}",
                    ),
                    selectedTabIndex = filter,
                    onTabSelected = { filter = it },
                    modifier = Modifier.padding(horizontal = 16.dp),
                )
            }

            if (visible.isEmpty()) {
                item {
                    EmptyState(
                        icon = AppIcons.Tasks,
                        title = if (data.needLogin) "登录后同步待办" else "暂无待办",
                        subtitle = if (data.needLogin) {
                            "学习通登录状态已失效，请在网页版重新登录。"
                        } else {
                            "作业和考试都会集中出现在这里，记得常来看看。"
                        },
                        actionText = if (data.needLogin) "去登录" else "刷新",
                        onAction = if (data.needLogin) onOpenWeb else onRefresh,
                    )
                }
            } else {
                items(visible.size) { index ->
                    TaskCard(
                        task = visible[index],
                        onClick = { task ->
                            if (task.url.isNotBlank()) onOpenUrl(task.url)
                        },
                    )
                }
            }
        }
    }
}

@Composable
private fun TaskCard(task: TaskItem, onClick: (TaskItem) -> Unit) {
    val statusColor = taskStatusColor(task.status)
    Card(
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 16.dp),
        onClick = { onClick(task) },
        colors = CardDefaults.defaultColors(color = MiuixTheme.colorScheme.surfaceContainer),
    ) {
        Column(modifier = Modifier.padding(16.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                StatusChip(
                    text = task.status.ifBlank { if (task.isExam) "考试" else "作业" },
                    color = statusColor,
                )
                Spacer(Modifier.width(8.dp))
                Text(
                    text = task.course.ifBlank { if (task.isExam) "考试" else "学习通" },
                    modifier = Modifier.weight(1f),
                    style = MiuixTheme.textStyles.footnote1,
                    color = MiuixTheme.colorScheme.onSurfaceContainerVariant,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
                if (task.isExam) {
                    StatusChip("考试", MiuixTheme.colorScheme.primary)
                }
            }
            Spacer(Modifier.height(8.dp))
            Text(
                text = task.title,
                style = MiuixTheme.textStyles.title3,
                color = MiuixTheme.colorScheme.onSurfaceContainer,
                fontWeight = FontWeight.Medium,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis,
            )
            Spacer(Modifier.height(10.dp))
            Row(verticalAlignment = Alignment.CenterVertically) {
                Icon(
                    imageVector = AppIcons.Timer,
                    contentDescription = null,
                    modifier = Modifier.size(15.dp),
                    tint = if (task.isUrgent) MiuixTheme.colorScheme.error
                    else MiuixTheme.colorScheme.onSurfaceContainerVariant,
                )
                Spacer(Modifier.width(4.dp))
                Text(
                    text = prettyDeadline(task.deadline, task.leftRaw),
                    style = MiuixTheme.textStyles.footnote1,
                    color = if (task.isUrgent) MiuixTheme.colorScheme.error
                    else MiuixTheme.colorScheme.onSurfaceContainerVariant,
                )
                Spacer(Modifier.weight(1f))
                Text(
                    text = remainingText(task.deadline) ?: task.leftRaw,
                    style = MiuixTheme.textStyles.footnote2,
                    color = if (task.isUrgent) MiuixTheme.colorScheme.error
                    else MiuixTheme.colorScheme.onSurfaceVariantSummary,
                    maxLines = 1,
                )
            }
        }
    }
}
