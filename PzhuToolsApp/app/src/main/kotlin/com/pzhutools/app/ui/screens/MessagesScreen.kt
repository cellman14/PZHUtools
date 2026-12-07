package com.pzhutools.app.ui.screens

import androidx.compose.foundation.background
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
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.pzhutools.app.data.DashboardData
import com.pzhutools.app.data.MessageItem
import com.pzhutools.app.data.prettyDateTime
import com.pzhutools.app.ui.AppIcons
import com.pzhutools.app.ui.AppScaffold
import com.pzhutools.app.ui.EmptyState
import com.pzhutools.app.ui.LoginHintCard
import com.pzhutools.app.ui.StatusChip
import top.yukonga.miuix.kmp.basic.Card
import top.yukonga.miuix.kmp.basic.CardDefaults
import top.yukonga.miuix.kmp.basic.Text
import top.yukonga.miuix.kmp.theme.MiuixTheme

@Composable
fun MessagesScreen(
    data: DashboardData,
    onBack: () -> Unit,
    onRefresh: () -> Unit,
    onOpenWeb: () -> Unit,
    onOpenUrl: (String) -> Unit,
) {
    val messages = data.messages.sortedWith(
        compareByDescending<MessageItem> { it.unread }
            .thenByDescending { it.sentAt },
    )

    AppScaffold(
        title = "消息中心",
        subtitle = "学习通收件箱 · ${messages.size} 条",
        loading = false,
        showBottomBar = false,
        back = onBack,
        onRefresh = onRefresh,
    ) { padding, modifier ->
        LazyColumn(
            modifier = modifier.fillMaxSize(),
            contentPadding = PaddingValues(
                top = padding.calculateTopPadding() + 10.dp,
                bottom = padding.calculateBottomPadding() + 28.dp,
            ),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            if (data.needLogin) {
                item { LoginHintCard(onOpenWeb = onOpenWeb) }
            }

            item {
                Card(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 16.dp),
                    colors = CardDefaults.defaultColors(
                        color = MiuixTheme.colorScheme.surfaceContainer,
                    ),
                ) {
                    Row(
                        modifier = Modifier.padding(horizontal = 18.dp, vertical = 16.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column(modifier = Modifier.weight(1f)) {
                            Text(
                                text = "收件箱",
                                style = MiuixTheme.textStyles.title3,
                                color = MiuixTheme.colorScheme.onSurfaceContainer,
                                fontWeight = FontWeight.Medium,
                            )
                            Text(
                                text = "只读同步，不会改变学习通中的已读状态",
                                style = MiuixTheme.textStyles.footnote2,
                                color = MiuixTheme.colorScheme.onSurfaceContainerVariant,
                            )
                        }
                        StatusChip(
                            text = "${data.unreadMessages} 条未读",
                            color = if (data.unreadMessages > 0) {
                                MiuixTheme.colorScheme.error
                            } else {
                                MiuixTheme.colorScheme.secondary
                            },
                        )
                    }
                }
            }

            if (messages.isEmpty()) {
                item {
                    EmptyState(
                        icon = AppIcons.Messages,
                        title = "暂无消息",
                        subtitle = if (data.needLogin) {
                            "登录学习通后，课程通知和作业提醒会同步到这里。"
                        } else {
                            "课程通知、作业提醒和系统消息都会出现在这里。"
                        },
                        actionText = if (data.needLogin) "去登录" else "刷新",
                        onAction = if (data.needLogin) onOpenWeb else onRefresh,
                    )
                }
            } else {
                items(messages.size) { index ->
                    MessageCard(
                        message = messages[index],
                        onClick = { item ->
                            if (item.url.isNotBlank()) onOpenUrl(item.url)
                        },
                    )
                }
            }
        }
    }
}

@Composable
private fun MessageCard(message: MessageItem, onClick: (MessageItem) -> Unit) {
    Card(
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 16.dp),
        onClick = { onClick(message) },
        colors = CardDefaults.defaultColors(color = MiuixTheme.colorScheme.surfaceContainer),
    ) {
        Column(modifier = Modifier.padding(16.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                if (message.unread) {
                    Box(
                        modifier = Modifier
                            .size(8.dp)
                            .background(MiuixTheme.colorScheme.error, CircleShape),
                    )
                    Spacer(Modifier.width(8.dp))
                }
                Text(
                    text = message.sender.ifBlank { "学习通" },
                    modifier = Modifier.weight(1f),
                    style = MiuixTheme.textStyles.footnote1,
                    color = MiuixTheme.colorScheme.primary,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
                Text(
                    text = prettyDateTime(message.sentAt),
                    style = MiuixTheme.textStyles.footnote2,
                    color = MiuixTheme.colorScheme.onSurfaceVariantSummary,
                )
            }
            Spacer(Modifier.height(6.dp))
            Text(
                text = message.title,
                style = MiuixTheme.textStyles.title3,
                color = MiuixTheme.colorScheme.onSurfaceContainer,
                fontWeight = if (message.unread) FontWeight.SemiBold else FontWeight.Medium,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis,
            )
            if (message.content.isNotBlank()) {
                Spacer(Modifier.height(6.dp))
                Text(
                    text = message.content,
                    style = MiuixTheme.textStyles.body2,
                    color = MiuixTheme.colorScheme.onSurfaceContainerVariant,
                    maxLines = 3,
                    overflow = TextOverflow.Ellipsis,
                )
            }
            if (message.url.isNotBlank()) {
                Spacer(Modifier.height(8.dp))
                Text(
                    text = "查看详情",
                    style = MiuixTheme.textStyles.footnote2,
                    color = MiuixTheme.colorScheme.primary,
                )
            }
        }
    }
}
