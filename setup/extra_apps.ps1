<#
  extra_apps.ps1 - 추가 프로그램만 설치하는 스크립트

  쓰는 곳
    - install_apps.ps1 이 기본 프로그램을 설치한 뒤 마지막에 자동으로 부름
    - 바탕 화면의 "추가 프로그램 설치" 바로 가기 (USB 에 파일을 더 넣은 뒤)

  찾는 위치 (모든 드라이브 문자를 확인)
    - C:\Setup\Apps\Extra            (ISO 를 만들 때 넣은 추가설치 파일)
    - <각 드라이브>\ExtraApps\       (USB 루트. ISO 를 구운 뒤에 넣어도 됩니다)
    - <각 드라이브>\추가설치\

  설치 방식
    - .msi : msiexec /i "<파일>" /qn /norestart
    - .exe : Inno Setup  -> /VERYSILENT /SUPPRESSMSGBOXES /NORESTART
             NSIS        -> /S
             그 밖      -> /silent -> /quiet -> /S 순서로 시도
    - 자동 설치가 끝나지 않으면 다음 로그온 때 설치 창을 다시 열어
      사용자가 마저 클릭할 수 있게 합니다.
    - 결과는 C:\SetupLogs\install_apps.log 에 기록합니다.
#>

$SetupDir = $PSScriptRoot
if ([string]::IsNullOrWhiteSpace($SetupDir)) { $SetupDir = 'C:\Setup' }

$libPath = Join-Path $SetupDir 'app_lib.ps1'
if (-not (Test-Path -LiteralPath $libPath)) {
    Write-Host ('공통 스크립트가 없습니다: ' + $libPath) -ForegroundColor Red
    Read-Host 'Enter 키를 누르면 닫힙니다' | Out-Null
    exit 1
}
. $libPath

$ExtraDir = Join-Path $SetupDir 'Apps\Extra'

$summary = $null
try {
    $summary = Invoke-ExtraApps -ExtraDir $ExtraDir
}
catch {
    Write-InstallLog ('추가 프로그램 설치 중 오류: ' + $_.Exception.Message) 'Red'
}

Write-Host ''
if ($summary -ne $null) {
    Write-Host ('  추가 프로그램: 전체 ' + $summary.Total + '개 / 설치 ' + $summary.Installed + '개 / 실패 ' + $summary.Failed.Count + '개') -ForegroundColor Green
    if ($summary.Failed.Count -gt 0) {
        Write-Host '  실패한 항목은 다음 로그온 때 설치 창이 다시 열립니다.' -ForegroundColor Yellow
    }
}
Write-Host ('  로그: ' + (Get-InstallLogPath))
Write-Host ''
Read-Host 'Enter 키를 누르면 닫힙니다' | Out-Null
exit 0
