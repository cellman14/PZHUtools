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
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.pzhutools.app.data.AppStore
import com.pzhutools.app.ui.AppIcons
import com.pzhutools.app.ui.AppScaffold
import com.pzhutools.app.ui.InfoRow
import com.pzhutools.app.ui.MainTab
import com.pzhutools.app.ui.SectionHeader
import com.pzhutools.app.ui.StatusChip
import kotlinx.coroutines.launch
import top.yukonga.miuix.kmp.basic.Badge
import top.yukonga.miuix.kmp.basic.Button
import top.yukonga.miuix.kmp.basic.ButtonDefaults
import top.yukonga.miuix.kmp.basic.Card
import top.yukonga.miuix.kmp.basic.CardDefaults
import top.yukonga.miuix.kmp.basic.HorizontalDivider
import top.yukonga.miuix.kmp.basic.Icon
import top.yukonga.miuix.kmp.basic.TabRow
import top.yukonga.miuix.kmp.basic.Text
import top.yukonga.miuix.kmp.basic.TextButton
import top.yukonga.miuix.kmp.basic.TextField
import top.yukonga.miuix.kmp.preference.ArrowPreference
import top.yukonga.miuix.kmp.preference.SwitchPreference
import top.yukonga.miuix.kmp.theme.MiuixTheme
import java.time.ZoneId
import java.time.format.DateTimeFormatter

@Composable
fun ProfileScreen(
    store: AppStore,
    onOpenMessages: () -> Unit,
    onOpenWeb: () -> Unit,
    onOpenUrl: (String) -> Unit,
    onRefresh: () -> Unit,
    onTabSelected: (Int) -> Unit,
) {
    val scope = rememberCoroutineScope()
    var urlInput by rememberSaveable { mutableStateOf(store.settings.baseUrl) }
    var testResult by rememberSaveable { mutableStateOf<String?>(null) }
    var testing by remember { mutableStateOf(false) }

    LaunchedEffect(store.settings.baseUrl) {
        urlInput = store.settings.baseUrl
    }

    val runTest: () -> Unit = {
        store.settings.updateBaseUrl(urlInput)
        testing = true
        testResult = null
        scope.launch {
            val result = store.testConnection(store.settings.baseUrl)
            testResult = result
            testing = false
            store.refresh()
        }
    }

    AppScaffold(
        title = "我的",
        largeTitle = "我的",
        subtitle = "攀大工具箱 · Miuix 0.9.5",
        selectedTab = MainTab.PROFILE.ordinal,
        unread = store.data.unreadMessages,
        loading = store.loading,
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
            item { ProfileHeaderCard(store) }
            item { MessagesEntryCard(store.data.unreadMessages, onOpenMessages) }

            item { SectionHeader("连接管理") }
            item {
                Card(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 16.dp),
                    colors = CardDefaults.defaultColors(color = MiuixTheme.colorScheme.surfaceContainer),
                ) {
                    Column(modifier = Modifier.padding(16.dp)) {
                        TextField(
                            value = urlInput,
                            onValueChange = { urlInput = it },
                            modifier = Modifier.fillMaxWidth(),
                            label = "本地服务地址",
                            useLabelAsPlaceholder = true,
                            singleLine = true,
                            keyboardOptions = KeyboardOptions(
                                keyboardType = KeyboardType.Uri,
                                imeAction = ImeAction.Done,
                            ),
                        )
                        Spacer(Modifier.height(10.dp))
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Button(
                                onClick = runTest,
                                modifier = Modifier.weight(1f),
                                enabled = !testing,
                                colors = ButtonDefaults.buttonColors(
                                    color = MiuixTheme.colorScheme.primary,
                                    contentColor = MiuixTheme.colorScheme.onPrimary,
                                    disabledColor = MiuixTheme.colorScheme.disabledPrimary,
                                    disabledContentColor = MiuixTheme.colorScheme.disabledOnPrimary,
                                ),
                            ) {
                                Text(if (testing) "正在测试…" else "保存并测试")
                            }
                            Spacer(Modifier.width(10.dp))
                            TextButton(
                                text = "网页版",
                                onClick = onOpenWeb,
                                colors = ButtonDefaults.textButtonColors(
                                    color = Color.Transparent,
                                    textColor = MiuixTheme.colorScheme.primary,
                                ),
                            )
                        }
                        testResult?.let { result ->
                            Spacer(Modifier.height(8.dp))
                            Text(
                                text = result,
                                style = MiuixTheme.textStyles.footnote1,
                                color = if (result.startsWith("连接成功")) {
                                    MiuixTheme.colorScheme.secondary
                                } else {
                                    MiuixTheme.colorScheme.error
                                },
                            )
                        }
                        Spacer(Modifier.height(12.dp))
                        HorizontalDivider(color = MiuixTheme.colorScheme.dividerLine)
                        InfoRow(
                            title = "服务状态",
                            value = if (store.data.online) "已连接" else "未连接",
                            icon = AppIcons.Wifi,
                        )
                        InfoRow(
                            title = "数据源",
                            value = "${store.data.sources.size} 个",
                            icon = AppIcons.Refresh,
                        )
                        InfoRow(
                            title = "最近同步",
                            value = store.data.lastSync?.let {
                                DateTimeFormatter.ofPattern("MM-dd HH:mm")
                                    .withZone(ZoneId.systemDefault())
                                    .format(it)
                            } ?: "尚未同步",
                            icon = AppIcons.Timer,
                        )
                        Text(
                            text = "模拟器访问宿主机请用 10.0.2.2；真机请填写电脑的局域网 IP，并让 PZHUtools 监听局域网地址。",
                            modifier = Modifier.padding(top = 8.dp),
                            style = MiuixTheme.textStyles.footnote2,
                            color = MiuixTheme.colorScheme.onSurfaceContainerVariant,
                        )
                    }
                }
            }

            item { SectionHeader("外观") }
            item {
                Card(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 16.dp),
                    colors = CardDefaults.defaultColors(color = MiuixTheme.colorScheme.surfaceContainer),
                ) {
                    Column(modifier = Modifier.padding(16.dp)) {
                        Text(
                            text = "主题模式",
                            style = MiuixTheme.textStyles.title3,
                            color = MiuixTheme.colorScheme.onSurfaceContainer,
                        )
                        Spacer(Modifier.height(10.dp))
                        TabRow(
                            tabs = listOf("系统", "浅色", "深色", "莫奈"),
                            selectedTabIndex = store.settings.themeMode.coerceIn(0, 3),
                            onTabSelected = { store.settings.updateThemeMode(it) },
                        )
                    }
                }
            }

            item { SectionHeader("数据") }
            item {
                Card(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 16.dp),
                    colors = CardDefaults.defaultColors(color = MiuixTheme.colorScheme.surfaceContainer),
                ) {
                    Column {
                        SwitchPreference(
                            checked = store.settings.demoFallback,
                            onCheckedChange = {
                                store.settings.updateDemoFallback(it)
                                if (!it) onRefresh()
                            },
                            title = "离线时展示演示数据",
                            summary = "连不上本地服务时，用示例课表和公告保持界面完整",
                        )
                        HorizontalDivider(
                            modifier = Modifier.padding(start = 16.dp),
                            color = MiuixTheme.colorScheme.dividerLine,
                        )
                        ArrowPreference(
                            title = "立即同步",
                            summary = "重新拉取待办、消息、课表与公告",
                            onClick = onRefresh,
                        )
                        HorizontalDivider(
                            modifier = Modifier.padding(start = 16.dp),
                            color = MiuixTheme.colorScheme.dividerLine,
                        )
                        ArrowPreference(
                            title = "打开网页版",
                            summary = store.settings.baseUrl,
                            onClick = onOpenWeb,
                        )
                    }
                }
            }

            item { SectionHeader("关于") }
            item {
                Card(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 16.dp),
                    colors = CardDefaults.defaultColors(color = MiuixTheme.colorScheme.surfaceContainer),
                ) {
                    Column {
                        InfoRow(title = "版本", value = "1.0.0")
                        InfoRow(title = "界面", value = "Miuix 0.9.5 · Compose")
                        InfoRow(
                            title = "后端",
                            value = "PZHUtools",
                            icon = AppIcons.Link,
                            onClick = { onOpenUrl("https://github.com/cellman14/PZHUtools") },
                        )
                        InfoRow(
                            title = "学校",
                            value = "攀枝花学院",
                            icon = AppIcons.Info,
                            onClick = { onOpenUrl("https://www.pzhu.cn/") },
                        )
                        Text(
                            text = "本应用仅在本机读取你已登录的校园数据，不保存账号密码。",
                            modifier = Modifier.padding(16.dp),
                            style = MiuixTheme.textStyles.footnote2,
                            color = MiuixTheme.colorScheme.onSurfaceVariantSummary,
                        )
                    }
                }
            }

            item {
                Text(
                    text = "Made for 攀大人 · PZHUtools",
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
private fun ProfileHeaderCard(store: AppStore) {
    Card(
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 16.dp),
        colors = CardDefaults.defaultColors(color = MiuixTheme.colorScheme.primaryContainer),
    ) {
        Row(
            modifier = Modifier.padding(horizontal = 18.dp, vertical = 18.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Box(
                modifier = Modifier
                    .size(56.dp)
                    .background(MiuixTheme.colorScheme.primary, CircleShape),
                contentAlignment = Alignment.Center,
            ) {
                Text(
                    text = "攀",
                    style = MiuixTheme.textStyles.title2,
                    color = MiuixTheme.colorScheme.onPrimary,
                    fontWeight = FontWeight.Bold,
                )
            }
            Spacer(Modifier.width(14.dp))
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = "攀大人",
                    style = MiuixTheme.textStyles.title2,
                    color = MiuixTheme.colorScheme.onPrimaryContainer,
                    fontWeight = FontWeight.SemiBold,
                )
                Spacer(Modifier.height(3.dp))
                Text(
                    text = if (store.data.online) "已连接本地 PZHUtools 服务" else "当前为演示数据",
                    style = MiuixTheme.textStyles.footnote1,
                    color = MiuixTheme.colorScheme.onPrimaryContainer.copy(alpha = 0.7f),
                )
                Spacer(Modifier.height(6.dp))
                StatusChip(
                    text = if (store.data.online) "在线" else "离线",
                    color = MiuixTheme.colorScheme.onPrimaryContainer,
                )
            }
        }
    }
}

@Composable
private fun MessagesEntryCard(unread: Int, onClick: () -> Unit) {
    Card(
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 16.dp),
        onClick = onClick,
        colors = CardDefaults.defaultColors(color = MiuixTheme.colorScheme.surfaceContainer),
    ) {
        Row(
            modifier = Modifier.padding(horizontal = 16.dp, vertical = 14.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Box(
                modifier = Modifier
                    .size(38.dp)
                    .background(MiuixTheme.colorScheme.error.copy(alpha = 0.10f), CircleShape),
                contentAlignment = Alignment.Center,
            ) {
                Icon(
                    imageVector = AppIcons.Messages,
                    contentDescription = null,
                    modifier = Modifier.size(20.dp),
                    tint = MiuixTheme.colorScheme.error,
                )
            }
            Spacer(Modifier.width(12.dp))
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = "消息中心",
                    style = MiuixTheme.textStyles.body1,
                    color = MiuixTheme.colorScheme.onSurfaceContainer,
                    fontWeight = FontWeight.Medium,
                )
                Text(
                    text = "学习通课程通知与作业提醒",
                    style = MiuixTheme.textStyles.footnote2,
                    color = MiuixTheme.colorScheme.onSurfaceContainerVariant,
                )
            }
            if (unread > 0) {
                Badge {
                    Text(
                        text = if (unread > 99) "99+" else unread.toString(),
                        style = MiuixTheme.textStyles.footnote2,
                    )
                }
                Spacer(Modifier.width(8.dp))
            }
            Icon(
                imageVector = AppIcons.Chevron,
                contentDescription = null,
                modifier = Modifier.size(16.dp),
                tint = MiuixTheme.colorScheme.onSurfaceVariantSummary,
            )
        }
    }
}
