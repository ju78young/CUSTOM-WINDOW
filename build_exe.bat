@echo off
rem ============================================================
rem  Win Custom GUI Builder - build WinCustomBuilder.exe
rem  Double-click this file on Windows. No Python needed: if
rem  Python is missing, this file DOWNLOADS AND INSTALLS
rem  Python 3.12 silently, then continues and builds the exe.
rem
rem  Output:
rem    dist\WinCustomBuilder\WinCustomBuilder.exe   (one folder)
rem    + setup\, presets\, tools\, _build_iso.ps1, usage text,
rem      sponsor QR image, icon, license notices
rem    Win_Custom_GUI_Builder_Public.zip            (one file to hand out)
rem
rem  ASCII only on purpose: cmd.exe misreads multi-byte (Korean)
rem  text in batch files. Korean file names are handled by the
rem  spec file and by the program itself.
rem ============================================================
setlocal enabledelayedexpansion
cd /d "%~dp0"
title Win Custom GUI Builder - build exe

echo ================================================================
echo  Win Custom GUI Builder - building WinCustomBuilder.exe
echo ================================================================
echo.

echo [1/5] Looking for Python...
set "PY="
call :findpy
if not defined PY (
  echo        Python not found on this PC.
  echo        Installing Python 3.12 automatically - no question asked.
  call :installpy
)
if not defined PY goto nopython
echo        Python: %PY%
"%PY%" -c "import tkinter" >nul 2>nul
if errorlevel 1 (
  echo        [WARN] This Python has no tkinter - the exe would not open a window.
  echo        [WARN] Installing the official Python 3.12 with tcl/tk...
  call :installpy
  if not defined PY goto nopython
)

echo.
echo [2/5] Installing PyInstaller ^(a minute^)
"%PY%" -m pip install --upgrade --disable-pip-version-check pyinstaller pillow
if errorlevel 1 (
  echo        pip failed - trying ensurepip and a user install...
  "%PY%" -m ensurepip --upgrade
  "%PY%" -m pip install --user --upgrade --disable-pip-version-check pyinstaller pillow
)
if errorlevel 1 (
  echo.
  echo [ERROR] pip install failed. Check the internet connection and try again.
  pause
  exit /b 1
)

echo.
echo [3/5] Building the exe ^(this can take 3-10 minutes^)...
"%PY%" -m PyInstaller --noconfirm --clean WinCustomBuilder.spec
if errorlevel 1 (
  echo.
  echo [ERROR] PyInstaller failed. The log above shows the reason.
  pause
  exit /b 1
)

echo.
echo [4/5] Checking the result...
if not exist "dist\WinCustomBuilder\WinCustomBuilder.exe" (
  echo [ERROR] dist\WinCustomBuilder\WinCustomBuilder.exe was not created.
  pause
  exit /b 1
)
"%PY%" build_check.py "dist\WinCustomBuilder"
if errorlevel 1 (
  echo [WARN] Some files are missing in the dist folder - see the list above.
)

echo.
echo [5/5] Making one zip to hand out...
where tar >nul 2>nul
if not errorlevel 1 (
  if exist "Win_Custom_GUI_Builder_Public.zip" del /q "Win_Custom_GUI_Builder_Public.zip"
  tar -a -c -f "Win_Custom_GUI_Builder_Public.zip" -C "dist" "WinCustomBuilder"
  if exist "Win_Custom_GUI_Builder_Public.zip" echo        Zip ready: %CD%\Win_Custom_GUI_Builder_Public.zip
)

echo.
echo ================================================================
echo  Done.
echo    Folder : %CD%\dist\WinCustomBuilder\
echo    EXE    : dist\WinCustomBuilder\WinCustomBuilder.exe
echo.
echo  Before you hand it out:
echo    - run dist\WinCustomBuilder\WinCustomBuilder.exe once
echo      (it asks for administrator rights - that is needed to build an ISO)
echo    - check the top bar shows: Jang Juyoung  +  the donate button
echo    - click the donate button and see the QR image
echo    - the GitHub best list shows 8 apps
echo ================================================================
start "" "%CD%\dist\WinCustomBuilder"
pause
exit /b 0

rem ---------------------------------------------------- find Python on this PC
:findpy
set "PY="
rem 1) py launcher
where py >nul 2>nul
if not errorlevel 1 (
  for /f "delims=" %%i in ('py -3 -c "import sys;print(sys.executable)" 2^>nul') do set "PY=%%i"
  if defined PY exit /b
)
rem 2) python on PATH
where python >nul 2>nul
if not errorlevel 1 (
  for /f "delims=" %%i in ('python -c "import sys;print(sys.executable)" 2^>nul') do set "PY=%%i"
  if defined PY exit /b
)
rem 3) usual install folders (3.12 first - the version this program is tested with)
for %%V in (312 311 313 310) do (
  if not defined PY if exist "%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe" (
    set "PY=%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe"
  )
  if not defined PY if exist "%ProgramFiles%\Python%%V\python.exe" (
    set "PY=%ProgramFiles%\Python%%V\python.exe"
  )
)
if defined PY exit /b
rem 4) any other Python3 folder
for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do (
  if not defined PY if exist "%%~fD\python.exe" set "PY=%%~fD\python.exe"
)
for /d %%D in ("%ProgramFiles%\Python3*") do (
  if not defined PY if exist "%%~fD\python.exe" set "PY=%%~fD\python.exe"
)
exit /b

rem ---------------------------------------------------- install Python automatically
rem  1) winget when present   2) official python.org installer, silent
:installpy
rem 1) winget
where winget >nul 2>nul
if not errorlevel 1 (
  echo        Trying winget: Python.Python.3.12 ...
  winget install --id Python.Python.3.12 --exact --source winget ^
    --accept-package-agreements --accept-source-agreements ^
    --silent --disable-interactivity --scope user
  call :findpy
  if defined PY exit /b
  echo        winget did not work - using the official installer.
)

rem 2) official installer (per-user, silent, adds to PATH)
call :download_installer 3.12.10
if not defined PY call :download_installer 3.12.8
if not defined PY call :download_installer 3.11.9
exit /b

:download_installer
set "PYVER=%~1"
set "PYURL=https://www.python.org/ftp/python/%PYVER%/python-%PYVER%-amd64.exe"
set "PYINS=%TEMP%\python-%PYVER%-amd64.exe"
echo        Downloading %PYURL%
if exist "%PYINS%" del /q "%PYINS%"
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; Invoke-WebRequest -Uri '%PYURL%' -OutFile '%PYINS%' -UseBasicParsing } catch { exit 1 }"
if not exist "%PYINS%" (
  echo        [WARN] Download failed: %PYURL%
  exit /b
)
echo        Installing Python %PYVER% silently ^(per-user, with tcl/tk^)
start /wait "" "%PYINS%" /quiet InstallAllUsers=0 PrependPath=1 Include_pip=1 Include_tcltk=1 Include_launcher=1 Include_test=0 Shortcuts=1
timeout /t 3 /nobreak >nul
call :findpy
if defined PY (
  echo        Python installed: %PY%
  exit /b
)
echo        [WARN] Python %PYVER% install did not finish as expected.
exit /b

:nopython
echo.
echo ================================================================
echo  [ERROR] Python could not be installed automatically.
echo.
echo  Do this once, then run this file again:
echo    1) open https://www.python.org/downloads/windows/
echo    2) download "Windows installer (64-bit)" for Python 3.12
echo    3) run it and tick "Add python.exe to PATH", then Install Now
echo    4) double-click build_exe.bat again
echo.
echo  If the PC has no internet, copy the installer from another PC.
echo ================================================================
pause
exit /b 1
