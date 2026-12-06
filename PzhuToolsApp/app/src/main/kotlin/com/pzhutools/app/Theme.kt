package com.pzhutools.app

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.graphics.Color
import top.yukonga.miuix.kmp.theme.ColorSchemeMode
import top.yukonga.miuix.kmp.theme.MiuixTheme
import top.yukonga.miuix.kmp.theme.ThemeColorSpec
import top.yukonga.miuix.kmp.theme.ThemeController
import top.yukonga.miuix.kmp.theme.ThemePaletteStyle

val PzhuBlue = Color(0xFF1B6EF3)

@Composable
fun PzhuToolsTheme(
    darkMode: Int = 0,
    content: @Composable () -> Unit,
) {
    val systemDark = isSystemInDarkTheme()
    val controller = remember(darkMode, systemDark) {
        when (darkMode) {
            1 -> ThemeController(ColorSchemeMode.Light)
            2 -> ThemeController(ColorSchemeMode.Dark)
            3 -> ThemeController(
                colorSchemeMode = ColorSchemeMode.MonetSystem,
                keyColor = PzhuBlue,
                colorSpec = ThemeColorSpec.Spec2025,
                paletteStyle = ThemePaletteStyle.TonalSpot,
                isDark = systemDark,
            )
            else -> ThemeController(ColorSchemeMode.System, isDark = systemDark)
        }
    }
    MiuixTheme(controller = controller, content = content)
}
