# -*- coding: utf-8 -*-
"""윈도우 커스텀 빌더 — 화면 배치 도식 (실제 창 캡처 대신 그린 그림)

  python3 tests/make_ui_diagram.py
    → UI_배치도식.png

목록(프로그램·유틸·GitHub 베스트)은 코드(win_builder_core.py)의 실제 데이터에서
가져와 그립니다. 그림과 프로그램이 서로 다른 말을 하지 않게 하려는 것입니다.
(이 환경에는 Tk 라이브러리가 없어 실제 창을 띄울 수 없습니다.)
"""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle

PKG = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PKG))
import win_builder_core as core  # noqa: E402

plt.rcParams["font.family"] = "Noto Sans CJK KR"

# 화면에 적히는 개수는 코드의 실제 목록에서 센다 (그림과 프로그램이 어긋나지 않게)
PROG_COUNT = len(core.DEFAULT_PROGRAMS) + len([d for d in core.DOWNLOADS if d.get("group") != "github"])
BLOAT_COUNT = len(core.BLOAT_ITEMS)
plt.rcParams["axes.unicode_minus"] = False

W = 1280
BG = "#eef1f6"
CARD = "#ffffff"
LINE = "#d8dee8"
TEXT = "#1e232b"
MUTED = "#65717f"
HEAD = "#0d3c6b"
ACCENT = "#1565c0"
GO = "#17803d"
LOGBG = "#12161c"
DONATE_BG = "#fff6ef"
DONATE_LINE = "#f0c9a6"
DONATE_HEAD = "#b3300b"
BMC = "#ffdd00"
KAKAO = "#fee500"

LX, LW = 10, 740
RX, RW = 762, 508
TOP = 58
GAP = 10

fig = plt.figure(figsize=(W / 100, 16), dpi=140)
ax = fig.add_axes([0, 0, 1, 1])
ax.axis("off")


def text(x, y, s, size=8.0, color=TEXT, weight="normal", ha="left", va="center"):
    ax.text(x, y, s, fontsize=size, color=color, fontweight=weight, ha=ha, va=va)


def button(x, y, w, h, label, fill="#f4f7fb", fg=TEXT, bold=False, size=7.6, edge=None):
    edge = edge or (LINE if fill in ("#f4f7fb", "#e3eaf4", "#ffffff") else fill)
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=2",
                                facecolor=fill, edgecolor=edge, linewidth=0.8))
    text(x + w / 2, y + h / 2 + 0.2, label, size, fg, "bold" if bold else "normal", ha="center")


def field(x, y, w, h, value="", placeholder=""):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=1.5",
                                facecolor="#ffffff", edgecolor=LINE, linewidth=0.8))
    if value:
        text(x + 6, y + h / 2 + 0.2, value, 6.9, TEXT)
    elif placeholder:
        text(x + 6, y + h / 2 + 0.2, placeholder, 6.9, MUTED)


BR = 3.2


def radio(x, y, label, on=False, size=7.4):
    ax.add_patch(plt.Circle((x + BR, y), BR, facecolor="#ffffff", edgecolor="#8b96a2", linewidth=0.8))
    if on:
        ax.add_patch(plt.Circle((x + BR, y), 1.6, facecolor=ACCENT, edgecolor=ACCENT))
    text(x + 10, y + 0.2, label, size)


def checkbox(x, y, label, checked=True, size=7.4):
    ax.add_patch(Rectangle((x, y - 3.3), 6.6, 6.6, facecolor="#ffffff", edgecolor="#8b96a2", linewidth=0.8))
    if checked:
        ax.plot([x + 1.2, x + 2.9, x + 5.5], [y, y + 1.9, y - 2.0], color=ACCENT, linewidth=1.3)
    text(x + 10, y + 0.2, label, size)


def card(x, y, w, h, title, hint="", face=CARD, edge=LINE, title_color=HEAD):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=1.5",
                                facecolor=face, edgecolor=edge, linewidth=0.9))
    if title:
        text(x + 10, y + 15, "■ " + title, 9.4, title_color, "bold")
    if hint:
        text(x + 26 + len(title) * 12.6, y + 15.5, hint, 6.9, MUTED)


def rows_height(count, row_h, cols=2):
    return ((count + cols - 1) // cols) * row_h


# ================================================================ 왼쪽 카드들
left_y = TOP

# ---- 1. 원본 ISO
h = 126
card(LX, left_y, LW, h, "원본 윈도우 ISO", "Windows 11 / 10 설치 ISO")
field(LX + 10, left_y + 24, 548, 21, "Windows11_Client_x64_ko-kr_26300_9457.iso   (8.1 GB, Windows 11)")
ax.add_patch(plt.Polygon([[550, left_y + 30], [558, left_y + 30], [554, left_y + 36]],
                         closed=True, facecolor="#5b6b7c"))
button(LX + 566, left_y + 24, 58, 21, "새로고침")
button(LX + 629, left_y + 24, 58, 21, "찾아보기")
text(LX + 10, left_y + 57, "Windows 11 · 8.1 GB", 8.0, ACCENT, "bold")
text(LX + 110, left_y + 73, "공식 다운로드", 7.6, TEXT, "bold")
button(LX + 182, left_y + 63, 70, 19, "Windows 11")
button(LX + 256, left_y + 63, 70, 19, "Windows 10")
button(LX + 330, left_y + 63, 108, 19, "최신 ISO 도우미(Fido)")
text(LX + 10, left_y + 95, "마이크로소프트는 ISO 직접 주소를 24시간이면 만료시킵니다 → 위 버튼으로 공식 페이지를 열어 받으세요.", 6.6, MUTED)
text(LX + 10, left_y + 109, "Fido 는 공식 서버에서 최신 ISO 를 받아 주는 오픈소스 도우미(MIT)입니다 — 링크를 열면 사용법이 나옵니다.", 6.6, MUTED)
left_y += h + GAP

# ---- 2. 윈도우 설정
h = 138
card(LX, left_y, LW, h, "윈도우 설정", "설치할 판·계정·파티션")
cols = [LX + 12, LX + 252, LX + 492]
text(cols[0], left_y + 40, "윈도우 판(에디션)", 7.8, TEXT, "bold")
for i, (label, on) in enumerate([("Pro (일반)", True), ("Home (기본)", False), ("설치할 때 고르기", False)]):
    radio(cols[0] + 2, left_y + 57 + i * 15, label, on)
text(cols[1], left_y + 40, "로컬 계정 이름", 7.8, TEXT, "bold")
field(cols[1] + 2, left_y + 47, 206, 16, "User")
text(cols[1], left_y + 72, "컴퓨터 이름 (비우면 자동)", 7.8, TEXT, "bold")
field(cols[1] + 2, left_y + 79, 206, 16, "")
text(cols[2], left_y + 40, "설치할 디스크", 7.8, TEXT, "bold")
radio(cols[2] + 2, left_y + 56, "직접 고르기 (안전)", True)
radio(cols[2] + 2, left_y + 70, "디스크 0번 자동 포맷 (고급)", False)
for i, label in enumerate(["첫 로그온 자동 로그인", "TPM·RAM·보안부팅 검사 우회",
                           "MS 계정 우회(BypassNRO)", "설치 후 자동 재부팅"]):
    checkbox(LX + 14 + i * 178, left_y + 108, label, True, 7.0)
text(LX + 12, left_y + 124, "‘직접 고르기’는 기존 데이터를 지우지 않게 설치 화면에서 디스크를 직접 고르고, ‘자동 포맷’은 디스크 0번을 전부 지웁니다.", 6.5, MUTED)
left_y += h + GAP

# ---- 2-1. 네트워크 설정 (수동 IP)
h = 116
card(LX, left_y, LW, h, "네트워크 설정", "유선 랜 · IPv4 · PC마다 다르면 USB의 network.ini")
checkbox(LX + 12, left_y + 32, "수동 IP 사용 (유선 랜)", False, 7.4)
text(LX + 176, left_y + 32, "끄면 자동 IP(DHCP) 그대로 둡니다", 6.6, MUTED)
net_fields = [("IP 주소", "192.168.0.10", ""), ("서브넷 마스크", "255.255.255.0", ""),
              ("게이트웨이", "192.168.0.1", ""), ("기본 DNS", "168.126.63.1", ""),
              ("보조 DNS (선택)", "", "예: 168.126.63.2")]
for i, (label, value, placeholder) in enumerate(net_fields):
    col = i % 3
    row = i // 3
    x = LX + 12 + col * 244
    y = left_y + 44 + row * 33
    text(x, y, label, 7.0, TEXT, "bold")
    field(x, y + 6, 226, 16, value, placeholder)
text(LX + 12, left_y + 104,
     "형식이 틀리거나 게이트웨이가 다른 대역이면 만들기 전에 알려 줍니다 · USB 루트 network.ini 가 우선 · 실패하면 자동 IP(DHCP) 로",
     6.2, MUTED)
left_y += h + GAP

# ---- 3. 추가할 프로그램
progs = [(p["name"], p["desc"]) for p in core.DEFAULT_PROGRAMS]
progs += [("iCloud (Apple)", "Apple 공식 무료 · Store 최신판 자동 설치"),
          ("7-Zip", "추가설치 폴더 · 2 MB · 자동 내려받기"),
          ("LocalSend", "GitHub 베스트 · 무선 파일 전송")]
prog_row = 22
h = 36 + 24 + rows_height(len(progs), prog_row) + 48
card(LX, left_y, LW, h, "추가할 프로그램", "체크한 것만 ISO 에 들어가 자동 설치됩니다")
by = left_y + 30
button(LX + 12, by, 54, 18, "전체 선택")
button(LX + 70, by, 54, 18, "전체 해제")
button(LX + 132, by, 92, 18, "＋ 프로그램 추가", "#e3eaf4")
text(LX + 230, by + 9, "추가설치 폴더를 엽니다", 6.6, MUTED)
button(LX + 340, by, 52, 18, "폴더 열기")
modes = ["자동", "자동", "직접", "자동", "자동"]
for i, (name, desc) in enumerate(progs):
    col = i % 2
    row = i // 2
    x = LX + 14 + col * 356
    y = by + 28 + row * prog_row
    checkbox(x, y, name, True, 7.4)
    text(x + 130, y, desc[:18], 6.0, MUTED)
    mode = modes[i % len(modes)]
    button(x + 292, y - 6, 56, 12, mode, "#f4f7fb", ACCENT if mode == "자동" else MUTED, False, 5.4)
    argtext = "무인 옵션  /S" if i not in (0, 1) else "무인 옵션  (프로그램마다 입력)"
    if mode == "직접":
        argtext = "무인 옵션  (직접 설치 — 쓰지 않음)"
    text(x + 10, y + 9, argtext, 5.6, "#9aa3ad")
note_y = by + 28 + rows_height(len(progs), prog_row) + 4
text(LX + 14, note_y, "파일이 없는 프로그램은 회색 ‘파일 없음’으로 표시됩니다 — ISO·설치 파일을 같은 폴더에 두면 자동으로 찾습니다.", 6.4, MUTED)
checkbox(LX + 14, note_y + 15, "USB 로 구운 뒤에도 USB 루트 ExtraApps 폴더의 프로그램을 자동 설치", True, 7.0)
left_y += h + GAP

# ---- 4. 유틸 내려받기
utils = [d for d in core.DOWNLOADS if d.get("group") != "github"]
util_row = 20
h = 34 + 22 + rows_height(len(utils), util_row) + 26
card(LX, left_y, LW, h, "오픈소스·프리웨어 유틸 내려받기",
     "저작권 걱정 없는 것만 · 받은 파일은 추가설치 폴더로")
by = left_y + 30
button(LX + 12, by, 112, 18, "오픈소스 추천 전체 선택")
button(LX + 128, by, 56, 18, "전체 선택")
button(LX + 188, by, 56, 18, "전체 해제")
button(LX + 596, by, 128, 18, "선택한 유틸 내려받기", ACCENT, "#ffffff", True)
for i, item in enumerate(utils):
    col = i % 2
    row = i // 2
    x = LX + 14 + col * 356
    y = by + 26 + row * util_row
    label = item["name"] if len(item["name"]) <= 22 else item["name"][:21] + "…"
    checkbox(x, y, label, bool(item.get("default_on")), 7.2)
    lic = item["license"].split(" (")[0]
    text(x + 168, y, "%s · %s" % (lic, item["desc"][:20]), 6.1, MUTED)
text(LX + 14, by + 26 + rows_height(len(utils), util_row) + 4,
     "체크 = 내려받기 + 설치 (위 목록과 같은 체크) · 받을 곳: 추가설치", 6.8, ACCENT, "bold")
left_y += h + GAP

# ---- 5. GitHub 베스트
gh = core.github_best_items()
gh_row = 44
h = 34 + 22 + rows_height(len(gh), gh_row) + 26
card(LX, left_y, LW, h, "GitHub 베스트 오픈소스", "실제 GitHub 릴리스 주소로 내려받아 자동 설치")
by = left_y + 30
button(LX + 12, by, 92, 18, "베스트 전체 선택")
button(LX + 108, by, 56, 18, "전체 해제")
button(LX + 508, by, 216, 18, "GitHub 인기 저장소(Trending) 보러가기", ACCENT, "#ffffff", True)
for i, item in enumerate(gh):
    col = i % 2
    row = i // 2
    x = LX + 14 + col * 356
    y = by + 28 + row * gh_row
    checkbox(x, y, item["name"], bool(item.get("default_on")), 7.6)
    button(x + 220, y - 9, 36, 15, "저장소", "#f4f7fb", ACCENT, False, 5.8)
    text(x + 24, y + 11, "%s · %s" % (item["repo"], item["license"]), 6.0, ACCENT)
    how = ("내려받기 %d MB" % int(int(item.get("size_hint") or 0) / 1024 / 1024)
           if item.get("src") else "설치할 때 winget")
    text(x + 24, y + 21, "%s · %s" % (item["desc"][:30], how), 5.9, MUTED)
text(LX + 14, by + 28 + rows_height(len(gh), gh_row) + 3,
     "체크한 것만 ISO 에 들어갑니다 · 내려받기가 막힌 네트워크에서는 ‘설치할 때 winget’ 으로 자동 전환", 6.4, MUTED)
left_y += h + GAP

# ---- 6. 기본 앱 정리
bloat_row = 16.5
h = 34 + 22 + rows_height(len(core.BLOAT_ITEMS), bloat_row) + 26
card(LX, left_y, LW, h, "윈도우 기본 프로그램 정리", "체크한 항목만 제거합니다")
by = left_y + 30
button(LX + 12, by, 54, 18, "추천 선택")
button(LX + 70, by, 54, 18, "모두 선택")
button(LX + 128, by, 54, 18, "모두 해제")
text(LX + 194, by + 9, "설치 직후 한 번 정리하고 로그를 남깁니다", 6.6, MUTED)
for i, item in enumerate(core.BLOAT_ITEMS):
    col = i % 2
    row = i // 2
    x = LX + 14 + col * 356
    y = by + 26 + row * bloat_row
    checkbox(x, y, item["name"], bool(item.get("recommend")), 6.9)
text(LX + 14, by + 26 + rows_height(len(core.BLOAT_ITEMS), bloat_row) + 3,
     "Edge 앱 본체는 마이크로소프트가 삭제를 막아 두었습니다 — ‘Edge 정리’는 바로가기·자동 실행만 정리하고, ‘제거 시도’를 체크하면 한 번 더 시도합니다.",
     6.3, MUTED)
left_y += h + GAP

# ---- 7. 결과물
h = 92
card(LX, left_y, LW, h, "결과물", "ISO 이름과 저장 위치")
text(LX + 12, left_y + 36, "저장 폴더", 7.6, TEXT, "bold")
field(LX + 80, left_y + 26, 556, 18, "C:\\Users\\User\\Downloads\\WinCustomBuilder")
button(LX + 644, left_y + 26, 50, 18, "찾기")
text(LX + 12, left_y + 62, "ISO 이름", 7.6, TEXT, "bold")
field(LX + 80, left_y + 52, 330, 18, "Windows11_사무용.iso")
text(LX + 424, left_y + 62, "작업 폴더", 7.6, TEXT, "bold")
field(LX + 492, left_y + 52, 202, 18, "C:\\WinBuild")
text(LX + 12, left_y + 84, "작업 폴더는 ISO 를 풀어 놓을 곳입니다. 원본 ISO 두 개 크기만큼 여유가 필요합니다 (경로에 공백이 없어야 함).", 6.3, MUTED)
left_bottom = left_y + h

# ================================================================ 오른쪽 카드들
right_y = TOP

# ---- 후원 카드
h = 150
card(RX, right_y, RW, h, "제작자 후원", "무료 배포 · 후원은 자발적입니다",
     face=DONATE_BG, edge=DONATE_LINE, title_color=DONATE_HEAD)
text(RX + 14, right_y + 34, "이 프로그램이 도움이 되셨다면 커피 한 잔으로 응원해 주세요.", 7.6, TEXT)
text(RX + 14, right_y + 47, "후원하지 않아도 모든 기능을 그대로 씁니다.", 7.6, TEXT)
button(RX + 14, right_y + 58, 148, 26, "Buy Me a Coffee", BMC, "#1e232b", True, 8.2)
button(RX + 170, right_y + 58, 134, 26, "카카오페이 QR 보기", KAKAO, "#1e232b", True, 8.2)
button(RX + 312, right_y + 58, 108, 26, "송금 링크 열기", "#ffffff", ACCENT, True, 7.8, DONATE_LINE)
text(RX + 14, right_y + 98, "QR 그림: 후원_QR.png (카카오페이 송금 QR) · 상단 [♥ 후원하기] 로도 열립니다", 6.3, "#9a6b4d")
text(RX + 14, right_y + 114, "Buy Me a Coffee   https://buymeacoffee.com/ju78young", 6.2, "#9a6b4d")
text(RX + 14, right_y + 128, "카카오페이   https://qr.kakaoapay.com/281006011000015568749138".replace("kakaoapay", "kakaopay"), 6.2, "#9a6b4d")
text(RX + 14, right_y + 142, "후원은 자발적입니다 — 후원하지 않아도 기능 제한·광고가 없습니다.", 6.2, "#9a6b4d")
right_y += h + GAP

# ---- 선택 요약
summary = [
    ("원본: Windows11_Client_x64_ko-kr_26300_9457.iso", TEXT),
    ("판: Windows 11 (Pro) · 계정: User · 컴퓨터 이름: 자동", TEXT),
    ("디스크: 직접 고르기 (안전)", TEXT),
    ("네트워크: 수동 IP 192.168.0.10 (게이트웨이 192.168.0.1)", TEXT),
    ("추가 프로그램 %d개 · 정리 항목 %d개" % (PROG_COUNT, BLOAT_COUNT), TEXT),
    ("예상 ISO 크기: 약 10.9 GB", TEXT),
    ("GitHub 베스트: 3개 (LocalSend, EarTrumpet, NanaZip)", ACCENT),
    ("내려받아야 할 유틸: 8개 (약 442 MB) — 만들 때 자동으로 받습니다", ACCENT),
]
h = 30 + len(summary) * 16 + 6
card(RX, right_y, RW, h, "선택 요약")
for i, (line, color) in enumerate(summary):
    text(RX + 12, right_y + 38 + i * 16, line, 7.4, color)
right_y += h + GAP

# ---- 제작 버튼
h = 122
card(RX, right_y, RW, h, "")
button(RX + 14, right_y + 14, RW - 28, 40, "▶  커스텀 ISO 제작 시작", GO, "#ffffff", True, 12.0)
button(RX + 14, right_y + 62, RW - 28, 22, "설정만 점검 (파일 만들기 — ISO 는 만들지 않음)", "#f4f7fb", TEXT, False, 7.2)
ax.add_patch(FancyBboxPatch((RX + 14, right_y + 92), RW - 28, 10, boxstyle="round,pad=0,rounding_size=3",
                            facecolor="#dfe5ee", edgecolor=LINE, linewidth=0.7))
ax.add_patch(FancyBboxPatch((RX + 14, right_y + 92), (RW - 28) * 0.55, 10, boxstyle="round,pad=0,rounding_size=3",
                            facecolor=ACCENT, edgecolor=ACCENT, linewidth=0.7))
text(RX + 14, right_y + 112, "4/7  ISO 내용 복사 — 8.7 GB 중 4.8 GB (55%)", 7.2, MUTED)
right_y += h + GAP

# ---- 진행 기록 (아래 끝까지)
log_h = left_bottom - right_y - 6
card(RX, right_y, RW, log_h, "진행 기록")
button(RX + RW - 84, right_y + 8, 72, 16, "기록 지우기")
button(RX + RW - 166, right_y + 8, 78, 16, "저장 폴더 열기")
ax.add_patch(FancyBboxPatch((RX + 12, right_y + 30), RW - 24, log_h - 42,
                            boxstyle="round,pad=0,rounding_size=2", facecolor=LOGBG, edgecolor=LOGBG))
log_lines = [
    ("===== 유틸리티 내려받기 시작: 3개", "#8fb7e8"),
    ("▶ LocalSend 최신 파일 주소 확인…", "#b8c7dc"),
    ("  [OK] LocalSend → LocalSend-1.19.0-windows-x86-64.exe (19 MB)", "#9fd3a8"),
    ("▶ Microsoft PowerToys 최신 파일 주소 확인…", "#b8c7dc"),
    ("  ! Microsoft PowerToys 내려받기 실패 (HTTP 403: rate limit exceeded)", "#e8b98f"),
    ("    → ISO 를 만들 때 winget(Microsoft.PowerToys) 으로 설치합니다.", "#e8b98f"),
    ("===== ISO 제작 준비 완료", "#8fb7e8"),
    ("  설정: 원본 Windows11...iso / 판 Windows 11 (Pro) / 프로그램 %d개" % PROG_COUNT, "#b8c7dc"),
    ("===== 5/7 : 무인 설치 파일·설치 파일 배치 =====", "#8fb7e8"),
    ("  [복사] LocalSend → Apps\\LocalSend-1.19.0-windows-x86-64.exe", "#b8c7dc"),
    ("  [winget] Microsoft PowerToys → 설치할 때 Store/winget 에서 받습니다", "#b8c7dc"),
    ("===== 6/7 : 부팅 가능한 새 ISO 생성 (oscdimg) =====", "#8fb7e8"),
]
for i, (line, color) in enumerate(log_lines):
    text(RX + 22, right_y + 48 + i * 15, line, 6.4, color)
text(RX + 22, right_y + 48 + len(log_lines) * 15 + 6,
     "…  (진행 기록은 계속 아래로 쌓입니다 / 스크롤)", 6.2, "#7f8da3")

# ================================================================ 위·아래 바
H = left_bottom + 46
ax.set_xlim(0, W)
ax.set_ylim(H, 0)
ax.add_patch(Rectangle((0, 0), W, H, facecolor=BG, edgecolor="none", zorder=-5))
ax.add_patch(Rectangle((0, 0), W, 46, facecolor=CARD, edgecolor=LINE, linewidth=0.9))
text(14, 23, "윈도우 커스텀 빌더", 12.6, HEAD, "bold")
text(196, 25, "v" + core.VERSION, 8.8, "#8b96a2", "bold")
text(214, 26, core.CREDIT, 7.6, "#5b6b7c", "bold")
text(336, 23, "프리셋", 8.4, TEXT, "bold")
field(378, 12, 116, 21, "사무용_추천")
ax.add_patch(plt.Polygon([[482, 18], [490, 18], [486, 24]], closed=True, facecolor="#5b6b7c"))
button(504, 12, 74, 21, "현재 설정 저장")
button(582, 12, 34, 21, "삭제")
button(944, 12, 76, 21, "♥ 후원하기", "#e8590c", "#ffffff", True, 7.8, "#c94a06")
button(1026, 12, 98, 21, "관리자 권한 OK", "#e9f7ee", "#1f7a3d", True, 7.0, "#a8d5ba")
button(1130, 12, 84, 21, "ISO 도구 OK", "#e9f7ee", "#1f7a3d", True, 7.0, "#a8d5ba")

ax.add_patch(Rectangle((LX + LW - 9, TOP), 5, left_bottom - TOP - 4, facecolor="#c9d2df", edgecolor="none"))

ax.add_patch(Rectangle((0, H - 30), W, 30, facecolor=CARD, edgecolor=LINE, linewidth=0.9))
text(12, H - 15, "폴더: C:\\...\\WinCustomBuilder · ISO 1개 · 프로그램 %d개" % PROG_COUNT, 6.6, MUTED)
text(W - 12, H - 15, "%s · Python 3.12 · 무료 배포" % core.CREDIT, 6.6, MUTED, ha="right")
text(W / 2, H - 6, "윈도우 커스텀 빌더 v%s — 화면 배치 도식 (실제 창 캡처가 아닌 도해입니다)" % core.VERSION, 6.2, "#8b96a2", ha="center")

fig.set_size_inches(W / 100, H / 100)
ax.set_position([0, 0, 1, 1])
out = PKG / "UI_배치도식.png"
fig.savefig(out, facecolor=BG)
print(out, "%.0fx%.0f" % (W, H))
