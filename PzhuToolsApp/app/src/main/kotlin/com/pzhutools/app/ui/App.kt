package com.pzhutools.app.ui

import android.app.Activity
import android.content.Context
import android.content.Intent
import android.net.Uri
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.SideEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.input.nestedscroll.nestedScroll
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalView
import androidx.core.view.WindowCompat
import com.pzhutools.app.data.AppStore
import com.pzhutools.app.ui.screens.MessagesScreen
import com.pzhutools.app.ui.screens.NewsScreen
import com.pzhutools.app.ui.screens.OverviewScreen
import com.pzhutools.app.ui.screens.ProfileScreen
import com.pzhutools.app.ui.screens.ScheduleScreen
import com.pzhutools.app.ui.screens.TasksScreen
import kotlinx.coroutines.launch
import top.yukonga.miuix.kmp.basic.Badge
import top.yukonga.miuix.kmp.basic.Icon
import top.yukonga.miuix.kmp.basic.IconButton
import top.yukonga.miuix.kmp.basic.MiuixScrollBehavior
import top.yukonga.miuix.kmp.basic.NavigationBar
import top.yukonga.miuix.kmp.basic.NavigationBarItem
import top.yukonga.miuix.kmp.basic.Scaffold
import top.yukonga.miuix.kmp.basic.SmallTopAppBar
import top.yukonga.miuix.kmp.basic.Text
import top.yukonga.miuix.kmp.basic.TopAppBar
import top.yukonga.miuix.kmp.theme.MiuixTheme

enum class MainTab(val label: String, val icon: ImageVector) {
    OVERVIEW("总览", AppIcons.Home),
    SCHEDULE("课表", AppIcons.Schedule),
    TASKS("待办", AppIcons.Tasks),
    NEWS("公告", AppIcons.News),
    PROFILE("我的", AppIcons.Profile),
}

@Composable
fun PzhuToolsApp(store: AppStore) {
    val context = LocalContext.current
    val view = LocalView.current
    val scope = rememberCoroutineScope()
    var tab by rememberSaveable { mutableIntStateOf(MainTab.OVERVIEW.ordinal) }
    var showMessages by rememberSaveable { mutableStateOf(false) }

    val systemDark = isSystemInDarkTheme()
    val dark = when (store.settings.themeMode) {
        AppStoreTheme.LIGHT -> false
        AppStoreTheme.DARK -> true
        else -> systemDark
    }
    SideEffect {
        val window = (view.context as? Activity)?.window ?: return@SideEffect
        WindowCompat.getInsetsController(window, view).apply {
            isAppearanceLightStatusBars = !dark
            isAppearanceLightNavigationBars = !dark
        }
    }

    LaunchedEffect(Unit) { store.refresh() }

    val openUrl: (String) -> Unit = { url -> openExternal(context, url) }
    val refresh: () -> Unit = { scope.launch { store.refresh() } }

    BackHandler(enabled = showMessages) { showMessages = false }

    if (showMessages) {
        MessagesScreen(
            data = store.data,
            onBack = { showMessages = false },
            onRefresh = refresh,
            onOpenWeb = { openExternal(context, store.settings.baseUrl) },
            onOpenUrl = openUrl,
        )
        return
    }

    when (MainTab.entries[tab]) {
        MainTab.OVERVIEW -> OverviewScreen(
            data = store.data,
            loading = store.loading,
            onRefresh = refresh,
            onTabSelected = { tab = it },
            onOpenMessages = { showMessages = true },
            onOpenWeb = { openExternal(context, store.settings.baseUrl) },
            onOpenUrl = openUrl,
        )

        MainTab.SCHEDULE -> ScheduleScreen(
            data = store.data,
            loading = store.loading,
            onRefresh = refresh,
            onTabSelected = { tab = it },
        )

        MainTab.TASKS -> TasksScreen(
            data = store.data,
            loading = store.loading,
            onRefresh = refresh,
            onOpenUrl = openUrl,
            onOpenWeb = { openExternal(context, store.settings.baseUrl) },
            onTabSelected = { tab = it },
        )

        MainTab.NEWS -> NewsScreen(
            data = store.data,
            loading = store.loading,
            onRefresh = refresh,
            onOpenUrl = openUrl,
            onTabSelected = { tab = it },
        )

        MainTab.PROFILE -> ProfileScreen(
            store = store,
            onOpenMessages = { showMessages = true },
            onOpenWeb = { openExternal(context, store.settings.baseUrl) },
            onOpenUrl = openUrl,
            onRefresh = refresh,
            onTabSelected = { tab = it },
        )
    }
}

private object AppStoreTheme {
    const val LIGHT = 1
    const val DARK = 2
}

@Composable
fun AppScaffold(
    title: String,
    largeTitle: String = title,
    subtitle: String = "",
    selectedTab: Int = 0,
    unread: Int = 0,
    loading: Boolean = false,
    showBottomBar: Boolean = true,
    back: (() -> Unit)? = null,
    onRefresh: (() -> Unit)? = null,
    onTabSelected: (Int) -> Unit = {},
    content: @Composable (PaddingValues, Modifier) -> Unit,
) {
    val scrollBehavior = MiuixScrollBehavior()
    val refreshAction: @Composable RowScope.() -> Unit = {
        if (onRefresh != null) {
            IconButton(onClick = onRefresh, enabled = !loading) {
                Icon(
                    imageVector = AppIcons.Refresh,
                    contentDescription = "刷新",
                    tint = if (loading) {
                        MiuixTheme.colorScheme.onSurfaceVariantSummary
                    } else {
                        MiuixTheme.colorScheme.primary
                    },
                )
            }
        }
    }

    Scaffold(
        modifier = Modifier.fillMaxSize(),
        containerColor = MiuixTheme.colorScheme.surface,
        topBar = {
            if (back != null) {
                SmallTopAppBar(
                    title = title,
                    subtitle = subtitle,
                    color = MiuixTheme.colorScheme.surface,
                    navigationIcon = {
                        IconButton(onClick = back) {
                            Icon(
                                imageVector = AppIcons.Back,
                                contentDescription = "返回",
                                tint = MiuixTheme.colorScheme.onBackground,
                            )
                        }
                    },
                    actions = refreshAction,
                )
            } else {
                TopAppBar(
                    title = title,
                    largeTitle = largeTitle,
                    subtitle = subtitle,
                    color = MiuixTheme.colorScheme.surface,
                    scrollBehavior = scrollBehavior,
                    actions = refreshAction,
                )
            }
        },
        bottomBar = {
            if (showBottomBar) {
                NavigationBar(color = MiuixTheme.colorScheme.surface) {
                    MainTab.entries.forEachIndexed { index, item ->
                        NavigationBarItem(
                            selected = index == selectedTab,
                            onClick = { onTabSelected(index) },
                            icon = item.icon,
                            label = item.label,
                            badge = if (item == MainTab.PROFILE && unread > 0) {
                                {
                                    Badge {
                                        Text(
                                            text = if (unread > 99) "99+" else unread.toString(),
                                            style = MiuixTheme.textStyles.footnote2,
                                        )
                                    }
                                }
                            } else {
                                null
                            },
                        )
                    }
                }
            }
        },
    ) { padding ->
        content(
            padding,
            Modifier.nestedScroll(scrollBehavior.nestedScrollConnection),
        )
    }
}

private fun openExternal(context: Context, url: String) {
    val target = url.trim()
    if (!target.startsWith("http://") && !target.startsWith("https://")) return
    runCatching {
        context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(target)))
    }
}
