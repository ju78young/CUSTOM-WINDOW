<#
  app_lib.ps1 - 커스텀 윈도우 공통 설치 도우미

  install_apps.ps1(기본 프로그램)과 extra_apps.ps1(추가 프로그램)이 함께 씁니다.
  이 파일은 직접 실행하는 것이 아니라 두 스크립트가 불러옵니다(dot-source).

  로그: C:\SetupLogs\install_apps.log
#>

$ErrorActionPreference = 'Continue'
$ProgressPreference = 'SilentlyContinue'

# winget 확인 결과 (Register-WingetPackage 가 한 번만 확인하도록 기억)
$script:WingetChecked = $false
$script:WingetPath = $null

# ---------------------------------------------------------------------------
# 로그
# ---------------------------------------------------------------------------

function Get-InstallLogPath {
    $dir = 'C:\SetupLogs'
    if (-not (Test-Path -LiteralPath $dir)) {
        New-Item -ItemType Directory -Path $dir -Force -ErrorAction SilentlyContinue | Out-Null
    }
    return (Join-Path $dir 'install_apps.log')
}

function Write-InstallLog {
    param(
        [string]$Text = '',
        [string]$Color = 'Gray'
    )
    $line = '{0}  {1}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $Text
    try {
        Add-Content -LiteralPath (Get-InstallLogPath) -Value $line -Encoding UTF8 -ErrorAction SilentlyContinue
    }
    catch { }
    try { Write-Host $line -ForegroundColor $Color } catch { Write-Host $line }
}

function Write-InstallBanner {
    param([string]$Text)
    Write-Host ''
    Write-Host ('=' * 70) -ForegroundColor DarkCyan
    Write-Host ('  ' + $Text) -ForegroundColor Cyan
    Write-Host ('=' * 70) -ForegroundColor DarkCyan
    Write-InstallLog ''
    Write-InstallLog ('=' * 70)
    Write-InstallLog $Text
    Write-InstallLog ('=' * 70)
}

function Format-InstallSize {
    param([double]$Bytes)
    if ($Bytes -ge 1GB) { return ('{0:N1} GB' -f ($Bytes / 1GB)) }
    if ($Bytes -ge 1MB) { return ('{0:N0} MB' -f ($Bytes / 1MB)) }
    return ('{0:N0} KB' -f ($Bytes / 1KB))
}

# ---------------------------------------------------------------------------
# 설치 파일 찾기 / 설치 여부 확인
# ---------------------------------------------------------------------------

function Find-InstallerFile {
    param(
        [string]$AppDir,
        [string[]]$Patterns = @()
    )
    if ([string]::IsNullOrWhiteSpace($AppDir)) { return $null }
    if (-not (Test-Path -LiteralPath $AppDir)) { return $null }
    foreach ($pattern in $Patterns) {
        $hit = Get-ChildItem -LiteralPath $AppDir -Filter $pattern -File -Force -ErrorAction SilentlyContinue |
            Select-Object -First 1
        if ($hit) { return $hit }
    }
    return $null
}

function Get-UninstallEntry {
    param([string]$DisplayNamePattern)
    if ([string]::IsNullOrWhiteSpace($DisplayNamePattern)) { return $null }
    $roots = @(
        'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*',
        'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*',
        'HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*'
    )
    foreach ($root in $roots) {
        try {
            $hits = Get-ItemProperty -Path $root -ErrorAction SilentlyContinue |
                Where-Object { $_.DisplayName -and $_.DisplayName -match $DisplayNamePattern }
            if ($hits) { return ($hits | Select-Object -First 1) }
        }
        catch { }
    }
    return $null
}

function Test-InstallMarker {
    param(
        [string[]]$Paths = @(),
        [string]$DisplayNamePattern = ''
    )
    foreach ($p in $Paths) {
        if ([string]::IsNullOrWhiteSpace($p)) { continue }
        try { $expanded = [System.Environment]::ExpandEnvironmentVariables($p) } catch { $expanded = $p }
        if (Test-Path -LiteralPath $expanded) { return $true }
    }
    if (-not [string]::IsNullOrWhiteSpace($DisplayNamePattern)) {
        if (Get-UninstallEntry -DisplayNamePattern $DisplayNamePattern) { return $true }
    }
    return $false
}

# ---------------------------------------------------------------------------
# 설치 파일 종류 판별 (Inno Setup / NSIS / MSI / 그 밖)
# ---------------------------------------------------------------------------

function Get-InstallerKind {
    param([string]$Path)

    if ([string]::IsNullOrWhiteSpace($Path)) { return 'unknown' }
    $ext = [System.IO.Path]::GetExtension($Path).ToLowerInvariant()
    if ($ext -eq '.msi') { return 'msi' }
    if ($ext -ne '.exe') { return 'unknown' }

    $text = ''
    try {
        $fs = [System.IO.File]::Open($Path, [System.IO.FileMode]::Open, [System.IO.FileAccess]::Read, [System.IO.FileShare]::ReadWrite)
        try {
            $length = [int][Math]::Min([int64]8388608, $fs.Length)
            $buffer = New-Object 'byte[]' $length
            $read = $fs.Read($buffer, 0, $length)
            if ($read -gt 0) { $text = [System.Text.Encoding]::ASCII.GetString($buffer, 0, $read) }
        }
        finally { $fs.Dispose() }
    }
    catch { $text = '' }

    if ($text -match 'Inno Setup') { return 'inno' }
    if ($text -match 'Nullsoft') { return 'nsis' }
    return 'unknown'
}

# ---------------------------------------------------------------------------
# 설치 실행
# ---------------------------------------------------------------------------

function Get-ManualInstallDir {
    # 바탕 화면의 "직접 설치" 폴더 (없으면 만든다)
    $candidates = @()
    try { $userDesktop = [System.Environment]::GetFolderPath('Desktop') } catch { $userDesktop = '' }
    if (-not [string]::IsNullOrWhiteSpace($userDesktop)) { $candidates += (Join-Path $userDesktop '직접 설치') }
    $candidates += 'C:\Users\Public\Desktop\직접 설치'
    foreach ($dir in $candidates) {
        try {
            if (-not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Path $dir -Force -ErrorAction Stop | Out-Null }
            if (Test-Path -LiteralPath $dir) { return $dir }
        }
        catch { }
    }
    $fallback = 'C:\Setup\직접 설치'
    if (-not (Test-Path -LiteralPath $fallback)) { New-Item -ItemType Directory -Path $fallback -Force -ErrorAction SilentlyContinue | Out-Null }
    return $fallback
}

function Copy-InstallerForManual {
    # 바탕 화면 "직접 설치" 폴더로 설치 파일만 복사한다 (사용자가 직접 실행)
    param(
        [string]$Name,
        [string]$FilePath
    )

    $result = [pscustomobject]@{
        Name    = $Name
        Status  = 'Manual'
        Detail  = ''
        Seconds = $null
    }

    Write-InstallLog ''
    Write-InstallLog ('▶ ' + $Name + ' (직접 설치)') 'Cyan'

    if ([string]::IsNullOrWhiteSpace($FilePath) -or -not (Test-Path -LiteralPath $FilePath)) {
        Write-InstallLog ('  설치 파일을 찾지 못했습니다: ' + $FilePath) 'Yellow'
        $result.Status = 'Failed'
        $result.Detail = '설치 파일 없음'
        return $result
    }

    try {
        $dir = Get-ManualInstallDir
        $item = Get-Item -LiteralPath $FilePath -ErrorAction Stop
        $dest = Join-Path $dir $item.Name
        if ($item.PSIsContainer) {
            Copy-Item -LiteralPath $item.FullName -Destination $dest -Recurse -Force -ErrorAction Stop
        }
        else {
            Copy-Item -LiteralPath $item.FullName -Destination $dest -Force -ErrorAction Stop
        }
        Write-InstallLog ('  복사: ' + $item.Name + ' → ' + $dir) 'Green'
        $result.Detail = '직접 설치 폴더'
    }
    catch {
        Write-InstallLog ('  복사하지 못했습니다: ' + $_.Exception.Message) 'Yellow'
        $result.Status = 'Failed'
        $result.Detail = '복사 실패'
    }
    return $result
}

function Move-FailedInstallerToManual {
    # 자동 설치가 끝나지 않은 파일을 "직접 설치" 폴더로 옮긴다 (사용자가 마저 설치)
    param([string]$Name, [string]$FilePath)
    if ([string]::IsNullOrWhiteSpace($FilePath) -or -not (Test-Path -LiteralPath $FilePath)) { return $false }
    try {
        $dir = Get-ManualInstallDir
        $item = Get-Item -LiteralPath $FilePath -ErrorAction Stop
        $dest = Join-Path $dir $item.Name
        if (Test-Path -LiteralPath $dest) {
            $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
            $dest = Join-Path $dir ($item.BaseName + '_' + $stamp + $item.Extension)
        }
        try { Move-Item -LiteralPath $item.FullName -Destination $dest -Force -ErrorAction Stop }
        catch { Copy-Item -LiteralPath $item.FullName -Destination $dest -Force -ErrorAction Stop }
        Write-InstallLog ('  → "직접 설치" 폴더로 옮겼습니다: ' + $dest) 'Cyan'
        return $true
    }
    catch {
        Write-InstallLog ('  "직접 설치" 폴더로 옮기지 못했습니다: ' + $_.Exception.Message) 'Yellow'
        return $false
    }
}

function Show-ManualInstallFolder {
    # "직접 설치" 폴더에 파일이 있으면 탐색기로 연다.
    # 자동 재부팅을 켠 경우에는 재부팅 뒤 첫 로그온 때 한 번만 연다.
    # 폴더가 없거나 비어 있으면 아무 것도 하지 않는다 (빈 폴더를 만들지 않음).
    param([bool]$AutoReboot = $false)
    try {
        $dir = ''
        $files = @()
        $candidates = @()
        try { $userDesktop = [System.Environment]::GetFolderPath('Desktop') } catch { $userDesktop = '' }
        if (-not [string]::IsNullOrWhiteSpace($userDesktop)) { $candidates += (Join-Path $userDesktop '직접 설치') }
        $candidates += 'C:\Users\Public\Desktop\직접 설치'
        $candidates += 'C:\Setup\직접 설치'
        foreach ($c in $candidates) {
            if (-not (Test-Path -LiteralPath $c)) { continue }
            $found = @(Get-ChildItem -LiteralPath $c -File -Force -ErrorAction SilentlyContinue |
                Where-Object { $_.Extension -ieq '.exe' -or $_.Extension -ieq '.msi' })
            if ($found.Count -gt 0) { $dir = $c; $files = $found; break }
        }
        if ([string]::IsNullOrWhiteSpace($dir)) { return }
        Write-InstallLog ('직접 설치할 파일 ' + $files.Count + '개 — ' + $dir) 'Cyan'
        foreach ($f in $files) { Write-InstallLog ('    - ' + $f.Name) }

        if ($AutoReboot) {
            $key = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\RunOnce'
            try {
                if (-not (Test-Path -LiteralPath $key)) { New-Item -Path $key -Force -ErrorAction Stop | Out-Null }
                $command = 'explorer.exe "' + $dir + '"'
                New-ItemProperty -Path $key -Name 'ZZManualInstall' -Value $command -PropertyType String -Force -ErrorAction Stop | Out-Null
                Write-InstallLog '  재부팅 뒤 첫 로그온 때 이 폴더를 한 번 엽니다.' 'Cyan'
            }
            catch {
                Write-InstallLog ('  폴더를 자동으로 열도록 예약하지 못했습니다: ' + $_.Exception.Message) 'Yellow'
            }
        }
        else {
            try { Start-Process -FilePath 'explorer.exe' -ArgumentList ('"' + $dir + '"') -ErrorAction SilentlyContinue } catch { }
            Write-InstallLog '  탐색기로 이 폴더를 열었습니다.' 'Cyan'
        }
    }
    catch { }
}

function Get-KnownSilentArguments {
    # 파일 이름만 보고 무인 옵션을 아는 프로그램 (추가설치 폴더·USB 파일에 쓴다)
    param([string]$Path)
    $name = ''
    try { $name = [System.IO.Path]::GetFileName($Path) } catch { $name = [string]$Path }
    $low = $name.ToLowerInvariant()
    $table = @(
        @('7z', '/S'),
        @('npp.', '/S'),
        @('notepad', '/S'),
        @('vlc', '/S'),
        @('potplayer', '/S'),
        @('everything', '/S'),
        @('localsend', '/S'),
        @('handbrake', '/S'),
        @('qbittorrent', '/S'),
        @('bleachbit', '/S'),
        @('sharex', '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART'),
        @('powertoys', '/quiet /norestart'),
        @('imageglass', '/qn /norestart'),
        @('keepassxc', '/qn /norestart'),
        @('onlyoffice', '/VERYSILENT /NORESTART'),
        @('desktopeditors', '/VERYSILENT /NORESTART'),
        @('libreoffice', '/qn /norestart'),
        @('pdfarranger', '/qn /norestart'),
        @('pdfsam', '/qn /norestart'),
        @('gimp', '/VERYSILENT /NORESTART'),
        @('pinta', '/S'),
        @('googlechromestandaloneenterprise', '/silent /install'),
        @('chrome', '/silent /install')
    )
    foreach ($row in $table) {
        if ($low.Contains($row[0])) { return $row[1] }
    }
    return ''
}

function Invoke-AppInstall {
    param(
        [Parameter(Mandatory = $true)][string]$Name,
        [string]$FilePath = '',
        [string[]]$VerifyPaths = @(),
        [string]$VerifyDisplayName = '',
        [string]$Arguments = '',
        [string[]]$FallbackArguments = @(),
        [int]$TimeoutMinutes = 10,
        [string]$WorkingDirectory = '',
        [switch]$SkipIfPresent,
        [switch]$AllowGenericAttempts,
        [switch]$SkipManualCopy
    )

    $result = [pscustomobject]@{
        Name    = $Name
        Status  = 'Failed'
        Detail  = ''
        Seconds = $null
    }

    Write-InstallLog ''
    Write-InstallLog ('▶ ' + $Name) 'Cyan'
    $totalWatch = [System.Diagnostics.Stopwatch]::StartNew()

    if ($SkipIfPresent) {
        if (Test-InstallMarker -Paths $VerifyPaths -DisplayNamePattern $VerifyDisplayName) {
            Write-InstallLog '  이미 설치되어 있어 건너뜁니다.' 'DarkGray'
            $result.Status = 'Skipped'
            $result.Detail = '이미 설치됨'
            return $result
        }
    }

    if ([string]::IsNullOrWhiteSpace($FilePath) -or -not (Test-Path -LiteralPath $FilePath)) {
        Write-InstallLog ('  설치 파일을 찾지 못했습니다: ' + $FilePath) 'Yellow'
        $result.Detail = '설치 파일 없음'
        return $result
    }

    # 압축을 풀어 둔 파일에 붙은 "인터넷에서 받은 파일" 표시를 지웁니다.
    try { Unblock-File -LiteralPath $FilePath -ErrorAction SilentlyContinue } catch { }

    $kind = Get-InstallerKind -Path $FilePath
    Write-InstallLog ('  종류: ' + $kind + ' / 파일: ' + (Split-Path -Leaf $FilePath))

    if ($kind -eq 'inno') {
        Write-InstallLog '  Inno Setup 설치 파일로 보여 전용 무인 옵션을 씁니다.'
    }
    elseif ($kind -eq 'nsis') {
        Write-InstallLog '  NSIS 설치 파일로 보여 전용 무인 옵션을 씁니다.'
    }

    # 시도할 명령 목록 만들기
    $attempts = New-Object System.Collections.ArrayList
    $exePath = $FilePath

    if ($kind -eq 'msi') {
        $exePath = Join-Path $env:SystemRoot 'System32\msiexec.exe'
        [void]$attempts.Add(('/i "' + $FilePath + '" /qn /norestart'))
        [void]$attempts.Add(('/i "' + $FilePath + '" /qb /norestart'))
    }
    else {
        if (-not [string]::IsNullOrWhiteSpace($Arguments)) {
            [void]$attempts.Add($Arguments)
        }
        else {
            if ($kind -eq 'inno') { [void]$attempts.Add('/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP-') }
            elseif ($kind -eq 'nsis') { [void]$attempts.Add('/S') }
            else { [void]$attempts.Add('/silent') }
        }

        foreach ($fallback in $FallbackArguments) {
            if (-not [string]::IsNullOrWhiteSpace($fallback) -and -not ($attempts -contains $fallback)) {
                [void]$attempts.Add($fallback)
            }
        }

        if ($AllowGenericAttempts) {
            foreach ($generic in @('/silent', '/quiet', '/S')) {
                if (-not ($attempts -contains $generic)) { [void]$attempts.Add($generic) }
            }
        }
    }

    $okCodes = @(0, 3010, 1641, 2359302, 1707)
    $runDir = Split-Path -Parent $FilePath
    if (-not [string]::IsNullOrWhiteSpace($WorkingDirectory) -and (Test-Path -LiteralPath $WorkingDirectory)) {
        $runDir = $WorkingDirectory
    }
    $lastCode = ''
    $succeeded = $false
    $timedOut = $false

    foreach ($argString in $attempts) {
        $sw = [System.Diagnostics.Stopwatch]::StartNew()
        Write-InstallLog ('  실행: ' + (Split-Path -Leaf $exePath) + ' ' + $argString)
        $code = $null
        $timedOut = $false

        try {
            if ([string]::IsNullOrWhiteSpace($argString)) {
                $proc = Start-Process -FilePath $exePath -WorkingDirectory $runDir -PassThru -ErrorAction Stop
            }
            else {
                $proc = Start-Process -FilePath $exePath -ArgumentList $argString -WorkingDirectory $runDir -PassThru -ErrorAction Stop
            }
            # 종료 코드를 읽으려면 프로세스 핸들을 붙잡고 있어야 한다 (없으면 $proc.ExitCode 가 비어 나온다)
            if ($proc) { $null = $proc.Handle }

            if (-not $proc.WaitForExit($TimeoutMinutes * 60 * 1000)) {
                $timedOut = $true
                # 자식 프로세스까지 함께 끝낸다 (설치 프로그램이 띄운 msiexec 등이 남지 않게)
                try { taskkill.exe /PID $proc.Id /T /F | Out-Null } catch { }
                try { $proc.Kill() } catch { }
                $code = 'timeout'
            }
            else {
                try { $code = $proc.ExitCode } catch { $code = 'unknown' }
            }
        }
        catch {
            Write-InstallLog ('  실행에 실패했습니다: ' + $_.Exception.Message) 'Red'
            $code = 'error'
        }

        $sw.Stop()
        $seconds = [int]$sw.Elapsed.TotalSeconds
        Write-InstallLog ('  종료 코드: ' + $code + ' / ' + $seconds + '초')
        $lastCode = $code

        $codeOk = $false
        if ($code -is [int] -and ($okCodes -contains $code)) { $codeOk = $true }

        $markerOk = $true
        if (-not [string]::IsNullOrWhiteSpace($VerifyDisplayName) -or ($VerifyPaths -and $VerifyPaths.Count -gt 0)) {
            Start-Sleep -Seconds 2
            $markerOk = Test-InstallMarker -Paths $VerifyPaths -DisplayNamePattern $VerifyDisplayName
            Write-InstallLog ('  설치 확인: ' + $markerOk)
        }

        if ($codeOk -and $markerOk) { $succeeded = $true; break }

        if ($timedOut) {
            Write-InstallLog ('  ' + $TimeoutMinutes + '분 안에 끝나지 않아 중단했습니다. 다른 옵션으로 다시 시도하지 않습니다.') 'Yellow'
            break
        }
    }

    $totalWatch.Stop()
    $result.Seconds = [int]$totalWatch.Elapsed.TotalSeconds

    if ($succeeded) {
        Write-InstallLog ('  ✔ ' + $Name + ' 완료 (' + $result.Seconds + '초)') 'Green'
        $result.Status = 'Installed'
        $result.Detail = '종료 코드 ' + $lastCode
        return $result
    }

    Write-InstallLog ('  ✖ ' + $Name + ' 자동 설치를 끝내지 못했습니다. (마지막 종료 코드 ' + $lastCode + ' / ' + $result.Seconds + '초)') 'Yellow'
    $result.Detail = '종료 코드 ' + $lastCode

    if (-not $SkipManualCopy) {
        [void](Move-FailedInstallerToManual -Name $Name -FilePath $FilePath)
    }

    return $result
}

# ---------------------------------------------------------------------------
# 추가 설치 파일 찾기 (ISO 안 + USB 루트의 ExtraApps / 추가설치 폴더)
# ---------------------------------------------------------------------------

function Find-ExtraAppsFolder {
    # USB(또는 다른 드라이브) 맨 위의 ExtraApps / 추가설치 폴더를 찾는다 (Ventoy USB 판)
    param([string]$Default = '')
    $folderNames = @('ExtraApps', '추가설치')
    $volumes = @()
    try {
        $volumes = Get-CimInstance -ClassName Win32_LogicalDisk -ErrorAction Stop |
            Where-Object { $_.DriveType -eq 2 -or $_.DriveType -eq 3 }
    }
    catch { $volumes = @() }
    foreach ($vol in $volumes) {
        foreach ($folderName in $folderNames) {
            $candidate = $vol.DeviceID + '\' + $folderName
            if (Test-Path -LiteralPath $candidate) { return $candidate }
        }
    }
    return $Default
}

function Get-ExtraAppFiles {
    param([string]$PrimaryDir = 'C:\Setup\Apps\Extra')

    $dirs = New-Object System.Collections.ArrayList
    $seenDirs = @{}

    $addDir = {
        param($p)
        if ([string]::IsNullOrWhiteSpace($p)) { return }
        if (-not (Test-Path -LiteralPath $p)) { return }
        $full = (Resolve-Path -LiteralPath $p -ErrorAction SilentlyContinue)
        if (-not $full) { return }
        $key = $full.Path.ToLowerInvariant()
        if (-not $seenDirs.ContainsKey($key)) {
            $seenDirs[$key] = $true
            [void]$dirs.Add($full.Path)
        }
    }

    if (-not [string]::IsNullOrWhiteSpace($PrimaryDir)) { & $addDir $PrimaryDir }

    $folderNames = @('ExtraApps', '추가설치')
    $volumes = @()
    try {
        $volumes = Get-CimInstance -ClassName Win32_LogicalDisk -ErrorAction Stop |
            Where-Object { $_.DriveType -eq 2 -or $_.DriveType -eq 3 }
    }
    catch {
        $volumes = @()
    }

    foreach ($vol in $volumes) {
        foreach ($folderName in $folderNames) {
            $candidate = $vol.DeviceID + '\' + $folderName
            & $addDir $candidate
        }
    }

    Write-InstallLog ('  추가 설치 파일을 찾은 폴더: ' + $dirs.Count + '개')
    foreach ($d in $dirs) { Write-InstallLog ('    - ' + $d) }

    $files = New-Object System.Collections.ArrayList
    $seenFiles = @{}
    foreach ($d in $dirs) {
        $found = @(Get-ChildItem -LiteralPath $d -File -Recurse -Force -ErrorAction SilentlyContinue |
            Where-Object { $_.Extension -ieq '.exe' -or $_.Extension -ieq '.msi' } |
            Sort-Object FullName)
        foreach ($f in $found) {
            $key = ($f.Name.ToLowerInvariant() + '|' + $f.Length)
            if ($seenFiles.ContainsKey($key)) { continue }
            $seenFiles[$key] = $true
            [void]$files.Add($f)
        }
    }
    return $files
}

function Get-ExtraInstallRecordPath {
    $dir = 'C:\SetupLogs'
    if (-not (Test-Path -LiteralPath $dir)) {
        New-Item -ItemType Directory -Path $dir -Force -ErrorAction SilentlyContinue | Out-Null
    }
    return (Join-Path $dir 'installed_extra_apps.txt')
}

function Invoke-ExtraApps {
    param(
        [string]$ExtraDir = 'C:\Setup\Apps\Extra',
        [int]$TimeoutMinutes = 10,
        [string[]]$SkipNames = @()
    )

    $summary = [pscustomobject]@{
        Total     = 0
        Installed = 0
        Skipped   = 0
        Manual    = New-Object System.Collections.ArrayList
        Failed    = New-Object System.Collections.ArrayList
    }

    Write-InstallBanner '추가 프로그램 자동 설치'

    $recordPath = Get-ExtraInstallRecordPath
    $already = @{}
    if (Test-Path -LiteralPath $recordPath) {
        foreach ($line in @(Get-Content -LiteralPath $recordPath -Encoding UTF8 -ErrorAction SilentlyContinue)) {
            if (-not [string]::IsNullOrWhiteSpace($line)) { $already[$line.Trim()] = $true }
        }
    }

    $files = @(Get-ExtraAppFiles -PrimaryDir $ExtraDir)
    $summary.Total = $files.Count

    if ($files.Count -eq 0) {
        Write-InstallLog '  추가로 설치할 파일이 없습니다. (정상)' 'DarkGray'
        return $summary
    }

    foreach ($f in $files) {
        if ($SkipNames -and ($SkipNames -contains $f.Name)) {
            Write-InstallLog ('  [이미 설치함] ' + $f.Name) 'DarkGray'
            $summary.Skipped = $summary.Skipped + 1
            continue
        }
        $recordKey = ($f.Name.ToLowerInvariant() + '|' + $f.Length)
        if ($already.ContainsKey($recordKey)) {
            Write-InstallLog ('  [이미 설치함] ' + $f.Name) 'DarkGray'
            $summary.Skipped = $summary.Skipped + 1
            continue
        }

        $kind = Get-InstallerKind -Path $f.FullName
        $knownArgs = Get-KnownSilentArguments -Path $f.FullName
        $minutes = 10
        if ($f.Length -ge 157286400) { $minutes = 20 }
        if ($minutes -lt $TimeoutMinutes) { $minutes = $TimeoutMinutes }

        if ($kind -eq 'msi' -or $kind -eq 'inno' -or $kind -eq 'nsis' -or -not [string]::IsNullOrWhiteSpace($knownArgs)) {
            # 종류를 알거나 무인 옵션을 아는 파일만 자동 설치한다
            $r = Invoke-AppInstall -Name ('추가: ' + $f.BaseName) -FilePath $f.FullName -Arguments $knownArgs -TimeoutMinutes $minutes
        }
        else {
            # 알 수 없는 방식 — 옵션을 바꿔 가며 시험하지 않고 "직접 설치" 폴더로 복사한다
            Write-InstallLog ('  종류를 알 수 없어 직접 설치로 둡니다: ' + $f.Name) 'Yellow'
            $r = Copy-InstallerForManual -Name ('추가: ' + $f.BaseName) -FilePath $f.FullName
        }

        switch ($r.Status) {
            'Installed' {
                $summary.Installed = $summary.Installed + 1
                try { Add-Content -LiteralPath $recordPath -Value $recordKey -Encoding UTF8 -ErrorAction SilentlyContinue } catch { }
            }
            'Skipped' { $summary.Skipped = $summary.Skipped + 1 }
            'Manual' {
                [void]$summary.Manual.Add($f.Name)
                try { Add-Content -LiteralPath $recordPath -Value $recordKey -Encoding UTF8 -ErrorAction SilentlyContinue } catch { }
            }
            default { [void]$summary.Failed.Add($f.Name) }
        }
    }

    Write-InstallLog ''
    Write-InstallLog ('  추가 프로그램: 전체 ' + $summary.Total + '개 / 설치 ' + $summary.Installed + '개 / 직접 설치 ' + $summary.Manual.Count + '개 / 실패 ' + $summary.Failed.Count + '개')
    return $summary
}

# ---------------------------------------------------------------------------
# 바로 가기 만들기
# ---------------------------------------------------------------------------

function New-InstallShortcut {
    param(
        [string]$LinkName,
        [string]$TargetScript,
        [string]$Description = ''
    )
    $desktop = 'C:\Users\Public\Desktop'
    if (-not (Test-Path -LiteralPath $desktop)) {
        $desktop = [System.Environment]::GetFolderPath('CommonDesktopDirectory')
    }
    if (-not (Test-Path -LiteralPath $desktop)) { return $false }
    $linkPath = Join-Path $desktop $LinkName
    try {
        $shell = New-Object -ComObject WScript.Shell
        $link = $shell.CreateShortcut($linkPath)
        $link.TargetPath = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"
        $link.Arguments = '-NoProfile -ExecutionPolicy Bypass -File "' + $TargetScript + '"'
        $link.WorkingDirectory = 'C:\Setup'
        $link.Description = $Description
        $link.IconLocation = "$env:SystemRoot\System32\shell32.dll,21"
        $link.Save()
        return $true
    }
    catch {
        Write-InstallLog ('  바로가기를 만들지 못했습니다(' + $LinkName + '): ' + $_.Exception.Message) 'Yellow'
        return $false
    }
}

function Remove-InstallShortcut {
    param([string]$LinkName)
    $desktop = 'C:\Users\Public\Desktop'
    if (-not (Test-Path -LiteralPath $desktop)) {
        $desktop = [System.Environment]::GetFolderPath('CommonDesktopDirectory')
    }
    if (-not (Test-Path -LiteralPath $desktop)) { return }
    $linkPath = Join-Path $desktop $LinkName
    if (Test-Path -LiteralPath $linkPath) {
        try { Remove-Item -LiteralPath $linkPath -Force -ErrorAction SilentlyContinue } catch { }
    }
}

# ---------------------------------------------------------------------------
# 설치 없이 쓰는 프로그램 (예: Rufus) — Apps\Tools 의 파일을 C:\Tools 로 복사
# ---------------------------------------------------------------------------

function Invoke-PortableCopy {
    param(
        [string]$AppsDir = 'C:\Setup\Apps',
        [string]$ToolsDir = 'C:\Tools'
    )

    $results = New-Object System.Collections.ArrayList
    $sourceDir = Join-Path $AppsDir 'Tools'
    if (-not (Test-Path -LiteralPath $sourceDir)) { return $results }
    if (-not (Test-Path -LiteralPath $ToolsDir)) {
        New-Item -ItemType Directory -Path $ToolsDir -Force -ErrorAction SilentlyContinue | Out-Null
    }

    $files = @(Get-ChildItem -LiteralPath $sourceDir -File -Force -ErrorAction SilentlyContinue | Where-Object { $_.Extension -ieq '.exe' })
    foreach ($f in $files) {
        $dest = Join-Path $ToolsDir $f.Name
        try {
            Copy-Item -LiteralPath $f.FullName -Destination $dest -Force -ErrorAction Stop
            Write-InstallLog ('  [복사] ' + $f.Name + ' → ' + $ToolsDir) 'Green'
            [void]$results.Add($dest)
            try {
                $desktop = 'C:\Users\Public\Desktop'
                if (-not (Test-Path -LiteralPath $desktop)) { $desktop = [System.Environment]::GetFolderPath('CommonDesktopDirectory') }
                $shell = New-Object -ComObject WScript.Shell
                $link = $shell.CreateShortcut((Join-Path $desktop ($f.BaseName + '.lnk')))
                $link.TargetPath = $dest
                $link.WorkingDirectory = $ToolsDir
                $link.Save()
            }
            catch { }
        }
        catch { Write-InstallLog ('  [실패] ' + $f.Name + ' 복사: ' + $_.Exception.Message) 'Yellow' }
    }
    return $results
}

# ---------------------------------------------------------------------------
# Microsoft Store / winget 으로 설치 (iCloud 처럼 공식 설치 파일 대신 Store 판을 쓰는 앱)
# ---------------------------------------------------------------------------

function Find-Winget {
    $cmd = Get-Command 'winget.exe' -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $candidates = @(
        (Join-Path $env:LOCALAPPDATA 'Microsoft\WindowsApps\winget.exe'),
        (Join-Path $env:ProgramFiles 'WindowsApps\winget.exe')
    )
    foreach ($c in $candidates) {
        if ($c -and (Test-Path -LiteralPath $c)) { return $c }
    }
    return $null
}

function Register-WingetPackage {
    # 첫 로그온 직후에는 winget(Microsoft Store 설치 도우미)이 아직 없을 수 있다.
    # App Installer 패키지 등록을 요청하고, winget 이 생길 때까지 최대 5분 기다린다.
    # 한 번 확인한 결과는 기억해 두어 앱마다 5분씩 기다리지 않는다.
    param([int]$WaitSeconds = 300)

    if ($script:WingetChecked) { return $script:WingetPath }

    $found = Find-Winget
    if ($found) {
        $script:WingetChecked = $true
        $script:WingetPath = $found
        return $found
    }

    $deadline = (Get-Date).AddSeconds($WaitSeconds)
    $requested = $false
    while ((Get-Date) -lt $deadline) {
        if (-not $requested) {
            $requested = $true
            try {
                Add-AppxPackage -RegisterByFamilyName -MainPackage Microsoft.DesktopAppInstaller_8wekyb3d8bbwe -ErrorAction Stop
                Write-InstallLog '  Microsoft Store 설치 도우미(App Installer)에 등록을 요청했습니다.' 'Cyan'
            }
            catch {
                Write-InstallLog ('  App Installer 등록 요청을 하지 못했습니다: ' + $_.Exception.Message) 'DarkYellow'
            }
        }
        Start-Sleep -Seconds 10
        $found = Find-Winget
        if ($found) {
            $script:WingetChecked = $true
            $script:WingetPath = $found
            return $found
        }
    }
    $script:WingetChecked = $true
    $script:WingetPath = $null
    return $null
}

function Invoke-WingetInstall {
    param(
        [Parameter(Mandatory = $true)][string]$Name,
        [Parameter(Mandatory = $true)][string]$Id,
        [string]$Source = 'msstore',
        [int]$TimeoutMinutes = 10
    )

    $result = [pscustomobject]@{
        Name    = $Name
        Status  = 'Failed'
        Detail  = ''
        Seconds = $null
    }

    Write-InstallLog ''
    Write-InstallLog ('▶ ' + $Name + ' (Store/winget: ' + $Id + ')') 'Cyan'
    $totalWatch = [System.Diagnostics.Stopwatch]::StartNew()

    $winget = Register-WingetPackage
    if (-not $winget) {
        Write-InstallLog '  winget(Microsoft Store 설치 도우미)을 찾지 못했습니다.' 'Yellow'
        Write-InstallLog '  인터넷이 되는 PC 라면 Microsoft Store 에서 직접 설치해 주세요: ' 'Yellow'
        Write-InstallLog ('    ' + $Name) 'Yellow'
        $result.Detail = 'winget 없음'
        return $result
    }

    $okCodes = @(0)
    $attempts = @(
        @('install', '--id', $Id, '--source', $Source, '--accept-package-agreements', '--accept-source-agreements'),
        @('install', '--id', $Id, '--source', $Source, '--accept-package-agreements', '--accept-source-agreements', '--force')
    )

    $lastCode = ''
    $timedOut = $false
    foreach ($wingetArgs in $attempts) {
        Write-InstallLog ('  실행: winget ' + ($wingetArgs -join ' '))
        $sw = [System.Diagnostics.Stopwatch]::StartNew()
        $code = 'error'
        $timedOut = $false
        try {
            $proc = Start-Process -FilePath $winget -ArgumentList $wingetArgs -PassThru -NoNewWindow -ErrorAction Stop
            if ($proc) { $null = $proc.Handle }
            if (-not $proc.WaitForExit($TimeoutMinutes * 60 * 1000)) {
                $timedOut = $true
                try { taskkill.exe /PID $proc.Id /T /F | Out-Null } catch { }
                try { $proc.Kill() } catch { }
                $code = 'timeout'
            }
            else { $code = $proc.ExitCode }
        }
        catch {
            Write-InstallLog ('  실행 실패: ' + $_.Exception.Message) 'Red'
            $code = 'error'
        }
        $sw.Stop()
        Write-InstallLog ('  종료 코드: ' + $code + ' / ' + [int]$sw.Elapsed.TotalSeconds + '초')
        $lastCode = $code
        if ($code -is [int] -and ($okCodes -contains $code)) {
            $totalWatch.Stop()
            $result.Seconds = [int]$totalWatch.Elapsed.TotalSeconds
            Write-InstallLog ('  ✔ ' + $Name + ' 설치 완료 (' + $result.Seconds + '초)') 'Green'
            $result.Status = 'Installed'
            $result.Detail = 'winget'
            return $result
        }
        if ($timedOut) {
            Write-InstallLog '  제한 시간을 넘어 중단했습니다. 다른 옵션으로 다시 시도하지 않습니다.' 'Yellow'
            break
        }
        Start-Sleep -Seconds 15
    }

    $totalWatch.Stop()
    $result.Seconds = [int]$totalWatch.Elapsed.TotalSeconds
    Write-InstallLog ('  ✖ ' + $Name + ' 자동 설치 실패 (마지막 종료 코드 ' + $lastCode + ' / ' + $result.Seconds + '초)') 'Yellow'
    Write-InstallLog ('    인터넷 연결을 확인하거나 Microsoft Store 에서 직접 설치해 주세요.') 'Yellow'
    $result.Detail = 'winget ' + $lastCode
    return $result
}
