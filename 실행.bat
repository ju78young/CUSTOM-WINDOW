@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title 윈도우 커스텀 빌더

rem ===================================================================
rem  윈도우 커스텀 GUI 빌더 — 이 파일을 더블클릭하세요.
rem
rem  1) 관리자 권한으로 다시 열기 (ISO 제작에 필요)
rem  2) Python 3 확인 (없으면 자동 설치)
rem  3) WinBuilder.pyw 실행
rem ===================================================================

net session >nul 2>&1
if errorlevel 1 (
    echo.
    echo  ISO 를 만들려면 관리자 권한이 필요합니다.
    echo  화면에 나오는 "예" 를 눌러 주세요.
    echo.
    powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

rem WinCustomBuilder.exe 가 같은 폴더에 있으면 그 실행파일을 연다 (파이썬 불필요)
if exist "%~dp0WinCustomBuilder.exe" (
    start "" "%~dp0WinCustomBuilder.exe"
    exit /b
)

set "PYEXE="
set "PYWEXE="
set "PYFULL="

rem py 런처가 있으면 그것을 사용
where py >nul 2>&1
if not errorlevel 1 (
    py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3,9) else 1)" >nul 2>&1
    if not errorlevel 1 (
        set "PYEXE=py -3"
        set "PYWEXE=pyw -3"
    )
)

if not defined PYEXE (
    where python >nul 2>&1
    if not errorlevel 1 (
        python -c "import sys; sys.exit(0 if sys.version_info >= (3,9) else 1)" >nul 2>&1
        if not errorlevel 1 (
            set "PYEXE=python"
            where pythonw >nul 2>&1
            if not errorlevel 1 set "PYWEXE=pythonw"
        )
    )
)

if not defined PYEXE (
    if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" (
        set "PYEXE=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
        set "PYWEXE=%LOCALAPPDATA%\Programs\Python\Python312\pythonw.exe"
        set "PYFULL=1"
    )
)

if defined PYEXE goto RUN

rem ------------------------------------------------------------------
rem  Python 이 없으면 설치
rem ------------------------------------------------------------------
echo.
echo  ==================================================================
echo   Python 이 없어 자동으로 설치합니다 (한 번만, 2~5분)
echo  ==================================================================
echo.

rem 1) winget 이 있으면 가장 빠르다
where winget >nul 2>&1
if not errorlevel 1 (
    winget install --id Python.Python.3.12 --exact --source winget --accept-package-agreements --accept-source-agreements --silent --scope user
    set "PYEXE=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
    set "PYWEXE=%LOCALAPPDATA%\Programs\Python\Python312\pythonw.exe"
    if exist "%PYEXE%" (
        set "PYFULL=1"
        goto RUN
    )
)

rem 2) winget 이 없거나 실패하면 python.org 공식 설치 파일을 무인 설치
call :INSTALL_PY 3.12.10
if not defined PYEXE call :INSTALL_PY 3.12.8
if not defined PYEXE goto NOPYTHON
goto RUN

:INSTALL_PY
set "PYVER=%~1"
set "PYURL=https://www.python.org/ftp/python/%PYVER%/python-%PYVER%-amd64.exe"
set "PYFILE=%TEMP%\python-%PYVER%-amd64.exe"
if exist "%PYFILE%" del /q "%PYFILE%"
echo   내려받는 중: %PYURL%
powershell -NoProfile -ExecutionPolicy Bypass -Command "try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; Invoke-WebRequest -Uri '%PYURL%' -OutFile '%PYFILE%' -UseBasicParsing } catch { exit 1 }"
if not exist "%PYFILE%" exit /b
echo   설치 중 (무인 설치, tcl/tk 포함)...
start /wait "" "%PYFILE%" /quiet InstallAllUsers=0 PrependPath=1 Include_pip=1 Include_tcltk=1 Include_launcher=1 Include_test=0
if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" (
    set "PYEXE=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
    set "PYWEXE=%LOCALAPPDATA%\Programs\Python\Python312\pythonw.exe"
    set "PYFULL=1"
)
exit /b

:NOPYTHON
echo.
echo  Python 을 자동으로 설치하지 못했습니다.
echo   - 인터넷 연결을 확인하거나
echo   - https://www.python.org/downloads/windows/ 에서 Python 3.12 를 설치한 뒤
echo     ('Add python.exe to PATH' 체크) 이 파일을 다시 더블클릭해 주세요.
echo.
start "" "https://www.python.org/downloads/windows/"
pause
exit /b

:RUN
if not defined PYWEXE set "PYWEXE=%PYEXE%"
echo.
echo  윈도우 커스텀 빌더를 엽니다...
if defined PYFULL (
    start "" "%PYWEXE%" "%~dp0WinBuilder.pyw"
) else (
    start "" %PYWEXE% "%~dp0WinBuilder.pyw"
)
endlocal
exit /b
