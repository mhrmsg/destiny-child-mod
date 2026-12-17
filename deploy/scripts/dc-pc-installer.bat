@echo off
chcp 65001 >nul
title 天命之子 修改版 · 电脑/模拟器一键安装器
powershell -NoProfile -ExecutionPolicy Bypass -Command "& {
$ErrorActionPreference = 'Stop'
$baseDir = Join-Path $PSScriptRoot 'dc_mod_cache'
New-Item -ItemType Directory -Force -Path $baseDir | Out-Null

Write-Host '================================================' -ForegroundColor Yellow
Write-Host '  天命之子 修改版 · 一键安装与云端资源同步工具' -ForegroundColor Yellow
Write-Host '================================================' -ForegroundColor Yellow

# 1. Locate ADB
$adb = (Get-Command adb -ErrorAction SilentlyContinue).Source
if (-not $adb) {
    $candidates = @(
        'D:\tool\android\MuMuPlayer\nx_main\adb.exe',
        'C:\Program Files\Netease\MuMuPlayer-12.0\shell\adb.exe',
        'D:\Program Files\Netease\MuMuPlayer-12.0\shell\adb.exe',
        'C:\leidian\LDPlayer9\adb.exe',
        'D:\leidian\LDPlayer9\adb.exe',
        (Join-Path $env:LOCALAPPDATA 'Android\Sdk\platform-tools\adb.exe')
    )
    foreach ($c in $candidates) { if (Test-Path $c) { $adb = $c; break } }
}
if (-not $adb) {
    Write-Host '[提示] 未自动找到 adb.exe，请输入你的 adb.exe 路径（或将本脚本放到模拟器安装目录运行）：' -ForegroundColor Red
    $adb = Read-Host 'adb.exe 路径'
}
Write-Host \"[ADB] 使用: $adb\" -ForegroundColor Cyan

# Try auto-connecting common emulator ports
foreach ($port in @(16384, 5555, 7555)) {
    & $adb connect \"127.0.0.1:$port\" 2>$null | Out-Null
}
$devs = (& $adb devices) | Select-String '\tdevice$' | ForEach-Object { ($_ -split '\t')[0].Trim() }
if (-not $devs) {
    Write-Host '[错误] 未检测到在线安卓设备或模拟器！请先启动模拟器或打开手机 USB 调试后重试。' -ForegroundColor Red
    Pause; exit 1
}
$usbDevs = @($devs | Where-Object { $_ -notmatch '^(emulator-|127\.0\.0\.1:)' })
$dev = if ($usbDevs.Count -gt 0) { $usbDevs[0] } else { @($devs)[0] }
Write-Host "[设备] 已连接: $dev" -ForegroundColor Green

# 2. Download & install native 64-bit destiny-child-2.9.5.apk if needed
$apkLocal = Join-Path $baseDir 'destiny-child-2.9.5.apk'
if (-not (Test-Path $apkLocal) -or (Get-Item $apkLocal).Length -lt 53000000) {
    Write-Host '[1/3] 正在从 Cloudflare R2 下载官方原生 64 位游戏本体 (51.1 MB)...' -ForegroundColor Yellow
    & curl.exe -fL -C - -o $apkLocal 'https://res.example.com/destiny-child-2.9.5.apk'
}
Write-Host '[1/3] 正在安装官方原生 64 位 (arm64-v8a) 游戏本体到设备...' -ForegroundColor Yellow
& $adb -s $dev install -r --no-incremental $apkLocal

# 3. Fetch manifest & download all 7 R2 parts with resume + SHA256
Write-Host '[2/3] 正在获取云端资源清单...' -ForegroundColor Yellow
$man = (Invoke-RestMethod -Uri 'https://res.example.com/manifest.json')
$extRoot = Join-Path $baseDir 'extracted_files'
New-Item -ItemType Directory -Force -Path $extRoot | Out-Null

$i = 0
foreach ($p in $man.parts) {
    $i++
    $zipPath = Join-Path $baseDir $p.filename
    $needDl = $true
    if ((Test-Path $zipPath) -and ((Get-Item $zipPath).Length -eq [int64]$p.size)) {
        $h = (Get-FileHash -Algorithm SHA256 $zipPath).Hash.ToLower()
        if ($h -eq $p.sha256.ToLower()) {
            Write-Host \"  [$i/$($man.parts.Count)] 跳过已校验分包: $($p.filename)\" -ForegroundColor DarkGreen
            $needDl = $false
        }
    }
    if ($needDl) {
        Write-Host \"  [$i/$($man.parts.Count)] 正在下载 $($p.filename) ($([math]::Round($p.size/1MB,1)) MB)...\" -ForegroundColor Cyan
        & curl.exe -fL -C - -o $zipPath $p.url
        $h = (Get-FileHash -Algorithm SHA256 $zipPath).Hash.ToLower()
        if ($h -ne $p.sha256.ToLower()) {
            Remove-Item -Force $zipPath
            throw \"SHA256 校验失败: $($p.filename)\"
        }
    }
    Write-Host \"  [$i/$($man.parts.Count)] 正在解压 $($p.filename)...\" -ForegroundColor Gray
    & tar.exe -xf $zipPath -C $extRoot
}

# 4. Push extracted files to device
Write-Host '[3/3] 正在写入游戏数据到设备 (/sdcard/Android/data/com.NextFloor.DestinyChild/files/)...' -ForegroundColor Yellow
& $adb -s $dev shell 'mkdir -p /sdcard/Android/data/com.NextFloor.DestinyChild/files'
& $adb -s $dev push \"$extRoot\.\" '/sdcard/Android/data/com.NextFloor.DestinyChild/files/'
& $adb -s $dev shell 'chmod -R 666 /sdcard/Android/data/com.NextFloor.DestinyChild/files/config.txt /sdcard/Android/data/com.NextFloor.DestinyChild/files/pack.pck /sdcard/Android/data/com.NextFloor.DestinyChild/files/locale.pck 2>/dev/null || true'
& $adb -s $dev shell 'am start -n com.NextFloor.DestinyChild/com.NextFloor.DestinyChild.MainActivity'

Write-Host '================================================' -ForegroundColor Green
Write-Host '  全部安装与资源同步完成！游戏已在设备启动！' -ForegroundColor Green
Write-Host '================================================' -ForegroundColor Green
Pause
}"
