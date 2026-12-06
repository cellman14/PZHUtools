[CmdletBinding()]
param(
    [string]$Python = ".venv\Scripts\python.exe",
    [switch]$SkipBuild
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

$versionMatch = Select-String -Path "installer.iss" -Pattern '#define AppVersion "([^"]+)"' | Select-Object -First 1
if (-not $versionMatch) { throw "installer.iss 缺少 AppVersion" }
$version = $versionMatch.Matches[0].Groups[1].Value

$stage = "dist\stage"
$portableZip = "dist\PZHUtools-v$version-win64.zip"
$installerDir = "dist\installer"

function Find-Iscc {
    $candidates = @(
        "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
        "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
        "$env:ProgramFiles\Inno Setup 6\ISCC.exe"
    )
    foreach ($path in $candidates) {
        if (Test-Path $path) { return $path }
    }
    $command = Get-Command iscc.exe -ErrorAction SilentlyContinue
    if ($command) { return $command.Source }
    return $null
}

$running = Get-Process PZHUtools -ErrorAction SilentlyContinue
if ($running) {
    $ids = ($running | ForEach-Object { $_.Id }) -join ", "
    throw "PZHUtools 正在运行（PID: $ids），请先关闭程序再构建"
}

$preserve = "dist\_preserve"

if (-not $SkipBuild) {
    if (-not (Test-Path $Python)) { throw "找不到 Python：$Python" }
    & $Python -c "import PyInstaller" 2>$null
    if ($LASTEXITCODE -ne 0) { throw "当前 Python 没有 PyInstaller：$Python -m pip install pyinstaller" }
    New-Item -ItemType Directory -Path $preserve -Force | Out-Null
    foreach ($name in @("vault", "plugins")) {
        $src = Join-Path "dist\PZHUtools" $name
        if (Test-Path $src) {
            $dst = Join-Path $preserve $name
            Remove-Item $dst -Recurse -Force -ErrorAction SilentlyContinue
            Move-Item $src $dst -Force
        }
    }
    Remove-Item "build", "dist\PZHUtools", $stage, $installerDir -Recurse -Force -ErrorAction SilentlyContinue
    if (Test-Path "dist\PZHUtools") { throw "无法清理 dist\PZHUtools，请先关闭正在运行的程序" }
    & $Python -m PyInstaller "PZHUtools.spec" --noconfirm --clean
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller 构建失败" }
    foreach ($name in @("vault", "plugins")) {
        $src = Join-Path $preserve $name
        if (Test-Path $src) {
            Move-Item $src (Join-Path "dist\PZHUtools" $name) -Force
        }
    }
    Remove-Item $preserve -Recurse -Force -ErrorAction SilentlyContinue
}

if (-not (Test-Path "dist\PZHUtools\PZHUtools.exe")) { throw "缺少 dist\PZHUtools\PZHUtools.exe" }

$pluginTarget = "dist\PZHUtools\Plugin"
Remove-Item $pluginTarget -Recurse -Force -ErrorAction SilentlyContinue
Copy-Item "App\Plugin" $pluginTarget -Recurse -Force
Get-ChildItem $pluginTarget -Recurse -Directory -Filter "__pycache__" | Remove-Item -Recurse -Force
Get-ChildItem $pluginTarget -Recurse -Directory -Filter "storage" | Remove-Item -Recurse -Force
Copy-Item "LICENSE" "dist\PZHUtools" -Force
Copy-Item "使用说明.txt" "dist\PZHUtools" -Force

Remove-Item $stage -Recurse -Force -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Path $stage | Out-Null

$skip = @("vault", "plugins", "README.md")
Get-ChildItem "dist\PZHUtools" -Force | Where-Object { $_.Name -notin $skip } | ForEach-Object {
    Copy-Item $_.FullName $stage -Recurse -Force
}

$leaks = Get-ChildItem $stage -Recurse -File | Where-Object {
    $_.FullName -match "\\vault\\|\\plugins\\|cookies|_token\.json|credentials\.bin$"
}
if ($leaks) {
    $leaks | ForEach-Object { Write-Host "LEAK: $($_.FullName)" }
    throw "staging 里仍有运行数据，已终止"
}

if (Test-Path $portableZip) { Remove-Item $portableZip -Force }
Compress-Archive -Path "$stage\*" -DestinationPath $portableZip -CompressionLevel Optimal
Write-Host "便携包：$portableZip"

$iscc = Find-Iscc
if (-not $iscc) {
    Write-Warning "未找到 Inno Setup 的 ISCC.exe，已跳过安装包。安装：winget install --id JRSoftware.InnoSetup -e"
    return
}

New-Item -ItemType Directory -Path $installerDir -Force | Out-Null
& $iscc "installer.iss"
if ($LASTEXITCODE -ne 0) { throw "Inno Setup 编译失败" }

$setup = Get-ChildItem "$installerDir\PZHUtools-Setup-*.exe" | Sort-Object LastWriteTime -Descending | Select-Object -First 1
if (-not $setup) { throw "没有找到生成的安装包" }
$hash = (Get-FileHash $setup.FullName -Algorithm SHA256).Hash
Write-Host ""
Write-Host "安装包：$($setup.FullName)"
Write-Host "SHA256：$hash"
