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
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.pzhutools.app.data.DashboardData
import com.pzhutools.app.data.NewsItem
import com.pzhutools.app.data.channelLabel
import com.pzhutools.app.data.prettyDateTime
import com.pzhutools.app.ui.AppIcons
import com.pzhutools.app.ui.AppScaffold
import com.pzhutools.app.ui.EmptyState
import com.pzhutools.app.ui.MainTab
import com.pzhutools.app.ui.StatusChip
import top.yukonga.miuix.kmp.basic.Card
import top.yukonga.miuix.kmp.basic.CardDefaults
import top.yukonga.miuix.kmp.basic.TabRow
import top.yukonga.miuix.kmp.basic.Text
import top.yukonga.miuix.kmp.theme.MiuixTheme

@Composable
fun NewsScreen(
    data: DashboardData,
    loading: Boolean,
    onRefresh: () -> Unit,
    onOpenUrl: (String) -> Unit,
    onTabSelected: (Int) -> Unit,
) {
    var filter by rememberSaveable { mutableIntStateOf(0) }
    val channels = listOf("pdyw", "tzgg", "board")
    val visible = if (filter == 0) {
        data.news
    } else {
        data.news.filter { it.channel == channels[filter - 1] }
    }

    AppScaffold(
        title = "公告",
        largeTitle = "校园公告",
        subtitle = "攀大要闻 · 通知公告 · 公告栏",
        selectedTab = MainTab.NEWS.ordinal,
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
                        "全部 ${data.news.size}",
                        "要闻 ${data.news.count { it.channel == "pdyw" }}",
                        "通知 ${data.news.count { it.channel == "tzgg" }}",
                        "公告栏 ${data.news.count { it.channel == "board" }}",
                    ),
                    selectedTabIndex = filter,
                    onTabSelected = { filter = it },
                    modifier = Modifier.padding(horizontal = 16.dp),
                )
            }

            if (visible.isEmpty()) {
                item {
                    EmptyState(
                        icon = AppIcons.News,
                        title = "暂无公告",
                        subtitle = if (data.online) {
                            "公告每 30 分钟自动刷新，也可以手动拉取。"
                        } else {
                            "连接本地服务后会同步三个校园公告频道。"
                        },
                        actionText = "刷新公告",
                        onAction = onRefresh,
                    )
                }
            } else {
                items(visible.size) { index ->
                    NewsCard(
                        news = visible[index],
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
private fun NewsCard(news: NewsItem, onClick: (NewsItem) -> Unit) {
    Card(
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 16.dp),
        onClick = { onClick(news) },
        colors = CardDefaults.defaultColors(color = MiuixTheme.colorScheme.surfaceContainer),
    ) {
        Column(modifier = Modifier.padding(16.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                StatusChip(channelLabel(news.channel), channelColor(news.channel))
                Spacer(Modifier.width(8.dp))
                Text(
                    text = prettyDateTime(news.publishedAt),
                    modifier = Modifier.weight(1f),
                    style = MiuixTheme.textStyles.footnote2,
                    color = MiuixTheme.colorScheme.onSurfaceContainerVariant,
                )
                Text(
                    text = "阅读全文",
                    style = MiuixTheme.textStyles.footnote2,
                    color = MiuixTheme.colorScheme.primary,
                )
            }
            Spacer(Modifier.height(8.dp))
            Text(
                text = news.title,
                style = MiuixTheme.textStyles.title3,
                color = MiuixTheme.colorScheme.onSurfaceContainer,
                fontWeight = FontWeight.Medium,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis,
            )
            if (news.snippet.isNotBlank()) {
                Spacer(Modifier.height(6.dp))
                Text(
                    text = news.snippet,
                    style = MiuixTheme.textStyles.body2,
                    color = MiuixTheme.colorScheme.onSurfaceContainerVariant,
                    maxLines = 3,
                    overflow = TextOverflow.Ellipsis,
                )
            }
            if (news.department.isNotBlank()) {
                Spacer(Modifier.height(10.dp))
                Text(
                    text = news.department,
                    style = MiuixTheme.textStyles.footnote2,
                    color = MiuixTheme.colorScheme.onSurfaceVariantSummary,
                )
            }
        }
    }
}

@Composable
private fun channelColor(channel: String): Color = when (channel) {
    "pdyw" -> MiuixTheme.colorScheme.primary
    "tzgg" -> MiuixTheme.colorScheme.onSurfaceContainer
    "board" -> MiuixTheme.colorScheme.error
    else -> MiuixTheme.colorScheme.onSurfaceVariantSummary
}
