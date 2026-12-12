# -*- coding: utf-8 -*-
<#
  _build_iso.ps1 — 윈도우 커스텀 GUI 빌더의 ISO 제작 엔진

  WinBuilder.pyw 가 만든 build_config.ini 를 읽어
    1) 원본 ISO 확인
    2) ISO 제작 도구(oscdimg.exe) 확인 (없으면 ADK 배포 도구 자동 설치)
    3) 디스크 공간 확인
    4) 원본 ISO 마운트 → 작업 폴더로 복사
    5) 무인 설치 파일(autounattend.xml) + 스크립트 + 선택한 설치 파일 배치
    6) 부팅 가능한 새 ISO 생성 (oscdimg)
    7) SHA256 체크섬 기록

  진행 상황은 화면(WinBuilder.pyw)이 읽을 수 있도록 아래 표시를 로그에 남깁니다.
    ##STEP|단계|전체|설명
    ##PERCENT|0~100
    ##DONE|완성된 ISO 경로
    ##ERROR|오류 내용

  로그: build_log.txt (UTF-8)
#>

[CmdletBinding()]
param(
    [string]$ConfigPath = '',
    [switch]$NoPrompt
)

$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }
try { $OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }
$script:LogFile = Join-Path $PSScriptRoot 'build_log.txt'
$script:Utf8 = New-Object System.Text.UTF8Encoding($true)

function Write-Log {
    param([string]$Text = '', [string]$Color = 'Gray')
    $line = '[{0}] {1}' -f (Get-Date -Format 'HH:mm:ss'), $Text
    try {
        [System.IO.File]::AppendAllText($script:LogFile, $line + "`r`n", $script:Utf8)
    }
    catch { }
    try { Write-Host $line -ForegroundColor $Color } catch { Write-Host $line }
}

function Write-Mark {
    param([string]$Mark)
    try { [System.IO.File]::AppendAllText($script:LogFile, $Mark + "`r`n", $script:Utf8) } catch { }
}

function Set-Step {
    param([int]$Number, [int]$Total, [string]$Text, [int]$Percent)
    Write-Mark ('##STEP|{0}|{1}|{2}' -f $Number, $Total, $Text)
    Write-Mark ('##PERCENT|{0}' -f $Percent)
    Write-Log ''
    Write-Log ('===== {0}/{1} : {2} =====' -f $Number, $Total, $Text) 'Cyan'
}

function Stop-Build {
    param([string]$Text)
    Write-Log ('오류: ' + $Text) 'Red'
    Write-Mark ('##ERROR|' + ($Text -replace "[`r`n]", ' '))
    if (-not $NoPrompt) {
        Write-Host ''
        try { Read-Host 'Enter 키를 누르면 창이 닫힙니다' | Out-Null } catch { }
    }
    exit 1
}

function Format-Size {
    param([double]$Bytes)
    if ($Bytes -ge 1GB) { return ('{0:N1} GB' -f ($Bytes / 1GB)) }
    if ($Bytes -ge 1MB) { return ('{0:N0} MB' -f ($Bytes / 1MB)) }
    return ('{0:N0} KB' -f ($Bytes / 1KB))
}

function Get-FreeSpace {
    param([string]$Path)
    try {
        $root = [System.IO.Path]::GetPathRoot($Path)
        $diskId = $root.TrimEnd('\')
        $disk = Get-CimInstance -ClassName Win32_LogicalDisk -Filter ("DeviceID='{0}'" -f $diskId) -ErrorAction Stop
        return [int64]$disk.FreeSpace
    }
    catch { return -1 }
}

function Get-ConfigValue {
    param([string]$Name, [string]$Default = '')
    $key = $Name.ToUpperInvariant()
    if ($script:Config.ContainsKey($key) -and -not [string]::IsNullOrWhiteSpace($script:Config[$key])) {
        return $script:Config[$key]
    }
    return $Default
}

function Find-Oscdimg {
    $paths = @(
        (Join-Path $PSScriptRoot 'tools\oscdimg.exe'),
        (Join-Path $PSScriptRoot 'tools\amd64\oscdimg.exe'),
        (Join-Path $PSScriptRoot 'tools\Oscdimg\oscdimg.exe')
    )
    $roots = @()
    if ($env:ProgramFiles) { $roots += $env:ProgramFiles }
    if (${env:ProgramFiles(x86)}) { $roots += ${env:ProgramFiles(x86)} }
    foreach ($root in $roots) {
        $paths += (Join-Path $root 'Windows Kits\10\Assessment and Deployment Kit\Deployment Tools\amd64\Oscdimg\oscdimg.exe')
        $paths += (Join-Path $root 'Windows Kits\10\Assessment and Deployment Kit\Deployment Tools\x86\Oscdimg\oscdimg.exe')
        $paths += (Join-Path $root 'Windows Kits\8.1\Assessment and Deployment Kit\Deployment Tools\amd64\Oscdimg\oscdimg.exe')
    }
    foreach ($p in $paths) {
        if ($p -and (Test-Path -LiteralPath $p)) { return $p }
    }
    $cmd = Get-Command 'oscdimg.exe' -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    return $null
}

# ---------------------------------------------------------------------------
# 0. 준비
# ---------------------------------------------------------------------------

try { if (Test-Path -LiteralPath $script:LogFile) { Remove-Item -LiteralPath $script:LogFile -Force -ErrorAction SilentlyContinue } } catch { }
Write-Mark '##PERCENT|0'

$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = New-Object Security.Principal.WindowsPrincipal($identity)
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Stop-Build '관리자 권한이 필요합니다. 패키지의 실행.bat 을 사용해 창을 열면 관리자 권한으로 실행됩니다.'
}

if ([string]::IsNullOrWhiteSpace($ConfigPath)) { $ConfigPath = Join-Path $PSScriptRoot 'build_config.ini' }
if (-not (Test-Path -LiteralPath $ConfigPath)) { Stop-Build ('설정 파일이 없습니다: ' + $ConfigPath) }

$script:Config = @{}
foreach ($line in (Get-Content -LiteralPath $ConfigPath -Encoding UTF8 -ErrorAction SilentlyContinue)) {
    $t = $line.Trim()
    if ($t -eq '' -or $t.StartsWith('#') -or $t.StartsWith(';')) { continue }
    $i = $t.IndexOf('=')
    if ($i -lt 1) { continue }
    $script:Config[$t.Substring(0, $i).Trim().ToUpperInvariant()] = $t.Substring($i + 1).Trim()
}

$totalSteps = 7
$sourceIso = Get-ConfigValue 'SOURCE_ISO'
$edition = Get-ConfigValue 'EDITION' 'Pro'
$outName = Get-ConfigValue 'OUTPUT_ISO' 'Windows11_Custom.iso'
$outDir = Get-ConfigValue 'OUTPUT_DIR' $PSScriptRoot
$isoLabel = Get-ConfigValue 'ISO_LABEL' 'WIN_CUSTOM'
$workDir = Get-ConfigValue 'WORK_DIR' 'C:\WinBuild'
$stageDir = Get-ConfigValue 'STAGE_DIR' (Join-Path $PSScriptRoot '빌드준비')
$autoAdk = (Get-ConfigValue 'AUTO_INSTALL_ADK' '1') -eq '1'
$extraUsb = (Get-ConfigValue 'EXTRA_USB' '1') -eq '1'

if ($outName -notmatch '(?i)\.iso$') { $outName = $outName + '.iso' }
if (-not [System.IO.Path]::IsPathRooted($outDir)) { $outDir = Join-Path $PSScriptRoot $outDir }
$outIso = Join-Path $outDir $outName
if ($isoLabel -notmatch '^[A-Za-z0-9_]+$') { $isoLabel = 'WIN_CUSTOM' }
if ($isoLabel.Length -gt 32) { $isoLabel = $isoLabel.Substring(0, 32) }

Write-Log ('윈도우 커스텀 GUI 빌더 — ISO 제작 시작') 'Cyan'
Write-Log ('시작: ' + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'))
Write-Log ('설정 파일: ' + $ConfigPath)
Write-Log ('원본 ISO: ' + $sourceIso)
Write-Log ('에디션: ' + $edition)
Write-Log ('출력 ISO: ' + $outIso)
Write-Log ('작업 폴더: ' + $workDir)
Write-Log ('준비 폴더: ' + $stageDir)

# ---------------------------------------------------------------------------
# 1. 준비 파일 확인
# ---------------------------------------------------------------------------
Set-Step 1 $totalSteps '준비 파일 확인' 3

if (-not (Test-Path -LiteralPath $sourceIso)) {
    Stop-Build ('원본 ISO 를 찾지 못했습니다: ' + $sourceIso)
}
$isoItem = Get-Item -LiteralPath $sourceIso
Write-Log ('원본 ISO 크기: ' + (Format-Size $isoItem.Length)) 'Green'

foreach ($need in @('autounattend.xml', 'SetupComplete.cmd', 'apps_manifest.json')) {
    $p = Join-Path $stageDir $need
    if (-not (Test-Path -LiteralPath $p)) {
        Stop-Build ('빌드 준비 파일이 없습니다: ' + $p + ' / 화면에서 [ISO 제작 시작] 을 다시 눌러 주세요.')
    }
}
$setupStage = Join-Path $stageDir 'Setup'
foreach ($need in @('install_apps.ps1', 'remove_bloat.ps1', 'set_network.ps1', 'app_lib.ps1', 'extra_apps.ps1', 'install_config.ini', 'network.ini')) {
    $p = Join-Path $setupStage $need
    if (-not (Test-Path -LiteralPath $p)) { Stop-Build ('설치 스크립트가 없습니다: ' + $p) }
}
Write-Log '무인 설치 파일·스크립트 확인 완료' 'Green'

$networkIni = Join-Path $setupStage 'network.ini'
if (Test-Path -LiteralPath $networkIni) {
    $networkText = Get-Content -LiteralPath $networkIni -Raw -Encoding UTF8
    if ($networkText -match '(?m)^\s*ENABLED\s*=\s*1') {
        $ipLine = ''
        foreach ($line in @($networkText -split "`n")) {
            if ($line -match '^\s*IP\s*=\s*(\S+)') { $ipLine = $Matches[1] }
        }
        Write-Log ('수동 IP: 켜짐 (' + $ipLine + ') — 첫 로그온에 유선 랜 주소를 바꿉니다.') 'Green'
        Write-Log 'USB 루트에 network.ini 를 두면 그 값이 우선합니다.' 'Cyan'
    }
    else {
        Write-Log '수동 IP: 꺼짐 — 자동 IP(DHCP) 그대로 둡니다.'
    }
}

$manifest = $null
try {
    $manifestText = Get-Content -LiteralPath (Join-Path $stageDir 'apps_manifest.json') -Raw -Encoding UTF8
    $manifest = $manifestText | ConvertFrom-Json
}
catch { Stop-Build ('설치 파일 목록(apps_manifest.json)을 읽지 못했습니다: ' + $_.Exception.Message) }

$manifestApps = @()
if ($manifest -and $manifest.apps) { $manifestApps = @($manifest.apps) }
$totalAppBytes = [int64]0
foreach ($app in $manifestApps) {
    if ($app.source -and (Test-Path -LiteralPath $app.source)) {
        $item = Get-Item -LiteralPath $app.source
        if ($item.PSIsContainer) {
            $sum = (Get-ChildItem -LiteralPath $item.FullName -Recurse -File -Force -ErrorAction SilentlyContinue | Measure-Object -Property Length -Sum).Sum
            $totalAppBytes += [int64]($sum)
        }
        else { $totalAppBytes += [int64]$item.Length }
    }
    elseif (-not $app.winget) {
        Write-Log ('  [없음] ' + $app.name + ' 의 설치 파일을 찾지 못했습니다: ' + $app.source) 'Yellow'
    }
}
Write-Log ('ISO 에 넣을 설치 파일: ' + $manifestApps.Count + '개 / 약 ' + (Format-Size $totalAppBytes)) 'Green'

# ---------------------------------------------------------------------------
# 2. ISO 제작 도구 확인
# ---------------------------------------------------------------------------
Set-Step 2 $totalSteps 'ISO 제작 도구(oscdimg.exe) 확인' 8

$oscdimg = Find-Oscdimg
if (-not $oscdimg) {
    Write-Log 'oscdimg.exe 를 찾지 못했습니다. (Windows ADK 의 "배포 도구"에 들어 있습니다)' 'Yellow'
    if (-not $autoAdk) {
        Stop-Build 'oscdimg.exe 가 없습니다. 화면에서 [ADK 배포 도구 자동 설치] 를 켜거나 tools 폴더에 oscdimg.exe 를 넣어 주세요.'
    }
    $adkSetup = Join-Path $env:TEMP 'adksetup.exe'
    $urls = @('https://go.microsoft.com/fwlink/?linkid=2289980', 'https://go.microsoft.com/fwlink/?linkid=2271337')
    $downloaded = $false
    foreach ($url in $urls) {
        try {
            Write-Log ('ADK 설치 프로그램을 내려받습니다: ' + $url)
            Invoke-WebRequest -Uri $url -OutFile $adkSetup -UseBasicParsing -ErrorAction Stop
            if ((Get-Item -LiteralPath $adkSetup).Length -gt 1000000) { $downloaded = $true; break }
        }
        catch { Write-Log ('내려받기 실패: ' + $_.Exception.Message) 'Yellow' }
    }
    if (-not $downloaded) { Stop-Build 'ADK 설치 프로그램을 내려받지 못했습니다. 인터넷 연결을 확인해 주세요.' }

    Write-Log 'ADK 배포 도구를 조용히 설치합니다 (몇 분 걸립니다).'
    try {
        $adkProc = Start-Process -FilePath $adkSetup -ArgumentList @('/quiet', '/norestart', '/ceip', 'off', '/features', 'OptionId.DeploymentTools') -Wait -PassThru
        Write-Log ('ADK 설치 프로그램 종료 코드: ' + $adkProc.ExitCode)
    }
    catch { Stop-Build ('ADK 설치 실행에 실패했습니다: ' + $_.Exception.Message) }

    for ($i = 0; $i -lt 60; $i++) {
        $oscdimg = Find-Oscdimg
        if ($oscdimg) { break }
        Start-Sleep -Seconds 5
    }
}
if (-not $oscdimg) { Stop-Build 'oscdimg.exe 가 없어 ISO 를 만들 수 없습니다.' }
Write-Log ('oscdimg: ' + $oscdimg) 'Green'

# ---------------------------------------------------------------------------
# 3. 공간 확인
# ---------------------------------------------------------------------------
Set-Step 3 $totalSteps '디스크 공간 확인' 12

if ($workDir -match '\s') {
    $workDir = Join-Path $env:SystemDrive 'WinBuild'
    Write-Log ('작업 폴더 경로에 공백이 있어 바꿉니다: ' + $workDir) 'Yellow'
}
$neededWork = [int64]($isoItem.Length * 1.35) + $totalAppBytes + 1GB
$freeWork = Get-FreeSpace $workDir
Write-Log ('작업 드라이브 여유: ' + (Format-Size $freeWork) + ' / 필요: 약 ' + (Format-Size $neededWork))
if ($freeWork -ge 0 -and $freeWork -lt $neededWork) {
    Stop-Build ('작업 드라이브 여유 공간이 부족합니다. 약 ' + (Format-Size $neededWork) + ' 가 필요합니다. (작업 폴더: ' + $workDir + ')')
}
if (-not (Test-Path -LiteralPath $outDir)) { New-Item -ItemType Directory -Path $outDir -Force | Out-Null }
if ((Split-Path -Qualifier $outDir) -ne (Split-Path -Qualifier $workDir)) {
    $freeOut = Get-FreeSpace $outDir
    $neededOut = [int64]($isoItem.Length * 1.1) + 1GB
    Write-Log ('출력 폴더 여유: ' + (Format-Size $freeOut) + ' / 필요: 약 ' + (Format-Size $neededOut))
    if ($freeOut -ge 0 -and $freeOut -lt $neededOut) {
        Stop-Build ('출력 폴더 여유 공간이 부족합니다. 약 ' + (Format-Size $neededOut) + ' 가 필요합니다. (출력 폴더: ' + $outDir + ')')
    }
}

# ---------------------------------------------------------------------------
# 4. 마운트 + 복사
# ---------------------------------------------------------------------------
Set-Step 4 $totalSteps '원본 ISO 마운트 및 작업 폴더로 복사' 20

if (Test-Path -LiteralPath $workDir) {
    Write-Log ('이전 작업 폴더를 정리합니다: ' + $workDir)
    try {
        Get-ChildItem -LiteralPath $workDir -Force -ErrorAction SilentlyContinue | ForEach-Object {
            try { $_.Attributes = 'Normal' } catch { }
        }
        Remove-Item -LiteralPath $workDir -Recurse -Force -ErrorAction SilentlyContinue
    }
    catch { }
}
New-Item -ItemType Directory -Path $workDir -Force | Out-Null

$mounted = $null
try {
    try { $mounted = Mount-DiskImage -ImagePath $sourceIso -PassThru -ErrorAction Stop }
    catch { Stop-Build ('원본 ISO 를 마운트하지 못했습니다: ' + $_.Exception.Message) }

    $driveLetter = $null
    for ($i = 0; $i -lt 20; $i++) {
        try {
            $volume = $mounted | Get-Volume -ErrorAction Stop
            if ($volume -and $volume.DriveLetter) { $driveLetter = $volume.DriveLetter; break }
        }
        catch { }
        Start-Sleep -Seconds 1
    }
    if (-not $driveLetter) { Stop-Build '마운트한 ISO 의 드라이브 문자를 찾지 못했습니다.' }

    $srcRoot = $driveLetter + ':\'
    Write-Log ('마운트됨: ' + $srcRoot) 'Green'
    Write-Log 'ISO 내용을 병렬(robocopy /MT:16)로 복사합니다.'
    $rc = Start-Process -FilePath 'robocopy.exe' -ArgumentList @($srcRoot, $workDir, '/E', '/COPY:DAT', '/R:1', '/W:1', '/MT:16', '/NFL', '/NDL', '/NJH', '/NJS') -Wait -PassThru -NoNewWindow
    Write-Log ('robocopy 종료 코드: ' + $rc.ExitCode)
    if ($rc.ExitCode -ge 8) { Stop-Build ('ISO 내용 복사에 실패했습니다 (robocopy ' + $rc.ExitCode + ').') }
    Start-Process -FilePath 'attrib.exe' -ArgumentList @('-R', '-S', '-H', (Join-Path $workDir '*.*'), '/S', '/D') -Wait -NoNewWindow | Out-Null
    Write-Mark '##PERCENT|45'

    # -----------------------------------------------------------------------
    # 5. 무인 설치 파일 배치
    # -----------------------------------------------------------------------
    Set-Step 5 $totalSteps '무인 설치 파일·설치 파일 배치' 48

    $sourcesDir = Join-Path $workDir 'sources'
    if (-not (Test-Path -LiteralPath $sourcesDir)) { Stop-Build 'ISO 안에 sources 폴더가 없습니다. 윈도우 설치 ISO 가 맞는지 확인해 주세요.' }

    $wimFile = $null
    foreach ($name in @('install.wim', 'install.esd')) {
        $candidate = Join-Path $sourcesDir $name
        if (Test-Path -LiteralPath $candidate) { $wimFile = Get-Item -LiteralPath $candidate; break }
    }
    if (-not $wimFile) { Stop-Build 'sources 폴더에서 install.wim / install.esd 를 찾지 못했습니다.' }
    Write-Log ('이미지 파일: ' + $wimFile.Name + ' (' + (Format-Size $wimFile.Length) + ')')

    # 에디션 이름 확인 (Pro / Home / 설치 시 선택)
    $unattendText = Get-Content -LiteralPath (Join-Path $stageDir 'autounattend.xml') -Raw -Encoding UTF8
    if ($edition -ne 'ask' -and $unattendText -match '__IMAGE_INDEX__') {
        $images = @()
        try {
            $images = @(Get-WindowsImage -ImagePath $wimFile.FullName -ErrorAction Stop)
        }
        catch {
            Write-Log 'Get-WindowsImage 로 읽지 못해 dism 으로 다시 시도합니다.' 'Yellow'
            try {
                $text = (& dism.exe /English /Get-WimInfo ('/WimFile:' + $wimFile.FullName) 2>&1) -join "`n"
                foreach ($m in [regex]::Matches($text, '(?ms)^Index\s*:\s*(\d+).*?^Name\s*:\s*(.+?)\r?$')) {
                    $images += [pscustomobject]@{ ImageIndex = [int]$m.Groups[1].Value; ImageName = $m.Groups[2].Value.Trim() }
                }
            }
            catch { }
        }
        if ($images.Count -eq 0) { Stop-Build '설치 이미지의 에디션 목록을 읽지 못했습니다.' }
        foreach ($img in $images) { Write-Log ('  [' + $img.ImageIndex + '] ' + $img.ImageName) }

        $osName = 'Windows 11'
        if ($isoItem.Name -match '(?i)win(dows)?10') { $osName = 'Windows 10' }
        $want = $osName + ' ' + $edition
        $selected = $images | Where-Object { $_.ImageName -eq $want } | Select-Object -First 1
        if (-not $selected) {
            $selected = $images | Where-Object {
                $_.ImageName -match ('(?i)' + [regex]::Escape($edition)) -and
                $_.ImageName -notmatch '(?i)\bN\b|Education|Single Language|Enterprise'
            } | Select-Object -First 1
        }
        if (-not $selected) {
            $selected = $images | Select-Object -First 1
            Write-Log ('요청한 에디션(' + $edition + ')을 찾지 못해 첫 항목을 씁니다: ' + $selected.ImageName) 'Yellow'
        }
        Write-Log ('선택된 에디션: [' + $selected.ImageIndex + '] ' + $selected.ImageName) 'Green'
        $unattendText = $unattendText -replace '__IMAGE_INDEX__', ([string]$selected.ImageIndex)
    }
    elseif ($edition -eq 'ask') {
        Write-Log '에디션은 윈도우 설치 화면에서 직접 고릅니다.' 'Green'
    }

    try { $null = [xml]$unattendText } catch { Stop-Build ('응답 파일 XML 형식이 올바르지 않습니다: ' + $_.Exception.Message) }
    $unattendOut = Join-Path $workDir 'autounattend.xml'
    [System.IO.File]::WriteAllText($unattendOut, $unattendText, (New-Object System.Text.UTF8Encoding($false)))
    Write-Log ('응답 파일 배치: ' + $unattendOut) 'Green'

    $oemRoot = Join-Path $workDir 'sources\$OEM$'
    $scriptsDir = Join-Path $oemRoot '$$\Setup\Scripts'
    $setupRoot = Join-Path $oemRoot '$1\Setup'
    $appsTarget = Join-Path $setupRoot 'Apps'
    $extraTarget = Join-Path $appsTarget 'Extra'
    $toolsTarget = Join-Path $appsTarget 'Tools'
    foreach ($d in @($scriptsDir, $setupRoot, $appsTarget, $extraTarget, $toolsTarget)) {
        New-Item -ItemType Directory -Path $d -Force | Out-Null
    }
    Copy-Item -LiteralPath (Join-Path $stageDir 'SetupComplete.cmd') -Destination (Join-Path $scriptsDir 'SetupComplete.cmd') -Force
    Write-Log 'SetupComplete.cmd 배치 완료'

    $srr = Start-Process -FilePath 'robocopy.exe' -ArgumentList @($setupStage, $setupRoot, '/E', '/COPY:DAT', '/R:1', '/W:1', '/NFL', '/NDL', '/NJH', '/NJS') -Wait -PassThru -NoNewWindow
    if ($srr.ExitCode -ge 8) { Stop-Build ('설치 스크립트 복사에 실패했습니다 (robocopy ' + $srr.ExitCode + ').') }
    Write-Log '설치 스크립트 배치 완료 (install_apps.ps1, remove_bloat.ps1, app_lib.ps1 …)' 'Green'

    # 선택한 설치 파일
    foreach ($app in $manifestApps) {
        if ($app.winget) {
            Write-Log ('  [Store] ' + $app.name + ' : 설치할 때 Microsoft Store 에서 최신판을 받습니다.') 'Green'
            continue
        }
        if (-not $app.source -or -not (Test-Path -LiteralPath $app.source)) {
            Write-Log ('  [건너뜀] ' + $app.name + ' : 설치 파일 없음') 'Yellow'
            continue
        }
        $sourceItem = Get-Item -LiteralPath $app.source
        if ($app.portable) {
            $dest = Join-Path $toolsTarget ([string]$app.target)
            Copy-Item -LiteralPath $sourceItem.FullName -Destination $dest -Force
            Write-Log ('  [복사] ' + $app.name + ' → Tools\' + $app.target + ' (' + (Format-Size $sourceItem.Length) + ')') 'Green'
            continue
        }
        if ($app.is_dir -or $sourceItem.PSIsContainer) {
            $dest = Join-Path $appsTarget ([string]$app.target)
            $drc = Start-Process -FilePath 'robocopy.exe' -ArgumentList @($sourceItem.FullName, $dest, '/E', '/R:1', '/W:1', '/MT:16', '/NFL', '/NDL', '/NJH', '/NJS') -Wait -PassThru -NoNewWindow
            if ($drc.ExitCode -ge 8) { Write-Log ('  [실패] ' + $app.name + ' 폴더 복사 (robocopy ' + $drc.ExitCode + ')') 'Yellow' }
            else { Write-Log ('  [복사] ' + $app.name + ' 폴더 → Apps\' + $app.target) 'Green' }
            continue
        }
        Copy-Item -LiteralPath $sourceItem.FullName -Destination (Join-Path $appsTarget ([string]$app.target)) -Force
        Write-Log ('  [복사] ' + $app.name + ' → Apps\' + $app.target + ' (' + (Format-Size $sourceItem.Length) + ')') 'Green'
    }

    # 추가설치 폴더에 있던 안내문 (Extra)
    $extraReadme = Join-Path $stageDir 'Setup\ExtraApps_안내.txt'
    if (Test-Path -LiteralPath $extraReadme) {
        Copy-Item -LiteralPath $extraReadme -Destination (Join-Path $extraTarget 'ExtraApps_안내.txt') -Force
    }

    # USB 로 구운 뒤 USB 루트 ExtraApps 폴더에 파일을 넣는 방식도 안내
    if ($extraUsb) {
        $usbDir = Join-Path $workDir 'ExtraApps'
        New-Item -ItemType Directory -Path $usbDir -Force | Out-Null
        $usbText = "USB(또는 이 ISO) 루트의 ExtraApps 폴더`r`n`r`n여기에 .exe / .msi 파일을 넣어 두면 윈도우 설치 후 첫 로그온에 자동으로 설치됩니다.`r`n(이미 윈도우가 설치된 PC라면 USB를 꽂고 바탕 화면의 '추가 프로그램 설치' 바로 가기를 실행하세요.)`r`n"
        [System.IO.File]::WriteAllText((Join-Path $usbDir '여기에_추가_설치파일_넣기.txt'), $usbText, $script:Utf8)
        Write-Log 'ISO 루트에 ExtraApps 폴더를 만들었습니다 (USB 나중 추가용)'
    }

    # network.ini 예시 파일 — USB 루트에 network.ini 로 두면 PC 마다 IP 만 바꿀 수 있다
    $netSample = Join-Path $stageDir 'network.ini.sample'
    if (Test-Path -LiteralPath $netSample) {
        Copy-Item -LiteralPath $netSample -Destination (Join-Path $workDir 'network.ini.sample') -Force
        Write-Log 'ISO 루트에 network.ini.sample 을 넣었습니다 (USB 루트에 network.ini 로 두면 PC 마다 IP 만 바꿀 수 있습니다).' 'Cyan'
    }

    $appsSize = (Get-ChildItem -LiteralPath $appsTarget -Recurse -File -Force -ErrorAction SilentlyContinue | Measure-Object -Property Length -Sum).Sum
    Write-Log ('ISO 에 들어간 설치 파일 용량: ' + (Format-Size ([int64]$appsSize))) 'Green'
    Write-Mark '##PERCENT|60'

    # -----------------------------------------------------------------------
    # 6. ISO 생성
    # -----------------------------------------------------------------------
    Set-Step 6 $totalSteps '부팅 가능한 새 ISO 생성 (oscdimg)' 65

    $bootBios = Join-Path $workDir 'boot\etfsboot.com'
    $bootUefi = Join-Path $workDir 'efi\microsoft\boot\efisys.bin'
    $hasBios = Test-Path -LiteralPath $bootBios
    $hasUefi = Test-Path -LiteralPath $bootUefi
    if (-not $hasUefi) { Stop-Build 'efi\microsoft\boot\efisys.bin 이 없어 UEFI 부팅 ISO 를 만들 수 없습니다.' }
    if ($hasBios) { Write-Log 'BIOS(UEFI-CSM) + UEFI 부팅을 모두 넣습니다.' }
    else { Write-Log 'UEFI 부팅만 넣습니다 (boot\etfsboot.com 없음 — Windows 11 ISO 는 정상).' }

    if (Test-Path -LiteralPath $outIso) {
        Write-Log ('기존 파일을 지우고 새로 만듭니다: ' + $outIso) 'Yellow'
        Remove-Item -LiteralPath $outIso -Force -ErrorAction SilentlyContinue
    }

    if ($hasBios) {
        $bootData = '-bootdata:2#p0,e,b{0}#pEF,e,b{1}' -f $bootBios, $bootUefi
    }
    else {
        $bootData = '-bootdata:1#pEF,e,b{0}' -f $bootUefi
    }
    $oscdimgArgs = @('-m', '-u2', '-udfver102', $bootData, ('-l' + $isoLabel), ('"{0}"' -f $workDir), ('"{0}"' -f $outIso))

    Write-Log 'oscdimg 를 실행합니다 (중복 파일 검사 생략 · 빠른 모드).'
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $oprocs = Start-Process -FilePath $oscdimg -ArgumentList $oscdimgArgs -Wait -PassThru -NoNewWindow
    $sw.Stop()
    Write-Log ('oscdimg 종료 코드: ' + $oprocs.ExitCode + ' / ' + [int]$sw.Elapsed.TotalMinutes + '분')
    if ($oprocs.ExitCode -ne 0) { Stop-Build ('ISO 생성에 실패했습니다 (oscdimg ' + $oprocs.ExitCode + '). build_log.txt 를 확인해 주세요.') }
    if (-not (Test-Path -LiteralPath $outIso)) { Stop-Build 'ISO 파일이 만들어지지 않았습니다.' }
    Write-Mark '##PERCENT|95'

    # -----------------------------------------------------------------------
    # 7. 검증
    # -----------------------------------------------------------------------
    Set-Step 7 $totalSteps '검증·마무리' 96

    $outItem = Get-Item -LiteralPath $outIso
    Write-Log ('완성: ' + $outItem.FullName + ' (' + (Format-Size $outItem.Length) + ')') 'Green'
    Write-Log 'SHA256 체크섬을 계산합니다.'
    $hash = Get-FileHash -LiteralPath $outIso -Algorithm SHA256
    $hashFile = $outIso + '.sha256.txt'
    [System.IO.File]::WriteAllText($hashFile, ($hash.Hash + '  ' + $outItem.Name + "`r`n"), (New-Object System.Text.UTF8Encoding($false)))
    Write-Log ('SHA256: ' + $hash.Hash)
    Write-Log ('체크섬 파일: ' + $hashFile)

    Write-Mark '##PERCENT|100'
    Write-Mark ('##DONE|' + $outItem.FullName)
    Write-Host ''
    Write-Host '  완료되었습니다.' -ForegroundColor Green
    Write-Host ('  ISO : ' + $outItem.FullName) -ForegroundColor Green
    Write-Host ('  크기: ' + (Format-Size $outItem.Length))
}
finally {
    if ($mounted) {
        try { Dismount-DiskImage -ImagePath $sourceIso -ErrorAction SilentlyContinue | Out-Null } catch { }
        Write-Log '원본 ISO 마운트를 해제했습니다.'
    }
}

if (-not $NoPrompt) {
    Write-Host ''
    try { Read-Host 'Enter 키를 누르면 창이 닫힙니다' | Out-Null } catch { }
}
exit 0
