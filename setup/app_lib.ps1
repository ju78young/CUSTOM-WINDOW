<#
  app_lib.ps1 - 커스텀 윈도우 공통 설치 도우미

  install_apps.ps1(기본 프로그램)과 extra_apps.ps1(추가 프로그램)이 함께 씁니다.
  이 파일은 직접 실행하는 것이 아니라 두 스크립트가 불러옵니다(dot-source).

  로그: C:\SetupLogs\install_apps.log
#>

$ErrorActionPreference = 'Continue'
$ProgressPreference = 'SilentlyContinue'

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

function Register-InteractiveRetry {
    param(
        [string]$Name,
        [string]$FilePath,
        [string]$Arguments = ''
    )
    if ([string]::IsNullOrWhiteSpace($FilePath)) { return $false }
    try {
        $key = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\RunOnce'
        if (-not (Test-Path -LiteralPath $key)) { New-Item -Path $key -Force -ErrorAction Stop | Out-Null }
        $safe = ($Name -replace '[^0-9A-Za-z가-힣]', '_')
        if ($safe.Length -gt 60) { $safe = $safe.Substring(0, 60) }
        $valueName = 'ZZSetup_' + $safe
        $command = '"' + $FilePath + '"'
        if (-not [string]::IsNullOrWhiteSpace($Arguments)) { $command = $command + ' ' + $Arguments }
        New-ItemProperty -Path $key -Name $valueName -Value $command -PropertyType String -Force -ErrorAction Stop | Out-Null
        Write-InstallLog ('  다음 로그온 때 설치 창을 다시 엽니다: ' + $command) 'Yellow'
        return $true
    }
    catch {
        Write-InstallLog ('  다시 열기 예약을 만들지 못했습니다: ' + $_.Exception.Message) 'Yellow'
        return $false
    }
}

function Invoke-AppInstall {
    param(
        [Parameter(Mandatory = $true)][string]$Name,
        [string]$FilePath = '',
        [string[]]$VerifyPaths = @(),
        [string]$VerifyDisplayName = '',
        [string]$Arguments = '',
        [string[]]$FallbackArguments = @(),
        [int]$TimeoutMinutes = 20,
        [string]$WorkDir = '',
        [switch]$SkipIfPresent,
        [switch]$AllowGenericAttempts,
        [switch]$NoInteractiveRetry
    )

    $result = [pscustomobject]@{
        Name   = $Name
        Status = 'Failed'
        Detail = ''
    }

    Write-InstallLog ''
    Write-InstallLog ('▶ ' + $Name) 'Cyan'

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
    $isMsi = $false

    if ($kind -eq 'msi') {
        $isMsi = $true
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
    $workDir = Split-Path -Parent $FilePath
    if (-not [string]::IsNullOrWhiteSpace($WorkDir) -and (Test-Path -LiteralPath $WorkDir)) { $workDir = $WorkDir }
    $lastCode = ''
    $succeeded = $false

    foreach ($argString in $attempts) {
        $sw = [System.Diagnostics.Stopwatch]::StartNew()
        Write-InstallLog ('  실행: ' + (Split-Path -Leaf $exePath) + ' ' + $argString)
        $code = $null
        $timedOut = $false

        try {
            if ([string]::IsNullOrWhiteSpace($argString)) {
                $proc = Start-Process -FilePath $exePath -WorkingDirectory $workDir -PassThru -ErrorAction Stop
            }
            else {
                $proc = Start-Process -FilePath $exePath -ArgumentList $argString -WorkingDirectory $workDir -PassThru -ErrorAction Stop
            }

            if (-not $proc.WaitForExit($TimeoutMinutes * 60 * 1000)) {
                $timedOut = $true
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
            Write-InstallLog '  제한 시간 안에 끝나지 않았습니다. (사용자 확인이 필요한 설치일 수 있습니다)' 'Yellow'
        }
    }

    if ($succeeded) {
        Write-InstallLog ('  ✔ ' + $Name + ' 완료') 'Green'
        $result.Status = 'Installed'
        $result.Detail = '종료 코드 ' + $lastCode
        return $result
    }

    Write-InstallLog ('  ✖ ' + $Name + ' 자동 설치를 끝내지 못했습니다. (마지막 종료 코드 ' + $lastCode + ')') 'Yellow'
    $result.Detail = '종료 코드 ' + $lastCode

    if (-not $NoInteractiveRetry) {
        $retryArgs = ''
        if ($isMsi) { $retryArgs = '/i "' + $FilePath + '"' }
        [void](Register-InteractiveRetry -Name $Name -FilePath $exePath -Arguments $retryArgs)
    }

    return $result
}

# ---------------------------------------------------------------------------
# 추가 설치 파일 찾기 (ISO 안 + USB 루트의 ExtraApps / 추가설치 폴더)
# ---------------------------------------------------------------------------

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
        [int]$TimeoutMinutes = 30
    )

    $summary = [pscustomobject]@{
        Total     = 0
        Installed = 0
        Skipped   = 0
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
        $recordKey = ($f.Name.ToLowerInvariant() + '|' + $f.Length)
        if ($already.ContainsKey($recordKey)) {
            Write-InstallLog ('  [이미 설치함] ' + $f.Name) 'DarkGray'
            $summary.Skipped = $summary.Skipped + 1
            continue
        }

        $r = Invoke-AppInstall -Name ('추가: ' + $f.BaseName) -FilePath $f.FullName -AllowGenericAttempts -TimeoutMinutes $TimeoutMinutes

        switch ($r.Status) {
            'Installed' {
                $summary.Installed = $summary.Installed + 1
                try { Add-Content -LiteralPath $recordPath -Value $recordKey -Encoding UTF8 -ErrorAction SilentlyContinue } catch { }
            }
            'Skipped' { $summary.Skipped = $summary.Skipped + 1 }
            default { [void]$summary.Failed.Add($f.Name) }
        }
    }

    Write-InstallLog ''
    Write-InstallLog ('  추가 프로그램: 전체 ' + $summary.Total + '개 / 설치 ' + $summary.Installed + '개 / 실패 ' + $summary.Failed.Count + '개')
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

function Invoke-WingetInstall {
    param(
        [Parameter(Mandatory = $true)][string]$Name,
        [Parameter(Mandatory = $true)][string]$Id,
        [string]$Source = 'msstore',
        [int]$TimeoutMinutes = 30
    )

    $result = [pscustomobject]@{
        Name   = $Name
        Status = 'Failed'
        Detail = ''
    }

    Write-InstallLog ''
    Write-InstallLog ('▶ ' + $Name + ' (Store/winget: ' + $Id + ')') 'Cyan'

    $winget = Find-Winget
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
    foreach ($wingetArgs in $attempts) {
        Write-InstallLog ('  실행: winget ' + ($wingetArgs -join ' '))
        $sw = [System.Diagnostics.Stopwatch]::StartNew()
        $code = 'error'
        try {
            $proc = Start-Process -FilePath $winget -ArgumentList $wingetArgs -PassThru -NoNewWindow -ErrorAction Stop
            if (-not $proc.WaitForExit($TimeoutMinutes * 60 * 1000)) {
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
            Write-InstallLog ('  ✔ ' + $Name + ' 설치 완료') 'Green'
            $result.Status = 'Installed'
            $result.Detail = 'winget'
            return $result
        }
        Start-Sleep -Seconds 15
    }

    Write-InstallLog ('  ✖ ' + $Name + ' 자동 설치 실패 (마지막 종료 코드 ' + $lastCode + ')') 'Yellow'
    Write-InstallLog ('    인터넷 연결을 확인하거나 Microsoft Store 에서 직접 설치해 주세요.') 'Yellow'
    $result.Detail = 'winget ' + $lastCode
    return $result
}
