@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title 윈도우 커스텀 ISO 빌드 (명령줄 방식)

rem ===================================================================
rem  창(GUI) 없이 build_config.ini 값으로 바로 ISO 를 만드는 예전 방식입니다.
rem  화면으로 고르고 싶으면 실행.bat 을 쓰세요.
rem ===================================================================

net session >nul 2>&1
if errorlevel 1 (
    echo.
    echo  관리자 권한이 필요합니다. "예" 를 눌러 주세요.
    powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

echo.
echo  ==================================================================
echo   윈도우 커스텀 ISO 빌드 (build_config.ini 사용)
echo  ==================================================================
echo.
echo   - build_config.ini 의 SOURCE_ISO / EDITION / OUTPUT_ISO 값을 읽습니다.
echo   - 무인 설치 파일은 '빌드준비' 폴더에 마지막으로 만들어진 것을 씁니다.
echo     (화면에서 [설정만 점검] 을 한 번 눌러 두면 최신 설정으로 만들어집니다.)
echo.

set "CFG=%~dp0build_config.ini"
if exist "%~dp0빌드준비\build_config.ini" set "CFG=%~dp0빌드준비\build_config.ini"
if not exist "%CFG%" goto NOCFG

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0_build_iso.ps1" -ConfigPath "%CFG%"

set "RC=%ERRORLEVEL%"
echo.
if "%RC%"=="0" (
    echo  빌드가 끝났습니다. 위에 표시된 ISO 경로를 확인하세요.
) else (
    echo  빌드가 정상적으로 끝나지 않았습니다. ^(종료 코드 %RC%^)
    echo  같은 폴더의 build_log.txt 를 열어 마지막 오류를 확인하세요.
)
echo.
pause
endlocal
exit /b

:NOCFG
echo.
echo  build_config.ini 파일이 없습니다. 패키지를 통째로 풀었는지 확인해 주세요.
pause
exit /b
