# -*- coding: utf-8 -*-
"""윈도우 커스텀 GUI 빌더 — 엔진 (화면 없는 부분)

이 파일이 하는 일
  1) 원본 ISO / 설치 파일 / 추가설치 폴더 스캔
  2) 무인 설치 응답 파일(autounattend.xml) 생성
  3) 프로그램 자동 설치 스크립트(install_apps.ps1) 생성
  4) 윈도우 기본 앱 제거 스크립트(remove_bloat.ps1) 생성
  5) 빌드 준비 폴더(빌드준비) + 설정 파일(build_config.ini) 생성
  6) 오픈소스·프리웨어 유틸리티 최신 설치 파일 주소 확인/내려받기
  7) GitHub 베스트 오픈소스 유틸리티 목록(주소·winget ID 검증본)

화면(WinBuilder.pyw)은 이 파일의 함수만 부른다.
이 파일에는 특정 회사·조직 전용 프로그램이나 제품키가 들어 있지 않다.
"""

from __future__ import annotations

import fnmatch
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

VERSION = "2.2"
CREDIT = "제작자 Jang Juyoung"
APP_NAME = "WinCustomBuilder"

# 설치 제한 시간 (분) — 기본 10분, 큰 프로그램만 20분
DEFAULT_TIMEOUT_MIN = 10
LONG_TIMEOUT_MIN = 20
LONG_APP_BYTES = 150 * 1024 * 1024      # 150MB 이상이면 큰 프로그램으로 본다

# 설치 방식 — 화면에서 프로그램마다 고를 수 있다
INSTALL_MODES = ("auto", "manual", "copy")
INSTALL_MODE_LABELS = {"auto": "자동 설치", "manual": "직접 설치", "copy": "복사만"}
INSTALLER_KIND_LABELS = {
    "msi": "MSI", "inno": "Inno Setup", "nsis": "NSIS",
    "portable": "설치 없이 씀", "folder": "설치 폴더", "winget": "winget(Store)",
    "unknown": "알 수 없음",
}
NETWORK_INI_SAMPLE_NAME = "network.ini.sample"

# ---------------------------------------------------------------------------
# 프로그램 분류 — 초보자가 ‘무슨 프로그램인지’ 한눈에 알 수 있게 묶는다
# ---------------------------------------------------------------------------

CATEGORY_ORDER = ["문서·오피스", "미디어", "사진 편집", "최적화·유틸", "클라우드·기타"]
CATEGORY_HINTS = {
    "문서·오피스": "문서 작성·PDF 합치기/나누기·오피스",
    "미디어": "동영상·음악 재생과 변환",
    "사진 편집": "사진 보기·편집",
    "최적화·유틸": "압축·검색·정리·파일 전송",
    "클라우드·기타": "클라우드 저장소 등",
}
CATEGORY_DEFAULT = "최적화·유틸"

# 프로그램마다 (분류, 역할). 역할(role)이 같으면 하는 일이 겹치는 프로그램이다.
PROGRAM_META = {
    "7zip": ("최적화·유틸", "archive"),
    "notepadpp": ("문서·오피스", "text"),
    "vlc": ("미디어", "player"),
    "handbrake": ("미디어", "convert"),
    "imageglass": ("사진 편집", "viewer"),
    "keepassxc": ("최적화·유틸", "security"),
    "onlyoffice": ("문서·오피스", "office"),
    "rufus": ("최적화·유틸", "usb"),
    "potplayer": ("미디어", "player"),
    "everything": ("최적화·유틸", "search"),
    "googledrive": ("클라우드·기타", "cloud"),
    "libreoffice": ("문서·오피스", "office"),
    "pdfarranger": ("문서·오피스", "pdf"),
    "pdfsam": ("문서·오피스", "pdf"),
    "gimp": ("사진 편집", "photo"),
    "pinta": ("사진 편집", "photo"),
    "bleachbit": ("최적화·유틸", "cleanup"),
    "powertoys": ("최적화·유틸", "tweak"),
    "localsend": ("최적화·유틸", "transfer"),
    "sharex": ("미디어", "capture"),
    "flowlauncher": ("최적화·유틸", "search"),
    "quicklook": ("최적화·유틸", "preview"),
    "unigetui": ("최적화·유틸", "store"),
    "eartrumpet": ("미디어", "audio"),
    "nanazip": ("최적화·유틸", "archive"),
}

# 역할 이름 (안내 문구에 쓴다)
ROLE_LABELS = {
    "archive": "압축 프로그램", "office": "오피스", "player": "동영상 재생",
    "pdf": "PDF 편집", "photo": "사진 편집", "search": "파일 검색",
    "text": "문서 편집", "viewer": "이미지 보기", "convert": "동영상 변환",
    "capture": "화면 캡처", "transfer": "파일 전송", "cleanup": "정리·최적화",
    "tweak": "윈도우 설정 도구", "security": "비밀번호 관리", "usb": "부팅 USB",
    "cloud": "클라우드", "preview": "미리보기", "store": "앱 관리", "audio": "소리 조절",
}

# ⭐ 추천 필수 유틸 — 전부 오픈소스(open=True)만. 무겁지 않은 핵심 조합.
RECOMMENDED_IDS = ["onlyoffice", "notepadpp", "vlc", "imageglass", "7zip", "powertoys", "localsend"]

# ---------------------------------------------------------------------------
# 후원 (프로그램은 무료 배포 — 후원은 자발적)
# ---------------------------------------------------------------------------
DONATE_URLS = {
    "bmc": "https://buymeacoffee.com/ju78young",
    "kakaopay": "https://qr.kakaopay.com/281006011000015568749138",
}
DONATE_QR_NAME = "후원_QR.png"
GITHUB_TRENDING = "https://github.com/trending"

HERE = Path(__file__).resolve().parent
EXTRA_DIR_NAME = "추가설치"
PRESET_DIR_NAME = "프리셋"
STAGE_DIR_NAME = "빌드준비"
TOOLS_DIR_NAME = "tools"

WIN11_PAGE = "https://www.microsoft.com/ko-kr/software-download/windows11"
WIN10_PAGE = "https://www.microsoft.com/ko-kr/software-download/windows10"
FIDO_PAGE = "https://github.com/pbatard/Fido"

# ---------------------------------------------------------------------------
# 기본 프로그램 — 실제 폴더에 있는 파일을 찾아 무인 옵션까지 정해 둔다
#   (회사·조직 전용 프로그램과 제품키는 넣지 않는다. 누구나 받을 수 있는 것만.)
# ---------------------------------------------------------------------------

DEFAULT_PROGRAMS = [
    {
        "id": "sumatra",
        "name": "SumatraPDF",
        "desc": "가볍고 빠른 PDF 뷰어",
        "patterns": ["SumatraPDF*-64-install.exe", "SumatraPDF*.exe"],
        "target": "SumatraPDF-setup.exe",
        "args": "-install -silent -all-users",
        "fallbacks": ["-install -silent"],
        "timeout": 10,
        "verify": [
            "(Join-Path $env:ProgramFiles 'SumatraPDF\\SumatraPDF.exe')",
            "(Join-Path $env:ProgramFiles 'SumatraPDF')",
        ],
        "verify_display": "SumatraPDF",
    },
    {
        "id": "obs",
        "name": "OBS Studio",
        "desc": "방송·화면 녹화 (NSIS)",
        "patterns": ["OBS-Studio*-Windows-x64-Installer.exe", "OBS-Studio*.exe"],
        "target": "OBS-Studio-setup.exe",
        "args": "/S",
        "fallbacks": [],
        "timeout": 20,
        "verify": [
            "(Join-Path $env:ProgramFiles 'obs-studio\\bin\\64bit\\obs64.exe')",
            "(Join-Path $env:ProgramFiles 'obs-studio')",
        ],
        "verify_display": "OBS Studio",
    },
    {
        "id": "whale",
        "name": "네이버 웨일",
        "desc": "웹브라우저 (가벼운 국산 브라우저)",
        "patterns": ["WhaleSetup*.exe"],
        "target": "WhaleSetup.exe",
        "args": "/silent",
        "fallbacks": ["--silent"],
        "timeout": 10,
        "verify": [
            "(Join-Path $env:ProgramFiles 'Naver\\Naver Whale\\Application\\whale.exe')",
            "(Join-Path $env:ProgramFiles 'Naver\\Naver Whale')",
            "(Join-Path $env:LOCALAPPDATA 'Naver\\Naver Whale\\Application\\whale.exe')",
        ],
        "verify_display": "Whale|웨일",
    },
]

# ---------------------------------------------------------------------------
# 윈도우 기본 앱(블로트웨어) — 체크한 것만 제거
#   kind: appx(앱 패키지) / onedrive / edge(정리) / edge_uninstall / policy(레지스트리)
# ---------------------------------------------------------------------------

BLOAT_ITEMS = [
    {"id": "onedrive", "name": "OneDrive", "desc": "설치·자동 실행 제거", "kind": "onedrive", "recommend": True},
    {"id": "edge_cleanup", "name": "Edge 정리", "desc": "바로가기·작업표시줄·자동 실행만 정리", "kind": "edge", "recommend": True},
    {"id": "edge_uninstall", "name": "Edge 앱 제거 시도", "desc": "Windows가 막으면 그대로 둠", "kind": "edge_uninstall", "recommend": False},
    {"id": "xbox", "name": "Xbox · 게임 바", "desc": "Xbox 앱·게임 바·오버레이", "kind": "appx", "recommend": True,
     "apps": ["Microsoft.Xbox*", "Microsoft.GamingApp", "Microsoft.XboxGamingOverlay", "Microsoft.XboxGameOverlay",
              "Microsoft.XboxIdentityProvider", "Microsoft.XboxSpeechToTextOverlay"]},
    {"id": "bing", "name": "Bing 뉴스·날씨·스포츠", "desc": "뉴스·날씨·스포츠·금융 앱", "kind": "appx", "recommend": True,
     "apps": ["Microsoft.BingNews", "Microsoft.BingWeather", "Microsoft.BingSports", "Microsoft.BingFinance"]},
    {"id": "teams", "name": "Teams · Skype", "desc": "개인용 Teams·스카이프", "kind": "appx", "recommend": True,
     "apps": ["MicrosoftTeams", "MSTeams", "SkypeApp"]},
    {"id": "clipchamp", "name": "Clipchamp", "desc": "동영상 편집기", "kind": "appx", "recommend": True,
     "apps": ["Clipchamp.Clipchamp"]},
    {"id": "solitaire", "name": "카드놀이", "desc": "Microsoft Solitaire", "kind": "appx", "recommend": True,
     "apps": ["Microsoft.MicrosoftSolitaireCollection"]},
    {"id": "todo", "name": "Microsoft To Do", "desc": "할 일 앱 (필요하면 해제)", "kind": "appx", "recommend": False,
     "apps": ["Microsoft.Todos"]},
    {"id": "sticky", "name": "스티커 메모", "desc": "Sticky Notes", "kind": "appx", "recommend": False,
     "apps": ["Microsoft.MicrosoftStickyNotes"]},
    {"id": "feedback", "name": "피드백 허브", "desc": "의견 보내기 앱", "kind": "appx", "recommend": True,
     "apps": ["Microsoft.WindowsFeedbackHub"]},
    {"id": "tips", "name": "시작하기(Tips)", "desc": "팁·추천 앱", "kind": "appx", "recommend": True,
     "apps": ["Microsoft.Getstarted"]},
    {"id": "gethelp", "name": "도움말(GetHelp)", "desc": "원격 도움말 앱", "kind": "appx", "recommend": True,
     "apps": ["Microsoft.GetHelp"]},
    {"id": "copilot", "name": "Copilot", "desc": "앱 제거 + 정책 끄기", "kind": "copilot", "recommend": True,
     "apps": ["Microsoft.Copilot", "Microsoft.Windows.Ai.Copilot"]},
    {"id": "widgets", "name": "위젯(뉴스 피드)", "desc": "WebExperience 제거 + 작업표시줄 끄기", "kind": "widgets", "recommend": True,
     "apps": ["MicrosoftWindows.Client.WebExperience"]},
    {"id": "officehub", "name": "Office 광고 앱", "desc": "Office 365 꾸러미", "kind": "appx", "recommend": True,
     "apps": ["Microsoft.MicrosoftOfficeHub"]},
    {"id": "maps", "name": "지도", "desc": "Windows 지도", "kind": "appx", "recommend": False,
     "apps": ["Microsoft.WindowsMaps"]},
    {"id": "phone", "name": "휴대폰 연결", "desc": "Phone Link", "kind": "appx", "recommend": False,
     "apps": ["Microsoft.YourPhone"]},
    {"id": "people", "name": "사람들", "desc": "People 앱", "kind": "appx", "recommend": False,
     "apps": ["Microsoft.People"]},
    {"id": "mailcal", "name": "메일·일정", "desc": "Windows 메일/캘린더", "kind": "appx", "recommend": False,
     "apps": ["microsoft.windowscommunicationsapps"]},
    {"id": "mr", "name": "3D 뷰어 · Mixed Reality", "desc": "3D·VR 앱", "kind": "appx", "recommend": True,
     "apps": ["Microsoft.Microsoft3DViewer", "Microsoft.MixedReality.Portal"]},
    {"id": "cortana", "name": "Cortana", "desc": "음성 비서 앱", "kind": "appx", "recommend": True,
     "apps": ["Microsoft.549981C3F5F10"]},
    {"id": "family", "name": "가족(Family)", "desc": "가족 안전 앱", "kind": "appx", "recommend": True,
     "apps": ["MicrosoftCorporationII.MicrosoftFamily"]},
    {"id": "quickassist", "name": "빠른 지원", "desc": "원격 지원 받기", "kind": "appx", "recommend": False,
     "apps": ["MicrosoftCorporationII.QuickAssist"]},
    {"id": "ads", "name": "시작 메뉴·잠금화면 광고 끄기", "desc": "추천 앱·팁·광고 문구 끄기", "kind": "ads", "recommend": True},
    {"id": "searchweb", "name": "검색창 웹 결과 끄기", "desc": "Bing 웹 검색 결과 숨기기", "kind": "searchweb", "recommend": True},
]

# ---------------------------------------------------------------------------
# 내려받기 목록 — 오픈소스(저작권 걱정 없음) + 추천 프리웨어
#   src.type : github(저장소 최신 릴리스) / static(고정 주소) / html(페이지에서 최신 링크 찾기)
# ---------------------------------------------------------------------------

DL_TIMEOUT = 30
UA = "WinCustomGUIBuilder/1.0 (+Windows ISO builder)"

DOWNLOADS = [
    {"id": "7zip", "name": "7-Zip", "license": "LGPL-2.1", "open": True, "default_on": True,
     "desc": "압축 풀기·만들기 (가장 가볍고 빠름)", "args": "/S", "size_hint": 1700000, "winget_id": "7zip.7zip",
     "src": {"type": "github", "repo": "ip7z/7zip", "asset": r"^7z\d+-x64\.exe$"}},
    {"id": "notepadpp", "name": "Notepad++", "license": "GPL-3.0", "open": True, "default_on": True,
     "desc": "가볍고 강력한 문서·코드 편집기", "args": "/S", "size_hint": 7048536, "winget_id": "Notepad++.Notepad++",
     "src": {"type": "github", "repo": "notepad-plus-plus/notepad-plus-plus", "asset": r"^npp\..*\.Installer\.x64\.exe$"}},
    {"id": "vlc", "name": "VLC 미디어 플레이어", "license": "GPL-2.0", "open": True, "default_on": True,
     "desc": "거의 모든 동영상·음악 재생", "args": "/S", "size_hint": 46269360, "winget_id": "VideoLAN.VLC",
     "src": {"type": "html", "page": "https://get.videolan.org/vlc/last/win64/",
             "pattern": r"vlc-[\d.]+-win64\.exe", "base": "https://get.videolan.org/vlc/last/win64/"}},
    {"id": "handbrake", "name": "HandBrake", "license": "GPL-2.0", "open": True, "default_on": False,
     "desc": "동영상 용량 줄이기·변환", "args": "/S", "size_hint": 25331264, "winget_id": "HandBrake.HandBrake",
     "src": {"type": "github", "repo": "HandBrake/HandBrake", "asset": r"^HandBrake-.*-x86_64-Win_GUI\.exe$"}},
    {"id": "imageglass", "name": "ImageGlass", "license": "GPL-3.0", "open": True, "default_on": True,
     "desc": "빠른 이미지 뷰어 (사진 넘겨 보기)", "args": "/qn /norestart", "size_hint": 35405824, "winget_id": "DuongDieuPhap.ImageGlass",
     "src": {"type": "github", "repo": "d2phap/ImageGlass", "asset": r"^ImageGlass_[\d.]+_win-x64\.msi$"}},
    {"id": "keepassxc", "name": "KeePassXC", "license": "GPL-2.0/3.0", "open": True, "default_on": False,
     "desc": "오프라인 비밀번호 금고", "args": "/qn /norestart", "size_hint": 69419008, "winget_id": "KeePassXCTeam.KeePassXC",
     "src": {"type": "github", "repo": "keepassxreboot/keepassxc", "asset": r"^KeePassXC-.*-x64\.msi$"}},
    {"id": "onlyoffice", "name": "ONLYOFFICE Desktop Editors", "license": "AGPL-3.0", "open": True, "default_on": True,
     "desc": "오픈소스 오피스 (엑셀·워드·PPT 호환)", "args": "/VERYSILENT /NORESTART", "size_hint": 299860896, "winget_id": "ONLYOFFICE.DesktopEditors",
     "src": {"type": "github", "repo": "ONLYOFFICE/DesktopEditors", "asset": r"^DesktopEditors_x64\.exe$"}},
    {"id": "rufus", "name": "Rufus", "license": "GPL-3.0", "open": True, "default_on": False, "portable": True,
     "desc": "부팅 USB 만들기 (설치 없이 C:\\Tools에 복사)", "args": "", "size_hint": 1985016, "winget_id": "Rufus.Rufus",
     "src": {"type": "github", "repo": "pbatard/rufus", "asset": r"^rufus-[\d.]+\.exe$"}},
    {"id": "potplayer", "name": "팟플레이어 64비트", "license": "프리웨어 (개인 무료 · 기업용 별도 확인)", "open": False,
     "default_on": False, "desc": "가볍고 자막 잘 되는 동영상 재생기 (오픈소스 아님)", "args": "/S", "size_hint": 51257600, "winget_id": "Daum.PotPlayer",
     "src": {"type": "static", "url": "https://t1.daumcdn.net/potplayer/PotPlayer/Version/Latest/PotPlayerSetup64.exe",
             "filename": "PotPlayerSetup64.exe"}},
    {"id": "everything", "name": "Everything", "license": "프리웨어 (개인·기업 무료)", "open": False, "default_on": False,
     "desc": "파일 이름 초고속 검색 (수십만 개도 즉시)", "args": "/S", "size_hint": 1998736, "winget_id": "voidtools.Everything",
     "src": {"type": "html", "page": "https://www.voidtools.com/downloads/",
             "pattern": r"Everything-1\.4\.[\d.]+\.x64-Setup\.exe", "base": "https://www.voidtools.com/"}},
    {"id": "googledrive", "name": "Google Drive", "license": "무료 공식 앱 (Google)", "open": False, "default_on": False,
     "desc": "내 드라이브·공유 드라이브를 탐색기에서 (클라우드)", "args": "--silent --desktop_shortcut", "size_hint": 280797848, "winget_id": "Google.GoogleDrive",
     "src": {"type": "static", "url": "https://dl.google.com/drive-file-stream/GoogleDriveSetup.exe",
             "filename": "GoogleDriveSetup.exe"}},
    # ---- 문서·오피스 (오픈소스) ----
    {"id": "libreoffice", "name": "LibreOffice", "license": "MPL-2.0", "open": True, "default_on": False,
     "desc": "오픈소스 오피스 (워드·엑셀·PPT 호환, 문서 표준 ODF)", "args": "/qn /norestart",
     "size_hint": 360000000, "glob": "LibreOffice_*_Win_x86-64.msi", "winget_id": "TheDocumentFoundation.LibreOffice",
     "src": {"type": "libreoffice"}},
    {"id": "pdfarranger", "name": "PDF Arranger", "license": "GPL-3.0", "open": True, "default_on": False,
     "desc": "PDF 합치기·나누기·페이지 순서 바꾸기·자르기", "args": "/qn /norestart",
     "size_hint": 63311360, "glob": "pdfarranger-*-windows-installer.msi", "winget_id": "PDFArranger.PDFArranger",
     "src": {"type": "github", "repo": "pdfarranger/pdfarranger",
             "asset": r"^pdfarranger-[\d.]+-windows-installer\.msi$"}},
    {"id": "pdfsam", "name": "PDFsam Basic", "license": "AGPL-3.0", "open": True, "default_on": False,
     "desc": "PDF 병합·분할·회전·페이지 추출", "args": "/qn /norestart",
     "size_hint": 99000000, "glob": "pdfsam-basic-*-windows-x64.msi", "winget_id": "PDFsam.PDFsam",
     "src": {"type": "github", "repo": "torakiki/pdfsam",
             "asset": r"^pdfsam-basic-[\d.]+-windows-x64\.msi$"}},
    # ---- 사진 편집 (오픈소스) ----
    {"id": "gimp", "name": "GIMP", "license": "GPL-3.0", "open": True, "default_on": False,
     "desc": "포토샵 대신 쓰는 본격 사진 편집 (레이어·필터)", "args": "/VERYSILENT /NORESTART",
     "size_hint": 320000000, "glob": "gimp-*-setup*.exe", "winget_id": "GIMP.GIMP.3",
     "src": {"type": "html", "page": "https://download.gimp.org/gimp/v3.0/windows/",
             "pattern": r"gimp-[\d.]+-setup(?:-\d+)?\.exe",
             "base": "https://download.gimp.org/gimp/v3.0/windows/"}},
    {"id": "pinta", "name": "Pinta", "license": "MIT", "open": True, "default_on": False,
     "desc": "가볍게 쓰는 사진 편집·그림 (Paint.NET 대안)", "args": "/S",
     "size_hint": 60723896, "glob": "Pinta-x86_64.exe", "winget_id": "Pinta.Pinta",
     "src": {"type": "github", "repo": "PintaProject/Pinta", "asset": r"^Pinta-x86_64\.exe$"}},
    # ---- 최적화·정리 (오픈소스) ----
    {"id": "bleachbit", "name": "BleachBit", "license": "GPL-3.0", "open": True, "default_on": False,
     "desc": "불필요한 캐시·임시 파일 정리 (디스크 최적화)", "args": "/S",
     "size_hint": 15140856, "glob": "BleachBit-*-setup.exe", "winget_id": "BleachBit.BleachBit",
     "src": {"type": "github", "repo": "bleachbit/bleachbit",
             "asset": r"^BleachBit-[\d.]+-setup\.exe$"}},
]

# 설치할 때 인터넷에서 최신판을 받아 설치하는 앱 (내려받기 파일 없음)
# 내려받은 파일과 짝짓는 이름 규칙 (이미 추가설치 폴더에 있으면 프로그램 목록이 그 파일을 쓴다)
DL_FILE_GLOB = {
    "7zip": "7z*-x64.exe",
    "powertoys": "PowerToysSetup-*-x64.exe",
    "notepadpp": "npp.*.Installer.x64.exe",
    "sharex": "ShareX-*-setup-x64.exe",
    "vlc": "vlc-*-win64.exe",
    "localsend": "LocalSend-*-windows-x86-64.exe",
    "handbrake": "HandBrake-*-x86_64-Win_GUI.exe",
    "imageglass": "ImageGlass_*_win-x64.msi",
    "keepassxc": "KeePassXC-*-x64.msi",
    "onlyoffice": "DesktopEditors_x64.exe",
    "rufus": "rufus-*.exe",
    "potplayer": "PotPlayerSetup64.exe",
    "everything": "Everything-*.x64-Setup.exe",
    "googledrive": "GoogleDriveSetup.exe",
}
for _item in DOWNLOADS:
    _item.setdefault("glob", DL_FILE_GLOB.get(_item["id"], ""))
    _item.setdefault("category", PROGRAM_META.get(_item["id"], (CATEGORY_DEFAULT, ""))[0])
    _item.setdefault("role", PROGRAM_META.get(_item["id"], (CATEGORY_DEFAULT, ""))[1])


# ---------------------------------------------------------------------------
# GitHub 베스트 오픈소스 유틸리티 (2026-11-28 확인)
#   · src 가 있는 것  : 그 저장소의 ‘최신 릴리스’에서 설치 파일을 자동으로 찾아 내려받는다.
#                       (api.github.com/repos/<repo>/releases/latest 의 asset 이름과 실주소 확인됨)
#   · src 가 없는 것  : GitHub 에 설치 파일이 없어(Store/msix 전용) 설치할 때 winget 으로 받는다.
#                       (microsoft/winget-pkgs 매니페스트와 PackageIdentifier 확인됨)
#   · repo  : 확인된 저장소 주소 (프로그램 화면의 ‘저장소’ 버튼이 여는 곳)
# ---------------------------------------------------------------------------

GITHUB_BEST = [
    {"id": "powertoys", "name": "Microsoft PowerToys", "repo": "microsoft/PowerToys",
     "license": "MIT", "open": True, "default_on": False, "group": "github",
     "desc": "화면 분할·이름 일괄 바꾸기·색 추출 등 MS 공식 파워유저 도구",
     "args": "/quiet /norestart", "fallbacks": ["/silent /norestart"], "size_hint": 323977120,
     "glob": "PowerToysSetup-*-x64.exe", "winget_id": "Microsoft.PowerToys",
     "src": {"type": "github", "repo": "microsoft/PowerToys",
             "asset": r"^PowerToysSetup-.*-x64\.exe$"}},
    {"id": "localsend", "name": "LocalSend", "repo": "localsend/localsend",
     "license": "MIT", "open": True, "default_on": True, "group": "github",
     "desc": "PC·휴대폰 무선 파일 전송 (같은 와이파이, 서버 없이)",
     "args": "/S", "size_hint": 19907936, "glob": "LocalSend-*-windows-x86-64.exe",
     "winget_id": "LocalSend.LocalSend",
     "src": {"type": "github", "repo": "localsend/localsend",
             "asset": r"^LocalSend-.*-windows-x86-64\.exe$"}},
    {"id": "sharex", "name": "ShareX", "repo": "ShareX/ShareX",
     "license": "GPL-3.0", "open": True, "default_on": False, "group": "github",
     "desc": "화면 캡처·녹화·자동 저장 (스크롤 캡처까지)",
     "args": "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART", "size_hint": 168213936,
     "glob": "ShareX-*-setup-x64.exe", "winget_id": "ShareX.ShareX",
     "src": {"type": "github", "repo": "ShareX/ShareX", "asset": r"^ShareX-.*-setup-x64\.exe$"}},
    {"id": "flowlauncher", "name": "Flow Launcher", "repo": "Flow-Launcher/Flow.Launcher",
     "license": "MIT", "open": True, "default_on": False, "group": "github",
     "desc": "Alt+Space 로 여는 실행·파일 검색 런처",
     "args": "--silent", "size_hint": 101789184, "glob": "Flow-Launcher-Setup.exe",
     "winget_id": "Flow-Launcher.Flow-Launcher",
     "src": {"type": "github", "repo": "Flow-Launcher/Flow.Launcher",
             "asset": r"^Flow-Launcher-Setup\.exe$"}},
    {"id": "quicklook", "name": "QuickLook", "repo": "QL-Win/QuickLook",
     "license": "GPL-3.0", "open": True, "default_on": False, "group": "github",
     "desc": "스페이스바로 파일 미리보기 (macOS 훑어보기처럼)",
     "args": "/qn /norestart", "size_hint": 94425456, "glob": "QuickLook-*.msi",
     "winget_id": "QL-Win.QuickLook",
     "src": {"type": "github", "repo": "QL-Win/QuickLook", "asset": r"^QuickLook-[\d.]+\.msi$"}},
    {"id": "unigetui", "name": "UniGetUI (구 WingetUI)", "repo": "marticliment/UniGetUI",
     "license": "MIT", "open": True, "default_on": False, "group": "github",
     "desc": "winget·Store·Scoop 프로그램을 한 화면에서 관리",
     "args": "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /ALLUSERS /NoWinGet /NoAutoStart",
     "size_hint": 38432864, "glob": "UniGetUI.Installer.x64.exe",
     "winget_id": "Devolutions.UniGetUI",
     "src": {"type": "github", "repo": "marticliment/UniGetUI",
             "asset": r"^UniGetUI\.Installer\.x64\.exe$"}},
    {"id": "eartrumpet", "name": "EarTrumpet", "repo": "File-New-Project/EarTrumpet",
     "license": "MIT", "open": True, "default_on": False, "group": "github",
     "desc": "앱마다 볼륨을 따로 조절 (Store 판) — 설치할 때 winget 으로 받습니다",
     "winget_id": "File-New-Project.EarTrumpet", "winget_source": "winget", "size_hint": 12000000},
    {"id": "nanazip", "name": "NanaZip", "repo": "M2Team/NanaZip",
     "license": "MIT", "open": True, "default_on": False, "group": "github",
     "desc": "7-Zip 기반 모던 압축 프로그램 (Store 판) — 설치할 때 winget 으로 받습니다",
     "winget_id": "M2Team.NanaZip", "winget_source": "winget", "size_hint": 12293079},
]

# GitHub 베스트에도 분류·역할을 붙인다 (화면에서 분류별로 보여 주기 위해)
for _item in GITHUB_BEST:
    _item.setdefault("category", PROGRAM_META.get(_item["id"], (CATEGORY_DEFAULT, ""))[0])
    _item.setdefault("role", PROGRAM_META.get(_item["id"], (CATEGORY_DEFAULT, ""))[1])

# 설치 파일이 있는 GitHub 베스트는 ‘내려받기 목록’에 그대로 넣어 같은 방식으로 받는다
for _item in GITHUB_BEST:
    if _item.get("src"):
        DOWNLOADS.append(_item)


def github_best_items() -> list[dict]:
    """화면에 보여 줄 GitHub 베스트 목록 (설치 방식까지 정리)"""
    rows = []
    for item in GITHUB_BEST:
        row = dict(item)
        row["how"] = "download" if item.get("src") else "winget"
        row["program_id"] = ("dl:" + item["id"]) if item.get("src") else ("winget:" + item["id"])
        row["url"] = "https://github.com/%s" % item["repo"]
        row["default_on"] = bool(item.get("default_on"))
        row["category"], row["role"] = PROGRAM_META.get(item["id"], (CATEGORY_DEFAULT, ""))
        rows.append(row)
    return rows


def category_order() -> list[str]:
    return list(CATEGORY_ORDER)


def catalog_item(download_id: str):
    """내려받기 id 로 카눌로그 항목 찾기 (GitHub 베스트 포함)"""
    for item in DOWNLOADS:
        if item["id"] == download_id:
            return item
    for item in GITHUB_BEST:
        if item["id"] == download_id:
            return item
    return None


def folder_matches(extra_files=None, downloads=None) -> dict:
    """‘추가설치’ 폴더에 이미 있는 내려받기 항목 — {download_id: 파일 이름}

    같은 앱이 두 름으로 나오지 않게, 폴더에 파일이 있으면 내려받기 목록에서는
    ‘내려받기’ 대신 ‘폴더에 이미 있음’으로 보여 준다(중복 방지).
    """
    extra_files = extra_files if extra_files is not None else scan_extra_files()
    downloads = downloads if downloads is not None else DOWNLOADS
    names = [(Path(f["path"]).name, Path(f["path"]).name.lower()) for f in extra_files if f.get("path")]
    found = {}
    for item in downloads:
        pattern = (item.get("glob") or "").lower()
        if not pattern:
            continue
        for real, name in names:
            if fnmatch.fnmatch(name, pattern):
                found[item["id"]] = real
                break
    return found


def role_of(download_id: str) -> str:
    return PROGRAM_META.get(download_id, (CATEGORY_DEFAULT, ""))[1]


def role_conflicts(programs: list[dict]) -> list[dict]:
    """역할이 겹치는 프로그램 — [{"role":..., "label":..., "names":[...]}]"""
    groups = {}
    for prog in programs or []:
        did = prog.get("download_id")
        role = prog.get("role") or (role_of(did) if did else "")
        if not role:
            continue
        groups.setdefault(role, []).append(prog.get("name") or prog.get("id") or "")
    out = []
    for role, names in groups.items():
        names = [n for n in names if n]
        if len(names) > 1:
            out.append({"role": role, "label": ROLE_LABELS.get(role, role), "names": names})
    return out


def conflict_warning_text(programs: list[dict]) -> str:
    """역할이 겹칠 때 화면에 보여 줄 한 줄 안내 (없으면 빈 문자열)"""
    rows = role_conflicts(programs)
    if not rows:
        return ""
    parts = []
    for row in rows:
        parts.append("%s: %s" % (row["label"], " ↔ ".join(row["names"])))
    return "역할이 겹치는 프로그램이 있습니다 — 하나만 고르는 것을 권합니다. " + " / ".join(parts)


def recommended_ids(extra_files=None, downloads=None, pick_one_per_role=True) -> list[str]:
    """⭐ 추천 필수 유틸 — **오픈소스만** 고른다.

    · RECOMMENDED_IDS 중 open=True 인 것만, 카눌로그 순서대로.
    · 이미 ‘추가설치’ 폴더에 파일이 있으면 그 항목은 ‘file:파일명’ id 로 돌려준다
      (내려받지 않고 그 파일을 쓴다 → 중복 없음).
    · 같은 역할(role)이 둘 이상이면 pick_one_per_role 일 때 하나만 남긴다.
    """
    downloads = downloads if downloads is not None else DOWNLOADS
    in_folder = folder_matches(extra_files, downloads)
    picked, roles = [], set()
    for did in RECOMMENDED_IDS:
        item = catalog_item(did)
        if item is None or not item.get("open"):
            continue                      # 오픈소스가 아니면 추천하지 않는다
        role = item.get("role") or role_of(did)
        if pick_one_per_role and role and role in roles:
            continue
        if role:
            roles.add(role)
        name = in_folder.get(did)
        picked.append("file:" + name if name else "dl:" + did)
    return picked


def recommended_programs(programs: list[dict], extra_files=None) -> list[dict]:
    """추천 오픈소스 목록을 실제 프로그램 항목으로 (화면·테스트용)"""
    wanted = set(recommended_ids(extra_files))
    return [p for p in programs if p.get("id") in wanted]


def open_source_only(downloads=None) -> list[dict]:
    downloads = downloads if downloads is not None else DOWNLOADS
    return [d for d in downloads if d.get("open")]


def find_github_item(name_or_id: str):
    """id 또는 표시 이름으로 GitHub 베스트 항목 찾기"""
    key = str(name_or_id or "").strip().lower()
    for item in GITHUB_BEST:
        if key in (item["id"].lower(), item["name"].lower()):
            return item
    return None


def donate_qr_path() -> Path:
    """후원 QR 그림 경로 (없으면 None 대신 경로만 돌려 준다)"""
    return HERE / DONATE_QR_NAME


WINGET_APPS = [
    {"id": "winget:icloud", "name": "iCloud (Apple)", "desc": "Apple 공식 무료 · Store 최신판 자동 설치",
     "winget_id": "9PKTQ5699M62", "source": "msstore", "found": True, "path": "", "size": 0,
     "kind": "winget", "is_dir": False, "target": "", "args": "", "fallbacks": [],
     "timeout": DEFAULT_TIMEOUT_MIN, "installer": "winget", "mode": "auto",
     "verify": [], "verify_display": ""},
]

# GitHub 베스트 중 설치 파일이 없어 winget 으로 받는 앱 (EarTrumpet · NanaZip)
for _item in GITHUB_BEST:
    if _item.get("src"):
        continue
    WINGET_APPS.append({
        "id": "winget:" + _item["id"],
        "name": _item["name"],
        "desc": _item.get("desc", "") + " · GitHub 베스트",
        "winget_id": _item["winget_id"],
        "source": _item.get("winget_source") or "winget",
        "repo": _item.get("repo", ""),
        "group": "github",
        "license": _item.get("license", ""),
        "open": True,
        "category": PROGRAM_META.get(_item["id"], (CATEGORY_DEFAULT, ""))[0],
        "role": PROGRAM_META.get(_item["id"], (CATEGORY_DEFAULT, ""))[1],
        "found": True, "path": "", "size": int(_item.get("size_hint") or 0),
        "kind": "winget", "is_dir": False, "target": "", "args": "", "fallbacks": [],
        "timeout": DEFAULT_TIMEOUT_MIN, "installer": "winget", "mode": "auto",
        "verify": [], "verify_display": "",
    })


# ---------------------------------------------------------------------------
# 작은 도우미
# ---------------------------------------------------------------------------

def install_timeout(size_hint=0, long=False) -> int:
    """설치 제한 시간(분) — 기본 10분, 큰 프로그램만 20분.

    예전에는 한 프로그램에 20~30분씩 기다려서, 설치가 멈춘 것처럼 보이면
    전체 설치가 오래 걸렸다. 이제는 기본 10분으로 줄이고 큰 것만 20분을 준다.
    """
    if long:
        return LONG_TIMEOUT_MIN
    try:
        if int(size_hint or 0) >= LONG_APP_BYTES:
            return LONG_TIMEOUT_MIN
    except (TypeError, ValueError):
        pass
    return DEFAULT_TIMEOUT_MIN


def human_size(num) -> str:
    try:
        num = float(num)
    except (TypeError, ValueError):
        return "-"
    if num >= 1024 ** 3:
        return "%.1f GB" % (num / 1024 ** 3)
    if num >= 1024 ** 2:
        return "%.0f MB" % (num / 1024 ** 2)
    if num >= 1024:
        return "%.0f KB" % (num / 1024)
    return "%d B" % num


def ps_quote(text: str) -> str:
    """PowerShell 작은따옴표 문자열 안전하게"""
    return "'" + str(text).replace("'", "''") + "'"


def xml_escape(text) -> str:
    return (str(text).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def md5_of(path) -> str:
    import hashlib
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def write_text(path, text, bom=False, crlf=True) -> Path:
    """윈도우 프로그램이 읽는 파일 — 기본 CRLF, 필요하면 UTF-8 BOM"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = text.replace("\r\n", "\n")
    if crlf:
        text = text.replace("\n", "\r\n")
    data = text.encode("utf-8")
    if bom:
        data = b"\xef\xbb\xbf" + data
    path.write_bytes(data)
    return path


# ---------------------------------------------------------------------------
# 스캔
# ---------------------------------------------------------------------------

def package_root() -> Path:
    return HERE


def extra_dir() -> Path:
    return HERE / EXTRA_DIR_NAME


def preset_dir() -> Path:
    return HERE / PRESET_DIR_NAME


def scan_roots() -> list[Path]:
    """ISO·설치 파일을 찾을 폴더 — 프로그램 폴더와 그 위 폴더"""
    roots = [HERE]
    try:
        parent = HERE.parent
        if parent != HERE:
            roots.append(parent)
    except Exception:
        pass
    return [r for r in roots if r.is_dir()]


def detect_iso_kind(name: str, path: str = "") -> str:
    """파일 이름으로 Windows 11 / 10 / 그 밖 판별"""
    text = (str(name) + " " + str(path)).lower()
    if "win11" in text or "windows11" in text or "windows 11" in text:
        return "win11"
    if "win10" in text or "windows10" in text or "windows 10" in text:
        return "win10"
    if re.search(r"2[0-9]{4}[._-]?[0-9]{4}", text) and "client" in text:
        return "win11"
    return "unknown"


def scan_isos(roots=None) -> list[dict]:
    roots = roots or scan_roots()
    seen, found = set(), []
    for root in roots:
        try:
            entries = list(root.iterdir())
        except OSError:
            continue
        for p in entries:
            try:
                if p.is_file() and p.suffix.lower() == ".iso":
                    key = str(p.resolve()).lower()
                    if key in seen:
                        continue
                    seen.add(key)
                    found.append({
                        "path": str(p),
                        "name": p.name,
                        "size": p.stat().st_size,
                        "kind": detect_iso_kind(p.name, str(p)),
                    })
            except OSError:
                continue
    found.sort(key=lambda x: (-x["size"], x["name"]))
    return found


def _match_patterns(folder: Path, patterns) -> Path | None:
    for pattern in patterns:
        hits = sorted(folder.glob(pattern))
        files = [h for h in hits if h.is_file()]
        if files:
            return files[0]
    return None


def find_default_programs(roots=None) -> list[dict]:
    """기본 6종 — 실제 파일이 있는 것만 (없으면 found=False 로 알려 준다)"""
    roots = roots or scan_roots()
    result = []
    for spec in DEFAULT_PROGRAMS:
        item = dict(spec)
        item["found"] = False
        item["path"] = ""
        item["size"] = 0
        if spec.get("folder"):
            for root in roots:
                try:
                    for p in root.iterdir():
                        if not p.is_dir():
                            continue
                        name_ok = any(p.match(pat) for pat in spec.get("patterns", []))
                        if name_ok and (p / "Install" / "Setup.exe").exists():
                            size = sum(f.stat().st_size for f in p.rglob("*") if f.is_file())
                            item.update(found=True, path=str(p), size=size, is_dir=True)
                            break
                except OSError:
                    continue
                if item["found"]:
                    break
        else:
            for root in roots:
                hit = _match_patterns(root, spec["patterns"])
                if hit:
                    item.update(found=True, path=str(hit), size=hit.stat().st_size, is_dir=False)
                    break
        item["kind"] = "default"
        item["target"] = spec["target"]
        item["pattern"] = hit_name_pattern(spec["patterns"][0], spec["target"])
        item["timeout"] = int(spec.get("timeout") or install_timeout(item.get("size")))
        result.append(mark_program(item))
    return result


def hit_name_pattern(first_pattern: str, target: str) -> str:
    """설치 스크립트가 쓸 파일 이름 패턴 (확장자 유지)"""
    ext = os.path.splitext(target)[1] or ".exe"
    if first_pattern.startswith("Sumatra"):
        return "SumatraPDF*" + ext
    if first_pattern.startswith("OBS"):
        return "OBS-Studio*" + ext
    if first_pattern.startswith("Whale"):
        return "WhaleSetup*" + ext
    return "*" + ext


def scan_extra_files(directory=None) -> list[dict]:
    directory = Path(directory or extra_dir())
    found = []
    if not directory.is_dir():
        return found
    try:
        files = [p for p in directory.rglob("*") if p.is_file() and p.suffix.lower() in (".exe", ".msi")]
    except OSError:
        return found
    for p in sorted(files, key=lambda x: x.name.lower()):
        size = p.stat().st_size
        found.append(mark_program({
            "id": "file:" + p.name.lower(),
            "name": p.stem,
            "desc": "추가설치 폴더",
            "path": str(p),
            "size": size,
            "is_dir": False,
            "kind": "extra",
            "found": True,
            "target": p.name,
            "args": dl_args_for_name(p.name),
            "fallbacks": [],
            "timeout": install_timeout(size),
            "verify": [],
            "verify_display": "",
            "portable": p.suffix.lower() in (".exe",) and looks_portable(p.name),
        }))
    return found


def match_catalog_program(item: dict, programs: list[dict]):
    """내려받기 항목에 해당하는 ‘이미 받아 둔 파일’ 프로그램 항목을 찾는다."""
    pattern = (item.get("glob") or "").lower()
    if not pattern:
        return None
    for prog in programs:
        if prog.get("kind") != "extra" or not prog.get("path"):
            continue
        if fnmatch.fnmatch(Path(prog["path"]).name.lower(), pattern):
            return prog
    return None


def find_catalog_programs(downloads=None, extra_files=None) -> list[dict]:
    """내려받기 목록의 유틸을 ‘설치할 프로그램’ 체크박스로도 보여 준다.

    이미 추가설치 폴더에 파일이 있으면 그 파일 항목(scan_extra_files)이 대신하므로
    여기서는 ‘아직 파일이 없는’ 유틸만 만든다.
    """
    downloads = downloads if downloads is not None else DOWNLOADS
    extra_files = extra_files if extra_files is not None else scan_extra_files()
    have = [Path(f["path"]).name.lower() for f in extra_files if f.get("path")]
    result = []
    for item in downloads:
        pattern = item.get("glob")
        if not pattern:
            continue
        if any(fnmatch.fnmatch(name, pattern.lower()) for name in have):
            continue
        result.append(mark_program({
            "id": "dl:" + item["id"],
            "name": item["name"],
            "desc": "%s · %s" % (item["license"], item["desc"]),
            "path": "",
            "size": int(item.get("size_hint") or 0),
            "found": True,
            "is_dir": False,
            "kind": "download",
            "download_id": item["id"],
            "target": item.get("glob", "").replace("*", ""),
            "args": item.get("args", ""),
            "fallbacks": item.get("fallbacks", []),
            "timeout": install_timeout(item.get("size_hint")),
            "verify": [],
            "verify_display": "",
            "portable": bool(item.get("portable")),
            "default_on": bool(item.get("default_on")),
            "license": item.get("license", ""),
            "open": bool(item.get("open")),
            "category": item.get("category") or CATEGORY_DEFAULT,
            "role": item.get("role") or "",
        }))
    return result


def app_from_download(item: dict, path) -> dict:
    """내려받은 파일을 설치 항목으로 바꾼다."""
    path = Path(path)
    size = path.stat().st_size if path.exists() else int(item.get("size_hint") or 0)
    return mark_program({
        "id": "file:" + path.name.lower(),
        "name": item["name"],
        "desc": "%s · %s" % (item["license"], item["desc"]),
        "path": str(path),
        "size": size,
        "found": True,
        "is_dir": False,
        "kind": "extra",
        "target": path.name,
        "args": item.get("args") or dl_args_for_name(path.name),
        "fallbacks": item.get("fallbacks", []),
        "timeout": install_timeout(size),
        "verify": [],
        "verify_display": "",
        "portable": bool(item.get("portable")) or looks_portable(path.name),
    })


def winget_fallback_app(item: dict):
    """내려받기가 안 될 때 쓰는 ‘설치할 때 winget 으로 받기’ 항목.

    GitHub API 는 같은 네트워크에서 시간당 호출 수 제한(403)이 있고,
    회사·학교 네트워크에서는 막힐 수도 있다. 그때도 ISO 제작이 멈추지 않도록
    확인해 둔 winget ID 로 설치를 넘긴다.
    """
    winget_id = (item or {}).get("winget_id")
    if not winget_id:
        return None
    return {
        "id": "winget:" + str(item["id"]),
        "name": item.get("name") or winget_id,
        "desc": "%s · 설치할 때 winget 으로 설치 (내려받기 대신)" % (item.get("license") or ""),
        "path": "", "size": 0, "found": True, "is_dir": False,
        "kind": "winget", "winget_id": winget_id,
        "source": item.get("winget_source") or "winget",
        "target": "", "args": "", "fallbacks": [], "timeout": DEFAULT_TIMEOUT_MIN,
        "installer": "winget", "mode": "auto",
        "verify": [], "verify_display": "",
    }


def find_winget_fallback(download_id: str):
    """내려받기 id 로 winget 대체 항목 찾기 (winget_id 가 있는 모든 프로그램)"""
    item = catalog_item(download_id)
    return winget_fallback_app(item) if item else None


def find_winget_programs() -> list[dict]:
    """설치 때 Store/winget 에서 받는 앱 — 파일이 없어도 체크할 수 있다"""
    return [dict(item) for item in WINGET_APPS]


def looks_portable(name: str) -> bool:
    low = name.lower()
    return low.startswith("rufus-") or "portable" in low


def dl_args_for_name(name: str) -> str:
    """내려받은 유틸에 맞는 무인 옵션 (모르면 빈 값 → 설치 중 자동 판별)"""
    low = name.lower()
    table = [
        ("7z", "/S"), ("notepad", "/S"), ("npp.", "/S"), ("vlc", "/S"), ("potplayer", "/S"),
        ("everything", "/S"), ("localsend", "/S"), ("sharex", "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART"),
        ("handbrake", "/S"), ("powertoys", "/quiet /norestart"), ("qbittorrent", "/S"),
        ("bleachbit", "/S"), ("imageglass", "/qn /norestart"), ("keepassxc", "/qn /norestart"),
        ("onlyoffice", "/VERYSILENT /NORESTART"), ("desktopeditors", "/VERYSILENT /NORESTART"),
    ]
    for key, args in table:
        if key in low:
            return args
    return ""


# ---------------------------------------------------------------------------
# 설치 파일 종류 판별 — 자동 설치 / 직접 설치를 나누기 위해
#   (setup\app_lib.ps1 의 Get-InstallerKind 와 같은 방식: 파일 앞부분에서 표시를 찾는다)
# ---------------------------------------------------------------------------

INSTALLER_SIGNATURE_BYTES = 4 * 1024 * 1024


def detect_installer_kind(path, name="") -> str:
    """설치 파일 종류 — msi / inno / nsis / portable / unknown

    · .msi 는 확장자만으로 알 수 있다.
    · .exe 는 앞부분(4MB)에서 'Inno Setup' · 'Nullsoft' 표시를 찾는다.
    · 이름에 portable 이 들어가면 portable 로 본다.
    알 수 없으면 'unknown' — 이때는 시험 실행하지 않고 '직접 설치'로 둔다.
    """
    filename = str(name or Path(str(path)).name or "")
    ext = os.path.splitext(filename)[1].lower()
    if not ext:
        ext = os.path.splitext(str(path))[1].lower()
    if ext == ".msi":
        return "msi"
    if ext != ".exe":
        return "unknown"
    if looks_portable(filename):
        return "portable"
    try:
        p = Path(path)
        if not p.is_file():
            return "unknown"
        with open(p, "rb") as f:
            head = f.read(INSTALLER_SIGNATURE_BYTES)
    except OSError:
        return "unknown"
    text = head.decode("ascii", "ignore")
    if "Inno Setup" in text:
        return "inno"
    if "Nullsoft" in text:
        return "nsis"
    return "unknown"


def installer_kind_label(kind: str) -> str:
    return INSTALLER_KIND_LABELS.get(str(kind or "").lower(), INSTALLER_KIND_LABELS["unknown"])


def decide_install_mode(installer: str, args: str = "", portable: bool = False) -> str:
    """설치 방식 기본값.

    · 설치 없이 쓰는 프로그램      → 'copy'  (C:\\Tools 로 복사)
    · 무인 옵션이 이미 정해져 있음 → 'auto'  (그 옵션으로 자동 설치)
    · MSI · Inno Setup · NSIS      → 'auto'  (종류별 무인 옵션으로 자동 설치)
    · 알 수 없음                   → 'manual' (바탕 화면 '직접 설치' 폴더로 복사)

    옵션을 바꿔 가며 시험 실행하지 않기 위해, 모르는 것은 직접 설치로 둔다.
    """
    if portable:
        return "copy"
    if str(args or "").strip():
        return "auto"
    if str(installer or "").lower() in ("msi", "inno", "nsis"):
        return "auto"
    return "manual"


def mark_program(app: dict) -> dict:
    """프로그램 항목에 설치 파일 종류와 기본 설치 방식을 붙인다."""
    item = app
    kind_type = item.get("kind")
    if kind_type == "winget":
        item["installer"] = "winget"
        item.setdefault("mode", "auto")
        return item
    if item.get("is_dir"):
        item["installer"] = "folder"
        item.setdefault("mode", "auto")
        return item
    path = item.get("path") or ""
    name = item.get("target") or Path(str(path)).name
    if not item.get("installer"):
        if item.get("portable"):
            installer = "portable"
        else:
            installer = detect_installer_kind(path, name) if path else detect_installer_kind("", name)
        item["installer"] = installer
    if not item.get("mode"):
        item["mode"] = decide_install_mode(installer, item.get("args") or "", bool(item.get("portable")))
    return item


# ---------------------------------------------------------------------------
# 수동 IP (유선 랜 · IPv4) 설정
# ---------------------------------------------------------------------------

DEFAULT_SUBNET_MASK = "255.255.255.0"


def _net_parse_ip(value):
    import ipaddress
    text = str(value or "").strip()
    if not text:
        return None
    try:
        return ipaddress.IPv4Address(text)
    except ValueError:
        return None


def _net_parse_mask(value):
    import ipaddress
    text = str(value or "").strip()
    if not text:
        return None
    try:
        net = ipaddress.IPv4Network("0.0.0.0/" + text, strict=False)
    except ValueError:
        return None
    if str(net.netmask) != text:
        return None
    return net


def validate_network(opts: dict) -> list[str]:
    """수동 IP 설정 점검 — 문제가 있으면 한국어 문장 목록을 돌려준다(없으면 정상)."""
    import ipaddress
    if not opts.get("manual_ip"):
        return []
    problems = []
    ip = _net_parse_ip(opts.get("ip_address"))
    mask = _net_parse_mask(opts.get("subnet_mask") or DEFAULT_SUBNET_MASK)
    gw = _net_parse_ip(opts.get("gateway"))
    dns1 = str(opts.get("dns_primary") or "").strip()
    dns2 = str(opts.get("dns_secondary") or "").strip()

    if not str(opts.get("ip_address") or "").strip():
        problems.append("IP 주소를 입력해 주세요.")
    elif ip is None:
        problems.append("IP 주소 형식이 아닙니다: %s (예: 192.168.0.10)" % opts.get("ip_address"))

    if not str(opts.get("subnet_mask") or "").strip():
        problems.append("서브넷 마스크를 입력해 주세요.")
    elif mask is None:
        problems.append("서브넷 마스크 형식이 아닙니다: %s (예: 255.255.255.0)" % opts.get("subnet_mask"))

    if not str(opts.get("gateway") or "").strip():
        problems.append("게이트웨이를 입력해 주세요.")
    elif gw is None:
        problems.append("게이트웨이 형식이 아닙니다: %s (예: 192.168.0.1)" % opts.get("gateway"))

    net = None                      # IP 와 마스크로 정해지는 대역
    if ip is not None and mask is not None:
        try:
            net = ipaddress.IPv4Network("%s/%d" % (ip, mask.prefixlen), strict=False)
        except ValueError:
            net = None

    if net is not None:
        if ip in (net.network_address, net.broadcast_address):
            problems.append("%s 은(는) 이 대역에서 쓸 수 없는 주소입니다(네트워크·브로드캐스트 주소)." % ip)
        if gw is not None and gw not in net:
            problems.append("게이트웨이 %s 은(는) IP 대역(%s)과 다릅니다. 같은 대역의 공유기 주소를 넣어 주세요."
                            % (gw, net.with_prefixlen))

    for label, value in (("기본 DNS", dns1), ("보조 DNS", dns2)):
        if value and _net_parse_ip(value) is None:
            problems.append("%s 주소 형식이 아닙니다: %s" % (label, value))
    return problems


def network_prefix_length(mask: str) -> int:
    parsed = _net_parse_mask(mask or DEFAULT_SUBNET_MASK)
    return int(parsed.prefixlen) if parsed else 24


def build_network_ini(opts: dict) -> str:
    """설치 스크립트가 읽을 network.ini (C:\\Setup\\network.ini)."""
    enabled = "1" if opts.get("manual_ip") else "0"
    lines = [
        "# network.ini — 첫 로그온에 유선 랜 IPv4 주소를 이 값으로 바꿉니다.",
        "# USB 루트에 같은 이름(network.ini)으로 두면 이 파일보다 먼저 읽힙니다.",
        "# ENABLED=1 이면 적용, 0 이면 그대로 둡니다 (자동 IP).",
        "ENABLED=%s" % enabled,
        "IP=%s" % (str(opts.get("ip_address") or "").strip() if opts.get("manual_ip") else ""),
        "MASK=%s" % (str(opts.get("subnet_mask") or "").strip() if opts.get("manual_ip") else ""),
        "GATEWAY=%s" % (str(opts.get("gateway") or "").strip() if opts.get("manual_ip") else ""),
        "DNS1=%s" % (str(opts.get("dns_primary") or "").strip() if opts.get("manual_ip") else ""),
        "DNS2=%s" % (str(opts.get("dns_secondary") or "").strip() if opts.get("manual_ip") else ""),
    ]
    return "\n".join(lines) + "\n"


NETWORK_INI_SAMPLE = """# network.ini — PC 마다 IP 를 바꾸고 싶을 때 쓰는 예시 파일입니다.
#
# 쓰는 법
#   1) 이 파일 이름을 network.ini 로 바꿉니다.
#   2) USB(부팅 USB·Ventoy) 맨 위(루트)에 넣습니다.
#      → 윈도우를 설치하는 PC 마다 ISO 를 다시 만들지 않고 IP 만 바꿀 수 있습니다.
#      (C:\\Setup\\network.ini 는 ISO 를 만들 때 넣은 값입니다. USB 루트 파일이 있으면 그 값이 이깁니다.)
#   3) ENABLED=1 로 두면 첫 로그온에 유선 랜 주소를 이 값으로 바꿉니다.
#      ENABLED=0 이면 건드리지 않습니다(자동 IP).
#
#  · 유선 랜(이더넷)에만 적용합니다. Wi-Fi·가상 어댑터는 건드리지 않습니다.
#  · 랜선이 꽂힌 어댑터를 먼저 고릅니다.
#  · 형식이 틀리거나 적용에 실패하면 자동 IP(DHCP)로 되돌리고 설치를 계속합니다.
#  · 결과는 C:\\SetupLogs\\network.log 에 남습니다.

ENABLED=1
IP=192.168.0.10
MASK=255.255.255.0
GATEWAY=192.168.0.1
DNS1=168.126.63.1
DNS2=168.126.63.2
"""


# ---------------------------------------------------------------------------
# 옵션 기본값 · 프리셋
# ---------------------------------------------------------------------------

def default_options() -> dict:
    return {
        "source_iso": "",
        "edition": "Pro",              # Pro / Home / ask
        "account": "User",
        "computer_name": "",
        "auto_logon": True,
        "partition": "manual",         # manual / auto
        "bypass_tpm": True,
        "bypass_nro": True,
        "auto_reboot": True,
        "extra_usb": True,
        "out_dir": str(HERE),
        "iso_name": "Windows11_Custom.iso",
        "work_dir": "C:\\WinBuild",
        "iso_label": "WIN_CUSTOM",
        "install_adk": True,
        # 수동 IP (유선 랜 · IPv4) — 기본은 꺼짐(자동 IP)
        "manual_ip": False,
        "ip_address": "",
        "subnet_mask": DEFAULT_SUBNET_MASK,
        "gateway": "",
        "dns_primary": "",
        "dns_secondary": "",
    }


def preset_paths() -> list[Path]:
    directory = preset_dir()
    if not directory.is_dir():
        return []
    return sorted(p for p in directory.glob("*.json") if p.is_file())


def load_preset(path) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    opts = default_options()
    opts.update(data.get("options", {}))
    return {
        "name": data.get("name") or Path(path).stem,
        "options": opts,
        "programs": list(data.get("programs", [])),
        "program_modes": dict(data.get("program_modes") or {}),
        "program_args": dict(data.get("program_args") or {}),
        "bloat": list(data.get("bloat", [])),
        "downloads": list(data.get("downloads", [])),
    }


def save_preset(path, name, options, programs, bloat, downloads,
                program_modes=None, program_args=None) -> Path:
    payload = {
        "name": name,
        "options": options,
        "programs": programs,
        "bloat": bloat,
        "downloads": downloads,
    }
    if program_modes:
        payload["program_modes"] = program_modes
    if program_args:
        payload["program_args"] = program_args
    return write_text(Path(path), json.dumps(payload, ensure_ascii=False, indent=2), bom=True)


def default_presets() -> dict:
    default_ids = [p["id"] for p in DEFAULT_PROGRAMS]
    recommend_bloat = [b["id"] for b in BLOAT_ITEMS if b.get("recommend")]
    office = default_options()
    office.update({
        "edition": "Pro", "account": "User", "auto_logon": True, "partition": "manual",
        "bypass_tpm": True, "bypass_nro": True, "auto_reboot": True, "extra_usb": True,
        "iso_name": "Windows11_사무용.iso",
    })
    clean = default_options()
    clean.update({
        "edition": "Pro", "account": "User", "auto_logon": True, "partition": "manual",
        "bypass_tpm": True, "bypass_nro": True, "auto_reboot": False, "extra_usb": False,
        "iso_name": "Windows11_순정최소.iso",
    })
    return {
        "사무용_추천": {"name": "사무용 추천", "options": office, "programs": default_ids,
                          "bloat": recommend_bloat,
                          "downloads": [d["id"] for d in DOWNLOADS if d.get("default_on")]},
        "순정_최소설치": {"name": "순정 최소 설치", "options": clean, "programs": [],
                          "bloat": [], "downloads": []},
    }


# ---------------------------------------------------------------------------
# autounattend.xml 생성
# ---------------------------------------------------------------------------

def build_autounattend(opts: dict) -> str:
    edition = (opts.get("edition") or "Pro").strip()
    account = safe_account(opts.get("account") or "User")
    computer = safe_computer(opts.get("computer_name") or "")
    bypass_tpm = bool(opts.get("bypass_tpm"))
    bypass_nro = bool(opts.get("bypass_nro"))
    auto_part = (opts.get("partition") or "manual") == "auto"
    auto_logon = bool(opts.get("auto_logon", True))
    win10 = (opts.get("iso_kind") or "") == "win10"
    osname = "Windows 10" if win10 else "Windows 11"

    L = []
    add = L.append
    add('<?xml version="1.0" encoding="utf-8"?>')
    add('<!--')
    add('  %s 커스텀 무인 설치 응답 파일' % osname)
    add('  윈도우 커스텀 GUI 빌더 %s · %s 가 %s 에 만들었습니다.' % (VERSION, CREDIT, time.strftime("%Y-%m-%d %H:%M")))
    add('  이 파일이 ISO 루트에 있으면 설치 프로그램이 자동으로 읽습니다.')
    add('-->')
    add('<unattend xmlns="urn:schemas-microsoft-com:unattend">')

    # ---------------- windowsPE ----------------
    add('  <settings pass="windowsPE">')
    add('    <component name="Microsoft-Windows-International-Core-WinPE" processorArchitecture="amd64" '
        'publicKeyToken="31bf3856ad364e35" language="neutral" versionScope="nonSxS" '
        'xmlns:wcm="http://schemas.microsoft.com/WMIConfig/2002/State" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">')
    for tag in ("SetupUILanguage", "InputLocale", "SystemLocale", "UILanguage", "UserLocale"):
        value = "ko-KR"
        if tag == "SetupUILanguage":
            add('      <SetupUILanguage><UILanguage>%s</UILanguage></SetupUILanguage>' % value)
        else:
            add('      <%s>%s</%s>' % (tag, value, tag))
    add('    </component>')

    add('    <component name="Microsoft-Windows-Setup" processorArchitecture="amd64" '
        'publicKeyToken="31bf3856ad364e35" language="neutral" versionScope="nonSxS" '
        'xmlns:wcm="http://schemas.microsoft.com/WMIConfig/2002/State" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">')

    if bypass_tpm:
        add('      <!-- 구형 PC 호환: TPM·보안부팅·RAM·CPU·저장장치 검사 우회 -->')
        add('      <RunSynchronous>')
        for i, key in enumerate(("BypassTPMCheck", "BypassSecureBootCheck", "BypassRAMCheck",
                                 "BypassCPUCheck", "BypassStorageCheck"), start=1):
            add('        <RunSynchronousCommand wcm:action="add">')
            add('          <Order>%d</Order>' % i)
            add('          <Path>reg add HKLM\\SYSTEM\\Setup\\LabConfig /v %s /t REG_DWORD /d 1 /f</Path>' % key)
            add('        </RunSynchronousCommand>')
        add('      </RunSynchronous>')

    if auto_part:
        add('      <!-- 고급: 디스크 0번 전체를 지우고 UEFI(GPT) 방식으로 자동 설치 -->')
        add('      <DiskConfiguration>')
        add('        <Disk wcm:action="add">')
        add('          <DiskID>0</DiskID>')
        add('          <WillWipeDisk>true</WillWipeDisk>')
        add('          <CreatePartitions>')
        add('            <CreatePartition wcm:action="add"><Order>1</Order><Type>EFI</Type><Size>300</Size></CreatePartition>')
        add('            <CreatePartition wcm:action="add"><Order>2</Order><Type>MSR</Type><Size>16</Size></CreatePartition>')
        add('            <CreatePartition wcm:action="add"><Order>3</Order><Type>Primary</Type><Extend>true</Extend></CreatePartition>')
        add('          </CreatePartitions>')
        add('          <ModifyPartitions>')
        add('            <ModifyPartition wcm:action="add"><Order>1</Order><PartitionID>1</PartitionID><Label>System</Label><Format>FAT32</Format></ModifyPartition>')
        add('            <ModifyPartition wcm:action="add"><Order>2</Order><PartitionID>3</PartitionID><Label>Windows</Label><Format>NTFS</Format><Letter>C</Letter></ModifyPartition>')
        add('          </ModifyPartitions>')
        add('        </Disk>')
        add('        <WillShowUI>OnError</WillShowUI>')
        add('      </DiskConfiguration>')

    add('      <ImageInstall>')
    add('        <OSImage>')
    if edition.lower() != "ask":
        add('          <InstallFrom>')
        add('            <MetaData wcm:action="add">')
        add('              <Key>/IMAGE/INDEX</Key>')
        add('              <Value>__IMAGE_INDEX__</Value>')
        add('            </MetaData>')
        add('          </InstallFrom>')
    if auto_part:
        add('          <InstallTo><DiskID>0</DiskID><PartitionID>3</PartitionID></InstallTo>')
    add('          <WillShowUI>%s</WillShowUI>' % ("AlwaysShow" if edition.lower() == "ask" else "OnError"))
    add('        </OSImage>')
    add('      </ImageInstall>')
    add('      <UserData><AcceptEula>true</AcceptEula><Overwrite>true</Overwrite></UserData>')
    add('    </component>')
    add('  </settings>')

    # ---------------- specialize ----------------
    add('  <settings pass="specialize">')
    add('    <component name="Microsoft-Windows-Shell-Setup" processorArchitecture="amd64" '
        'publicKeyToken="31bf3856ad364e35" language="neutral" versionScope="nonSxS" '
        'xmlns:wcm="http://schemas.microsoft.com/WMIConfig/2002/State" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">')
    add('      <TimeZone>Korea Standard Time</TimeZone>')
    add('      <RegisteredOwner>%s</RegisteredOwner>' % xml_escape(account))
    add('      <RegisteredOrganization>%s</RegisteredOrganization>' % xml_escape(account))
    if computer:
        add('      <ComputerName>%s</ComputerName>' % xml_escape(computer))
    add('    </component>')
    if bypass_nro:
        add('    <component name="Microsoft-Windows-Deployment" processorArchitecture="amd64" '
            'publicKeyToken="31bf3856ad364e35" language="neutral" versionScope="nonSxS" '
            'xmlns:wcm="http://schemas.microsoft.com/WMIConfig/2002/State" '
            'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">')
        add('      <RunSynchronous>')
        add('        <RunSynchronousCommand wcm:action="add">')
        add('          <Order>1</Order>')
        add('          <Path>reg add HKLM\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\OOBE /v BypassNRO /t REG_DWORD /d 1 /f</Path>')
        add('        </RunSynchronousCommand>')
        add('      </RunSynchronous>')
        add('    </component>')
    add('  </settings>')

    # ---------------- oobeSystem ----------------
    add('  <settings pass="oobeSystem">')
    add('    <component name="Microsoft-Windows-International-Core" processorArchitecture="amd64" '
        'publicKeyToken="31bf3856ad364e35" language="neutral" versionScope="nonSxS" '
        'xmlns:wcm="http://schemas.microsoft.com/WMIConfig/2002/State" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">')
    add('      <InputLocale>ko-KR</InputLocale>')
    add('      <SystemLocale>ko-KR</SystemLocale>')
    add('      <UILanguage>ko-KR</UILanguage>')
    add('      <UserLocale>ko-KR</UserLocale>')
    add('    </component>')
    add('    <component name="Microsoft-Windows-Shell-Setup" processorArchitecture="amd64" '
        'publicKeyToken="31bf3856ad364e35" language="neutral" versionScope="nonSxS" '
        'xmlns:wcm="http://schemas.microsoft.com/WMIConfig/2002/State" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">')
    add('      <OOBE>')
    add('        <HideEULAPage>true</HideEULAPage>')
    add('        <HideOEMRegistrationScreen>true</HideOEMRegistrationScreen>')
    add('        <HideOnlineAccountScreens>true</HideOnlineAccountScreens>')
    add('        <HideWirelessSetupInOOBE>true</HideWirelessSetupInOOBE>')
    add('        <NetworkLocation>Work</NetworkLocation>')
    add('        <ProtectYourPC>3</ProtectYourPC>')
    add('      </OOBE>')
    add('      <UserAccounts>')
    add('        <LocalAccounts>')
    add('          <LocalAccount wcm:action="add">')
    add('            <Name>%s</Name>' % account)
    add('            <DisplayName>%s</DisplayName>' % account)
    add('            <Group>Administrators</Group>')
    add('            <Password><Value></Value><PlainText>true</PlainText></Password>')
    add('          </LocalAccount>')
    add('        </LocalAccounts>')
    add('      </UserAccounts>')
    if auto_logon:
        add('      <AutoLogon>')
        add('        <Username>%s</Username>' % account)
        add('        <Password><Value></Value><PlainText>true</PlainText></Password>')
        add('        <Enabled>true</Enabled>')
        add('        <LogonCount>1</LogonCount>')
        add('      </AutoLogon>')
    add('      <FirstLogonCommands>')
    if (opts.get("mode") or "iso") == "ventoy":
        # Ventoy USB 판 — USB 어디에 있든 Setup\bootstrap.ps1 을 찾아 실행한다
        ps_one = (
            "$src=$null; "
            "foreach($v in (Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=2 or DriveType=3')) { "
            "$p=Join-Path ($v.DeviceID+'\\') 'Setup\\bootstrap.ps1'; "
            "if (Test-Path -LiteralPath $p) { $src=$p; break } }; "
            "if ($src) { & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $src }"
        )
        usb_cmd = ('powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "& { %s }"' % ps_one)
        usb_cmd = usb_cmd.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        add('        <SynchronousCommand wcm:action="add">')
        add('          <Order>1</Order>')
        add('          <Description>USB의 Setup 폴더로 설치 시작</Description>')
        add('          <CommandLine>%s</CommandLine>' % usb_cmd)
        add('          <RequiresUserInput>false</RequiresUserInput>')
        add('        </SynchronousCommand>')
        add('      </FirstLogonCommands>')
        add('      <TimeZone>Korea Standard Time</TimeZone>')
        add('    </component>')
        add('  </settings>')
        add('</unattend>')
        return "\n".join(L) + "\n"
    add('        <SynchronousCommand wcm:action="add">')
    add('          <Order>1</Order>')
    add('          <Description>네트워크(수동 IP) 설정</Description>')
    add('          <CommandLine>powershell.exe -NoProfile -ExecutionPolicy Bypass -File "C:\\Setup\\set_network.ps1"</CommandLine>')
    add('          <RequiresUserInput>false</RequiresUserInput>')
    add('        </SynchronousCommand>')
    add('        <SynchronousCommand wcm:action="add">')
    add('          <Order>2</Order>')
    add('          <Description>윈도우 기본 앱 정리</Description>')
    add('          <CommandLine>powershell.exe -NoProfile -ExecutionPolicy Bypass -File "C:\\Setup\\remove_bloat.ps1"</CommandLine>')
    add('          <RequiresUserInput>false</RequiresUserInput>')
    add('        </SynchronousCommand>')
    add('        <SynchronousCommand wcm:action="add">')
    add('          <Order>3</Order>')
    add('          <Description>프로그램 자동 설치</Description>')
    add('          <CommandLine>powershell.exe -NoProfile -ExecutionPolicy Bypass -File "C:\\Setup\\install_apps.ps1"</CommandLine>')
    add('          <RequiresUserInput>false</RequiresUserInput>')
    add('        </SynchronousCommand>')
    add('      </FirstLogonCommands>')
    add('      <TimeZone>Korea Standard Time</TimeZone>')
    add('    </component>')
    add('  </settings>')
    add('</unattend>')
    return "\n".join(L) + "\n"


def safe_account(name: str) -> str:
    name = (name or "User").strip()
    name = re.sub(r"[^0-9A-Za-z가-힣_.-]", "", name)
    return name[:20] or "User"


def safe_computer(name: str) -> str:
    name = (name or "").strip().upper().replace(" ", "-")
    name = re.sub(r"[^0-9A-Z-]", "", name)
    return name[:15]


# ---------------------------------------------------------------------------
# install_apps.ps1 생성
# ---------------------------------------------------------------------------

PS_HEADER = """# -*- coding: utf-8 -*-
<#
  install_apps.ps1 — 첫 로그온 자동 설치 (윈도우 커스텀 GUI 빌더가 만들었습니다)

  실행 시점 : 윈도우 설치 후 첫 로그온 1회 (autounattend.xml 의 FirstLogonCommands)
  실행 순서 : 1) set_network.ps1(수동 IP) → 2) remove_bloat.ps1 → 3) install_apps.ps1
  실행 위치 : C:\\Setup\\install_apps.ps1
  설치 파일 : C:\\Setup\\Apps  (+ C:\\Setup\\Apps\\Extra : 추가 프로그램)
  로그      : C:\\SetupLogs\\install_apps.log

  설치 방식 (프로그램마다 고른 대로)
    - 자동 설치 : 무인 옵션으로 조용히 설치합니다.
    - 직접 설치 : 바탕 화면의 [직접 설치] 폴더로 설치 파일만 복사합니다.
    - 복사만    : C:\\Tools 에 파일을 복사하고 바로 가기를 만듭니다.
  자동 설치가 실패한 파일도 [직접 설치] 폴더로 옮깁니다.
  다음 로그온 때 설치 창을 자동으로 다시 여는 예약(RunOnce)은 하지 않습니다.

  선택한 프로그램
{app_lines}

  이미 설치된 프로그램은 건너뛰므로 몇 번을 다시 실행해도 안전합니다.
#>

param(
    [switch]$NoExtraApps,
    [switch]$NoReboot
)

$SetupDir = $PSScriptRoot
if ([string]::IsNullOrWhiteSpace($SetupDir)) {{ $SetupDir = 'C:\\Setup' }}

$libPath = Join-Path $SetupDir 'app_lib.ps1'
if (-not (Test-Path -LiteralPath $libPath)) {{
    Write-Host ('공통 스크립트가 없습니다: ' + $libPath) -ForegroundColor Red
    Start-Sleep -Seconds 20
    exit 1
}}
. $libPath

$AppsDir = Join-Path $SetupDir 'Apps'
{apps_dir_block}
$ExtraDir = Join-Path $AppsDir 'Extra'
$ConfigFile = Join-Path $SetupDir 'install_config.ini'

$AutoReboot = {auto_reboot}
if (Test-Path -LiteralPath $ConfigFile) {{
    foreach ($line in @(Get-Content -LiteralPath $ConfigFile -Encoding UTF8 -ErrorAction SilentlyContinue)) {{
        if ($line -match '^\\s*AUTO_REBOOT\\s*=\\s*(\\d)\\s*$') {{
            $AutoReboot = ($matches[1] -eq '1')
        }}
    }}
}}
if ($NoReboot) {{ $AutoReboot = $false }}

Write-InstallBanner '커스텀 윈도우 - 프로그램 자동 설치'
Write-InstallLog ('시작: ' + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'))
Write-InstallLog ('컴퓨터: ' + $env:COMPUTERNAME + ' / 사용자: ' + $env:USERNAME)
Write-InstallLog ('설치 파일 폴더: ' + $AppsDir)
Write-InstallLog ('설치 후 자동 재시작: ' + $AutoReboot)

try {{
    $os = Get-CimInstance -ClassName Win32_OperatingSystem -ErrorAction Stop
    Write-InstallLog ('운영체제: ' + $os.Caption + ' (' + $os.Version + ')')
}}
catch {{ }}

if (-not (Test-Path -LiteralPath $AppsDir)) {{
    Write-InstallLog ('설치 파일 폴더가 없습니다: ' + $AppsDir) 'Red'
    Start-Sleep -Seconds 30
    exit 1
}}

$results = New-Object System.Collections.ArrayList

"""


def installer_patterns(app: dict) -> list[str]:
    """설치 스크립트가 찾을 파일 이름 목록 — **정확한 파일 이름을 맨 앞에** 둔다.

    예전에는 pattern 이 없는 항목(내려받은 유틸·추가설치 폴더 파일)이 '*.exe' 로
    찾아져서, 여러 개를 고르면 늘 첫 번째 파일 하나만 실행되는 버그가 있었다.
    ISO 안에서는 파일 이름이 target 과 같으므로 target 이 곧 정확한 이름이다.
    """
    target = str(app.get("target") or "").strip()
    pattern = str(app.get("pattern") or "").strip()
    out = []
    if target:
        out.append(target)
    if pattern and pattern not in out:
        out.append(pattern)
    if not out:
        out.append("*.exe")
    return out


def app_manual_block(app: dict) -> str:
    """[직접 설치] 블록 — 설치하지 않고 바탕 화면 '직접 설치' 폴더로 복사만 한다.

    알 수 없는 방식의 설치 파일이나, 사용자가 '직접 설치'를 고른 프로그램에 쓴다.
    옵션을 바꿔 가며 시험 실행하지 않고, 사용자가 직접 실행하도록 파일만 모아 둔다.
    """
    lines = []
    lines.append('# ---------------------------------------------------------------------------')
    lines.append('# %s — 직접 설치 (파일만 복사)' % (app.get("name") or "프로그램"))
    if app.get("desc"):
        lines.append('#   %s' % app["desc"])
    lines.append('# ---------------------------------------------------------------------------')
    if app.get("is_dir") and app.get("inner_installer"):
        lines.append("$f = Get-Item -LiteralPath (Join-Path $AppsDir %s) -ErrorAction SilentlyContinue"
                     % ps_quote(app.get("target")))
    else:
        lines.append("$f = Find-InstallerFile -AppDir $AppsDir -Patterns @(%s)"
                     % ", ".join(ps_quote(x) for x in installer_patterns(app)))
    lines.append("$r = Copy-InstallerForManual -Name %s -FilePath $(if ($f) { $f.FullName } else { '' })"
                 % ps_quote(app.get("name") or "프로그램"))
    lines.append("[void]$results.Add($r)")
    lines.append("")
    return "\n".join(lines)


def app_install_block(app: dict) -> str:
    """프로그램 하나 설치 블록"""
    if (app.get("mode") or "auto") == "manual":
        return app_manual_block(app)

    name = ps_quote(app.get("name") or "프로그램")
    patterns = installer_patterns(app)
    args = app.get("args") or ""
    fallbacks = [f for f in (app.get("fallbacks") or []) if f]
    timeout = int(app.get("timeout") or DEFAULT_TIMEOUT_MIN)
    verify = app.get("verify") or []
    display = app.get("verify_display") or ""

    lines = []
    lines.append('# ---------------------------------------------------------------------------')
    lines.append('# %s' % (app.get("name") or "프로그램"))
    if app.get("desc"):
        lines.append('#   %s' % app["desc"])
    lines.append('# ---------------------------------------------------------------------------')
    if app.get("is_dir") and app.get("inner_installer"):
        inner = app["inner_installer"].replace("\\", "\\\\")
        lines.append("$f = Join-Path $AppsDir '%s\\%s'" % (app.get("target"), app["inner_installer"]))
        lines.append("if (-not (Test-Path -LiteralPath $f)) { $f = $null }")
    else:
        lines.append("$f = Find-InstallerFile -AppDir $AppsDir -Patterns @(%s)"
                     % ", ".join(ps_quote(x) for x in patterns))
    file_expr = "$(if ($f) { $f.FullName } else { '' })"
    parts = ["-Name " + name, "-FilePath " + file_expr]
    if args:
        parts.append("-Arguments " + ps_quote(args))
    if fallbacks:
        parts.append("-FallbackArguments @(%s)" % ", ".join(ps_quote(x) for x in fallbacks))
    if not args:
        parts.append("-AllowGenericAttempts")
    if verify:
        parts.append("-VerifyPaths @(%s)" % ", ".join(verify))
    if display:
        parts.append("-VerifyDisplayName " + ps_quote(display))
    if app.get("workdir_sub"):
        parts.append("-WorkingDirectory (Join-Path $AppsDir %s)" % ps_quote(app["workdir_sub"]))
    parts.append("-TimeoutMinutes %d" % timeout)
    parts.append("-SkipIfPresent")

    lines.append("$r = Invoke-AppInstall `")
    for i, part in enumerate(parts):
        tail = " `" if i < len(parts) - 1 else ""
        lines.append("    %s%s" % (part, tail))
    lines.append("[void]$results.Add($r)")
    lines.append("")
    return "\n".join(lines)


def build_install_apps_ps1(opts: dict, apps: list[dict]) -> str:
    app_lines = ""
    if apps:
        for app in apps:
            suffix = "  → 직접 설치" if (app.get("mode") or "auto") == "manual" else ""
            app_lines += "    - %s%s\n" % (app.get("name") or "프로그램", suffix)
    else:
        app_lines += "    - (선택한 기본 프로그램 없음 — 추가 프로그램만 설치)\n"
    auto_reboot = "$true" if opts.get("auto_reboot", True) else "$false"
    ventoy = (opts.get("mode") or "iso") == "ventoy"
    if ventoy:
        # Ventoy USB 판: 설치 파일이 USB 의 ExtraApps 폴더에 있다 (C:\Apps 로 복사하지 않는다)
        apps_dir_block = (
            "# Ventoy USB 판 — USB 의 ExtraApps 폴더에 있는 설치 파일을 쓴다\n"
            "$usbApps = Find-ExtraAppsFolder\n"
            "if ($usbApps) {\n"
            "    $AppsDir = $usbApps\n"
            "    Write-InstallLog ('설치 파일 폴더(USB): ' + $AppsDir)\n"
            "}"
        )
    else:
        apps_dir_block = ""
    head = PS_HEADER.format(app_lines=app_lines.rstrip("\n"), auto_reboot=auto_reboot,
                            apps_dir_block=apps_dir_block)

    body = []
    portable = [a for a in apps if a.get("portable") and (a.get("mode") or "auto") != "manual"]
    manual = [a for a in apps if (a.get("mode") or "auto") == "manual"]
    winget_apps = [a for a in apps if a.get("kind") == "winget" and (a.get("mode") or "auto") != "manual"
                   and not a.get("portable")]
    normal = [a for a in apps if not a.get("portable") and a.get("kind") != "winget"
              and (a.get("mode") or "auto") != "manual"]

    for app in normal:
        body.append(app_install_block(app))

    if winget_apps:
        body.append("# ---------------------------------------------------------------------------")
        body.append("# 설치할 때 인터넷에서 최신판을 받는 앱 (Microsoft Store / winget)")
        body.append("# ---------------------------------------------------------------------------")
        for app in winget_apps:
            body.append("$r = Invoke-WingetInstall -Name %s -Id %s -Source %s -TimeoutMinutes %d" % (
                ps_quote(app.get("name")), ps_quote(app.get("winget_id")),
                ps_quote(app.get("source") or "msstore"),
                int(app.get("timeout") or DEFAULT_TIMEOUT_MIN)))
            body.append("[void]$results.Add($r)")
            body.append("")

    if portable:
        body.append("# ---------------------------------------------------------------------------")
        body.append("# 설치 없이 쓰는 프로그램 — C:\\\\Tools 로 복사하고 바탕 화면 바로가기")
        body.append("# ---------------------------------------------------------------------------")
        body.append("$toolsDir = 'C:\\\\Tools'")
        body.append("if (-not (Test-Path -LiteralPath $toolsDir)) { New-Item -ItemType Directory -Path $toolsDir -Force | Out-Null }")
        body.append("$portable = Invoke-PortableCopy -AppsDir $AppsDir -ToolsDir $toolsDir")
        body.append("if ($portable -ne $null) {")
        body.append("    Write-InstallLog ('설치 없이 쓰는 프로그램: ' + $portable.Count + '개를 C:\\\\Tools 에 두었습니다.')")
        body.append("}")
        body.append("")

    if manual:
        body.append("# ---------------------------------------------------------------------------")
        body.append("# 직접 설치 — 바탕 화면의 '직접 설치' 폴더로 복사만 합니다 (사용자가 직접 실행)")
        body.append("# ---------------------------------------------------------------------------")
        body.append("$manualDir = Get-ManualInstallDir")
        body.append("Write-InstallLog ('직접 설치 폴더: ' + $manualDir)")
        for app in manual:
            body.append(app_manual_block(app))

    body.append("# ---------------------------------------------------------------------------")
    body.append("# 추가 프로그램 (추가설치 폴더 / USB 루트 ExtraApps)")
    body.append("# ---------------------------------------------------------------------------")
    body.append("$extraSummary = $null")
    body.append("if (-not $NoExtraApps) {")
    if ventoy:
        skip = [str(a.get("target") or Path(str(a.get("path") or "")).name) for a in apps]
        skip = [s for s in skip if s]
        if skip:
            body.append("    # 기본 프로그램은 위에서 이미 설치했으니 ExtraApps 에서는 건너뛴다")
            body.append("    try { $extraSummary = Invoke-ExtraApps -ExtraDir $ExtraDir -SkipNames @(%s) }"
                        % ", ".join(ps_quote(s) for s in skip))
        else:
            body.append("    try { $extraSummary = Invoke-ExtraApps -ExtraDir $ExtraDir }")
    else:
        body.append("    try { $extraSummary = Invoke-ExtraApps -ExtraDir $ExtraDir }")
    body.append("    catch { Write-InstallLog ('추가 프로그램 설치 중 오류: ' + $_.Exception.Message) 'Red' }")
    body.append("}")
    body.append("")

    body.append("# ---------------------------------------------------------------------------")
    body.append("# 결과 정리")
    body.append("# ---------------------------------------------------------------------------")
    body.append("Write-InstallBanner '설치 결과'")
    body.append("$failed = New-Object System.Collections.ArrayList")
    body.append("$manualDone = New-Object System.Collections.ArrayList")
    body.append("$done = 0")
    body.append("$skipped = 0")
    body.append("foreach ($item in $results) {")
    body.append("    $took = ''")
    body.append("    if ($item.PSObject.Properties.Name -contains 'Seconds' -and $item.Seconds -ne $null) { $took = ' / ' + [string]$item.Seconds + '초' }")
    body.append("    if ($item.Status -eq 'Installed') { $done = $done + 1; Write-InstallLog ('  ✔ ' + $item.Name + $took) 'Green' }")
    body.append("    elseif ($item.Status -eq 'Skipped') { $skipped = $skipped + 1; Write-InstallLog ('  - ' + $item.Name + ' (이미 설치됨)') 'DarkGray' }")
    body.append("    elseif ($item.Status -eq 'Manual') { [void]$manualDone.Add($item.Name); Write-InstallLog ('  → ' + $item.Name + ' : 직접 설치 폴더에 넣었습니다') 'Cyan' }")
    body.append("    else { [void]$failed.Add($item.Name); Write-InstallLog ('  ✖ ' + $item.Name + ' (' + $item.Detail + ')' + $took) 'Yellow' }")
    body.append("}")
    body.append("Write-InstallLog ''")
    body.append("Write-InstallLog ('기본 프로그램: 새로 설치 ' + $done + '개 / 이미 설치 ' + $skipped + '개 / 직접 설치 ' + $manualDone.Count + '개 / 확인 필요 ' + $failed.Count + '개')")
    body.append("if ($extraSummary -ne $null) {")
    body.append("    Write-InstallLog ('추가 프로그램: 전체 ' + $extraSummary.Total + '개 / 설치 ' + $extraSummary.Installed + '개 / 직접 설치 ' + $extraSummary.Manual.Count + '개 / 실패 ' + $extraSummary.Failed.Count + '개')")
    body.append("    foreach ($name in $extraSummary.Failed) { [void]$failed.Add('추가: ' + $name) }")
    body.append("}")
    body.append("")
    body.append("$extraShortcut = New-InstallShortcut -LinkName '추가 프로그램 설치.lnk' `")
    body.append("    -TargetScript (Join-Path $SetupDir 'extra_apps.ps1') `")
    body.append("    -Description 'USB(ExtraApps 폴더)에 넣어 둔 추가 프로그램을 설치합니다'")
    body.append("if ($extraShortcut) { Write-InstallLog '바탕 화면에 \"추가 프로그램 설치\" 바로 가기를 만들었습니다.' }")
    body.append("")
    body.append("if ($failed.Count -eq 0) {")
    body.append("    Remove-InstallShortcut -LinkName '설치 안 된 프로그램 다시 설치.lnk'")
    body.append("    Write-InstallLog '설치 파일을 정리합니다 (C:\\\\Setup\\\\Apps — 직접 설치 폴더는 그대로 둡니다).' 'Gray'")
    body.append("    Start-Sleep -Seconds 3")
    body.append("    Remove-Item -LiteralPath $AppsDir -Recurse -Force -ErrorAction SilentlyContinue")
    body.append("}")
    body.append("else {")
    body.append("    Write-InstallLog '실패한 설치 파일은 바탕 화면의 직접 설치 폴더로 옮겨 두었습니다.' 'Yellow'")
    body.append("    $shortcut = New-InstallShortcut -LinkName '설치 안 된 프로그램 다시 설치.lnk' `")
    body.append("        -TargetScript (Join-Path $SetupDir 'install_apps.ps1') `")
    body.append("        -Description '자동 설치가 끝나지 않은 프로그램을 다시 설치합니다'")
    body.append("    if ($shortcut) { Write-InstallLog '바탕 화면에 \"설치 안 된 프로그램 다시 설치\" 바로 가기를 만들었습니다.' 'Yellow' }")
    body.append("}")
    body.append("")
    body.append("# 직접 설치할 파일이 있으면 탐색기로 열어 준다 (자동 재부팅이면 재부팅 뒤 첫 로그온 때 한 번만)")
    body.append("Show-ManualInstallFolder -AutoReboot $AutoReboot")
    body.append("")
    body.append("if ($AutoReboot) {")
    body.append("    Write-InstallLog ''")
    body.append("    Write-InstallLog '2분 뒤 컴퓨터를 다시 시작합니다. (취소: shutdown /a)' 'Cyan'")
    body.append("    try { shutdown.exe /r /t 120 /c \"프로그램 설치가 끝나 재시작합니다.\" | Out-Null } catch { }")
    body.append("}")
    body.append("else {")
    body.append("    Write-InstallLog '자동 재시작은 꺼져 있습니다. 직접 재시작해 주세요.' 'Cyan'")
    body.append("}")
    body.append("Write-InstallLog '스크립트를 종료합니다.'")
    body.append("exit 0")
    body.append("")
    return head + "\n".join(body)

# ---------------------------------------------------------------------------
# remove_bloat.ps1 생성
# ---------------------------------------------------------------------------

BLOAT_HEADER = """# -*- coding: utf-8 -*-
<#
  remove_bloat.ps1 — 윈도우 기본 앱 정리 (윈도우 커스텀 GUI 빌더가 만들었습니다)

  실행 시점 : 첫 로그온, 프로그램 설치 전 (autounattend.xml FirstLogonCommands 2번)
  실행 위치 : C:\\Setup\\remove_bloat.ps1
  로그      : C:\\SetupLogs\\remove_bloat.log

  선택한 항목
{bloat_lines}

  안전 원칙
    - 앱 패키지만 지웁니다. 윈도우 시스템 파일은 건드리지 않습니다.
    - 지울 수 없는 항목(예: Edge 앱 본체)은 건너뛰고 로그에 남깁니다.
    - 잘못 지웠을 때는 Microsoft Store 에서 다시 설치할 수 있습니다.
#>

$ErrorActionPreference = 'Continue'
$ProgressPreference = 'SilentlyContinue'

$LogDir = 'C:\\SetupLogs'
if (-not (Test-Path -LiteralPath $LogDir)) {{ New-Item -ItemType Directory -Path $LogDir -Force | Out-Null }}
$LogFile = Join-Path $LogDir 'remove_bloat.log'

function Write-BloatLog {{
    param([string]$Text = '', [string]$Color = 'Gray')
    $line = '{{0}}  {{1}}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $Text
    try {{ Add-Content -LiteralPath $LogFile -Value $line -Encoding UTF8 -ErrorAction SilentlyContinue }} catch {{ }}
    try {{ Write-Host $line -ForegroundColor $Color }} catch {{ Write-Host $line }}
}}

function Remove-AppxByPattern {{
    param([string]$Pattern)
    $removed = 0
    try {{
        $packages = @(Get-AppxPackage -AllUsers -ErrorAction SilentlyContinue | Where-Object {{ $_.Name -like $Pattern }})
        foreach ($pkg in $packages) {{
            try {{
                Remove-AppxPackage -Package $pkg.PackageFullName -AllUsers -ErrorAction Stop
                $removed = $removed + 1
                Write-BloatLog ('  [제거] ' + $pkg.Name)
            }}
            catch {{
                Write-BloatLog ('  [건너뜀] ' + $pkg.Name + ' : ' + $_.Exception.Message) 'DarkYellow'
            }}
        }}
    }}
    catch {{ }}
    try {{
        $prov = @(Get-AppxProvisionedPackage -Online -ErrorAction SilentlyContinue | Where-Object {{ $_.DisplayName -like $Pattern }})
        foreach ($p in $prov) {{
            try {{
                Remove-AppxProvisionedPackage -Online -PackageName $p.PackageName -ErrorAction Stop | Out-Null
                Write-BloatLog ('  [새 계정에도 안 깔리게] ' + $p.DisplayName)
            }}
            catch {{ Write-BloatLog ('  [건너뜀] ' + $p.DisplayName) 'DarkYellow' }}
        }}
    }}
    catch {{ }}
    if ($removed -eq 0) {{ Write-BloatLog ('  [없음] ' + $Pattern) 'DarkGray' }}
}}

function Set-RegValue {{
    param([string]$Path, [string]$Name, $Value, [string]$Type = 'DWord')
    try {{
        if (-not (Test-Path -LiteralPath $Path)) {{ New-Item -Path $Path -Force -ErrorAction Stop | Out-Null }}
        New-ItemProperty -Path $Path -Name $Name -Value $Value -PropertyType $Type -Force -ErrorAction Stop | Out-Null
    }}
    catch {{ Write-BloatLog ('  [레지스트리 실패] ' + $Path + ' ' + $Name) 'DarkYellow' }}
}}

Write-BloatLog ('==== 윈도우 기본 앱 정리 시작: ' + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'))
Write-BloatLog ('컴퓨터: ' + $env:COMPUTERNAME + ' / 사용자: ' + $env:USERNAME)

"""


def bloat_block(item: dict) -> str:
    kind = item.get("kind")
    lines = []
    lines.append("# ---------------------------------------------------------------------------")
    lines.append("# %s — %s" % (item.get("name"), item.get("desc", "")))
    lines.append("# ---------------------------------------------------------------------------")
    if kind == "appx":
        lines.append("Write-BloatLog '%s' 'Cyan'" % item.get("name"))
        for pat in item.get("apps", []):
            lines.append("Remove-AppxByPattern %s" % ps_quote(pat))
        lines.append("")
    elif kind == "onedrive":
        lines.append("Write-BloatLog 'OneDrive 제거' 'Cyan'")
        lines.append("try {")
        lines.append("    Get-Process -Name 'OneDrive', 'OneDriveSetup' -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue")
        lines.append("    $oneDriveSetups = @(")
        lines.append("        (Join-Path $env:SystemRoot 'SysWOW64\\OneDriveSetup.exe'),")
        lines.append("        (Join-Path $env:SystemRoot 'System32\\OneDriveSetup.exe')")
        lines.append("    )")
        lines.append("    foreach ($setup in $oneDriveSetups) {")
        lines.append("        if (Test-Path -LiteralPath $setup) {")
        lines.append("            Write-BloatLog ('  제거 실행: ' + $setup)")
        lines.append("            Start-Process -FilePath $setup -ArgumentList '/uninstall' -Wait -NoNewWindow -ErrorAction SilentlyContinue")
        lines.append("        }")
        lines.append("    }")
        lines.append("    $oneDriveDir = Join-Path $env:LOCALAPPDATA 'Microsoft\\OneDrive'")
        lines.append("    if (Test-Path -LiteralPath $oneDriveDir) { Remove-Item -LiteralPath $oneDriveDir -Recurse -Force -ErrorAction SilentlyContinue }")
        lines.append("    Remove-Item -LiteralPath 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Run\\OneDrive' -Force -ErrorAction SilentlyContinue")
        lines.append("    Set-RegValue 'HKLM:\\SOFTWARE\\Policies\\Microsoft\\Windows\\OneDrive' 'DisableFileSyncNGSC' 1")
        lines.append("    Write-BloatLog '  OneDrive 제거·자동 실행 정리 완료' 'Green'")
        lines.append("}")
        lines.append("catch { Write-BloatLog ('  OneDrive 정리 중 오류: ' + $_.Exception.Message) 'DarkYellow' }")
        lines.append("")
    elif kind == "edge":
        lines.append("Write-BloatLog 'Edge 바로가기·자동 실행 정리' 'Cyan'")
        lines.append("try {")
        lines.append("    $shortcutTargets = @(")
        lines.append("        (Join-Path ([Environment]::GetFolderPath('CommonDesktopDirectory')) 'Microsoft Edge.lnk'),")
        lines.append("        (Join-Path ([Environment]::GetFolderPath('Desktop')) 'Microsoft Edge.lnk'),")
        lines.append("        (Join-Path $env:APPDATA 'Microsoft\\Internet Explorer\\Quick Launch\\User Pinned\\TaskBar\\Microsoft Edge.lnk')")
        lines.append("    )")
        lines.append("    foreach ($lnk in $shortcutTargets) {")
        lines.append("        if ($lnk -and (Test-Path -LiteralPath $lnk)) { Remove-Item -LiteralPath $lnk -Force -ErrorAction SilentlyContinue }")
        lines.append("    }")
        lines.append("    Set-RegValue 'HKLM:\\SOFTWARE\\Policies\\Microsoft\\Edge' 'StartupBoostEnabled' 0")
        lines.append("    Set-RegValue 'HKLM:\\SOFTWARE\\Policies\\Microsoft\\Edge' 'BackgroundModeEnabled' 0")
        lines.append("    Write-BloatLog '  Edge 바로가기·시작 부스트 정리 완료 (앱 본체는 그대로)' 'Green'")
        lines.append("}")
        lines.append("catch { Write-BloatLog ('  Edge 정리 중 오류: ' + $_.Exception.Message) 'DarkYellow' }")
        lines.append("")
    elif kind == "edge_uninstall":
        lines.append("Write-BloatLog 'Edge 앱 제거 시도 (Windows가 막으면 그대로 둡니다)' 'Cyan'")
        lines.append("try {")
        lines.append("    $edgeSetup = Join-Path ${env:ProgramFiles(x86)} 'Microsoft\\Edge\\Application'")
        lines.append("    $setupExe = $null")
        lines.append("    if (Test-Path -LiteralPath $edgeSetup) {")
        lines.append("        $cand = Get-ChildItem -LiteralPath $edgeSetup -Directory -ErrorAction SilentlyContinue |")
        lines.append("            Where-Object { Test-Path -LiteralPath (Join-Path $_.FullName 'Installer\\setup.exe') } |")
        lines.append("            Sort-Object Name -Descending | Select-Object -First 1")
        lines.append("        if ($cand) { $setupExe = Join-Path $cand.FullName 'Installer\\setup.exe' }")
        lines.append("    }")
        lines.append("    if ($setupExe) {")
        lines.append("        Start-Process -FilePath $setupExe -ArgumentList '--uninstall --system-level --verbose-logging --force-uninstall' -Wait -NoNewWindow -ErrorAction SilentlyContinue")
        lines.append("        Write-BloatLog '  Edge 제거 명령을 실행했습니다. (Windows 정책에 따라 남을 수 있음)' 'Yellow'")
        lines.append("    }")
        lines.append("    else { Write-BloatLog '  Edge 설치 폴더를 찾지 못했습니다.' 'DarkYellow' }")
        lines.append("    Remove-AppxByPattern 'Microsoft.MicrosoftEdge*'")
        lines.append("}")
        lines.append("catch { Write-BloatLog ('  Edge 제거 시도 중 오류: ' + $_.Exception.Message) 'DarkYellow' }")
        lines.append("")
    elif kind == "copilot":
        lines.append("Write-BloatLog 'Copilot 제거' 'Cyan'")
        for pat in item.get("apps", []):
            lines.append("Remove-AppxByPattern %s" % ps_quote(pat))
        lines.append("Set-RegValue 'HKCU:\\Software\\Policies\\Microsoft\\Windows\\WindowsCopilot' 'TurnOffWindowsCopilot' 1")
        lines.append("Set-RegValue 'HKLM:\\SOFTWARE\\Policies\\Microsoft\\Windows\\WindowsCopilot' 'TurnOffWindowsCopilot' 1")
        lines.append("Set-RegValue 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Advanced' 'ShowCopilotButton' 0")
        lines.append("")
    elif kind == "widgets":
        lines.append("Write-BloatLog '위젯 제거' 'Cyan'")
        for pat in item.get("apps", []):
            lines.append("Remove-AppxByPattern %s" % ps_quote(pat))
        lines.append("Set-RegValue 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Advanced' 'TaskbarDa' 0")
        lines.append("Set-RegValue 'HKLM:\\SOFTWARE\\Policies\\Microsoft\\Dsh' 'AllowNewsAndInterests' 0")
        lines.append("")
    elif kind == "ads":
        lines.append("Write-BloatLog '시작 메뉴·잠금화면 광고/추천 끄기' 'Cyan'")
        lines.append("$cdm = 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\ContentDeliveryManager'")
        for name, value in (
            ("ContentDeliveryAllowed", 0),
            ("FeatureManagementEnabled", 0),
            ("OemPreInstalledAppsEnabled", 0),
            ("PreInstalledAppsEnabled", 0),
            ("PreInstalledAppsEverEnabled", 0),
            ("SilentInstalledAppsEnabled", 0),
            ("SoftLandingEnabled", 0),
            ("SubscribedContent-310093Enabled", 0),
            ("SubscribedContent-338387Enabled", 0),
            ("SubscribedContent-338388Enabled", 0),
            ("SubscribedContent-338389Enabled", 0),
            ("SubscribedContent-338393Enabled", 0),
            ("SubscribedContent-353694Enabled", 0),
            ("SubscribedContent-353696Enabled", 0),
            ("SystemPaneSuggestionsEnabled", 0),
            ("RotatingLockScreenOverlayEnabled", 0),
        ):
            lines.append("Set-RegValue $cdm '%s' %d" % (name, value))
        lines.append("Set-RegValue 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Advanced' 'ShowSyncProviderNotifications' 0")
        lines.append("Set-RegValue 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\AdvertisingInfo' 'Enabled' 0")
        lines.append("Set-RegValue 'HKLM:\\SOFTWARE\\Policies\\Microsoft\\Windows\\CloudContent' 'DisableWindowsConsumerFeatures' 1")
        lines.append("Write-BloatLog '  광고·추천 설정을 껐습니다.' 'Green'")
        lines.append("")
    elif kind == "searchweb":
        lines.append("Write-BloatLog '검색창 웹 결과 끄기' 'Cyan'")
        lines.append("Set-RegValue 'HKCU:\\Software\\Policies\\Microsoft\\Windows\\Explorer' 'DisableSearchBoxSuggestions' 1")
        lines.append("Set-RegValue 'HKLM:\\SOFTWARE\\Policies\\Microsoft\\Windows\\Windows Search' 'DisableWebSearch' 1")
        lines.append("Set-RegValue 'HKLM:\\SOFTWARE\\Policies\\Microsoft\\Windows\\Windows Search' 'ConnectedSearchUseWeb' 0")
        lines.append("")
    return "\n".join(lines)


def build_remove_bloat_ps1(opts: dict, items: list[dict]) -> str:
    lines = ""
    if items:
        for item in items:
            lines += "    - %s (%s)\n" % (item.get("name"), item.get("desc", ""))
    else:
        lines += "    - (선택한 항목 없음 — 정리하지 않습니다)\n"
    out = [BLOAT_HEADER.format(bloat_lines=lines.rstrip("\n"))]
    if not items:
        out.append("Write-BloatLog '정리할 항목이 선택되지 않았습니다. 그대로 종료합니다.'")
        out.append("exit 0")
        out.append("")
        return "\n".join(out)
    for item in items:
        out.append(bloat_block(item))
    out.append("Write-BloatLog ''")
    out.append("Write-BloatLog '기본 앱 정리를 마쳤습니다. 로그: ' + $LogFile")
    out.append("exit 0")
    out.append("")
    return "\n".join(out)


# ---------------------------------------------------------------------------
# 빌드 준비 폴더 만들기
# ---------------------------------------------------------------------------

def apps_for_build(selected_ids: list[str], programs: list[dict],
                   modes=None, args_map=None) -> list[dict]:
    """체크된 프로그램 id → 실제 설치 정보 목록 (순서 유지)

    modes     : {프로그램 id: 'auto'/'manual'/'copy'}  — 화면에서 고른 설치 방식
    args_map  : {프로그램 id: '무인 옵션'}            — 화면에서 직접 넣은 옵션
    """
    by_id = {}
    for p in programs:
        by_id[p["id"]] = p
    chosen = []
    for pid in selected_ids:
        app = by_id.get(pid)
        if app and app.get("found") and (app.get("path") or app.get("kind") in ("winget", "download")):
            item = mark_program(dict(app))
            if modes and pid in modes and modes[pid] in INSTALL_MODES:
                item["mode"] = modes[pid]
            if args_map and pid in args_map:
                item["args"] = args_map[pid]
            # 방식과 ‘설치 없이 쓰기’ 를 서로 어긋나지 않게 맞춘다
            if item["mode"] == "copy":
                item["portable"] = True
            elif item["mode"] == "manual":
                item["portable"] = False
            chosen.append(item)
    return chosen


def build_manifest(apps: list[dict]) -> dict:
    entries = []
    for app in apps:
        if app.get("kind") == "download":
            # 내려받기 전 항목 — 빌드 직전에 실제 파일로 바뀐다
            continue
        entry = {
            "name": app.get("name"),
            "source": app.get("path") or "",
            "target": app.get("target") or os.path.basename(app.get("path") or ""),
            "is_dir": bool(app.get("is_dir")),
            "portable": bool(app.get("portable")),
            "winget": app.get("kind") == "winget",
            "mode": app.get("mode") or "auto",
            "installer": app.get("installer") or "unknown",
        }
        entries.append(entry)
    return {"apps": entries}


def build_install_config(opts: dict) -> str:
    return "AUTO_REBOOT=%s\nEXTRA_USB=%s\n" % (
        "1" if opts.get("auto_reboot", True) else "0",
        "1" if opts.get("extra_usb", True) else "0",
    )


SETUP_COMPLETE_CMD = """@echo off
chcp 65001 >nul
rem ===================================================================
rem  커스텀 윈도우 - 설치 마무리 스크립트
rem  윈도우 설치가 끝나고 첫 로그온 직전에 SYSTEM 권한으로 한 번 실행됩니다.
rem ===================================================================

set "LOGDIR=C:\\SetupLogs"
if not exist "%LOGDIR%" mkdir "%LOGDIR%"
set "LOG=%LOGDIR%\\setup.log"

echo [%date% %time%] SetupComplete: 설치 마무리 단계 >> "%LOG%"
for /f "tokens=*" %%v in ('ver') do echo   OS: %%v >> "%LOG%"

if exist "C:\\Setup\\install_apps.ps1" (
    echo   설치 스크립트 확인 >> "%LOG%"
) else (
    echo   경고: C:\\Setup\\install_apps.ps1 이 없습니다. >> "%LOG%"
)
if exist "C:\\Setup\\Apps" (
    echo   설치 파일 폴더 확인 >> "%LOG%"
) else (
    echo   경고: C:\\Setup\\Apps 폴더가 없습니다. >> "%LOG%"
)

exit /b 0
"""

EXTRA_README = """여기에 추가로 설치할 프로그램(.exe / .msi)을 넣어 두세요.

- 윈도우 커스텀 GUI 빌더의 [추가할 프로그램] 목록에 바로 나타납니다.
- ISO 를 만들 때 이 폴더의 파일이 ISO 안으로 함께 들어가고,
  윈도우 설치 후 첫 로그온에 자동 설치됩니다.
- USB 에 ISO 를 구운 뒤에는 USB 루트에 ExtraApps 폴더를 만들고
  같은 방식으로 파일을 넣어도 자동 설치됩니다.
"""


def build_config_ini(opts: dict, stage_dir: Path) -> str:
    lines = [
        "# 윈도우 커스텀 GUI 빌더가 만든 설정 파일 (직접 고쳐도 됩니다)",
        "SOURCE_ISO=%s" % (opts.get("source_iso") or ""),
        "EDITION=%s" % (opts.get("edition") or "Pro"),
        "OUTPUT_ISO=%s" % (opts.get("iso_name") or "Windows11_Custom.iso"),
        "OUTPUT_DIR=%s" % (opts.get("out_dir") or str(HERE)),
        "ISO_LABEL=%s" % (opts.get("iso_label") or "WIN_CUSTOM"),
        "WORK_DIR=%s" % (opts.get("work_dir") or "C:\\WinBuild"),
        "STAGE_DIR=%s" % str(stage_dir),
        "AUTO_INSTALL_ADK=%s" % ("1" if opts.get("install_adk", True) else "0"),
        "EXTRA_USB=%s" % ("1" if opts.get("extra_usb", True) else "0"),
    ]
    return "\n".join(lines) + "\n"


def prepare_stage(opts: dict, selected_apps: list[dict], bloat_items: list[dict],
                  stage_dir=None) -> dict:
    """빌드에 필요한 작은 파일들을 한 폴더에 모은다 (큰 설치 파일은 원본 경로만 기록)"""
    stage_dir = Path(stage_dir or (HERE / STAGE_DIR_NAME))
    if stage_dir.exists():
        shutil.rmtree(stage_dir, ignore_errors=True)
    setup_dir = stage_dir / "Setup"
    setup_dir.mkdir(parents=True, exist_ok=True)

    written = {}
    written["autounattend"] = write_text(stage_dir / "autounattend.xml", build_autounattend(opts))
    written["setupcomplete"] = write_text(stage_dir / "SetupComplete.cmd", SETUP_COMPLETE_CMD, bom=False)
    written["install_apps"] = write_text(setup_dir / "install_apps.ps1",
                                         build_install_apps_ps1(opts, selected_apps), bom=True)
    written["remove_bloat"] = write_text(setup_dir / "remove_bloat.ps1",
                                         build_remove_bloat_ps1(opts, bloat_items), bom=True)
    written["install_config"] = write_text(setup_dir / "install_config.ini", build_install_config(opts))
    written["network_ini"] = write_text(setup_dir / "network.ini", build_network_ini(opts), bom=False)
    written["network_sample"] = write_text(stage_dir / NETWORK_INI_SAMPLE_NAME, NETWORK_INI_SAMPLE,
                                           bom=False)
    written["manifest"] = write_text(stage_dir / "apps_manifest.json",
                                     json.dumps(build_manifest(selected_apps), ensure_ascii=False, indent=2))
    # 공용 라이브러리 (패키지에 들어 있는 파일을 그대로 복사)
    for name in ("app_lib.ps1", "extra_apps.ps1", "set_network.ps1"):
        src = HERE / "setup" / name
        if src.exists():
            shutil.copy2(src, setup_dir / name)
            written[name] = setup_dir / name
    written["extra_readme"] = write_text(setup_dir / "ExtraApps_안내.txt", EXTRA_README)
    # 생성한 설정은 준비 폴더에만 둔다 (패키지의 build_config.ini 주석 템플릿은 그대로 보존)
    written["config"] = write_text(stage_dir / "build_config.ini", build_config_ini(opts, stage_dir))
    return {"stage": stage_dir, "files": written}


def estimate_total_size(iso_size: int, apps: list[dict]) -> int:
    apps_size = sum(int(a.get("size") or 0) for a in apps)
    if apps_size > 0:
        apps_size = int(apps_size * 1.02)
    base = int(iso_size or 0)
    return base + apps_size + 200 * 1024 * 1024


def selected_by_ids(items: list[dict], ids: list[str]) -> list[dict]:
    idset = set(ids)
    return [i for i in items if i["id"] in idset]


# ---------------------------------------------------------------------------
# 내려받기 (오픈소스·프리웨어 유틸리티)
# ---------------------------------------------------------------------------

def _http_get(url: str, timeout: int = DL_TIMEOUT, headers=None) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def resolve_download(item: dict) -> dict:
    """최신 설치 파일 주소 확인 → {url, filename, size, version}"""
    src = item["src"]
    kind = src["type"]
    if kind == "libreoffice":
        # stable/ 폴더에서 가장 높은 버전을 찾은 뒤 win/x86_64 의 MSI 주소를 만든다
        index = "https://download.documentfoundation.org/libreoffice/stable/"
        html = _http_get(index).decode("utf-8", "replace")
        versions = re.findall(r'href="(\d+\.\d+\.\d+)/"', html)
        if not versions:
            raise RuntimeError("LibreOffice 최신 버전 폴더를 찾지 못했습니다")
        versions.sort(key=_version_key, reverse=True)
        version = versions[0]
        filename = "LibreOffice_%s_Win_x86-64.msi" % version
        url = "%s%s/win/x86_64/%s" % (index, version, filename)
        size = 0
        try:
            req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=DL_TIMEOUT) as resp:
                size = int(resp.headers.get("Content-Length") or 0)
        except Exception:
            size = 0
        return {"url": url, "filename": filename, "size": size, "version": version}

    if kind == "static":
        url = src["url"]
        filename = src.get("filename") or url.rsplit("/", 1)[-1]
        size = 0
        try:
            req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=DL_TIMEOUT) as resp:
                size = int(resp.headers.get("Content-Length") or 0)
        except Exception:
            size = 0
        return {"url": url, "filename": filename, "size": size, "version": ""}

    if kind == "github":
        api = "https://api.github.com/repos/%s/releases/latest" % src["repo"]
        pattern = re.compile(src["asset"])
        try:
            data = json.loads(_http_get(api, headers={"Accept": "application/vnd.github+json"}).decode("utf-8"))
            assets = [a for a in data.get("assets", []) if pattern.match(a.get("name", ""))]
            if not assets:
                raise RuntimeError("최신 릴리스에 설치 파일이 없습니다 (%s)" % src["repo"])
            assets.sort(key=lambda a: a.get("size", 0), reverse=True)
            asset = assets[0]
            return {
                "url": asset["browser_download_url"],
                "filename": asset["name"],
                "size": int(asset.get("size") or 0),
                "version": data.get("tag_name", ""),
            }
        except Exception:
            # api.github.com 이 막혔거나 호출 제한(403)일 때 — 릴리스 페이지에서 파일 이름을 찾는다
            return _resolve_github_from_page(src["repo"], src["asset"])

    if kind == "html":
        page = src["page"]
        html = _http_get(page).decode("utf-8", "replace")
        matches = sorted(set(re.findall(src["pattern"], html)))
        if not matches:
            raise RuntimeError("페이지에서 최신 파일을 찾지 못했습니다: %s" % page)
        matches.sort(key=_version_key, reverse=True)
        name = matches[0]
        url = urllib.parse.urljoin(src.get("base") or page, name)
        size = 0
        try:
            req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=DL_TIMEOUT) as resp:
                size = int(resp.headers.get("Content-Length") or 0)
        except Exception:
            size = 0
        return {"url": url, "filename": name, "size": size, "version": ""}

    raise RuntimeError("알 수 없는 내려받기 방식: %s" % kind)


def _version_key(name: str):
    return [int(x) for x in re.findall(r"\d+", name)[:6]]


def _resolve_github_from_page(repo: str, asset_pattern: str) -> dict:
    """GitHub API 없이 릴리스 페이지(HTML)에서 최신 설치 파일 이름을 찾는다.

    회사·학교 네트워크에서 api.github.com 이 막혔거나 호출 제한(403)일 때도
    내려받을 수 있게 한다. GitHub 는 파일 목록을 따로(expanded_assets) 보낸다.
    """
    page = "https://github.com/%s/releases/latest" % repo
    html = _http_get(page, timeout=max(DL_TIMEOUT, 60)).decode("utf-8", "replace")
    tag_match = re.search(r"releases/tag/([^\"'<> ]+)", html)
    tags = [t for t in re.findall(r"releases/tag/([^\"'<> ]+)", html)
            if not any(ch in t for ch in ("*", "{", "$", ":"))]
    if not tags:
        raise RuntimeError("릴리스 페이지에서 판(태그)을 찾지 못했습니다 (%s)" % repo)
    tag = tags[0]
    listing = html
    pattern = re.compile(asset_pattern)
    names = re.findall(r"releases/download/[^/]+/([^\"'?&<> ]+)", listing)
    names = [n for n in dict.fromkeys(names) if pattern.match(n)]
    if not names:
        url = "https://github.com/%s/releases/expanded_assets/%s" % (repo, tag)
        listing = _http_get(url, timeout=max(DL_TIMEOUT, 60)).decode("utf-8", "replace")
        names = re.findall(r"releases/download/[^/]+/([^\"'?&<> ]+)", listing)
        names = [n for n in dict.fromkeys(names) if pattern.match(n)]
    if not names:
        raise RuntimeError("릴리스 페이지에서 설치 파일을 찾지 못했습니다 (%s)" % repo)
    filename = names[0]
    return {
        "url": "https://github.com/%s/releases/latest/download/%s" % (repo, filename),
        "filename": filename,
        "size": 0,
        "version": tag,
    }


def download_utility(item: dict, target_dir=None, progress=None) -> dict:
    """실제 내려받기 → 추가설치 폴더. progress(받은바이트, 전체바이트)"""
    target_dir = Path(target_dir or extra_dir())
    target_dir.mkdir(parents=True, exist_ok=True)
    info = resolve_download(item)
    filename = info["filename"]
    dest = target_dir / filename
    tmp = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(info["url"], headers={"User-Agent": UA})
    total = int(info.get("size") or 0)
    got = 0
    with urllib.request.urlopen(req, timeout=120) as resp:
        total = total or int(resp.headers.get("Content-Length") or 0)
        with open(tmp, "wb") as f:
            while True:
                chunk = resp.read(1024 * 256)
                if not chunk:
                    break
                f.write(chunk)
                got += len(chunk)
                if progress:
                    progress(got, total)
    if got < 100 * 1024:
        tmp.unlink(missing_ok=True)
        raise RuntimeError("내려받은 파일이 너무 작습니다 (%d bytes)" % got)
    head = tmp.read_bytes()[:4]
    if dest.suffix.lower() == ".msi":
        ok = head[:4] == b"\xd0\xcf\x11\xe0"
    else:
        ok = head[:2] == b"MZ"
    if not ok:
        tmp.unlink(missing_ok=True)
        raise RuntimeError("설치 파일 형식이 아닙니다 (MZ/CFB 아님)")
    if dest.exists():
        dest.unlink()
    tmp.rename(dest)
    return {"path": str(dest), "filename": filename, "size": got, "version": info.get("version", "")}


def url_ok(url: str) -> tuple[bool, str]:
    """주소가 실제로 열리는지 확인 (테스트·진단용)

    · HEAD 로 먼저 확인하고, 응답이 느린 거울 서버(VLC 등)에서는
      아주 작은 범위만 GET 으로 받아 본다.
    · 3xx(다른 주소로 넘김)는 ‘주소는 살아 있다’로 본다.
    """
    try:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=DL_TIMEOUT) as resp:
            if 200 <= resp.status < 400:
                return True, "%s / %s bytes" % (resp.status, resp.headers.get("Content-Length", "?"))
    except urllib.error.HTTPError as exc:
        if 300 <= exc.code < 400:
            return True, "%s (다른 주소로 넘김)" % exc.code
        return False, "HTTP %s" % exc.code
    except Exception:
        pass
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Range": "bytes=0-0"})
        with urllib.request.urlopen(req, timeout=DL_TIMEOUT * 2) as resp:
            return True, "%s / GET 확인" % resp.status
    except urllib.error.HTTPError as exc:
        if 300 <= exc.code < 400:
            return True, "%s (다른 주소로 넘김)" % exc.code
        return False, "HTTP %s" % exc.code
    except Exception as exc:
        return False, str(exc)


# ---------------------------------------------------------------------------
# 병렬 내려받기 — 여러 유틸을 동시에 (이미 있으면 0초)
# ---------------------------------------------------------------------------

MAX_DL_WORKERS = 4


def cached_utility(item: dict, directory=None, extra_files=None) -> str:
    """이미 받아 둔 파일 이름 (없으면 빈 문자열) — 캐시 재사용으로 0초"""
    if extra_files is None:
        extra_files = scan_extra_files(directory)
    return folder_matches(extra_files, [item]).get(item["id"], "")


def download_utilities(items: list[dict], target_dir=None, progress=None,
                       max_workers: int = MAX_DL_WORKERS) -> dict:
    """여러 유틸을 병렬로 내려받기 → {id: {path, filename, size, cached, error}}

    · 이미 ‘추가설치’ 폴더에 같은 앱 파일이 있으면 내려받지 않는다(0초).
    · progress(name, got, total) 는 **작업 스레드**에서 불린다 → 화면은 queue 로 받아야 한다.
    · 하나가 실패해도 나머지는 계속 받는다(오류는 결과에 담는다).
    """
    from concurrent.futures import ThreadPoolExecutor, as_completed

    target_dir = Path(target_dir or extra_dir())
    target_dir.mkdir(parents=True, exist_ok=True)
    existing = scan_extra_files(target_dir)
    results = {}
    todo = []
    for item in items:
        hit = cached_utility(item, target_dir, existing)
        if hit:
            path = target_dir / hit
            results[item["id"]] = {"path": str(path), "filename": hit,
                                   "size": path.stat().st_size if path.exists() else 0,
                                   "cached": True, "error": ""}
        else:
            todo.append(item)

    def work(item):
        def report(got, total, name=item["name"]):
            if progress:
                try:
                    progress(name, got, total)
                except Exception:
                    pass

        try:
            info = download_utility(item, target_dir=target_dir, progress=report)
            info["cached"] = False
            info["error"] = ""
            return item["id"], info
        except Exception as exc:
            return item["id"], {"path": "", "filename": "", "size": 0,
                               "cached": False, "error": str(exc)}

    if todo:
        workers = max(1, min(int(max_workers or 1), len(todo)))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(work, item) for item in todo]
            for fut in as_completed(futures):
                key, info = fut.result()
                results[key] = info
    return results


# ---------------------------------------------------------------------------
# Ventoy — 부팅 USB에 1분 만에 넣기
# ---------------------------------------------------------------------------

VENTOY_REPO = "ventoy/Ventoy"
VENTOY_PAGE = "https://www.ventoy.net/en/download.html"
VENTOY_ITEM = {
    "id": "ventoy", "name": "Ventoy", "license": "GPL-3.0", "open": True,
    "desc": "부팅 USB 제작 도구 (ISO 를 그대로 넣어 부팅)", "size_hint": 16644654,
    "src": {"type": "github", "repo": VENTOY_REPO, "asset": r"^ventoy-[\d.]+-windows\.zip$"},
}
VENTOY_TEMPLATE = "/ventoy/autounattend.xml"


def ventoy_release() -> dict:
    """Ventoy 최신 Windows ZIP 주소 확인"""
    return resolve_download(VENTOY_ITEM)


def download_ventoy(target_dir=None, progress=None) -> dict:
    """Ventoy 최신 ZIP 을 받아 풀고 Ventoy2Disk.exe 경로를 돌려 준다"""
    target_dir = Path(target_dir or (HERE / "tools"))
    target_dir.mkdir(parents=True, exist_ok=True)
    info = ventoy_release()
    zip_path = target_dir / info["filename"]
    if not zip_path.exists() or zip_path.stat().st_size < 1024 * 1024:
        req = urllib.request.Request(info["url"], headers={"User-Agent": UA})
        tmp = zip_path.with_suffix(".part")
        got = 0
        with urllib.request.urlopen(req, timeout=180) as resp:
            total = int(resp.headers.get("Content-Length") or info.get("size") or 0)
            with open(tmp, "wb") as f:
                while True:
                    chunk = resp.read(1024 * 512)
                    if not chunk:
                        break
                    f.write(chunk)
                    got += len(chunk)
                    if progress:
                        try:
                            progress(got, total)
                        except Exception:
                            pass
        if got < 1024 * 1024:
            tmp.unlink(missing_ok=True)
            raise RuntimeError("Ventoy 파일을 받지 못했습니다 (%d bytes)" % got)
        tmp.replace(zip_path)
    out_dir = target_dir / ("ventoy-" + (info.get("version") or "latest").lstrip("v"))
    exe = next(iter(out_dir.glob("**/Ventoy2Disk.exe")), None)
    if exe is None:
        with zipfile.ZipFile(zip_path) as zf:
            zf.extractall(target_dir)
        exe = next(iter(out_dir.glob("**/Ventoy2Disk.exe")), None) or \
            next(iter(target_dir.glob("**/Ventoy2Disk.exe")), None)
    return {"zip": str(zip_path), "dir": str(exe.parent if exe else out_dir),
            "exe": str(exe) if exe else "", "version": info.get("version", "")}


def list_usb_drives() -> list[dict]:
    """USB(이동식) 드라이브 목록 — 윈도우에서만 실제 목록, 다른 OS 는 빈 목록"""
    drives = []
    if os.name != "nt":
        return drives
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        mask = kernel32.GetLogicalDrives()
        for i in range(26):
            if not (mask >> i) & 1:
                continue
            letter = "%s:\\" % chr(ord("A") + i)
            kind = kernel32.GetDriveTypeW(ctypes.c_wchar_p(letter))
            if kind != 2:                     # 2 = 이동식(USB)
                continue
            drives.append({"root": letter, "label": "%s (USB)" % letter, "type": "removable"})
    except Exception:
        return []
    return drives


def inspect_usb(root) -> dict:
    """USB 한 개를 자동 점검 — Ventoy 준비/순정 ISO/준비 완료 세 가지 상태

    돌려주는 값
      ventoy      : True/False  (USB 안에 ventoy 폴더가 있는지)
      ventoy_note : 사람이 읽을 안내
      isos        : [{"path", "name", "size"}] — USB 루트와 한 칸 아래 폴더의 *.iso
      setup       : True/False  (이 프로그램이 만든 Setup 폴더가 있는지)
      ready       : ventoy 와 iso 가 모두 확인됨
      messages    : 화면에 그대로 보여 줄 안내 문장들
    """
    root = Path(str(root or ""))
    out = {"root": str(root), "exists": root.is_dir(), "ventoy": False, "ventoy_note": "",
           "isos": [], "setup": False, "network_ini": False, "ready": False, "messages": []}
    if not out["exists"]:
        out["messages"].append("USB 드라이브를 찾지 못했습니다. USB 를 꽂고 [새로고침]을 눌러 주세요.")
        return out

    ventoy_dir = root / "ventoy"
    if ventoy_dir.is_dir():
        out["ventoy"] = True
        out["ventoy_note"] = "USB 에 Ventoy 가 설치되어 있습니다."
    elif (root / "Ventoy2Disk.exe").is_file():
        out["ventoy_note"] = "Ventoy 설치 파일만 있습니다 — Ventoy2Disk.exe 를 실행해 USB 에 설치해 주세요."
    else:
        out["ventoy_note"] = "이 USB 에는 Ventoy 가 아직 없습니다 — [Ventoy 설치] 를 해 주세요."

    try:
        candidates = [p for p in root.glob("*.iso") if p.is_file()]
        for sub in root.iterdir():
            if sub.is_dir() and sub.name.lower() != "ventoy":
                try:
                    candidates.extend([p for p in sub.glob("*.iso") if p.is_file()])
                except OSError:
                    continue
    except OSError:
        candidates = []
    seen = set()
    for p in sorted(candidates, key=lambda x: x.name.lower()):
        key = str(p).lower()
        if key in seen:
            continue
        seen.add(key)
        try:
            out["isos"].append({"path": str(p), "name": p.name, "size": p.stat().st_size,
                                "kind": detect_iso_kind(p.name, str(p))})
        except OSError:
            continue
    out["setup"] = (root / "Setup" / "install_apps.ps1").is_file()
    out["network_ini"] = (root / "network.ini").is_file()
    out["ready"] = bool(out["ventoy"] and out["isos"])

    if out["ventoy"]:
        out["messages"].append("① Ventoy 준비: 준비됨")
    else:
        out["messages"].append("① Ventoy 준비: 아직 없음 — [Ventoy 설치]를 눌러 주세요")
    if out["isos"]:
        out["messages"].append("② 순정 윈도우 ISO: %s 확인됨" % out["isos"][0]["name"])
    else:
        out["messages"].append("② 순정 윈도우 ISO: 없음 — .iso 파일을 이 USB에 복사해 주세요")
    if out["ready"]:
        out["messages"].append("③ 준비 끝! [다음 단계]를 눌러 설치할 프로그램을 고르세요")
    else:
        out["messages"].append("③ 위 두 가지가 확인되면 [다음 단계]로 넘어갈 수 있습니다")
    return out


def pick_usb_iso(usb: dict, name: str = "") -> str:
    """USB 점검 결과에서 ISO 고르기 — 이름이 없으면 첫 번째(윈도우 11 우선)"""
    isos = (usb or {}).get("isos") or []
    if not isos:
        return ""
    if name:
        for iso in isos:
            if iso["name"] == name or iso["path"].lower() == str(name).lower():
                return iso["path"]
    for iso in isos:
        if iso.get("kind") == "win11":
            return iso["path"]
    return isos[0]["path"]


def ventoy_json_text(existing_text=None, iso_name: str = "") -> str:
    """Ventoy 플러그인 설정(ventoy/ventoy.json) — 기존 설정은 보존하고 auto_install 만 맞춘다"""
    data = {}
    if existing_text and str(existing_text).strip():
        try:
            loaded = json.loads(existing_text)
            if isinstance(loaded, dict):
                data = loaded
        except Exception:
            data = {}                     # 깨진 파일은 옮겨 두고 새로 쓴다(윗 단계에서 .bak)
    image = "/" + str(iso_name or "").lstrip("/") if iso_name else "/"
    entries = data.get("auto_install")
    if not isinstance(entries, list):
        entries = []
    ours = {"image": image, "template": VENTOY_TEMPLATE}
    merged, replaced = [], False
    for entry in entries:
        if isinstance(entry, dict) and str(entry.get("image", "")).lower() == image.lower():
            merged.append(dict(entry, **{"template": VENTOY_TEMPLATE}))
            replaced = True
        else:
            merged.append(entry)
    if not replaced:
        merged.append(ours)
    data["auto_install"] = merged
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


BOOTSTRAP_PS1 = """# -*- coding: utf-8 -*-
<#
  bootstrap.ps1 — Ventoy USB 판 설치 시작 스크립트

  윈도우 설치 후 첫 로그온에 autounattend.xml 이 이 파일을 찾아 실행합니다.
  하는 일
    1) USB(또는 이 프로그램이 만든 Setup 폴더)를 찾아 C:\\Setup 으로 복사
    2) 네트워크(수동 IP) → 기본 앱 정리 → 프로그램 설치 순서로 실행
  로그: C:\\SetupLogs\\bootstrap.log
#>

$ErrorActionPreference = 'Continue'
$LogDir = 'C:\\SetupLogs'
if (-not (Test-Path -LiteralPath $LogDir)) { New-Item -ItemType Directory -Path $LogDir -Force | Out-Null }
$Log = Join-Path $LogDir 'bootstrap.log'
function Write-BootLog {
    param([string]$Text = '')
    $line = '{0}  {1}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $Text
    try { Add-Content -LiteralPath $Log -Value $line -Encoding UTF8 -ErrorAction SilentlyContinue } catch { }
    try { Write-Host $line } catch { }
}

Write-BootLog '==== Ventoy USB 설치 시작'
$target = 'C:\\Setup'
$source = $PSScriptRoot
if (-not $source -or -not (Test-Path -LiteralPath (Join-Path $source 'install_apps.ps1'))) {
    $volumes = @()
    try {
        $volumes = Get-CimInstance -ClassName Win32_LogicalDisk -ErrorAction Stop |
            Where-Object { $_.DriveType -eq 2 -or $_.DriveType -eq 3 }
    }
    catch { $volumes = @() }
    foreach ($vol in $volumes) {
        $cand = Join-Path ($vol.DeviceID + '\\') 'Setup'
        if (Test-Path -LiteralPath (Join-Path $cand 'install_apps.ps1')) { $source = $cand; break }
    }
}
if (-not $source -or -not (Test-Path -LiteralPath $source)) {
    Write-BootLog 'Setup 폴더를 찾지 못했습니다 — USB 를 꽂은 채로 다시 실행해 주세요.'
    exit 1
}
Write-BootLog ('Setup 폴더: ' + $source)
if ((Resolve-Path -LiteralPath $source).Path.ToLowerInvariant() -ne (Resolve-Path -LiteralPath $target -ErrorAction SilentlyContinue).Path) {
    if (-not (Test-Path -LiteralPath $target)) { New-Item -ItemType Directory -Path $target -Force | Out-Null }
    $rc = Start-Process -FilePath 'robocopy.exe' -ArgumentList @($source, $target, '/E', '/COPY:DAT', '/R:1', '/W:1', '/NFL', '/NDL', '/NJH', '/NJS') -Wait -PassThru -NoNewWindow
    Write-BootLog ('Setup 복사: robocopy ' + $rc.ExitCode)
}

foreach ($step in @('set_network.ps1', 'remove_bloat.ps1', 'install_apps.ps1')) {
    $path = Join-Path $target $step
    if (-not (Test-Path -LiteralPath $path)) { Write-BootLog ('건너뜀(없음): ' + $step); continue }
    Write-BootLog ('실행: ' + $step)
    try {
        & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $path
    }
    catch { Write-BootLog ('오류: ' + $step + ' — ' + $_.Exception.Message) }
}
Write-BootLog '==== Ventoy USB 설치 마침'
exit 0
"""


# ---------------------------------------------------------------------------
# Ventoy USB 1분 컷 — USB 루트에 넣을 것만 빠르게 만들기★
# ---------------------------------------------------------------------------

def prepare_ventoy_stage(opts: dict, apps: list[dict], stage_dir=None,
                         usb_root=None, iso_name: str = "") -> dict:
    """USB 루트에 그대로 붙여 넣을 폴더를 만든다 (30초~1분)

    만드는 것
      autounattend.xml             (첫 로그온에 bootstrap.ps1 실행)
      ventoy/ventoy.json           (지정한 순정 ISO + autounattend 연결)
      ventoy/autounattend.xml      (같은 파일 사본 — Ventoy 플러그인이 읽는 위치)
      Setup/                       (install_apps·remove_bloat·set_network·app_lib·bootstrap)
      ExtraApps/                   (고른 유틸 설치 파일)
      network.ini                  (수동 IP 값)
    """
    stage_dir = Path(stage_dir or (HERE / "Ventoy준비"))
    if stage_dir.exists():
        shutil.rmtree(stage_dir, ignore_errors=True)
    setup_dir = stage_dir / "Setup"
    setup_dir.mkdir(parents=True, exist_ok=True)
    ventoy_dir = stage_dir / "ventoy"
    ventoy_dir.mkdir(parents=True, exist_ok=True)
    extra_apps = stage_dir / "ExtraApps"
    extra_apps.mkdir(parents=True, exist_ok=True)

    stage_opts = dict(opts)
    stage_opts["mode"] = "ventoy"
    written = {}
    xml = build_autounattend(stage_opts)
    written["autounattend"] = write_text(stage_dir / "autounattend.xml", xml)
    written["ventoy_autounattend"] = write_text(ventoy_dir / "autounattend.xml", xml)
    written["install_apps"] = write_text(setup_dir / "install_apps.ps1",
                                         build_install_apps_ps1(stage_opts, apps), bom=True)
    written["remove_bloat"] = write_text(setup_dir / "remove_bloat.ps1",
                                         build_remove_bloat_ps1(opts, opts.get("bloat_items") or []), bom=True)
    written["install_config"] = write_text(setup_dir / "install_config.ini", build_install_config(stage_opts))
    written["network_ini"] = write_text(setup_dir / "network.ini", build_network_ini(opts), bom=False)
    written["network_root"] = write_text(stage_dir / "network.ini", build_network_ini(opts), bom=False)
    written["bootstrap"] = write_text(setup_dir / "bootstrap.ps1", BOOTSTRAP_PS1, bom=True)
    for name in ("app_lib.ps1", "extra_apps.ps1", "set_network.ps1"):
        src = HERE / "setup" / name
        if src.exists():
            shutil.copy2(src, setup_dir / name)
            written[name] = setup_dir / name

    # 고른 유틸 설치 파일 → ExtraApps (파일이 있는 것만)
    copied, missing = [], []
    for app in apps:
        path = Path(str(app.get("path") or ""))
        if app.get("kind") == "winget" or not path.is_file():
            missing.append(app.get("name") or "?")
            continue
        dest = extra_apps / path.name
        if not dest.exists() or dest.stat().st_size != path.stat().st_size:
            shutil.copy2(path, dest)
        copied.append(dest.name)
    manifest = build_manifest(apps)
    manifest["ventoy"] = {"iso": iso_name, "extra_apps": copied}
    written["manifest"] = write_text(stage_dir / "apps_manifest.json",
                                     json.dumps(manifest, ensure_ascii=False, indent=2))

    # 기존 ventoy.json 이 있으면 다른 설정은 보존하고 auto_install 만 맞춘다
    existing = ""
    if usb_root:
        old = Path(str(usb_root)) / "ventoy" / "ventoy.json"
        if old.is_file():
            try:
                existing = old.read_text(encoding="utf-8-sig", errors="replace")
            except OSError:
                existing = ""
    written["ventoy_json"] = write_text(ventoy_dir / "ventoy.json",
                                        ventoy_json_text(existing, iso_name), bom=False)

    written["readme"] = write_text(stage_dir / "설치안내.txt", VENTOY_README % iso_name, bom=False)
    return {"stage": stage_dir, "files": written, "extra_apps": copied,
            "missing_extra": missing, "iso_name": iso_name}


VENTOY_README = """Ventoy USB 에 넣는 방법 (1분)

1) USB 를 꽂고 이 폴더(Ventoy준비) 안의 것들을 USB 맨 위(루트)에 그대로 복사합니다.
     autounattend.xml · ventoy 폴더 · Setup 폴더 · ExtraApps 폴더 · network.ini
   → ventoy 폴더는 ‘합치기’로 복사하세요 (기존 ventoy.json 설정은 프로그램이 보존했습니다).

2) 윈도우를 설치할 PC 에 USB 를 꽂고 부팅 메뉴에서 USB 를 고릅니다.
   Ventoy 화면에서 순정 ISO(%s) 를 고르고 [Boot in normal mode] 를 누릅니다.
   (Ventoy 가 autounattend.xml 을 자동으로 넣어 줍니다 — 설치 화면이 저절로 진행됩니다.)

3) 설치 후 첫 로그온에 Setup\bootstrap.ps1 이 저절로 실행되어
   네트워크(수동 IP) → 기본 앱 정리 → 프로그램 설치를 합니다.
   (ExtraApps 폴더의 프로그램은 같은 단계에서 함께 설치됩니다.)
   ** 첫 로그온이 끝날 때까지 USB 를 꽂아 두세요 — 설치 파일을 USB 에서 읽습니다. **

결과 로그: C:\\SetupLogs\\bootstrap.log · install_apps.log
"""


def copy_ventoy_stage_to_usb(stage_dir, usb_root, progress=None) -> dict:
    """만든 폴더(Ventoy준비)를 USB 맨 위로 복사 — 1분컷 엔진

    · ventoy 폴더는 **합치기**: 기존 ventoy.json 은 준비 단계에서 이미 합쳐 두고,
      나머지 파일(theme·menu 등)은 건드리지 않는다.
    · 같은 이름 파일은 덮어쓴다(설정 바뀜 반영).
    돌려주는 값 {copied: [...], bytes: n, errors: [...]}
    """
    stage_dir = Path(stage_dir)
    usb_root = Path(usb_root)
    out = {"copied": [], "bytes": 0, "errors": []}
    if not stage_dir.is_dir():
        out["errors"].append("준비 폴더가 없습니다: %s" % stage_dir)
        return out
    if not usb_root.is_dir():
        out["errors"].append("USB 폴더를 찾지 못했습니다: %s" % usb_root)
        return out
    for src in sorted(stage_dir.rglob("*")):
        if not src.is_file():
            continue
        rel = src.relative_to(stage_dir)
        dest = usb_root / rel
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)
            out["copied"].append(str(rel))
            out["bytes"] += src.stat().st_size
            if progress:
                try:
                    progress(str(rel), out["bytes"])
                except Exception:
                    pass
        except OSError as exc:
            out["errors"].append("%s: %s" % (rel, exc))
    return out


def ventoy_plan(usb: dict, opts: dict) -> dict:
    """1단계 화면에 보여 줄 ‘무엇을 하면 되는지’ 정리 (테스트하기 쉬운 순수 함수)"""
    usb = usb or {}
    plan = {
        "next": "",                      # 다음에 누를 버튼 이름
        "ready": bool(usb.get("ready")),
        "iso_name": "",
        "steps": [],
    }
    if not usb.get("exists"):
        plan["next"] = "usb_refresh"
        plan["steps"] = ["USB 를 컴퓨터에 꽂아 주세요"]
        return plan
    if not usb.get("ventoy"):
        plan["next"] = "ventoy_install"
    iso = pick_usb_iso(usb, (opts or {}).get("usb_iso_name") or "")
    plan["iso_name"] = next((i.get("name") or "" for i in usb.get("isos") or []
                            if i.get("path") == iso), "")
    if not iso:
        plan["next"] = plan["next"] or "iso_copy"
        plan["steps"].append("순정 윈도우 .iso 파일을 USB 에 복사해 주세요")
    if plan["ready"]:
        plan["next"] = "next_step"
        plan["steps"].append("준비 끝 — [다음 단계]로 넘어가세요")
    return plan


# ---------------------------------------------------------------------------
# 빌드 실행 (PowerShell)
# ---------------------------------------------------------------------------

def find_powershell() -> str:
    for name in ("powershell.exe", "powershell", "pwsh"):
        path = shutil.which(name)
        if path:
            return path
    return "powershell.exe"


def is_admin() -> bool:
    """윈도우 관리자 권한인지 (다른 OS 에서는 False)"""
    if os.name != "nt":
        return False
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def find_oscdimg() -> str:
    """oscdimg.exe 위치 (tools 폴더 → ADK 설치 경로 순서)"""
    candidates = [
        HERE / TOOLS_DIR_NAME / "oscdimg.exe",
        HERE / TOOLS_DIR_NAME / "amd64" / "oscdimg.exe",
        HERE / TOOLS_DIR_NAME / "Oscdimg" / "oscdimg.exe",
    ]
    for env in ("ProgramFiles", "ProgramFiles(x86)"):
        base = os.environ.get(env)
        if base:
            candidates.append(Path(base) / "Windows Kits" / "10" / "Assessment and Deployment Kit" /
                              "Deployment Tools" / "amd64" / "Oscdimg" / "oscdimg.exe")
            candidates.append(Path(base) / "Windows Kits" / "10" / "Assessment and Deployment Kit" /
                              "Deployment Tools" / "x86" / "Oscdimg" / "oscdimg.exe")
    found = shutil.which("oscdimg.exe")
    if found:
        return found
    for c in candidates:
        if c.exists():
            return str(c)
    return ""


def build_command(config_path, no_prompt=True):
    ps = find_powershell()
    args = [ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
            str(HERE / "_build_iso.ps1"), "-ConfigPath", str(config_path)]
    if no_prompt:
        args.append("-NoPrompt")
    return args
