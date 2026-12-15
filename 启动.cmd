@echo off
setlocal EnableExtensions
chcp 65001 >nul
title PZHUtools 启动器
cd /d "%~dp0"

set "VENV_PY=.venv\Scripts\python.exe"
set "HOST=127.0.0.1"
set "PORT=8768"
if defined PZHUTOOLS_HOST set "HOST=%PZHUTOOLS_HOST%"
if defined PZHUTOOLS_PORT set "PORT=%PZHUTOOLS_PORT%"
if "%HOST%"=="0.0.0.0" set "HOST=127.0.0.1"
set "URL=http://%HOST%:%PORT%/"

echo.
echo  ==========================================
echo    PZHUtools 攀大工具箱
echo  ==========================================
echo.

rem 带参数时按命令行使用（如 migrate / list），不做“已在运行”检查
if not "%~1"=="" goto :check_python

rem 服务已在运行时直接打开浏览器，避免端口冲突
powershell -NoProfile -Command "try { $r = Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 '%URL%api/health'; if ($r.StatusCode -eq 200) { exit 0 } } catch { }; exit 1" >nul 2>nul
if not errorlevel 1 (
    echo  检测到服务已在运行，正在打开浏览器...
    start "" "%URL%"
    exit /b 0
)

:check_python
rem 选择一个 3.11+ 的 Python 解释器
set "PY_CMD="
where py >nul 2>nul
if errorlevel 1 goto :try_python
py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>nul
if not errorlevel 1 (
    set "PY_CMD=py -3"
    goto :have_python
)

:try_python
where python >nul 2>nul
if errorlevel 1 goto :no_python
python -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>nul
if errorlevel 1 goto :no_python
set "PY_CMD=python"

:have_python
rem 虚拟环境：不存在就创建，损坏或版本过低就重建
if not exist "%VENV_PY%" goto :create_venv
"%VENV_PY%" -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>nul
if errorlevel 1 (
    echo  [1/3] 虚拟环境不可用，正在重建...
    rmdir /s /q .venv
    goto :create_venv
)
echo  [1/3] 虚拟环境已就绪。
goto :check_deps

:create_venv
echo  [1/3] 首次运行，正在创建虚拟环境...
%PY_CMD% -m venv .venv
if errorlevel 1 goto :failed
if not exist "%VENV_PY%" goto :failed

:check_deps
"%VENV_PY%" -c "import flask, requests, bs4, lxml, Crypto" >nul 2>nul
if not errorlevel 1 (
    echo  [2/3] 依赖已就绪。
    goto :run
)
echo  [2/3] 正在安装依赖，首次需要几分钟...
"%VENV_PY%" -m pip install --disable-pip-version-check -r "App\requirements.txt"
if errorlevel 1 goto :failed

:run
if not "%~1"=="" goto :exec
echo  [3/3] 正在启动，浏览器会自动打开...
echo.
echo  访问地址：%URL%
echo  按 Ctrl+C 或关闭本窗口可停止服务。
echo.

:exec
set "PZHUTOOLS_OPEN_BROWSER=1"
"%VENV_PY%" "App\Main.py" %*
if errorlevel 1 goto :server_exit
exit /b 0

:no_python
echo  [错误] 没有找到 Python 3.11 或更高版本。
echo.
echo  请先从 https://www.python.org/downloads/ 安装，
echo  安装时勾选 "Add python.exe to PATH"。
echo.
pause
exit /b 1

:failed
echo.
echo  [错误] 启动失败，请查看上面的错误信息。
echo.
pause
exit /b 1

:server_exit
echo.
echo  服务已退出。
echo  如果这不是你主动关闭的，请向上翻看错误信息。
echo.
pause
exit /b 1
