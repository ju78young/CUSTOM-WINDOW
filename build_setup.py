#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""윈도우 커스텀 빌더 — 설치형(Setup.exe) 빌드

    python3 build_setup.py                 # dist/WinCustomBuilder-Setup-v1.1.0.exe
    python3 build_setup.py --stage only    # 묶을 내용(payload)만 만들고 멈춤
    python3 build_setup.py --verify        # 만든 Setup.exe 안을 다시 열어 확인

만드는 것
    dist/WinCustomBuilder-Setup-v1.1.0.exe
      → %LOCALAPPDATA%\\WinCustomBuilder 에 설치 (관리자 권한 없이 설치)
        바탕화면·시작 메뉴 바로가기, 제거 프로그램(Windows 설정 → 앱)
      → 파이썬이 없는 PC 에서도 창이 바로 열리도록
        윈도우용 파이썬 3.12(tkinter · tcl/tk 포함)를 함께 넣습니다.

왜 이렇게 만나
    · 이 프로그램은 tkinter 창 하나와 표준 라이브러리만 씁니다(외부 패키지 없음).
      그래서 설치 파일에 '파이썬 3.12 + 프로그램 파일'만 넣으면 바로 뜽니다.
    · 윈도우 임베디드(embeddable) 파이썬에는 tkinter/tcl/tk 가 빠져 있어 창이 뜨지 않습니다.
      여기서는 tkinter·tcl/tk 가 들어 있는 설치형 배포판(python-build-standalone)을 씁니다.
    · ISO 제작(DISM·oscdimg)에는 관리자 권한이 필요합니다.
      설치 자체는 권한 없이 하고, 프로그램을 열 때 스스로 관리자 권한을 요청합니다
      (WinBuilder.pyw 의 relaunch_as_admin — 거절하면 권한 없이 창은 뜽니다).

리눅스에서도 빌드됩니다 (NSIS 3.11 + 윈도우용 파이썬을 묶음).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
VERSION = "1.1.0"
APPNAME = "윈도우 커스텀 빌더"
DIST = Path(os.environ.get("WCB_DIST_DIR") or (HERE / "dist"))
BUILD = Path(os.environ.get("WCB_BUILD_DIR") or (HERE / "build" / "setup"))
CACHE = BUILD.parent / "cache"    # build/setup 은 매번 지우므로 캐시는 밖에 둔다
PAYLOAD = BUILD / "payload"

# 윈도우용 파이썬 3.12 — tkinter·tcl/tk·pip 가 들어 있는 설치형 배포판
PY_VER = "3.12.16"
PY_TAG = "20261124"
PY_URL = ("https://github.com/astral-sh/python-build-standalone/releases/download/"
          f"{PY_TAG}/cpython-{PY_VER}+{PY_TAG}-x86_64-pc-windows-msvc-install_only.tar.gz")

# 프로그램이 실행할 때 같은 폴더에서 읽는 파일
APP_FILES = [
    "WinBuilder.pyw", "win_builder_core.py",
    "_build_iso.ps1", "build_config.ini", "build_custom_win11_iso.bat",
    "사용법.txt", "사용_조건_및_면책.txt", "THIRD_PARTY_LICENSES.txt", "README.md",
    "후원_QR.png", "아이콘.ico", "아이콘.png", "UI_배치도식.png", "network.ini.sample",
]
APP_DIRS = ["setup", "프리셋", "tools"]
APP_EMPTY = ["추가설치"]

# 내장 파이썬에서 덜어 낼 것 (디버그 심볼·헤더·예제 — 실행에는 쓰이지 않음)
STRIP_DIRS = ["include", "libs", "Lib/test", "Lib/idlelib", "Lib/turtledemo", "Lib/lib2to3",
              "tcl/tix8.4.3", "tcl/nmake", "tcl/tcl8.6/demos", "tcl/tk8.6/demos"]
STRIP_GLOBS = ("tcl/*.lib", "tcl/*Config.sh")
STRIP_RECURSIVE = ("*.pdb",)          # 디버그 심볼 — 실행에 쓰이지 않는다 (DLLs 안에도 있다)


def log(*a):
    print(*a, flush=True)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ------------------------------------------------------------------ 내장 파이썬
def fetch_python() -> Path:
    CACHE.mkdir(parents=True, exist_ok=True)
    dest = CACHE / f"python-{PY_VER}-win64.tar.gz"
    if dest.exists() and dest.stat().st_size > 20_000_000:
        log(f"  내장 파이썬 캐시 사용: {dest.name} ({dest.stat().st_size/1048576:.1f}MB)")
        return dest
    log(f"  내려받는 중: {PY_URL}")
    tmp = dest.with_suffix(".part")
    with urllib.request.urlopen(PY_URL, timeout=180) as r, open(tmp, "wb") as f:
        shutil.copyfileobj(r, f)
    tmp.replace(dest)
    log(f"  받음: {dest.stat().st_size/1048576:.1f}MB")
    return dest


def extract_python(tar_path: Path, out: Path):
    """tar 안의 python/ 폴더를 payload/python 으로 푼다."""
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    with tarfile.open(tar_path) as t:
        for m in t.getmembers():
            if not m.name.startswith("python/") or m.name == "python/":
                continue
            rel = m.name[len("python/"):]
            if not rel:
                continue
            target = out / rel
            if m.isdir():
                target.mkdir(parents=True, exist_ok=True)
            elif m.isfile():
                target.parent.mkdir(parents=True, exist_ok=True)
                with t.extractfile(m) as src, open(target, "wb") as dst:
                    shutil.copyfileobj(src, dst)
    log(f"  내장 파이썬 풀기 완료: {sum(1 for _ in out.rglob('*') if _.is_file())} 파일")


def strip_python(py: Path):
    removed = 0
    for d in STRIP_DIRS:
        p = py / d
        if p.is_dir():
            removed += sum(1 for _ in p.rglob("*") if _.is_file())
            shutil.rmtree(p, ignore_errors=True)
    for pat in STRIP_GLOBS:
        for p in py.glob(pat):
            if p.is_file():
                removed += 1
                p.unlink()
    for pat in STRIP_RECURSIVE:
        for p in py.rglob(pat):
            if p.is_file():
                removed += 1
                p.unlink()
    log(f"  덜어 낸 파일: {removed}개")


# ------------------------------------------------------------------ 프로그램 파일
def copy_app():
    for name in APP_FILES:
        src = HERE / name
        if not src.exists():
            sys.exit(f"빌드에 필요한 파일이 없습니다: {name}")
        shutil.copy2(src, PAYLOAD / name)
    for name in APP_DIRS:
        src = HERE / name
        if src.is_dir():
            shutil.copytree(src, PAYLOAD / name, dirs_exist_ok=True)
    for name in APP_EMPTY:
        (PAYLOAD / name).mkdir(parents=True, exist_ok=True)
        (PAYLOAD / name / "여기에_추가_설치파일_넣기.txt").write_text(
            "이 폴더에 .exe / .msi / .zip 설치 파일을 넣으면 창의 [추가할 프로그램] 목록에 나옵니다.\r\n"
            "체크한 것만 ISO 에 들어갑니다.\r\n", encoding="utf-8")


READ_ME = """{app} v{ver} — 설치형 (Windows PC)
==========================================

■ 실행
  바탕화면의 [{app}] 아이콘을 누르세요.
  (시작 메뉴 → {app} 에도 있습니다.)

  처음 열 때 “이 앱이 디바이스를 변경할 수 있도록 허용할까요?” 하고 물으면 [예]를 누르세요.
  ISO 를 만들려면 관리자 권한이 필요해서 묻습니다. [아니오]를 눌러도 창은 열립니다
  (권한 없이도 원본 ISO 찾기·설정 점검·미리보기는 됩니다).

■ 처음 한 번만
  · 원본 윈도우 11/10 ISO 를 이 폴더(또는 이 폴더 위)에 둡니다.
  · ISO 제작 도구(oscdimg)가 없으면 만들 때 Microsoft ADK 배포 도구를 자동으로 받습니다
    (인터넷 필요, 몇 분).

■ 폴더
  추가설치\\   여기에 .exe/.msi 를 넣으면 목록에 나옵니다
  프리셋\\     저장한 설정 (사무용_추천 · 순정_최소설치 기본 포함)
  tools\\      oscdimg.exe 를 직접 넣어 둘 수 있습니다
  setup\\      ISO 안에 들어갈 스크립트 원본
  build_config.ini   창 없이 배치 파일로 만들 때 쓰는 설정

■ 제거
  Windows 설정 → 앱 → [{app}] → 제거
  또는 시작 메뉴 → {app} → 제거
  ※ 제거해도 추가설치\\ 폴더에 넣은 설치 파일과 프리셋은 지우지 않습니다.

■ 문제가 생기면
  시작 메뉴 → {app} → [진단용(콘솔) 실행] 을 누르면 검은 창에 오류 내용이 보입니다.
  같은 폴더의 오류기록.txt 에도 남습니다.

■ 만든 사람
  ju78young · https://github.com/ju78young/CUSTOM-WINDOW
  무료로 쓰시고, 도움이 되었다면 후원은 선택입니다.
"""


def write_readme():
    (PAYLOAD / "읽어보기.txt").write_text(
        READ_ME.format(app=APPNAME, ver=VERSION), encoding="utf-8")


def write_bats():
    """바로가기를 잃어버렸을 때 쓸 실행 파일 (내장 파이썬 사용)."""
    run = ("@echo off\r\n"
           "rem ASCII only on purpose (cmd.exe misreads Korean text in batch files)\r\n"
           "cd /d \"%~dp0\"\r\n"
           "start \"\" \"%~dp0python\\pythonw.exe\" \"%~dp0WinBuilder.pyw\"\r\n")
    (PAYLOAD / "윈도우 커스텀 빌더 실행.bat").write_text(run, encoding="ascii")
    diag = ("@echo off\r\n"
            "rem ASCII only on purpose (cmd.exe misreads Korean text in batch files)\r\n"
            "cd /d \"%~dp0\"\r\n"
            "\"%~dp0python\\python.exe\" \"%~dp0WinBuilder.pyw\"\r\n"
            "echo.\r\n"
            "echo (If an error shows above, please capture it and send it.)\r\n"
            "pause\r\n")
    (PAYLOAD / "진단용(콘솔) 실행.bat").write_text(diag, encoding="ascii")


LICENSE_TXT = """{app} v{ver} — 이용 안내
========================================

1. 이 프로그램은 무료입니다. 후원은 선택이며, 후원하지 않아도 모든 기능을 쓸 수 있습니다.
2. 이 프로그램은 사용자의 PC 안에서 동작합니다.
   · 만든 ISO 와 설정은 사용자의 PC(설치 폴더·작업 폴더)에만 저장됩니다.
   · 인터넷은 ① 체크한 유틸리티 내려받기 ② ISO 제작 도구(oscdimg) 내려받기
     ③ 공식 페이지 열기에만 씁니다.
3. 윈도우와 윈도우 ISO 는 마이크로소프트의 것입니다.
   이 프로그램은 사용자가 가진 원본 ISO 에 설정 파일을 더할 뿐이며,
   정품 인증을 우회하지 않습니다.
4. 윈도우 판·계정 이름·파티션 등 설치 설정의 최종 책임은 사용자에게 있습니다.
   ‘디스크 자동 포맷’을 고르면 그 디스크의 모든 데이터가 지워집니다.
5. 이 프로그램은 있는 그대로 제공됩니다. 자세한 내용은 사용_조건_및_면책.txt 를 보세요.

계속하려면 [동의함]을 눌러 주세요.
"""

# NSIS 는 $ · ${...} 를 자기 문법으로 쓰므로, 바꿔 넣을 값은 @TOKEN@ 으로 표시한다
NSIS_TEMPLATE = r"""
Unicode true
!include "MUI2.nsh"
!include "FileFunc.nsh"

!define APPNAME "@APP@"
!define APPVER "@VER@"
!define REGKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\WinCustomBuilder"
!define MUI_ICON "@ICON@"
!define MUI_UNICON "@ICON@"
!define MUI_ABORTWARNING
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_TEXT "지금 @APP@ 열기"
!define MUI_FINISHPAGE_RUN_FUNCTION LaunchApp
!define MUI_FINISHPAGE_NOREBOOTSUPPORT
!define MUI_WELCOMEPAGE_TITLE "@APP@를 설치합니다"
!define MUI_WELCOMEPAGE_TEXT "체크만 하면 내 입맛대로 설치되는 윈도우 11/10 무인 설치 ISO 를 만드는 프로그램입니다.$\r$\n$\r$\n· 설치 위치: 내 계정 폴더(LOCALAPPDATA)\WinCustomBuilder — 관리자 권한 없이 설치됩니다.$\r$\n· 파이썬이 없는 PC 에서도 창이 바로 뜨도록 파이썬 3.12(tkinter 포함)를 함께 설치합니다.$\r$\n· ISO 를 만들려면 관리자 권한이 필요합니다 — 프로그램을 열 때 한 번 묻습니다."
!define MUI_DIRECTORYPAGE_TEXT_TOP "설치 폴더를 고르세요. (기본: 내 계정 전용 폴더 — 관리자 권한 불필요)"
!define MUI_FINISHPAGE_SHOWREADME
!define MUI_FINISHPAGE_SHOWREADME_TEXT "읽어보기 열기 (처음 실행 안내)"
!define MUI_FINISHPAGE_SHOWREADME_FUNCTION OpenReadme

Name "${APPNAME} ${APPVER}"
OutFile "@OUTFILE@"
InstallDir "$LOCALAPPDATA\WinCustomBuilder"
InstallDirRegKey HKCU "${REGKEY}" "InstallLocation"
RequestExecutionLevel user
SetCompressor /SOLID lzma
SetCompressorDictSize 64
BrandingText "@APP@ v@VER@ · 윈도우 무인 설치 ISO 제작기"
VIProductVersion "@VIER@"
VIAddVersionKey "ProductName" "@APP@"
VIAddVersionKey "FileDescription" "@APP@ 설치"
VIAddVersionKey "FileVersion" "@VER@"
VIAddVersionKey "ProductVersion" "@VER@"
VIAddVersionKey "LegalCopyright" "ju78young"

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_LICENSE "@LICENSE@"
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH

!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES

!insertmacro MUI_LANGUAGE "Korean"
!insertmacro MUI_LANGUAGE "English"

Function LaunchApp
  Exec '"$INSTDIR\python\pythonw.exe" "$INSTDIR\WinBuilder.pyw"'
FunctionEnd

Function OpenReadme
  ExecShell "open" "$INSTDIR\읽어보기.txt"
FunctionEnd

Section "@APP@" SecMain
  SetShellVarContext current
  SetOutPath "$INSTDIR"
  File /r "@FILES@\*.*"

  CreateShortcut "$DESKTOP\@APP@.lnk" "$INSTDIR\python\pythonw.exe" '"$INSTDIR\WinBuilder.pyw"' "$INSTDIR\아이콘.ico" 0 SW_SHOWNORMAL "" "@APP@ — 윈도우 무인 설치 ISO 제작기"
  CreateDirectory "$SMPROGRAMS\@APP@"
  CreateShortcut "$SMPROGRAMS\@APP@\@APP@.lnk" "$INSTDIR\python\pythonw.exe" '"$INSTDIR\WinBuilder.pyw"' "$INSTDIR\아이콘.ico" 0 SW_SHOWNORMAL "" "@APP@ — 윈도우 무인 설치 ISO 제작기"
  CreateShortcut "$SMPROGRAMS\@APP@\진단용(콘솔) 실행.lnk" "$INSTDIR\진단용(콘솔) 실행.bat" "" "$INSTDIR\아이콘.ico"
  CreateShortcut "$SMPROGRAMS\@APP@\사용법.lnk" "$INSTDIR\사용법.txt"
  CreateShortcut "$SMPROGRAMS\@APP@\읽어보기.lnk" "$INSTDIR\읽어보기.txt"
  CreateShortcut "$SMPROGRAMS\@APP@\설치 폴더 열기.lnk" "$INSTDIR"
  CreateShortcut "$SMPROGRAMS\@APP@\제거.lnk" "$INSTDIR\Uninstall.exe"

  WriteUninstaller "$INSTDIR\Uninstall.exe"

  WriteRegStr HKCU "${REGKEY}" "DisplayName" "${APPNAME}"
  WriteRegStr HKCU "${REGKEY}" "DisplayVersion" "${APPVER}"
  WriteRegStr HKCU "${REGKEY}" "Publisher" "ju78young"
  WriteRegStr HKCU "${REGKEY}" "URLInfoAbout" "https://github.com/ju78young/CUSTOM-WINDOW"
  WriteRegStr HKCU "${REGKEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${REGKEY}" "DisplayIcon" "$INSTDIR\아이콘.ico"
  WriteRegStr HKCU "${REGKEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegDWORD HKCU "${REGKEY}" "NoModify" 1
  WriteRegDWORD HKCU "${REGKEY}" "NoRepair" 1
  ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
  WriteRegDWORD HKCU "${REGKEY}" "EstimatedSize" $0
SectionEnd

Section "Uninstall"
  SetShellVarContext current
  Delete "$DESKTOP\@APP@.lnk"
  Delete "$SMPROGRAMS\@APP@\@APP@.lnk"
  Delete "$SMPROGRAMS\@APP@\진단용(콘솔) 실행.lnk"
  Delete "$SMPROGRAMS\@APP@\사용법.lnk"
  Delete "$SMPROGRAMS\@APP@\읽어보기.lnk"
  Delete "$SMPROGRAMS\@APP@\설치 폴더 열기.lnk"
  Delete "$SMPROGRAMS\@APP@\제거.lnk"
  RMDir "$SMPROGRAMS\@APP@"

  ; 프로그램 파일만 지운다 — 추가설치\ 의 설치 파일과 프리셋\ 은 남긴다
  RMDir /r "$INSTDIR\python"
  RMDir /r "$INSTDIR\setup"
  RMDir /r "$INSTDIR\tools"
  Delete "$INSTDIR\WinBuilder.pyw"
  Delete "$INSTDIR\win_builder_core.py"
  Delete "$INSTDIR\_build_iso.ps1"
  Delete "$INSTDIR\build_config.ini"
  Delete "$INSTDIR\build_custom_win11_iso.bat"
  Delete "$INSTDIR\사용법.txt"
  Delete "$INSTDIR\사용_조건_및_면책.txt"
  Delete "$INSTDIR\THIRD_PARTY_LICENSES.txt"
  Delete "$INSTDIR\README.md"
  Delete "$INSTDIR\읽어보기.txt"
  Delete "$INSTDIR\윈도우 커스텀 빌더 실행.bat"
  Delete "$INSTDIR\진단용(콘솔) 실행.bat"
  Delete "$INSTDIR\아이콘.ico"
  Delete "$INSTDIR\아이콘.png"
  Delete "$INSTDIR\UI_배치도식.png"
  Delete "$INSTDIR\후원_QR.png"
  Delete "$INSTDIR\network.ini.sample"
  Delete "$INSTDIR\창설정.json"
  Delete "$INSTDIR\오류기록.txt"
  Delete "$INSTDIR\build_log.txt"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir /r "$INSTDIR\빌드준비"
  RMDir "$INSTDIR"
  DeleteRegKey HKCU "${REGKEY}"
SectionEnd
"""


def find_makensis() -> Path:
    for cand in (os.environ.get("MAKENSIS"), "/workspace/.nsis/root/usr/bin/makensis"):
        if cand and Path(cand).exists():
            return Path(cand)
    found = shutil.which("makensis")
    if found:
        return Path(found)
    sys.exit("makensis(NSIS)를 찾지 못했습니다 — NSIS 를 설치하거나 MAKENSIS 환경변수로 알려 주세요")


def build():
    t0 = time.time()
    log(f"■ {APPNAME} v{VERSION} 설치형 빌드")
    if BUILD.exists():
        shutil.rmtree(BUILD)
    PAYLOAD.mkdir(parents=True)

    log("· 내장 파이썬 준비")
    tar = fetch_python()
    py = PAYLOAD / "python"
    extract_python(tar, py)
    strip_python(py)

    log("· 프로그램 파일 복사")
    copy_app()
    write_readme()
    write_bats()

    log("· 라이선스 문서")
    lic = BUILD / "license.txt"
    lic.write_text(LICENSE_TXT.format(app=APPNAME, ver=VERSION), encoding="utf-8")

    log("· NSIS 스크립트")
    DIST.mkdir(parents=True, exist_ok=True)
    out = DIST / f"WinCustomBuilder-Setup-v{VERSION}.exe"
    nsi = BUILD / "installer.nsi"
    icon = HERE / "아이콘.ico"
    text = (NSIS_TEMPLATE
            .replace("@APP@", APPNAME)
            .replace("@VIER@", f"{VERSION}.0")
            .replace("@VER@", VERSION)
            .replace("@OUTFILE@", str(out))
            .replace("@ICON@", str(icon))
            .replace("@FILES@", str(PAYLOAD))
            .replace("@LICENSE@", str(lic)))
    nsi.write_bytes(b"\xef\xbb\xbf" + text.encode("utf-8"))   # BOM → 한글 파일 이름 보존
    log(f"  {nsi}")

    env = dict(os.environ)
    root = Path("/workspace/.nsis/root")
    if (root / "usr/share/nsis").is_dir():
        env.setdefault("NSISDIR", str(root / "usr/share/nsis"))
        env["LD_LIBRARY_PATH"] = str(root / "usr/lib/7zip")
    r = subprocess.run([str(find_makensis()), "-V3", "-INPUTCHARSET", "UTF8", str(nsi)],
                       cwd=str(HERE), env=env, capture_output=True, text=True)
    if r.returncode != 0:
        log(r.stdout[-3000:])
        log(r.stderr[-2000:])
        sys.exit("NSIS 빌드 실패")
    tail = [ln for ln in (r.stdout or "").strip().splitlines() if ln.strip()][-5:]
    for ln in tail:
        log("  " + ln)

    size = out.stat().st_size
    log(f"\n■ 완성: {out}  ({size/1048576:.1f} MB)")
    log(f"  sha256 {sha256(out)}")

    files = sorted(str(p.relative_to(PAYLOAD)) for p in PAYLOAD.rglob("*") if p.is_file())
    manifest = {
        "app": APPNAME, "version": VERSION, "installer": out.name,
        "size": size, "sha256": sha256(out), "python": PY_VER,
        "payload_files": len(files), "built_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "build_seconds": round(time.time() - t0, 1),
    }
    (DIST / f"WinCustomBuilder-Setup-v{VERSION}.manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"  파일 {len(files)}개 · 기록: dist/WinCustomBuilder-Setup-v{VERSION}.manifest.json")
    return out


# ------------------------------------------------------------------ 검증
def find_7z():
    root = Path("/workspace/.nsis/root/usr/lib/7zip")
    for p in (root / "7z", root / "7za", root / "7zr"):
        if p.exists():
            return p
    return shutil.which("7z")


def seven_zip_list(exe: Path) -> list[str]:
    sz = find_7z()
    if not sz:
        return []
    env = dict(os.environ)
    env["LD_LIBRARY_PATH"] = str(Path("/workspace/.nsis/root/usr/lib/7zip"))
    r = subprocess.run([str(sz), "l", "-slt", str(exe)], env=env, capture_output=True, text=True)
    if r.returncode != 0:
        return []
    out: list[str] = []
    cur = None          # (경로, 폴더인가)
    for line in r.stdout.splitlines():
        if line.startswith("Path = "):
            if cur and not cur[1]:
                out.append(cur[0])
            cur = (line[7:].strip().replace("\\", "/"), False)
        elif line.startswith("Folder = ") and cur:
            cur = (cur[0], True)
        elif line.startswith("Attributes = ") and cur and "D" in line:
            cur = (cur[0], True)
        elif not line.strip() and cur:
            if not cur[1]:
                out.append(cur[0])
            cur = None
    if cur and not cur[1]:
        out.append(cur[0])
    return [p for p in out if not p.endswith("=0") and "Physical Size" not in p]


MUST_HAVE = [
    # 내장 파이썬 — 창이 뜨려면 tkinter · tcl/tk 가 반드시 있어야 한다
    "python/pythonw.exe", "python/python.exe", "python/python312.dll",
    "python/DLLs/_tkinter.pyd", "python/DLLs/tcl86t.dll", "python/DLLs/tk86t.dll",
    "python/tcl/tcl8.6/init.tcl", "python/tcl/tk8.6/tk.tcl",
    "python/Lib/tkinter/__init__.py",
    # 프로그램
    "WinBuilder.pyw", "win_builder_core.py", "_build_iso.ps1", "build_config.ini",
    "build_custom_win11_iso.bat", "setup/app_lib.ps1", "setup/extra_apps.ps1",
    "setup/set_network.ps1", "network.ini.sample",
    "프리셋/사무용_추천.json", "프리셋/순정_최소설치.json",
    "tools/README.txt", "추가설치/여기에_추가_설치파일_넣기.txt",
    "사용법.txt", "사용_조건_및_면책.txt", "THIRD_PARTY_LICENSES.txt", "README.md",
    "읽어보기.txt", "아이콘.ico", "후원_QR.png",
    "윈도우 커스텀 빌더 실행.bat", "진단용(콘솔) 실행.bat",
]

# 배포본에 남으면 안 되는 것 — 회사 전용 정보·개인정보·서버 경로·시크릿
# (공개 저장소에 점검 낱말을 글자 그대로 남기지 않도록 코드값으로 조립한다 — tests/test_core_public.py 와 같은 방식)
def _w(*codes):
    return "".join(chr(c) for c in codes)


FORBIDDEN = [
    (_w(85, 66, 67), "회사 이름 약자"),
    (_w(77, 73, 83), "회사 내부 시스템 이름"),
    (_w(54620, 52980), "회사에서 쓰는 오피스 제품"),
    (_w(50872, 49328), "회사 소재지"),
    (_w(49324, 45236), "회사 전용 표시"),
    (r"HOP-windows", "회사 배포 파일"),
    (r"/workspace", "서버 경로(/workspace)"),
    (r"(?i)[A-Za-z]:\\{1,2}Users\\{1,2}(?!Public\b)", "PC 사용자 경로"),
    (r"ghp_[0-9A-Za-z]{20,}", "GitHub 토큰"),
    (r"sk-[A-Za-z0-9]{20,}", "API 키"),
    (r"BEGIN PRIVATE KEY", "개인키"),
    (r"010-\d{4}-\d{4}", "전화번호"),
    (r"ju78young@gmail\.com|ju78young@naver\.com", "이메일 주소"),
]


def scan_text(text: str):
    hits = []
    for pat, label in FORBIDDEN:
        if re.search(pat, text):
            hits.append(label)
    return hits


def verify(exe: Path) -> bool:
    """만든 Setup.exe 를 7z 로 다시 열어, 묶은 내용이 그대로 들어갔는지 확인한다."""
    log(f"■ 검증: {exe.name}")
    problems: list[str] = []
    files = seven_zip_list(exe)
    if not files:
        problems.append("7z 로 설치 파일 내용을 열지 못했습니다")
    log(f"  설치 파일 안 항목 {len(files)}개")
    joined = "\n".join(files)
    for m in MUST_HAVE:
        if files and m not in joined:
            problems.append(f"빠짐: {m}")
    for name in ("추가설치/",):
        if files and not any(f.startswith(name) for f in files):
            problems.append(f"빠짐: {name} 폴더")

    # 묶은 내용에 회사 전용 정보·개인정보·시크릿이 섞이지 않았는지
    # (프로그램이 만든 파일만 본다 — 내장 파이썬은 파이썬 재단 배포 그대로다)
    for p in PAYLOAD.rglob("*"):
        if not p.is_file() or p.suffix.lower() in (".ico", ".png", ".jpg", ".dll", ".pyd", ".exe", ".whl"):
            continue
        if p.relative_to(PAYLOAD).parts[0] == "python":
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        for label in scan_text(text):
            problems.append(f"의심 문자열 {label}: {p.relative_to(PAYLOAD)}")

    if problems:
        log("  ✖ 문제:")
        for p in problems:
            log("    -", p)
        return False
    log("  ✔ 내장 파이썬(tkinter·tcl/tk) · 프로그램 파일 · 프리셋 · 작업 폴더 들어 있음")
    log("  ✔ 회사 전용 정보·개인정보·서버 경로·시크릿 의심 문자열 없음")
    return True


def main(argv=None):
    ap = argparse.ArgumentParser(description="윈도우 커스텀 빌더 설치형(Setup.exe) 빌드")
    ap.add_argument("--stage", choices=["all", "only"], default="all",
                    help="only = 묶을 내용만 만들고 NSIS 는 돌리지 않음")
    ap.add_argument("--verify", action="store_true", help="만들지 않고 기존 Setup.exe 만 검증")
    a = ap.parse_args(argv)
    exe = DIST / f"WinCustomBuilder-Setup-v{VERSION}.exe"
    if a.verify:
        return 0 if verify(exe) else 1
    out = build()
    ok = verify(out)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
