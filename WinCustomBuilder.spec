# -*- mode: python ; coding: utf-8 -*-
"""윈도우 커스텀 GUI 빌더 — PyInstaller 빌드 설정 (WinCustomBuilder.spec)

  build_exe.bat 을 더블클릭하면 이 파일로 dist\\WinCustomBuilder\\WinCustomBuilder.exe 를 만듭니다.
  (onedir = 폴더형. 파이썬을 설치하지 않은 PC에서도 바로 뜨고, 시작이 빠릅니다.)

  · 설치 중에 쓰이는 파일(_build_iso.ps1, setup\\, 프리셋\\, 추가설치\\, tools\\,
    사용법.txt, 후원_QR.png, 아이콘)을 exe 옆에 그대로 복사합니다.
    → 프로그램은 exe 가 있는 폴더를 기준으로 이 파일들을 찾습니다.
  · tkinter 는 exe 안에 함께 묶습니다. (사용자는 파이썬 설치 불필요)
  · uac_admin=True — ISO 를 만들려면 관리자 권한이 필요하므로 시작할 때 한 번 묻습니다.
"""

import shutil
from pathlib import Path

APP_NAME = "WinCustomBuilder"
PROJECT = Path(SPECPATH).resolve()          # 이 spec 이 있는 폴더 = 프로그램 소스 폴더

# ---------------------------------------------------------------- 묶을 모듈
hiddenimports = [
    "tkinter", "tkinter.ttk", "tkinter.scrolledtext", "tkinter.filedialog",
    "tkinter.messagebox", "tkinter.simpledialog", "win_builder_core",
    "urllib.request", "json", "queue", "threading", "webbrowser", "zipfile",
]

datas = []
for name in ("사용법.txt", "사용_조건_및_면책.txt", "THIRD_PARTY_LICENSES.txt",
             "후원_QR.png", "아이콘.png", "_build_iso.ps1", "build_config.ini",
             "network.ini.sample"):
    p = PROJECT / name
    if p.exists():
        datas.append((str(p), "."))

a = Analysis(
    [str(PROJECT / "WinBuilder.pyw")],
    pathex=[str(PROJECT)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["pytest", "numpy", "matplotlib", "scipy", "pandas", "PIL"],
    noarchive=False,
)
pyz = PYZ(a.pure)

icon = PROJECT / "아이콘.ico"
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=APP_NAME,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,                 # 콘솔 창 없는 GUI 실행파일
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(icon) if icon.exists() else None,
    uac_admin=True,                # ISO 제작에 필요한 관리자 권한 요청
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name=APP_NAME,
)

# ---------------------------------------------------------------- 배포 폴더 정리
# exe 옆에 프로그램이 쓰는 폴더·설정·안내문·후원 QR 그림을 그대로 둡니다.
DIST = Path(DISTPATH) / APP_NAME
RUNTIME_DIRS = ["setup", "프리셋", "추가설치", "tools"]
RUNTIME_FILES = [
    "_build_iso.ps1", "build_config.ini", "build_custom_win11_iso.bat",
    "사용법.txt", "사용_조건_및_면책.txt", "THIRD_PARTY_LICENSES.txt",
    "후원_QR.png", "아이콘.png", "아이콘.ico", "실행.bat", "network.ini.sample",
]


def _copy_runtime() -> None:
    if not DIST.exists():
        print("[spec] 배포 폴더가 없습니다: %s" % DIST)
        return
    for name in RUNTIME_DIRS:
        src = PROJECT / name
        if src.is_dir():
            shutil.copytree(src, DIST / name, dirs_exist_ok=True)
    for name in RUNTIME_FILES:
        src = PROJECT / name
        if src.is_file():
            shutil.copy2(src, DIST / name)
    # 배포본에는 ‘빌드 파일’을 넣지 않는다 (사용자에게 필요 없음)
    for name in ("build_exe.bat", "WinCustomBuilder.spec", "build_check.py"):
        junk = DIST / name
        if junk.exists():
            junk.unlink()
    print("[spec] 배포 폴더 준비 완료: %s" % DIST)


_copy_runtime()
