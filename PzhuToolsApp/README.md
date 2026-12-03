# PzhuToolsApp（攀大工具箱 Android 客户端）

PZHUtools 的 Android 客户端，使用 Jetpack Compose + [Miuix](https://github.com/compose-miuix-ui/miuix) 构建。应用本身不抓取校园数据，只通过 HTTP 读取本机运行的 PZHUtools 看板接口。

## 功能

- **总览**：今日课程、待办/考试倒计时、未读消息、校园公告聚合。
- **课表**：按周/按日查看课程，显示来源（智行校园 / 教务系统 / 示例数据）。
- **待办**：学习通作业与考试，按全部 / 作业 / 考试筛选。
- **公告**：攀大要闻、通知公告、公告栏三个渠道，支持跳转原文。
- **我的**：主题模式、离线演示数据、连接测试、同步、打开网页版、收件箱。

## 运行前

先启动 PZHUtools 看板（默认 `http://127.0.0.1:8768`）：

```bash
cd App/pzhutools
pip install -r requirements.txt
python Main.py
```

客户端默认地址是 `http://10.0.2.2:8768`，适用于 Android 模拟器访问宿主机。

- **真机 USB 调试**：执行 `adb reverse tcp:8768 tcp:8768`，然后在「我的」里把地址改为 `http://127.0.0.1:8768`。
- **真机局域网**：把地址改为电脑的局域网 IP（如 `http://192.168.1.10:8768`），并确保看板允许该访问方式。
- **模拟器**：保持默认 `http://10.0.2.2:8768` 即可。

学习通、教务、智行仍需要在网页版「连接管理」完成登录；客户端只展示已同步的数据。

## 构建

环境要求：

- JDK 17
- Android SDK Platform 37（compileSdk 37.2）
- Gradle 9.9.1（仓库自带 wrapper）

```bash
cd PzhuToolsApp
./gradlew :app:assembleDebug
```

Windows：

```powershell
.\gradlew.bat :app:assembleDebug
```

APK 输出在 `app/build/outputs/apk/debug/app-debug.apk`。

安装：

```bash
adb install -r app/build/outputs/apk/debug/app-debug.apk
```

## 技术栈

- Kotlin + Jetpack Compose
- Miuix `0.9.5-rc03`（`miuix-ui` / `miuix-preference` / `miuix-icons-symbol`）
- `HttpURLConnection` + `org.json`，无额外网络库
- 设置项保存在 `SharedPreferences`，不保存账号密码

## 目录

```
app/src/main/kotlin/com/pzhutools/app/
├── MainActivity.kt
├── Theme.kt
├── data/          # 模型、API、状态、演示数据
└── ui/            # 根布局、通用组件、各页面
```

## 说明

- 客户端不包含登录能力，登录态与凭据仍由 PZHUtools 后端管理。
- 后端未启动或未登录时，应用会显示空状态；开启「离线时展示演示数据」可用示例数据预览界面。
- 课表数据源后续计划支持导入教务系统导出文件。
