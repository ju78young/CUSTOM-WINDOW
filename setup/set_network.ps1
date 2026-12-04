<#
  set_network.ps1 — 첫 로그온에 유선 랜(이더넷) IPv4 주소를 network.ini 값으로 바꿉니다.
                     (윈도우 커스텀 GUI 빌더가 함께 넣었습니다)

  실행 순서 (autounattend.xml 의 FirstLogonCommands)
    1) set_network.ps1   ← 이 파일 (프로그램 설치보다 먼저)
    2) remove_bloat.ps1
    3) install_apps.ps1

  읽는 파일 (위에 있는 것이 먼저 — USB 루트 파일이 ISO 값보다 우선)
    1) <USB·다른 드라이브>:\network.ini
    2) C:\Setup\network.ini

  지키는 것
    · 유선 랜(802.3)만 대상으로 합니다. Wi-Fi·가상 어댑터는 건드리지 않습니다.
    · 어댑터 이름을 어느 한 이름으로 고정하지 않고, 랜선이 꽂힌(Status Up) 것을 먼저 고릅니다.
    · 기존 IPv4 주소와 기본 경로를 지운 뒤 적용합니다.
    · 적용에 실패하면 자동 IP(DHCP)로 되돌리고, 설치를 멈추지 않고 계속합니다(항상 exit 0).
    · 결과는 C:\SetupLogs\network.log 에 남기고, 바탕 화면에
      "네트워크 다시 설정" 바로 가기를 만듭니다.

  직접 실행
    바탕 화면의 "네트워크 다시 설정" 을 두 번 누르면 됩니다.
    (관리자 권한을 묻는 창이 뜨면 [예])
#>

[CmdletBinding()]
param(
    [switch]$Pause,
    [switch]$NoElevate
)

$ErrorActionPreference = 'Continue'
$ProgressPreference = 'SilentlyContinue'

$LogDir = 'C:\SetupLogs'
$LogFile = Join-Path $LogDir 'network.log'
try {
    if (-not (Test-Path -LiteralPath $LogDir)) { New-Item -ItemType Directory -Path $LogDir -Force | Out-Null }
}
catch { }

function Write-NetLog {
    param([string]$Text = '', [string]$Color = 'Gray')
    $line = '{0}  {1}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $Text
    try { Add-Content -LiteralPath $LogFile -Value $line -Encoding UTF8 -ErrorAction SilentlyContinue } catch { }
    try { Write-Host $line -ForegroundColor $Color } catch { Write-Host $line }
}

function Test-IsAdmin {
    try {
        $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
        $principal = New-Object Security.Principal.WindowsPrincipal($identity)
        return $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    }
    catch { return $false }
}

# 관리자 권한이 아니면 스스로 한 번 다시 열어 달라고 요청한다(바로 가기로 실행할 때).
# 첫 로그온에서는 이미 관리자 권한이라 이 부분을 지나간다.
if (-not (Test-IsAdmin) -and -not $NoElevate) {
    $argLine = '-NoProfile -ExecutionPolicy Bypass -File "' + $PSCommandPath + '"'
    if ($Pause) { $argLine = $argLine + ' -Pause' }
    Write-Host '관리자 권한으로 다시 엽니다. (권한을 묻는 창이 뜨면 [예])' -ForegroundColor Yellow
    try { Start-Process -FilePath 'powershell.exe' -ArgumentList $argLine -Verb RunAs -ErrorAction Stop }
    catch { Write-Host ('관리자 권한으로 열지 못했습니다: ' + $_.Exception.Message) -ForegroundColor Red }
    exit 0
}

# ---------------------------------------------------------------------------
# network.ini 읽기
# ---------------------------------------------------------------------------

function Read-NetworkIni {
    param([string]$Path)
    $map = @{}
    foreach ($line in @(Get-Content -LiteralPath $Path -Encoding UTF8 -ErrorAction SilentlyContinue)) {
        $t = $line.Trim()
        if ($t -eq '') { continue }
        if ($t.StartsWith('#') -or $t.StartsWith(';')) { continue }
        $i = $t.IndexOf('=')
        if ($i -lt 1) { continue }
        $key = $t.Substring(0, $i).Trim().ToUpperInvariant()
        $value = $t.Substring($i + 1).Trim()
        $map[$key] = $value
    }
    return $map
}

function Get-IniValue {
    param($Map, [string[]]$Keys, [string]$Default = '')
    foreach ($k in $Keys) {
        if ($Map.ContainsKey($k)) {
            $v = [string]$Map[$k]
            if (-not [string]::IsNullOrWhiteSpace($v)) { return $v.Trim() }
        }
    }
    return $Default
}

function Find-NetworkIni {
    param([string]$SetupDir)

    $candidates = New-Object System.Collections.ArrayList
    $systemDrive = $env:SystemDrive
    if ([string]::IsNullOrWhiteSpace($systemDrive)) { $systemDrive = 'C:' }

    try {
        foreach ($vol in @(Get-CimInstance -ClassName Win32_LogicalDisk -ErrorAction SilentlyContinue)) {
            if (-not $vol.DeviceID) { continue }
            if ($vol.DriveType -ne 2 -and $vol.DriveType -ne 3) { continue }   # USB(2) · 고정 디스크(3)만
            if ($vol.DeviceID -ieq $systemDrive) { continue }
            [void]$candidates.Add((Join-Path ($vol.DeviceID + '\') 'network.ini'))
        }
    }
    catch { }

    if (-not [string]::IsNullOrWhiteSpace($SetupDir)) {
        [void]$candidates.Add((Join-Path $SetupDir 'network.ini'))
    }

    foreach ($c in $candidates) {
        if ([string]::IsNullOrWhiteSpace($c)) { continue }
        if (Test-Path -LiteralPath $c) {
            Write-NetLog ('network.ini 를 찾았습니다: ' + $c)
            return $c
        }
    }
    return $null
}

# ---------------------------------------------------------------------------
# 주소 점검
# ---------------------------------------------------------------------------

function Test-IPv4 {
    param([string]$Text)
    $addr = $null
    if (-not [System.Net.IPAddress]::TryParse($Text, [ref]$addr)) { return $false }
    return ($addr.AddressFamily -eq [System.Net.Sockets.AddressFamily]::InterNetwork)
}

function Convert-MaskToPrefix {
    param([string]$Mask)
    if (-not (Test-IPv4 $Mask)) { return -1 }
    $bytes = ([System.Net.IPAddress]::Parse($Mask)).GetAddressBytes()
    $prefix = 0
    $zeroSeen = $false
    foreach ($b in $bytes) {
        $value = [int]$b
        for ($i = 7; $i -ge 0; $i--) {
            $bit = [int][math]::Floor($value / [math]::Pow(2, $i)) % 2
            if ($bit -eq 1) {
                if ($zeroSeen) { return -1 }
                $prefix = $prefix + 1
            }
            else { $zeroSeen = $true }
        }
    }
    if ($prefix -lt 1 -or $prefix -gt 32) { return -1 }
    return $prefix
}

function Test-SameSubnet {
    param([string]$Ip, [string]$Other, [int]$Prefix)
    if ($Prefix -lt 1 -or $Prefix -gt 32) { return $false }
    $a = ([System.Net.IPAddress]::Parse($Ip)).GetAddressBytes()
    $b = ([System.Net.IPAddress]::Parse($Other)).GetAddressBytes()
    $fullBytes = [int][math]::Floor($Prefix / 8)
    for ($i = 0; $i -lt $fullBytes; $i++) {
        if ([int]$a[$i] -ne [int]$b[$i]) { return $false }
    }
    $rest = $Prefix % 8
    if ($rest -gt 0) {
        $maskValue = 256 - [int][math]::Pow(2, (8 - $rest))
        if (([int]$a[$fullBytes] -band $maskValue) -ne ([int]$b[$fullBytes] -band $maskValue)) { return $false }
    }
    return $true
}

# ---------------------------------------------------------------------------
# 유선 랜 어댑터 고르기 (Wi-Fi·가상 어댑터 제외, 랜선 꽂힌 것 우선)
# ---------------------------------------------------------------------------

function Test-IsWiredPhysical {
    param($Adapter)
    if ($Adapter -eq $null) { return $false }
    $desc = [string]$Adapter.InterfaceDescription
    $name = [string]$Adapter.Name
    if ($desc -match '(?i)Hyper-V|VirtualBox|VMware|Loopback|TAP-|WAN Miniport|Wi-Fi Direct|Bluetooth|Npcap') { return $false }
    foreach ($c in @($Adapter.Caption, $Adapter.InterfaceName)) {
        if ([string]$c -match '(?i)Hyper-V|VirtualBox|VMware|Loopback|WAN Miniport|Wi-Fi Direct') { return $false }
    }

    $media = [string]$Adapter.PhysicalMediaType
    $medium = $Adapter.NdisPhysicalMedium
    if ($media -match '(?i)802\.11') { return $false }
    if ($medium -ne $null -and [int]$medium -eq 9) { return $false }        # 9 = 네이티브 802.11(Wi-Fi)
    if ($media -ne '' -and $media -notmatch '(?i)802\.3') { return $false }  # 유선은 802.3
    return $true
}

function Get-WiredAdapter {
    $all = @()
    try { $all = @(Get-NetAdapter -Physical -ErrorAction Stop) }
    catch {
        Write-NetLog ('네트워크 어댑터 목록을 읽지 못했습니다: ' + $_.Exception.Message) 'Yellow'
        return $null
    }

    Write-NetLog ('어댑터 ' + $all.Count + '개를 확인합니다.')
    $wired = @()
    foreach ($a in $all) {
        $ok = Test-IsWiredPhysical -Adapter $a
        $mark = '제외'
        if ($ok) { $mark = '후보'; $wired += $a }
        Write-NetLog ('  [{0}] {1} / {2} / 상태 {3} / 연결 {4}' -f $mark, $a.Name, $a.InterfaceDescription, $a.Status, $a.PhysicalMediaType)
    }

    if ($wired.Count -eq 0) { return $null }

    $upList = @($wired | Where-Object { $_.Status -eq 'Up' })
    if ($upList.Count -gt 0) {
        return ($upList | Sort-Object InterfaceIndex | Select-Object -First 1)
    }
    return ($wired | Sort-Object InterfaceIndex | Select-Object -First 1)
}

# ---------------------------------------------------------------------------
# 적용 · 되돌리기
# ---------------------------------------------------------------------------

function Clear-NetworkConfig {
    param([int]$InterfaceIndex)
    try { Remove-NetRoute -InterfaceIndex $InterfaceIndex -AddressFamily IPv4 -Confirm:$false -ErrorAction SilentlyContinue } catch { }
    try { Remove-NetIPAddress -InterfaceIndex $InterfaceIndex -AddressFamily IPv4 -Confirm:$false -ErrorAction SilentlyContinue } catch { }
}

function Reset-ToDhcp {
    param([int]$InterfaceIndex)
    Write-NetLog '  자동 IP(DHCP)로 되돌립니다.' 'Yellow'
    Clear-NetworkConfig -InterfaceIndex $InterfaceIndex
    try { Set-NetIPInterface -InterfaceIndex $InterfaceIndex -Dhcp Enabled -ErrorAction Stop } catch {
        Write-NetLog ('  DHCP 켜기 실패: ' + $_.Exception.Message) 'Yellow'
    }
    try { Set-DnsClientServerAddress -InterfaceIndex $InterfaceIndex -ResetServerAddresses -ErrorAction SilentlyContinue } catch { }
    try { ipconfig.exe /renew | Out-Null } catch { }
    Start-Sleep -Seconds 3
    try {
        $cfg = Get-NetIPConfiguration -InterfaceIndex $InterfaceIndex -ErrorAction SilentlyContinue
        if ($cfg) {
            foreach ($ip in @($cfg.IPv4Address)) {
                if ($ip) { Write-NetLog ('  현재 주소(자동): ' + $ip.IPAddress + '/' + $ip.PrefixLength) }
            }
        }
    }
    catch { }
}

function Set-StaticNetwork {
    param(
        [int]$InterfaceIndex,
        [string]$Ip,
        [int]$Prefix,
        [string]$Gateway,
        [string[]]$DnsServers
    )
    Write-NetLog '  기존 IPv4 주소·기본 경로를 정리합니다.'
    try { Set-NetIPInterface -InterfaceIndex $InterfaceIndex -Dhcp Disabled -ErrorAction Stop }
    catch { Write-NetLog ('  DHCP 끄기 실패(계속): ' + $_.Exception.Message) 'DarkYellow' }
    Clear-NetworkConfig -InterfaceIndex $InterfaceIndex

    Write-NetLog ('  주소 적용: ' + $Ip + '/' + $Prefix + ' 게이트웨이 ' + $Gateway)
    if ([string]::IsNullOrWhiteSpace($Gateway)) {
        New-NetIPAddress -InterfaceIndex $InterfaceIndex -IPAddress $Ip -PrefixLength $Prefix -ErrorAction Stop | Out-Null
    }
    else {
        New-NetIPAddress -InterfaceIndex $InterfaceIndex -IPAddress $Ip -PrefixLength $Prefix -DefaultGateway $Gateway -ErrorAction Stop | Out-Null
    }

    if ($DnsServers.Count -gt 0) {
        Write-NetLog ('  DNS 적용: ' + ($DnsServers -join ', '))
        Set-DnsClientServerAddress -InterfaceIndex $InterfaceIndex -ServerAddresses $DnsServers -ErrorAction Stop | Out-Null
    }
    Start-Sleep -Seconds 3
}

function Write-NetworkReport {
    param([int]$InterfaceIndex)
    try {
        Write-NetLog '  --- 현재 설정 ---'
        $cfg = Get-NetIPConfiguration -InterfaceIndex $InterfaceIndex -ErrorAction SilentlyContinue
        if ($cfg) {
            Write-NetLog ('  어댑터: ' + $cfg.InterfaceAlias + ' (인덱스 ' + $InterfaceIndex + ')')
            foreach ($ip in @($cfg.IPv4Address)) {
                if ($ip) { Write-NetLog ('  IP: ' + $ip.IPAddress + '/' + $ip.PrefixLength) }
            }
            if ($cfg.IPv4DefaultGateway) { Write-NetLog ('  게이트웨이: ' + $cfg.IPv4DefaultGateway.NextHop) }
            foreach ($d in @($cfg.DNSServer | Where-Object { $_.AddressFamily -eq 2 })) {
                foreach ($s in @($d.ServerAddresses)) { if ($s) { Write-NetLog ('  DNS: ' + $s) } }
            }
        }
    }
    catch { Write-NetLog ('  설정을 읽지 못했습니다: ' + $_.Exception.Message) 'DarkYellow' }
}

function Write-ConnectivityReport {
    param([string]$Gateway, [string[]]$DnsServers)
    if (-not [string]::IsNullOrWhiteSpace($Gateway)) {
        $pingOk = $false
        try { $pingOk = Test-Connection -ComputerName $Gateway -Count 2 -Quiet -ErrorAction Stop } catch { $pingOk = $false }
        if ($pingOk) { Write-NetLog ('  게이트웨이 응답: 확인됨 (' + $Gateway + ')') 'Green' }
        else { Write-NetLog ('  게이트웨이 응답: 없음 (' + $Gateway + ') — 랜선·공유기 주소를 확인해 주세요.') 'Yellow' }
    }

    $dnsOk = $false
    $dnsName = 'www.microsoft.com'
    try {
        $r = @(Resolve-DnsName -Name $dnsName -Type A -ErrorAction Stop -QuickTimeout)
        if ($r.Count -gt 0) { $dnsOk = $true }
    }
    catch {
        try {
            $h = [System.Net.Dns]::GetHostAddresses($dnsName)
            if ($h -and $h.Count -gt 0) { $dnsOk = $true }
        }
        catch { $dnsOk = $false }
    }
    if ($dnsOk) { Write-NetLog ('  DNS 확인: 성공 (' + $dnsName + ')') 'Green' }
    else { Write-NetLog ('  DNS 확인: 실패 (' + $dnsName + ') — DNS 주소나 인터넷 연결을 확인해 주세요.') 'Yellow' }
}

# ---------------------------------------------------------------------------
# 바탕 화면 바로 가기 "네트워크 다시 설정"
# ---------------------------------------------------------------------------

function New-NetworkShortcut {
    $desktop = 'C:\Users\Public\Desktop'
    if (-not (Test-Path -LiteralPath $desktop)) {
        try { $desktop = [System.Environment]::GetFolderPath('CommonDesktopDirectory') } catch { $desktop = '' }
    }
    if ([string]::IsNullOrWhiteSpace($desktop) -or -not (Test-Path -LiteralPath $desktop)) { return $false }
    $linkPath = Join-Path $desktop '네트워크 다시 설정.lnk'
    try {
        $shell = New-Object -ComObject WScript.Shell
        $link = $shell.CreateShortcut($linkPath)
        $link.TargetPath = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"
        $link.Arguments = '-NoProfile -ExecutionPolicy Bypass -File "' + $PSCommandPath + '" -Pause'
        $link.WorkingDirectory = $PSScriptRoot
        $link.Description = 'network.ini 값으로 유선 랜 IP 를 다시 설정합니다'
        $link.IconLocation = "$env:SystemRoot\System32\shell32.dll,20"
        $link.Save()
        Write-NetLog ('바탕 화면에 "네트워크 다시 설정" 바로 가기를 만들었습니다.') 'Green'
        return $true
    }
    catch {
        Write-NetLog ('바로 가기를 만들지 못했습니다: ' + $_.Exception.Message) 'DarkYellow'
        return $false
    }
}

# ---------------------------------------------------------------------------
# 실행
# ---------------------------------------------------------------------------

Write-NetLog ('===== 네트워크 설정 시작: ' + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'))
Write-NetLog ('컴퓨터: ' + $env:COMPUTERNAME + ' / 사용자: ' + $env:USERNAME)

$SetupDir = $PSScriptRoot
if ([string]::IsNullOrWhiteSpace($SetupDir)) { $SetupDir = 'C:\Setup' }

try {
    $iniPath = Find-NetworkIni -SetupDir $SetupDir
    if ([string]::IsNullOrWhiteSpace($iniPath)) {
        Write-NetLog 'network.ini 가 없습니다. 자동 IP 그대로 두고 넘어갑니다.'
        [void](New-NetworkShortcut)
        if ($Pause) { try { Read-Host 'Enter 키를 누르면 닫힙니다' | Out-Null } catch { } }
        exit 0
    }

    $conf = Read-NetworkIni -Path $iniPath
    $enabled = Get-IniValue -Map $conf -Keys @('ENABLED', 'USE', 'MANUAL') -Default '0'
    if ($enabled -notmatch '^(1|true|yes|on|y)$') {
        Write-NetLog ('ENABLED=' + $enabled + ' — 수동 IP 를 쓰지 않습니다. 그대로 둡니다.')
        [void](New-NetworkShortcut)
        if ($Pause) { try { Read-Host 'Enter 키를 누르면 닫힙니다' | Out-Null } catch { } }
        exit 0
    }

    $ip = Get-IniValue -Map $conf -Keys @('IP', 'IPADDRESS', 'IP_ADDRESS', 'ADDRESS')
    $mask = Get-IniValue -Map $conf -Keys @('MASK', 'SUBNET', 'SUBNETMASK', 'SUBNET_MASK') -Default '255.255.255.0'
    $gateway = Get-IniValue -Map $conf -Keys @('GATEWAY', 'GW', 'DEFAULTGATEWAY', 'DEFAULT_GATEWAY')
    $dns1 = Get-IniValue -Map $conf -Keys @('DNS1', 'DNS', 'DNS_PRIMARY', 'PRIMARYDNS')
    $dns2 = Get-IniValue -Map $conf -Keys @('DNS2', 'DNS_SECONDARY', 'SECONDARYDNS')

    $problems = New-Object System.Collections.ArrayList
    if (-not (Test-IPv4 $ip)) { [void]$problems.Add('IP 형식이 아닙니다: ' + $ip) }
    $prefix = Convert-MaskToPrefix -Mask $mask
    if ($prefix -lt 1) { [void]$problems.Add('서브넷 마스크 형식이 아닙니다: ' + $mask) }
    if (-not [string]::IsNullOrWhiteSpace($gateway)) {
        if (-not (Test-IPv4 $gateway)) { [void]$problems.Add('게이트웨이 형식이 아닙니다: ' + $gateway) }
        elseif ($prefix -ge 1 -and -not (Test-SameSubnet -Ip $ip -Other $gateway -Prefix $prefix)) {
            [void]$problems.Add('게이트웨이(' + $gateway + ')가 IP 대역과 다릅니다.')
        }
    }
    if (-not [string]::IsNullOrWhiteSpace($dns1) -and -not (Test-IPv4 $dns1)) { [void]$problems.Add('기본 DNS 형식이 아닙니다: ' + $dns1) }
    if (-not [string]::IsNullOrWhiteSpace($dns2) -and -not (Test-IPv4 $dns2)) { [void]$problems.Add('보조 DNS 형식이 아닙니다: ' + $dns2) }

    if ($problems.Count -gt 0) {
        foreach ($p in $problems) { Write-NetLog ('  [값 오류] ' + $p) 'Red' }
        Write-NetLog 'network.ini 값을 고친 뒤 바탕 화면의 "네트워크 다시 설정" 을 실행해 주세요.' 'Yellow'
        [void](New-NetworkShortcut)
        if ($Pause) { try { Read-Host 'Enter 키를 누르면 닫힙니다' | Out-Null } catch { } }
        exit 0
    }

    Write-NetLog ('적용할 값: ' + $ip + '/' + $prefix + ' / 게이트웨이 ' + $gateway + ' / DNS ' + $dns1 + ' ' + $dns2)

    $adapter = Get-WiredAdapter
    if ($adapter -eq $null) {
        Write-NetLog '유선 랜 어댑터를 찾지 못했습니다. (Wi-Fi·가상 어댑터는 건드리지 않습니다)' 'Yellow'
        [void](New-NetworkShortcut)
        if ($Pause) { try { Read-Host 'Enter 키를 누르면 닫힙니다' | Out-Null } catch { } }
        exit 0
    }

    $index = [int]$adapter.InterfaceIndex
    Write-NetLog ('대상 어댑터: ' + $adapter.Name + ' (인덱스 ' + $index + ', 상태 ' + $adapter.Status + ')') 'Cyan'

    $dnsServers = @()
    if (-not [string]::IsNullOrWhiteSpace($dns1)) { $dnsServers += $dns1 }
    if (-not [string]::IsNullOrWhiteSpace($dns2)) { $dnsServers += $dns2 }

    $applied = $false
    try {
        Set-StaticNetwork -InterfaceIndex $index -Ip $ip -Prefix $prefix -Gateway $gateway -DnsServers $dnsServers
        $applied = $true
    }
    catch {
        Write-NetLog ('주소 적용에 실패했습니다: ' + $_.Exception.Message) 'Red'
        $applied = $false
    }

    if ($applied) {
        Write-NetLog '고정 IP 를 적용했습니다.' 'Green'
        Write-NetworkReport -InterfaceIndex $index
        Write-ConnectivityReport -Gateway $gateway -DnsServers $dnsServers
    }
    else {
        Reset-ToDhcp -InterfaceIndex $index
        Write-NetLog '자동 IP 로 되돌렸습니다. 프로그램 설치는 그대로 계속합니다.' 'Yellow'
    }
}
catch {
    Write-NetLog ('예상하지 못한 오류: ' + $_.Exception.Message) 'Red'
}

[void](New-NetworkShortcut)
Write-NetLog '네트워크 설정을 마쳤습니다 (설치를 계속합니다).'
Write-NetLog ''

if ($Pause) {
    try { Read-Host 'Enter 키를 누르면 닫힙니다' | Out-Null } catch { }
}
exit 0
