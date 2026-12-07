package com.pzhutools.app

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.runtime.remember
import com.pzhutools.app.data.AppStore
import com.pzhutools.app.ui.PzhuToolsApp

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent {
            val store = remember { AppStore(applicationContext) }
            PzhuToolsTheme(darkMode = store.settings.themeMode) {
                PzhuToolsApp(store)
            }
        }
    }
}
