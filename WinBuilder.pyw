# -*- coding: utf-8 -*-
"""윈도우 커스텀 GUI 빌더 — 창 프로그램 (실행.bat 또는 WinCustomBuilder.exe 로 여세요)

화면
  - 위   : 프리셋 고르기 · 저장/삭제, 관리자 권한·ISO 도구 상태, [♥ 후원하기]
  - 왼쪽 : 원본 ISO / 윈도우 설정 / 추가할 프로그램 / 오픈소스 유틸 내려받기 /
           GitHub 베스트 오픈소스 / 윈도우 기본 앱 정리 / 결과물 (카드형, 스크롤)
  - 오른쪽: ♥ 제작자 후원 · 선택 요약 · [ISO 제작 시작] · 진행바 · 실시간 로그

이 프로그램은 무료로 배포하며, 후원은 자발적입니다(후원하지 않아도 모든 기능을 쓴다).
회사·조직 전용 프로그램이나 제품키는 들어 있지 않다.
"""

import json
import os
import queue
import subprocess
import sys
import threading
import time
import traceback
import webbrowser
import zipfile
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk
import tkinter as tk
from tkinter.scrolledtext import ScrolledText

HERE = Path(__file__).resolve().parent
# 창 프로그램(pythonw)은 콘솔이 없어 출력할 곳이 없음 → 오류기록.txt 로 보냄
if sys.stdout is None or sys.stderr is None:
    _sink = open(HERE / "오류기록.txt", "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stdout or _sink
    sys.stderr = sys.stderr or _sink

sys.path.insert(0, str(HERE))
import win_builder_core as core  # noqa: E402


def relaunch_as_admin() -> bool:
    """ISO 제작(DISM · oscdimg)에 필요한 관리자 권한으로 스스로 다시 열기.

    · 윈도우에서만 동작한다 (다른 OS 에서는 아무 것도 하지 않고 False).
    · 이미 관리자이거나, 사용자가 권한 요청에서 [아니오]를 누르면
      False 를 돌려주고 그대로 창을 연다 — 권한 없이도 설정 점검·미리보기는 된다.
    · 새로 띄웠으면 True — 이 창은 바로 닫는다(창이 두 개 뜨지 않게).
    """
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        if ctypes.windll.shell32.IsUserAnAdmin():
            return False
        exe = sys.executable or "pythonw.exe"
        params = " ".join('"%s"' % a for a in [str(Path(sys.argv[0]).resolve()), *sys.argv[1:]])
        rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, params, str(HERE), 1)
    except Exception:
        return False
    return int(rc or 0) > 32          # 32 초과 = 성공, 5 = 사용자가 [아니오]


STATE_FILE = HERE / "창설정.json"

FONT_NAME = "맑은 고딕"
F_BODY = (FONT_NAME, 12)
F_BOLD = (FONT_NAME, 12, "bold")
F_HEAD = (FONT_NAME, 13, "bold")
F_SMALL = (FONT_NAME, 10)
F_INPUT = (FONT_NAME, 12)
F_GO = (FONT_NAME, 15, "bold")
F_APP = (FONT_NAME, 18, "bold")

BG = "#eef1f6"
CARD = "#ffffff"
LINE = "#d8dee8"
TEXT = "#1e232b"
MUTED = "#65717f"
HEAD = "#0d3c6b"
ACCENT = "#1565c0"
GO = "#17803d"
GO_HOVER = "#0f6a30"
WARN = "#b45309"
BAD = "#b3261e"
DONATE_BG = "#fff6ef"
DONATE_LINE = "#f0c9a6"
DONATE_HEAD = "#b3300b"
BMC = "#ffdd00"
KAKAO = "#fee500"

EDITION_LABELS = {"Pro": "Pro (일반)", "Home": "Home (기본)", "ask": "설치할 때 고르기"}
PARTITION_LABELS = {"manual": "직접 고르기 (안전)", "auto": "디스크 0번 자동 포맷 (고급)"}


class WinBuilderApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("윈도우 커스텀 빌더 — %s" % core.CREDIT)
        self.root.configure(bg=BG)
        try:
            self.root.tk.call("tk", "scaling", 1.25)
        except Exception:
            pass

        self.opts = core.default_options()
        self.programs = []
        self.isos = []
        self.iso_kind = ""
        self.bloat_items = [dict(b) for b in core.BLOAT_ITEMS]
        self.dl_items = [dict(d) for d in core.DOWNLOADS]
        self.prog_vars = {}
        self.prog_modes = {}            # {프로그램 id: 'auto'/'manual'/'copy'}
        self.prog_args = {}             # {프로그램 id: 무인 옵션}
        self.prog_mode_vars = {}
        self.prog_arg_vars = {}
        self.bloat_vars = {}
        self.dl_vars = {}
        self.net_entries = []

        self.q = queue.Queue()
        self.building = False
        self.proc = None
        self.log_pos = 0
        self._wrap_left = []
        self._wrap_right = []
        self.preset_files = core.preset_paths()

        self._make_vars()
        self._styles()
        self._build_window()
        self._load_state()
        self.refresh_isos()
        self.refresh_programs(keep_checked=False)
        self.update_badges()

        self.ready = True
        self.update_summary()
        self.root.after(80, self.pump)
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    # ------------------------------------------------------------ 변수
    def _make_vars(self):
        o = self.opts
        self.v_iso = tk.StringVar(value=o["source_iso"])
        self.v_iso_info = tk.StringVar(value="원본 ISO 를 고르세요")
        self.v_edition = tk.StringVar(value=o["edition"])
        self.v_account = tk.StringVar(value=o["account"])
        self.v_computer = tk.StringVar(value=o["computer_name"])
        self.v_partition = tk.StringVar(value=o["partition"])
        self.v_autologon = tk.BooleanVar(value=o["auto_logon"])
        self.v_tpm = tk.BooleanVar(value=o["bypass_tpm"])
        self.v_nro = tk.BooleanVar(value=o["bypass_nro"])
        self.v_reboot = tk.BooleanVar(value=o["auto_reboot"])
        self.v_extra_usb = tk.BooleanVar(value=o["extra_usb"])
        self.v_out_dir = tk.StringVar(value=o["out_dir"])
        self.v_iso_name = tk.StringVar(value=o["iso_name"])
        self.v_work_dir = tk.StringVar(value=o["work_dir"])
        self.v_manual_ip = tk.BooleanVar(value=bool(o.get("manual_ip")))
        self.v_ip = tk.StringVar(value=o.get("ip_address", ""))
        self.v_mask = tk.StringVar(value=o.get("subnet_mask") or core.DEFAULT_SUBNET_MASK)
        self.v_gateway = tk.StringVar(value=o.get("gateway", ""))
        self.v_dns1 = tk.StringVar(value=o.get("dns_primary", ""))
        self.v_dns2 = tk.StringVar(value=o.get("dns_secondary", ""))
        self.v_preset = tk.StringVar()
        self.v_summary = tk.StringVar()
        self.v_progress = tk.StringVar(value="아직 시작하지 않았습니다")
        self.v_status = tk.StringVar(value="")
        self.v_dl = tk.StringVar(value="")
        self.v_badge_admin = tk.StringVar()
        self.v_badge_tool = tk.StringVar()

        for var in (self.v_iso, self.v_edition, self.v_account, self.v_computer, self.v_partition,
                    self.v_autologon, self.v_tpm, self.v_nro, self.v_reboot, self.v_extra_usb,
                    self.v_out_dir, self.v_iso_name, self.v_work_dir,
                    self.v_manual_ip, self.v_ip, self.v_mask, self.v_gateway, self.v_dns1, self.v_dns2):
            var.trace_add("write", lambda *_a: self.on_option_changed())

    # ------------------------------------------------------------ 스타일
    def _styles(self):
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure(".", background=BG, foreground=TEXT, font=F_BODY)
        style.configure("TFrame", background=CARD)
        style.configure("TLabel", background=CARD, foreground=TEXT, font=F_BODY)
        style.configure("TButton", font=F_BODY, padding=(12, 6), background="#f4f7fb",
                        bordercolor=LINE, focusthickness=0)
        style.map("TButton", background=[("active", "#e3eaf4"), ("disabled", "#f0f2f5")],
                  foreground=[("disabled", "#9aa3ad")])
        style.configure("Go.TButton", font=F_GO, padding=(26, 12), background=GO,
                        foreground="#ffffff", bordercolor=GO, focusthickness=0)
        style.map("Go.TButton", background=[("active", GO_HOVER), ("disabled", "#a9c6b3")],
                  foreground=[("disabled", "#f2f6f3")])
        style.configure("Blue.TButton", font=(FONT_NAME, 12, "bold"), padding=(14, 7),
                        background=ACCENT, foreground="#ffffff", bordercolor=ACCENT, focusthickness=0)
        style.map("Blue.TButton", background=[("active", "#0d47a1"), ("disabled", "#a8bcd4")],
                  foreground=[("disabled", "#eef2f7")])
        style.configure("TEntry", fieldbackground="#ffffff", padding=(7, 6), bordercolor=LINE)
        style.configure("TCombobox", fieldbackground="#ffffff", padding=(7, 5), bordercolor=LINE)
        style.configure("TCheckbutton", background=CARD, foreground=TEXT, font=F_BODY, focuscolor=CARD)
        style.map("TCheckbutton", background=[("active", CARD)])
        style.configure("TRadiobutton", background=CARD, foreground=TEXT, font=F_BODY, focuscolor=CARD)
        style.map("TRadiobutton", background=[("active", CARD)])
        style.configure("TProgressbar", background=ACCENT, troughcolor="#dfe5ee", bordercolor=LINE,
                        lightcolor=ACCENT, darkcolor=ACCENT)

    def card(self, parent, title, hint=None):
        outer = tk.Frame(parent, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        outer.pack(fill="x", padx=2, pady=(0, 9))
        head = tk.Frame(outer, bg=CARD)
        head.pack(fill="x", padx=14, pady=(10, 0))
        tk.Label(head, text="■ " + title, bg=CARD, fg=HEAD, font=F_HEAD).pack(side="left")
        if hint:
            tk.Label(head, text=hint, bg=CARD, fg=MUTED, font=F_SMALL).pack(side="left", padx=(10, 0))
        body = tk.Frame(outer, bg=CARD)
        body.pack(fill="x", padx=14, pady=(8, 13))
        body.grid_columnconfigure(1, weight=1)
        return body

    def hint(self, body, r, text, row_span=1):
        lb = tk.Label(body, text=text, bg=CARD, fg=MUTED, font=F_SMALL, anchor="w", justify="left")
        lb.grid(row=r, column=0, columnspan=8, rowspan=row_span, sticky="ew", pady=(0, 2))
        self._wrap_left.append(lb)
        return lb

    def label(self, body, r, text):
        tk.Label(body, text=text, bg=CARD, fg=TEXT, font=F_BOLD, anchor="w", justify="left").grid(
            row=r, column=0, sticky="w", padx=(0, 12), pady=5)

    # ------------------------------------------------------------ 화면
    def _build_window(self):
        self._topbar()
        self._bottombar()

        main = tk.Frame(self.root, bg=BG)
        main.pack(fill="both", expand=True, padx=10, pady=(8, 6))
        main.grid_rowconfigure(0, weight=1)
        main.grid_columnconfigure(0, weight=3)
        main.grid_columnconfigure(1, weight=2, minsize=430)

        holder = tk.Frame(main, bg=BG)
        holder.grid(row=0, column=0, sticky="nsew", padx=(1, 6))
        self.lcanvas = tk.Canvas(holder, bg=BG, highlightthickness=0, bd=0)
        vsb = ttk.Scrollbar(holder, orient="vertical", command=self.lcanvas.yview)
        self.lcanvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        self.lcanvas.pack(side="left", fill="both", expand=True)
        self.left = tk.Frame(self.lcanvas, bg=BG)
        self.lwin = self.lcanvas.create_window((0, 0), window=self.left, anchor="nw")
        self.left.bind("<Configure>", lambda _e: self.lcanvas.configure(scrollregion=self.lcanvas.bbox("all")))
        self.lcanvas.bind("<Configure>", self._on_left_configure)

        self._card_iso()
        self._card_windows()
        self._card_network()
        self._card_programs()
        self._card_downloads()
        self._card_github()
        self._card_bloat()
        self._card_output()

        rholder = tk.Frame(main, bg=BG)
        rholder.grid(row=0, column=1, sticky="nsew", padx=(6, 1))
        self.rcanvas = tk.Canvas(rholder, bg=BG, highlightthickness=0, bd=0)
        rsb = ttk.Scrollbar(rholder, orient="vertical", command=self.rcanvas.yview)
        self.rcanvas.configure(yscrollcommand=rsb.set)
        rsb.pack(side="right", fill="y")
        self.rcanvas.pack(side="left", fill="both", expand=True)
        self.right = tk.Frame(self.rcanvas, bg=BG)
        self.rwin = self.rcanvas.create_window((0, 0), window=self.right, anchor="nw")
        self.right.bind("<Configure>", lambda _e: self.rcanvas.configure(scrollregion=self.rcanvas.bbox("all")))
        self.rcanvas.bind("<Configure>", self._on_right_configure)

        self._card_donate(self.right)
        self._card_summary(self.right)
        self._card_build(self.right)
        self._card_log(self.right)

        self._bind_wheel(self.left, self.lcanvas)
        self._bind_wheel(self.right, self.rcanvas)

    def _topbar(self):
        bar = tk.Frame(self.root, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        bar.pack(fill="x", side="top")

        left = tk.Frame(bar, bg=CARD)
        left.pack(side="left", padx=14, pady=10)
        tk.Label(left, text="🖥️ 윈도우 커스텀 빌더", bg=CARD, fg=HEAD, font=F_APP).pack(side="left")
        tk.Label(left, text="v" + core.VERSION, bg=CARD, fg="#8b96a2", font=(FONT_NAME, 12, "bold")).pack(
            side="left", padx=(6, 10), pady=(9, 0))
        tk.Label(left, text=core.CREDIT, bg=CARD, fg="#5b6b7c", font=(FONT_NAME, 10, "bold")).pack(
            side="left", padx=(0, 22), pady=(7, 0))
        tk.Label(left, text="프리셋", bg=CARD, fg=TEXT, font=F_BOLD).pack(side="left")
        self.cb_preset = ttk.Combobox(left, textvariable=self.v_preset, width=18, state="readonly", font=F_BODY)
        self.cb_preset.pack(side="left", padx=(8, 6))
        self.cb_preset.bind("<<ComboboxSelected>>", lambda _e: self.on_preset_pick())
        ttk.Button(left, text="현재 설정 저장", command=self.save_current_preset).pack(side="left", padx=2)
        ttk.Button(left, text="삭제", width=6, command=self.delete_current_preset).pack(side="left", padx=2)

        right = tk.Frame(bar, bg=CARD)
        right.pack(side="right", padx=14, pady=9)
        self.l_badge_tool = tk.Label(right, textvariable=self.v_badge_tool, bg="#eef1f6", fg=MUTED,
                                     font=(FONT_NAME, 11, "bold"), padx=12, pady=6)
        self.l_badge_tool.pack(side="right")
        self.l_badge_admin = tk.Label(right, textvariable=self.v_badge_admin, bg="#eef1f6", fg=MUTED,
                                      font=(FONT_NAME, 11, "bold"), padx=12, pady=6)
        self.l_badge_admin.pack(side="right", padx=(0, 8))
        self.b_donate = tk.Button(right, text="♥ 후원하기", command=self.show_donate,
                                  bg="#e8590c", fg="#ffffff", activebackground="#c94a06",
                                  activeforeground="#ffffff", relief="flat", bd=0, cursor="hand2",
                                  font=(FONT_NAME, 11, "bold"), padx=16, pady=7)
        self.b_donate.pack(side="right", padx=(0, 10))

    def _bottombar(self):
        bar = tk.Frame(self.root, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        bar.pack(fill="x", side="bottom")
        tk.Label(bar, textvariable=self.v_status, bg=CARD, fg=MUTED, font=F_SMALL, anchor="w").pack(
            side="left", padx=12, pady=6)
        tk.Label(bar, text="%s · Python %d.%d" % (core.CREDIT, sys.version_info[0], sys.version_info[1]),
                 bg=CARD, fg=MUTED, font=F_SMALL).pack(side="right", padx=12, pady=6)

    # ------------------------------------------------------------ 카드: 원본 ISO
    def _card_iso(self):
        body = self.card(self.left, "원본 윈도우 ISO", "Windows 11 / 10 설치 ISO")
        row = tk.Frame(body, bg=CARD)
        row.grid(row=0, column=0, columnspan=3, sticky="ew", pady=(0, 4))
        self.cb_iso = ttk.Combobox(row, font=F_INPUT, state="readonly")
        self.cb_iso.pack(side="left", fill="x", expand=True)
        self.cb_iso.bind("<<ComboboxSelected>>", lambda _e: self.on_iso_pick())
        ttk.Button(row, text="새로고침", width=8, command=self.refresh_isos).pack(side="left", padx=(8, 0))
        ttk.Button(row, text="찾아보기", width=8, command=self.browse_iso).pack(side="left", padx=(5, 0))
        tk.Label(body, textvariable=self.v_iso_info, bg=CARD, fg=ACCENT, font=F_BOLD, anchor="w").grid(
            row=1, column=0, columnspan=3, sticky="w", pady=(2, 6))

        dl = tk.Frame(body, bg=CARD)
        dl.grid(row=2, column=0, columnspan=3, sticky="ew", pady=(0, 2))
        tk.Label(dl, text="공식 다운로드", bg=CARD, fg=TEXT, font=F_BOLD).pack(side="left", padx=(0, 8))
        ttk.Button(dl, text="Windows 11", command=lambda: self.open_url(core.WIN11_PAGE)).pack(side="left", padx=2)
        ttk.Button(dl, text="Windows 10", command=lambda: self.open_url(core.WIN10_PAGE)).pack(side="left", padx=2)
        ttk.Button(dl, text="최신 ISO 도우미(Fido)", command=lambda: self.open_url(core.FIDO_PAGE)).pack(side="left", padx=2)
        self.hint(body, 3, "마이크로소프트는 ISO 직접 주소를 24시간이면 만료시킵니다. 위 버튼으로 공식 페이지를 열어 "
                          "‘Windows 11 디스크 이미지(ISO) 다운로드’에서 받으세요.\n"
                          "Fido 는 공식 서버에서 최신 ISO 를 받아 주는 오픈소스 도우미(MIT)입니다 — 링크를 열면 사용법이 나옵니다.")

    # ------------------------------------------------------------ 카드: 윈도우 설정
    def _card_windows(self):
        body = self.card(self.left, "윈도우 설정", "설치할 판·계정·파티션")
        row = tk.Frame(body, bg=CARD)
        row.grid(row=0, column=0, columnspan=3, sticky="ew")
        row.grid_columnconfigure(0, weight=1, uniform="w1")
        row.grid_columnconfigure(1, weight=1, uniform="w1")
        row.grid_columnconfigure(2, weight=1, uniform="w1")

        c0 = tk.Frame(row, bg=CARD)
        c0.grid(row=0, column=0, sticky="ew", padx=(0, 12))
        tk.Label(c0, text="윈도우 판(에디션)", bg=CARD, fg=TEXT, font=F_BOLD, anchor="w").pack(fill="x")
        for key in ("Pro", "Home", "ask"):
            ttk.Radiobutton(c0, text=EDITION_LABELS[key], variable=self.v_edition, value=key).pack(
                anchor="w", pady=1)

        c1 = tk.Frame(row, bg=CARD)
        c1.grid(row=0, column=1, sticky="ew", padx=(0, 12))
        tk.Label(c1, text="로컬 계정 이름", bg=CARD, fg=TEXT, font=F_BOLD, anchor="w").pack(fill="x")
        ttk.Entry(c1, textvariable=self.v_account, font=F_INPUT).pack(fill="x", pady=(3, 8))
        tk.Label(c1, text="컴퓨터 이름 (비우면 자동)", bg=CARD, fg=TEXT, font=F_BOLD, anchor="w").pack(fill="x")
        ttk.Entry(c1, textvariable=self.v_computer, font=F_INPUT).pack(fill="x", pady=(3, 0))

        c2 = tk.Frame(row, bg=CARD)
        c2.grid(row=0, column=2, sticky="ew")
        tk.Label(c2, text="설치할 디스크", bg=CARD, fg=TEXT, font=F_BOLD, anchor="w").pack(fill="x")
        for key in ("manual", "auto"):
            ttk.Radiobutton(c2, text=PARTITION_LABELS[key], variable=self.v_partition, value=key).pack(
                anchor="w", pady=1)

        opt = tk.Frame(body, bg=CARD)
        opt.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(10, 0))
        ttk.Checkbutton(opt, text="첫 로그온 자동 로그인", variable=self.v_autologon).pack(side="left", padx=(0, 16))
        ttk.Checkbutton(opt, text="TPM·RAM·보안부팅 검사 우회", variable=self.v_tpm).pack(side="left", padx=(0, 16))
        ttk.Checkbutton(opt, text="MS 계정 우회(BypassNRO)", variable=self.v_nro).pack(side="left", padx=(0, 16))
        ttk.Checkbutton(opt, text="설치 후 자동 재부팅", variable=self.v_reboot).pack(side="left")

        self.hint(body, 2, "‘직접 고르기’는 기존 데이터를 지우지 않도록 설치 화면에서 디스크를 직접 선택합니다. "
                          "‘디스크 0번 자동 포맷’은 그 디스크를 전부 지우고 UEFI 방식으로 설치합니다 — 처음 PC에만 쓰세요.")

    # ------------------------------------------------------------ 카드: 네트워크
    def _card_network(self):
        body = self.card(self.left, "네트워크 설정", "유선 랜 · IPv4 · PC마다 다르면 USB의 network.ini")
        top = tk.Frame(body, bg=CARD)
        top.grid(row=0, column=0, columnspan=3, sticky="ew")
        ttk.Checkbutton(top, text="수동 IP 사용 (유선 랜)", variable=self.v_manual_ip,
                        command=self.on_manual_ip_toggle).pack(side="left")
        tk.Label(top, text="끄면 자동 IP(DHCP) 그대로 둡니다", bg=CARD, fg=MUTED,
                 font=F_SMALL).pack(side="left", padx=(10, 0))

        grid = tk.Frame(body, bg=CARD)
        grid.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(8, 0))
        for i in range(3):
            grid.grid_columnconfigure(i, weight=1, uniform="n")

        self.net_entries = []
        fields = [
            ("IP 주소", self.v_ip, "192.168.0.10"),
            ("서브넷 마스크", self.v_mask, "255.255.255.0"),
            ("게이트웨이", self.v_gateway, "192.168.0.1"),
            ("기본 DNS", self.v_dns1, "168.126.63.1"),
            ("보조 DNS (선택)", self.v_dns2, "168.126.63.2"),
        ]
        for idx, (label, var, example) in enumerate(fields):
            cell = tk.Frame(grid, bg=CARD)
            cell.grid(row=idx // 3, column=idx % 3, sticky="ew", padx=(0, 10), pady=(0, 6))
            tk.Label(cell, text=label, bg=CARD, fg=TEXT, font=F_BOLD, anchor="w").pack(fill="x")
            entry = ttk.Entry(cell, textvariable=var, font=F_INPUT)
            entry.pack(fill="x", pady=(2, 0))
            self.net_entries.append(entry)
            tk.Label(cell, text="예: " + example, bg=CARD, fg=MUTED, font=F_SMALL, anchor="w").pack(fill="x")

        self.hint(body, 2, "형식이 틀리거나 IP와 게이트웨이가 다른 대역이면 ISO를 만들기 전에 알려 드립니다.\n"
                          "USB 루트에 network.ini(첨부한 network.ini.sample 을 메모장으로 고침)를 두면 ISO에 넣은 값보다 "
                          "먼저 적용됩니다 — PC마다 ISO를 다시 만들지 않아도 됩니다.\n"
                          "첫 로그온에 프로그램 설치보다 먼저 적용하고, 실패하면 자동 IP(DHCP)로 되돌리며 설치를 멈추지 않습니다. "
                          "결과: C:\\SetupLogs\\network.log · 바탕 화면 ‘네트워크 다시 설정’ 바로 가기")
        self.on_manual_ip_toggle()

    def on_manual_ip_toggle(self):
        """수동 IP를 끄면 입력칸을 잠근다(값은 지우지 않음)."""
        state = "normal" if self.v_manual_ip.get() else "disabled"
        for entry in getattr(self, "net_entries", []):
            try:
                entry.configure(state=state)
            except Exception:
                pass
        self.update_summary()

    # ------------------------------------------------------------ 카드: 프로그램
    def _card_programs(self):
        body = self.card(self.left, "추가할 프로그램", "체크한 것만 ISO 에 들어가 자동 설치됩니다")
        bar = tk.Frame(body, bg=CARD)
        bar.grid(row=0, column=0, columnspan=3, sticky="ew", pady=(0, 6))
        ttk.Button(bar, text="전체 선택", command=lambda: self.set_all_programs(True)).pack(side="left")
        ttk.Button(bar, text="전체 해제", command=lambda: self.set_all_programs(False)).pack(side="left", padx=(6, 0))
        ttk.Button(bar, text="＋ 프로그램 추가", command=self.add_program_file).pack(side="left", padx=(12, 0))
        tk.Label(bar, text="추가설치 폴더를 엽니다", bg=CARD, fg=MUTED, font=F_SMALL).pack(side="left", padx=(10, 0))
        ttk.Button(bar, text="폴더 열기", width=8, command=self.open_extra_folder).pack(side="left", padx=(4, 0))

        self.prog_body = tk.Frame(body, bg=CARD)
        self.prog_body.grid(row=1, column=0, columnspan=3, sticky="ew")
        self.prog_body.grid_columnconfigure(0, weight=1, uniform="p")
        self.prog_body.grid_columnconfigure(1, weight=1, uniform="p")

        ttk.Checkbutton(body, text="USB 로 구운 뒤에도 USB 루트 ExtraApps 폴더의 프로그램을 자동 설치",
                        variable=self.v_extra_usb).grid(row=2, column=0, columnspan=3, sticky="w", pady=(8, 0))
        self.hint(body, 3, "파일이 없는 기본 프로그램은 회색으로 표시됩니다 — ISO·설치 파일을 이 창과 같은 폴더"
                          "(또는 그 위 폴더)에 두면 자동으로 찾습니다.\n"
                          "프로그램마다 [자동 설치 / 직접 설치 / 복사만] 을 고를 수 있습니다. 방식이 확실치 않은 파일은 "
                          "‘직접 설치’가 기본이며, 바탕 화면의 ‘직접 설치’ 폴더로 복사만 됩니다(옵션을 바꿔 가며 시험 실행하지 않음).\n"
                          "무인 옵션(예: /S)을 직접 넣을 수도 있고, 프리셋에 함께 저장됩니다.")

    def _card_downloads(self):
        body = self.card(self.left, "오픈소스·프리웨어 유틸 내려받기",
                         "저작권 걱정 없는 것만 · 받은 파일은 추가설치 폴더로")
        bar = tk.Frame(body, bg=CARD)
        bar.grid(row=0, column=0, columnspan=3, sticky="ew", pady=(0, 6))
        ttk.Button(bar, text="오픈소스 추천 전체 선택", command=lambda: self.set_dl("open")).pack(side="left")
        ttk.Button(bar, text="전체 선택", command=lambda: self.set_dl("all")).pack(side="left", padx=(6, 0))
        ttk.Button(bar, text="전체 해제", command=lambda: self.set_dl("none")).pack(side="left", padx=(6, 0))
        ttk.Button(bar, text="선택한 유틸 내려받기", style="Blue.TButton",
                   command=self.start_downloads).pack(side="right")

        self.dl_body = tk.Frame(body, bg=CARD)
        self.dl_body.grid(row=1, column=0, columnspan=3, sticky="ew")
        self.dl_body.grid_columnconfigure(0, weight=1, uniform="d")
        self.dl_body.grid_columnconfigure(1, weight=1, uniform="d")

        tk.Label(body, textvariable=self.v_dl, bg=CARD, fg=ACCENT, font=F_SMALL, anchor="w",
                 justify="left").grid(row=2, column=0, columnspan=3, sticky="ew", pady=(6, 0))
        self.hint(body, 3, "내려받은 파일은 추가설치 폴더에 저장되고, [추가할 프로그램] 목록에 자동으로 체크됩니다. "
                          "인터넷이 필요하며, 라이선스는 항목마다 표시했습니다 (프리웨어는 기업 사용 조건을 확인하세요).\n"
                          "iCloud 는 내려받기 없이 [추가할 프로그램]에서 체크해 두면 설치할 때 Microsoft Store 최신판을 받아 설치합니다.")

    def _card_bloat(self):
        body = self.card(self.left, "윈도우 기본 프로그램 정리", "체크한 항목만 제거합니다")
        bar = tk.Frame(body, bg=CARD)
        bar.grid(row=0, column=0, columnspan=3, sticky="ew", pady=(0, 6))
        ttk.Button(bar, text="추천 선택", command=lambda: self.set_bloat("recommend")).pack(side="left")
        ttk.Button(bar, text="모두 선택", command=lambda: self.set_bloat("all")).pack(side="left", padx=(6, 0))
        ttk.Button(bar, text="모두 해제", command=lambda: self.set_bloat("none")).pack(side="left", padx=(6, 0))
        tk.Label(bar, text="설치 직후 한 번 정리하고 로그를 남깁니다", bg=CARD, fg=MUTED,
                 font=F_SMALL).pack(side="left", padx=(10, 0))

        self.bloat_body = tk.Frame(body, bg=CARD)
        self.bloat_body.grid(row=1, column=0, columnspan=3, sticky="ew")
        self.bloat_body.grid_columnconfigure(0, weight=1, uniform="b")
        self.bloat_body.grid_columnconfigure(1, weight=1, uniform="b")
        self.hint(body, 2, "Edge 앱 본체는 마이크로소프트가 삭제를 막아 두었습니다 — ‘Edge 정리’는 바로가기·자동 실행만 "
                          "정리하고, ‘제거 시도’를 함께 체크하면 한 번 더 시도합니다. 지운 앱은 스토어에서 다시 설치할 수 있습니다.")

    def _card_output(self):
        body = self.card(self.left, "결과물", "ISO 이름과 저장 위치")
        r0 = tk.Frame(body, bg=CARD)
        r0.grid(row=0, column=0, columnspan=3, sticky="ew", pady=(0, 4))
        tk.Label(r0, text="저장 폴더", bg=CARD, fg=TEXT, font=F_BOLD).pack(side="left")
        ttk.Entry(r0, textvariable=self.v_out_dir, font=F_INPUT).pack(side="left", fill="x", expand=True, padx=(10, 6))
        ttk.Button(r0, text="찾기", width=6, command=self.pick_out_dir).pack(side="left")

        r1 = tk.Frame(body, bg=CARD)
        r1.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(0, 4))
        tk.Label(r1, text="ISO 이름", bg=CARD, fg=TEXT, font=F_BOLD).pack(side="left")
        ttk.Entry(r1, textvariable=self.v_iso_name, font=F_INPUT).pack(side="left", fill="x", expand=True, padx=(10, 6))

        r2 = tk.Frame(body, bg=CARD)
        r2.grid(row=2, column=0, columnspan=3, sticky="ew")
        tk.Label(r2, text="작업 폴더", bg=CARD, fg=TEXT, font=F_BOLD).pack(side="left")
        ttk.Entry(r2, textvariable=self.v_work_dir, font=F_INPUT).pack(side="left", fill="x", expand=True, padx=(10, 0))
        self.hint(body, 3, "작업 폴더는 ISO 를 풀어 놓을 곳입니다. 원본 ISO 두 개 크기만큼 여유가 필요합니다 (경로에 공백이 없어야 함).")

    def _card_github(self):
        body = self.card(self.left, "GitHub 베스트 오픈소스",
                         "실제 GitHub 릴리스 주소로 내려받아 자동 설치")
        bar = tk.Frame(body, bg=CARD)
        bar.grid(row=0, column=0, columnspan=3, sticky="ew", pady=(0, 6))
        ttk.Button(bar, text="베스트 전체 선택", command=lambda: self.set_github(True)).pack(side="left")
        ttk.Button(bar, text="전체 해제", command=lambda: self.set_github(False)).pack(side="left", padx=(6, 0))
        ttk.Button(bar, text="GitHub 인기 저장소(Trending) 보러가기", style="Blue.TButton",
                   command=lambda: self.open_url(core.GITHUB_TRENDING)).pack(side="right")

        self.gh_body = tk.Frame(body, bg=CARD)
        self.gh_body.grid(row=1, column=0, columnspan=3, sticky="ew")
        self.gh_body.grid_columnconfigure(0, weight=1, uniform="g")
        self.gh_body.grid_columnconfigure(1, weight=1, uniform="g")

        self.hint(body, 2, "체크한 것만 ISO 에 들어가 윈도우 설치 후 조용히 설치됩니다. 위 [추가할 프로그램]·"
                           "[유틸 내려받기]와 같은 체크입니다(하나를 풀면 함께 풀림).\n"
                           "설치 파일이 있는 것은 미리·자동으로 내려받고(PowerToys·ShareX·LocalSend·Flow Launcher·"
                           "QuickLook·UniGetUI), Store/MSIX 전용인 EarTrumpet·NanaZip 은 설치할 때 winget 으로 받습니다.\n"
                           "GitHub 내려받기가 막힌 네트워크(회사·학교 등)에서는 설치할 때 winget 으로 넘깁니다.")
        self._render_github()

    def _github_var(self, item):
        """GitHub 베스트 항목의 체크 변수 — 이미 내려받은 파일과도 하나로 묶는다."""
        pid = item.get("program_id") or (("dl:" if item.get("src") else "winget:") + item["id"])
        var = self.prog_vars.get(pid)
        if var is None and item.get("src"):
            hit = core.match_catalog_program(item, self.programs)
            if hit is not None and hit["id"] in self.prog_vars:
                var = self.prog_vars[hit["id"]]
        if var is None:
            var = tk.BooleanVar(value=bool(item.get("default_on")))
            var.trace_add("write", lambda *_a: self.update_summary())
            self.prog_vars[pid] = var
        return var

    def set_github(self, value):
        for item in core.github_best_items():
            self._github_var(item).set(bool(value))
        self.update_summary()

    def _render_github(self):
        """GitHub 베스트 카드 그리기 — 항목은 core.GITHUB_BEST 에서 온다."""
        if not hasattr(self, "gh_body"):
            return
        for child in list(self.gh_body.winfo_children()):
            child.destroy()
        for idx, item in enumerate(core.github_best_items()):
            col = idx % 2
            row = idx // 2
            box = tk.Frame(self.gh_body, bg=CARD)
            box.grid(row=row, column=col, sticky="ew", padx=(0, 10), pady=(0, 6))
            var = self._github_var(item)
            line = tk.Frame(box, bg=CARD)
            line.pack(fill="x")
            ttk.Checkbutton(line, text=item["name"], variable=var).pack(side="left")
            ttk.Button(line, text="저장소", width=7,
                       command=lambda u=item["url"]: self.open_url(u)).pack(side="right")
            tk.Label(box, text="%s · %s" % (item["repo"], item["license"]), bg=CARD, fg=ACCENT,
                     font=F_SMALL, anchor="w").pack(fill="x", padx=(22, 0))
            how = ("내려받기 필요 (%s)" % core.human_size(item.get("size_hint") or 0)
                   if item.get("src") else "설치할 때 winget 으로 받아 설치")
            tk.Label(box, text="%s · %s" % (item.get("desc", ""), how), bg=CARD, fg=MUTED,
                     font=F_SMALL, anchor="w", justify="left",
                     wraplength=330).pack(fill="x", padx=(22, 0))

    # ------------------------------------------------------------ 카드: 후원
    def _card_donate(self, parent):
        outer = tk.Frame(parent, bg=DONATE_BG, highlightbackground=DONATE_LINE, highlightthickness=1)
        outer.pack(fill="x", padx=2, pady=(0, 9))
        head = tk.Frame(outer, bg=DONATE_BG)
        head.pack(fill="x", padx=14, pady=(10, 0))
        tk.Label(head, text="♥ 제작자 후원", bg=DONATE_BG, fg=DONATE_HEAD, font=F_HEAD).pack(side="left")
        tk.Label(head, text="무료 배포 · 후원은 자발적입니다", bg=DONATE_BG, fg="#9a6b4d",
                 font=F_SMALL).pack(side="left", padx=(10, 0))
        body = tk.Frame(outer, bg=DONATE_BG)
        body.pack(fill="x", padx=14, pady=(8, 12))
        msg = tk.Label(body, text="이 프로그램이 도움이 되셨다면 커피 한 잔으로 응원해 주세요.\n"
                                  "후원하지 않아도 모든 기능을 그대로 씁니다.",
                       bg=DONATE_BG, fg=TEXT, font=(FONT_NAME, 11), anchor="w", justify="left")
        msg.pack(fill="x")
        self._wrap_right.append(msg)

        row = tk.Frame(body, bg=DONATE_BG)
        row.pack(fill="x", pady=(9, 0))
        tk.Button(row, text="☕ Buy Me a Coffee", command=lambda: self.open_url(core.DONATE_URLS["bmc"]),
                  bg=BMC, fg="#1e232b", activebackground="#f2d200", activeforeground="#1e232b",
                  relief="flat", bd=0, cursor="hand2", font=(FONT_NAME, 11, "bold"),
                  padx=14, pady=7).pack(side="left")
        tk.Button(row, text="카카오페이 QR 보기", command=self.show_qr,
                  bg=KAKAO, fg="#1e232b", activebackground="#e6d000", activeforeground="#1e232b",
                  relief="flat", bd=0, cursor="hand2", font=(FONT_NAME, 11, "bold"),
                  padx=14, pady=7).pack(side="left", padx=(8, 0))
        tk.Button(row, text="송금 링크 열기", command=lambda: self.open_url(core.DONATE_URLS["kakaopay"]),
                  bg="#ffffff", fg=ACCENT, activebackground="#eef3fb", activeforeground=ACCENT,
                  highlightbackground=DONATE_LINE, relief="flat", bd=0, cursor="hand2",
                  font=(FONT_NAME, 11, "bold"), padx=12, pady=7).pack(side="left", padx=(8, 0))

        tk.Label(body, text="QR 그림: %s (프로그램 폴더) · 후원 링크는 프로그램에 고정되어 있습니다"
                            % core.DONATE_QR_NAME,
                 bg=DONATE_BG, fg="#9a6b4d", font=F_SMALL, anchor="w").pack(fill="x", pady=(7, 0))

    def show_donate(self):
        """♥ 후원 창 — QR·링크를 한 화면에 보여 준다."""
        win = tk.Toplevel(self.root)
        win.title("제작자 후원 — %s" % core.CREDIT)
        win.configure(bg=CARD)
        try:
            win.geometry("480x680")
            win.minsize(420, 560)
        except Exception:
            pass

        tk.Label(win, text="♥ 제작자 후원", bg=CARD, fg=DONATE_HEAD,
                 font=(FONT_NAME, 18, "bold")).pack(pady=(16, 2))
        tk.Label(win, text="윈도우 커스텀 빌더는 무료로 배포합니다.\n도움이 되셨다면 후원으로 응원해 주세요.",
                 bg=CARD, fg=TEXT, font=(FONT_NAME, 11), justify="center").pack(pady=(0, 10))

        qr_path = core.donate_qr_path()
        self._qr_image = None
        if qr_path.exists():
            try:
                img = tk.PhotoImage(file=str(qr_path))
                factor = max(1, int(round(float(img.width()) / 300.0)))
                if factor > 1:
                    img = img.subsample(factor, factor)
                self._qr_image = img
                tk.Label(win, image=img, bg=CARD).pack(pady=(0, 4))
                tk.Label(win, text="카카오페이 송금 QR — 휴대폰 카메라로 찍으세요", bg=CARD, fg=MUTED,
                         font=F_SMALL).pack()
            except Exception:
                tk.Label(win, text="QR 그림을 열지 못했습니다 (%s).\n아래 [송금 링크 열기]를 눌러 주세요."
                                   % core.DONATE_QR_NAME,
                         bg=CARD, fg=WARN, font=F_SMALL, justify="center").pack(pady=(0, 6))
        else:
            tk.Label(win, text="QR 그림(%s)이 프로그램 폴더에 없습니다.\n아래 [송금 링크 열기]를 눌러 주세요."
                               % core.DONATE_QR_NAME,
                     bg=CARD, fg=WARN, font=F_SMALL, justify="center").pack(pady=(0, 6))

        box = tk.Frame(win, bg=CARD)
        box.pack(pady=(10, 4))
        tk.Button(box, text="☕ Buy Me a Coffee", command=lambda: self.open_url(core.DONATE_URLS["bmc"]),
                  bg=BMC, fg="#1e232b", activebackground="#f2d200", activeforeground="#1e232b",
                  relief="flat", bd=0, cursor="hand2", font=(FONT_NAME, 12, "bold"),
                  padx=18, pady=9).pack(side="left")
        tk.Button(box, text="카카오페이 송금 링크 열기", command=lambda: self.open_url(core.DONATE_URLS["kakaopay"]),
                  bg=KAKAO, fg="#1e232b", activebackground="#e6d000", activeforeground="#1e232b",
                  relief="flat", bd=0, cursor="hand2", font=(FONT_NAME, 12, "bold"),
                  padx=18, pady=9).pack(side="left", padx=(10, 0))

        tk.Label(win, text="후원은 자발적입니다 — 후원하지 않아도 모든 기능을 그대로 씁니다.",
                 bg=CARD, fg=MUTED, font=F_SMALL).pack(pady=(8, 2))
        ttk.Button(win, text="닫기", command=win.destroy).pack(pady=(6, 14))
        return win

    def show_qr(self):
        return self.show_donate()

    # ------------------------------------------------------------ 오른쪽 카드
    def _card_summary(self, parent):
        outer = tk.Frame(parent, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        outer.pack(fill="x", padx=2, pady=(0, 9))
        head = tk.Frame(outer, bg=CARD)
        head.pack(fill="x", padx=14, pady=(10, 0))
        tk.Label(head, text="■ 선택 요약", bg=CARD, fg=HEAD, font=F_HEAD).pack(side="left")
        body = tk.Frame(outer, bg=CARD)
        body.pack(fill="x", padx=14, pady=(8, 12))
        self.l_summary = tk.Label(body, textvariable=self.v_summary, bg=CARD, fg=TEXT, font=(FONT_NAME, 11),
                                  anchor="w", justify="left")
        self.l_summary.pack(fill="x")
        self._wrap_right.append(self.l_summary)

    def _card_build(self, parent):
        outer = tk.Frame(parent, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        outer.pack(fill="x", padx=2, pady=(0, 9))
        body = tk.Frame(outer, bg=CARD)
        body.pack(fill="x", padx=14, pady=12)
        self.b_build = ttk.Button(body, text="▶  커스텀 ISO 제작 시작", style="Go.TButton", command=self.start_build)
        self.b_build.pack(fill="x")
        ttk.Button(body, text="설정만 점검 (파일 만들기 — ISO 는 만들지 않음)",
                   command=self.make_files_only).pack(fill="x", pady=(8, 0))
        self.pb = ttk.Progressbar(body, mode="determinate", maximum=100)
        self.pb.pack(fill="x", pady=(12, 4))
        tk.Label(body, textvariable=self.v_progress, bg=CARD, fg=MUTED, font=F_SMALL, anchor="w").pack(fill="x")

    def _card_log(self, parent):
        outer = tk.Frame(parent, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        outer.pack(fill="both", expand=True, padx=2, pady=(0, 9))
        head = tk.Frame(outer, bg=CARD)
        head.pack(fill="x", padx=14, pady=(10, 0))
        tk.Label(head, text="■ 진행 기록", bg=CARD, fg=HEAD, font=F_HEAD).pack(side="left")
        ttk.Button(head, text="기록 지우기", width=9, command=self.clear_log).pack(side="right")
        ttk.Button(head, text="저장 폴더 열기", width=11, command=self.open_out_dir).pack(side="right", padx=(0, 6))
        self.logbox = ScrolledText(outer, height=16, font=(FONT_NAME, 10), state="disabled", wrap="word",
                                   bg="#12161c", fg="#d8e2ef", insertbackground="#d8e2ef",
                                   relief="flat", padx=8, pady=6)
        self.logbox.pack(fill="both", expand=True, padx=12, pady=(8, 12))

    # ------------------------------------------------------------ 스크롤
    def _on_left_configure(self, e):
        try:
            self.lcanvas.itemconfigure(self.lwin, width=e.width)
        except Exception:
            pass
        wrap = max(300, e.width - 46)
        for lb in self._wrap_left:
            try:
                lb.configure(wraplength=wrap)
            except Exception:
                pass

    def _on_right_configure(self, e):
        try:
            self.rcanvas.itemconfigure(self.rwin, width=e.width)
        except Exception:
            pass
        wrap = max(240, e.width - 36)
        for lb in self._wrap_right:
            try:
                lb.configure(wraplength=wrap)
            except Exception:
                pass

    def _bind_wheel(self, widget, canvas, skip=None):
        if skip is None:
            skip = (ttk.Combobox, ttk.Entry, ttk.Spinbox, ScrolledText, tk.Text)
        try:
            if not isinstance(widget, skip):
                widget.bind("<MouseWheel>", lambda e, c=canvas: self._scroll_canvas(c, e))
                widget.bind("<Button-4>", lambda e, c=canvas: self._scroll_canvas(c, e, 1))
                widget.bind("<Button-5>", lambda e, c=canvas: self._scroll_canvas(c, e, -1))
            for child in widget.winfo_children():
                self._bind_wheel(child, canvas, skip)
        except Exception:
            pass

    def _scroll_canvas(self, canvas, event, step=None):
        try:
            first, last = canvas.yview()
            if first <= 0.0 and last >= 1.0:
                return "break"
            if step is None:
                delta = getattr(event, "delta", 0) or -120
                step = -1 if delta > 0 else 1
            canvas.yview_scroll(step, "units")
        except Exception:
            pass
        return "break"

    # ------------------------------------------------------------ ISO
    def refresh_isos(self):
        self.isos = core.scan_isos()
        labels = ["%s  (%s, %s)" % (i["name"], core.human_size(i["size"]),
                                    {"win11": "Windows 11", "win10": "Windows 10"}.get(i["kind"], "판별 안 됨"))
                  for i in self.isos]
        self.cb_iso["values"] = labels
        current = self.v_iso.get()
        picked = None
        if current:
            for i, iso in enumerate(self.isos):
                if os.path.normcase(iso["path"]) == os.path.normcase(current):
                    picked = i
                    break
        if picked is None and self.isos:
            win11 = next((i for i in self.isos if i["kind"] == "win11"), self.isos[0])
            picked = self.isos.index(win11)
        if picked is None:
            self.v_iso.set("")
            self.cb_iso.set("(ISO 를 찾지 못했습니다)")
            self.v_iso_info.set("ISO 를 찾지 못했습니다 — [찾아보기]로 고르거나 위 공식 다운로드 버튼을 쓰세요")
            return
        self.cb_iso.current(picked)
        self.v_iso.set(self.isos[picked]["path"])
        self.on_iso_pick(quiet=True)

    def on_iso_pick(self, quiet=False):
        path = ""
        try:
            idx = self.cb_iso.current()
        except Exception:
            idx = -1
        if isinstance(idx, int) and 0 <= idx < len(self.isos):
            path = self.isos[idx]["path"]
        if not path:
            path = self.v_iso.get()
        hit = next((i for i in self.isos if os.path.normcase(i["path"]) == os.path.normcase(path)), None)
        if hit is None and path and os.path.exists(path):
            kind = core.detect_iso_kind(os.path.basename(path), path)
            hit = {"path": path, "name": os.path.basename(path), "size": os.path.getsize(path), "kind": kind}
        if hit:
            self.iso_kind = hit["kind"]
            label = {"win11": "Windows 11", "win10": "Windows 10"}.get(hit["kind"], "판별 안 됨 (이름 확인)")
            self.v_iso_info.set("%s · %s" % (label, core.human_size(hit["size"])))
            self.v_iso.set(hit["path"])
            self.opts["source_iso"] = hit["path"]
            self.opts["iso_kind"] = hit["kind"]
            if hit["kind"] == "win10" and str(self.v_iso_name.get()).startswith("Windows11"):
                self.v_iso_name.set("Windows10_Custom.iso")
            if hit["kind"] == "win11" and str(self.v_iso_name.get()).startswith("Windows10"):
                self.v_iso_name.set("Windows11_Custom.iso")
        else:
            self.v_iso_info.set("ISO 파일을 확인할 수 없습니다")
        self.update_summary()

    def browse_iso(self):
        path = filedialog.askopenfilename(title="원본 윈도우 ISO 선택",
                                          filetypes=[("윈도우 ISO", "*.iso"), ("모든 파일", "*.*")])
        if not path:
            return
        if not any(os.path.normcase(i["path"]) == os.path.normcase(path) for i in self.isos):
            self.isos.insert(0, {"path": path, "name": os.path.basename(path),
                                 "size": os.path.getsize(path),
                                 "kind": core.detect_iso_kind(os.path.basename(path), path)})
            self.cb_iso["values"] = ["%s  (%s)" % (i["name"], core.human_size(i["size"])) for i in self.isos]
        idx = next(i for i, iso in enumerate(self.isos) if os.path.normcase(iso["path"]) == os.path.normcase(path))
        self.cb_iso.current(idx)
        self.v_iso.set(path)
        self.on_iso_pick()

    # ------------------------------------------------------------ 프로그램 목록
    def refresh_programs(self, keep_checked=True):
        checked = set(k for k, v in self.prog_vars.items() if v.get())
        defaults = core.find_default_programs()
        extras = core.scan_extra_files()
        cloud = core.find_winget_programs()
        catalog = core.find_catalog_programs(core.DOWNLOADS, extras)
        self.programs = defaults + extras + catalog + cloud
        self.prog_vars = {}
        new_checked = set()
        for item in self.programs:
            if not item.get("found"):
                continue
            keep = (item["id"] in checked) if keep_checked else False
            if not keep_checked:
                if item.get("kind") in ("default", "winget") or (item.get("kind") == "download" and item.get("default_on")):
                    keep = True
            new_checked.add(item["id"]) if keep else None
            self.prog_vars[item["id"]] = tk.BooleanVar(value=keep)
            self.prog_vars[item["id"]].trace_add("write", lambda *_a: self.update_summary())
        self._init_program_modes()
        self._render_programs(new_checked)
        self.sync_download_vars()
        if hasattr(self, "dl_body"):
            self._render_downloads()
        self._render_github()
        self.update_summary()

    def _init_program_modes(self):
        """프로그램마다 설치 방식(자동 설치 / 직접 설치 / 복사만)과 무인 옵션을 준비한다."""
        if not isinstance(getattr(self, "prog_modes", None), dict):
            self.prog_modes = {}
        if not isinstance(getattr(self, "prog_args", None), dict):
            self.prog_args = {}
        for item in self.programs:
            pid = item["id"]
            if pid not in self.prog_modes:
                item = core.mark_program(item)
                self.prog_modes[pid] = item.get("mode") or "auto"
            if pid not in self.prog_args:
                self.prog_args[pid] = item.get("args") or ""

    def program_mode(self, pid):
        return self.prog_modes.get(pid) or "auto"

    def set_program_mode(self, pid):
        """목록의 [자동 설치 / 직접 설치 / 복사만] 을 바꿨을 때"""
        var = self.prog_mode_vars.get(pid)
        if var is None:
            return
        label = var.get()
        for code, text in core.INSTALL_MODE_LABELS.items():
            if text == label:
                self.prog_modes[pid] = code
                break
        self.update_summary()

    def on_program_args_changed(self, pid):
        var = self.prog_arg_vars.get(pid)
        if var is not None:
            self.prog_args[pid] = var.get()

    def _render_programs(self, checked):
        for child in list(self.prog_body.winfo_children()):
            child.destroy()
        self.prog_mode_vars = {}
        self.prog_arg_vars = {}
        row = 0
        shown = [p for p in self.programs if p.get("found")]
        missing = [p for p in self.programs if not p.get("found")]
        for idx, item in enumerate(shown):
            col = idx % 2
            if idx % 2 == 0 and idx:
                row += 1
            pid = item["id"]
            item = core.mark_program(item)
            box = tk.Frame(self.prog_body, bg=CARD)
            box.grid(row=row, column=col, sticky="ew", padx=(0, 10), pady=(0, 6))
            var = self.prog_vars.get(pid)
            if var is None:
                var = tk.BooleanVar(value=False)
                self.prog_vars[pid] = var

            line = tk.Frame(box, bg=CARD)
            line.pack(fill="x")
            ttk.Checkbutton(line, text=item["name"], variable=var).pack(side="left")
            mode_var = tk.StringVar(value=core.INSTALL_MODE_LABELS.get(self.program_mode(pid), "자동 설치"))
            self.prog_mode_vars[pid] = mode_var
            combo = ttk.Combobox(line, textvariable=mode_var, width=9, font=F_SMALL, state="readonly",
                                 values=[core.INSTALL_MODE_LABELS[m] for m in core.INSTALL_MODES])
            combo.pack(side="right")
            combo.bind("<<ComboboxSelected>>", lambda _e, p=pid: self.set_program_mode(p))

            kind_text = core.installer_kind_label(item.get("installer"))
            if item.get("kind") == "winget":
                info = "%s · %s · 인터넷에서 받아 설치" % (kind_text, item.get("desc", ""))
            elif item.get("kind") == "download":
                info = "%s · %s · 내려받기 필요 (%s)" % (kind_text, item.get("desc", ""),
                                                         core.human_size(item.get("size", 0)))
            else:
                info = "%s · %s · %s" % (kind_text, item.get("desc", ""), core.human_size(item.get("size", 0)))
            tk.Label(box, text=info, bg=CARD, fg=MUTED, font=F_SMALL, anchor="w", justify="left").pack(
                anchor="w", padx=(22, 0))

            argrow = tk.Frame(box, bg=CARD)
            argrow.pack(fill="x", padx=(22, 0))
            tk.Label(argrow, text="무인 옵션", bg=CARD, fg=MUTED, font=F_SMALL).pack(side="left")
            arg_var = tk.StringVar(value=self.prog_args.get(pid, ""))
            self.prog_arg_vars[pid] = arg_var
            ttk.Entry(argrow, textvariable=arg_var, font=F_SMALL, width=16).pack(
                side="left", fill="x", expand=True, padx=(6, 0))
            arg_var.trace_add("write", lambda *_a, p=pid: self.on_program_args_changed(p))

        if shown:
            row += 1
        for item in missing:
            tk.Label(self.prog_body, text="%s — 파일 없음" % item["name"], bg=CARD, fg="#9aa3ad",
                     font=F_SMALL, anchor="w").grid(row=row, column=0, columnspan=2, sticky="w", padx=(20, 0))
            row += 1
        if not shown and not missing:
            tk.Label(self.prog_body, text="추가할 프로그램이 없습니다 — [＋ 프로그램 추가]로 넣으세요",
                     bg=CARD, fg=MUTED, font=F_SMALL, anchor="w").grid(row=0, column=0, columnspan=2, sticky="w")

    def set_all_programs(self, value):
        for pid, var in self.prog_vars.items():
            var.set(value)
        self.update_summary()

    def add_program_file(self):
        paths = filedialog.askopenfilenames(title="추가할 프로그램 선택 (.exe / .msi)",
                                            filetypes=[("설치 파일", "*.exe *.msi"), ("모든 파일", "*.*")])
        if not paths:
            return
        dest_dir = core.extra_dir()
        dest_dir.mkdir(parents=True, exist_ok=True)
        added = []
        for path in paths:
            try:
                dest = dest_dir / Path(path).name
                if os.path.normcase(path) != os.path.normcase(str(dest)):
                    if dest.exists():
                        if not messagebox.askyesno("같은 이름", "%s 이(가) 이미 있습니다. 바꿀까요?" % dest.name):
                            continue
                    import shutil
                    shutil.copy2(path, dest)
                added.append(dest.name)
            except Exception as exc:
                messagebox.showerror("복사 실패", "%s\n%s" % (path, exc))
        if added:
            self.refresh_programs()
            for name in added:
                pid = "file:" + name.lower()
                if pid in self.prog_vars:
                    self.prog_vars[pid].set(True)
            self.log("추가설치 폴더에 넣었습니다: " + ", ".join(added))

    def open_extra_folder(self):
        d = core.extra_dir()
        d.mkdir(parents=True, exist_ok=True)
        self.open_path(d)

    # ------------------------------------------------------------ 다운로드
    def set_dl(self, mode):
        """유틸 내려받기 카드의 전체 선택/해제 (GitHub 베스트는 따로 고른다)"""
        for item in self.dl_items:
            if item.get("group") == "github":
                continue
            var = self.dl_vars.get(item["id"])
            if var is None:
                continue
            if mode == "all":
                var.set(True)
            elif mode == "none":
                var.set(False)
            elif mode == "open":
                var.set(bool(item.get("open")))

    def sync_download_vars(self):
        """유틸 카드의 체크박스와 [추가할 프로그램] 체크박스를 같은 상태로 묶는다."""
        for item in self.dl_items:
            var = None
            pid = "dl:" + item["id"]
            if pid in self.prog_vars:
                var = self.prog_vars[pid]
            else:
                hit = core.match_catalog_program(item, self.programs)
                if hit is not None:
                    var = self.prog_vars.get(hit["id"])
            if var is not None:
                self.dl_vars[item["id"]] = var

    def _render_downloads(self):
        for child in list(self.dl_body.winfo_children()):
            child.destroy()
        row = 0
        items = [i for i in self.dl_items if i.get("group") != "github"]
        for idx, item in enumerate(items):
            col = idx % 2
            if idx % 2 == 0 and idx:
                row += 1
            box = tk.Frame(self.dl_body, bg=CARD)
            box.grid(row=row, column=col, sticky="ew", padx=(0, 10), pady=(0, 5))
            var = self.dl_vars.get(item["id"])
            if var is None:
                var = tk.BooleanVar(value=bool(item.get("default_on")))
                var.trace_add("write", lambda *_a: self.update_dl_summary())
                self.dl_vars[item["id"]] = var
            ttk.Checkbutton(box, text=item["name"], variable=var).pack(anchor="w")
            lic_fg = "#1f7a3d" if item.get("open") else WARN
            tk.Label(box, text="%s · %s" % (item["license"], item["desc"]), bg=CARD, fg=MUTED,
                     font=F_SMALL, anchor="w", justify="left",
                     wraplength=260).pack(anchor="w", padx=(22, 0))

    def update_dl_summary(self):
        chosen = [i for i in self.dl_items if self.dl_vars.get(i["id"]) and self.dl_vars[i["id"]].get()]
        size = sum(int(i.get("size_hint") or 0) for i in chosen)
        self.v_dl.set("선택 %d개 · 약 %s · 받을 곳: %s" % (len(chosen), core.human_size(size), core.extra_dir().name))

    def start_downloads(self):
        chosen = [i for i in self.dl_items if self.dl_vars.get(i["id"]) and self.dl_vars[i["id"]].get()]
        if not chosen:
            messagebox.showinfo("내려받기", "내려받을 유틸리티를 먼저 체크해 주세요.")
            return
        size = sum(int(i.get("size_hint") or 0) for i in chosen)
        if not messagebox.askokcancel("유틸리티 내려받기",
                                      "선택 %d개 (약 %s)를 %s 폴더에 내려받습니다.\n인터넷 연결이 필요합니다."
                                      % (len(chosen), core.human_size(size), core.extra_dir().name)):
            return
        self.log("===== 유틸리티 내려받기 시작: %d개" % len(chosen))
        threading.Thread(target=self._download_worker, args=(chosen,), daemon=True).start()

    def _download_worker(self, chosen):
        ok, failed = [], []
        for item in chosen:
            try:
                self.q.put(("log", "▶ %s 최신 파일 주소 확인…" % item["name"]))
                last = {"t": 0}

                def progress(got, total, name=item["name"], last=last):
                    now = time.time()
                    if now - last["t"] < 0.4 and got != total:
                        return
                    last["t"] = now
                    pct = int(got * 100 / total) if total else 0
                    self.q.put(("dl", "%s  %s / %s (%d%%)" % (name, core.human_size(got),
                                                              core.human_size(total) if total else "?", pct)))

                info = core.download_utility(item, progress=progress)
                ok.append(info["filename"])
                self.q.put(("log", "  ✔ %s → %s (%s)" % (item["name"], info["filename"], core.human_size(info["size"]))))
            except Exception as exc:
                failed.append(item["name"])
                fallback = core.find_winget_fallback(item["id"])
                if fallback is not None:
                    self.q.put(("log", "  ! %s 내려받기 실패: %s" % (item["name"], exc)))
                    self.q.put(("log", "    → ISO 를 만들 때 winget(%s) 으로 설치합니다."
                                % fallback["winget_id"]))
                else:
                    self.q.put(("log", "  ✖ %s 내려받기 실패: %s" % (item["name"], exc)))
        self.q.put(("downloads_done", (ok, failed)))

    def on_downloads_done(self, ok, failed):
        self.refresh_programs()
        self.sync_download_vars()
        self._render_downloads()
        for name in ok:
            pid = "file:" + name.lower()
            if pid in self.prog_vars:
                self.prog_vars[pid].set(True)
        self.update_dl_summary()
        msg = "내려받기 완료: %d개" % len(ok)
        if failed:
            msg += " / 실패: %s" % ", ".join(failed)
        self.v_dl.set(msg)
        self.log("===== " + msg)
        if ok and not failed:
            messagebox.showinfo("내려받기 완료",
                                "%d개를 %s 폴더에 내려받았습니다.\n[추가할 프로그램]에 자동으로 체크했습니다."
                                % (len(ok), core.extra_dir().name))

    # ------------------------------------------------------------ 기본 앱 정리
    def _render_bloat(self):
        for child in list(self.bloat_body.winfo_children()):
            child.destroy()
        row = 0
        for idx, item in enumerate(self.bloat_items):
            col = idx % 2
            if idx % 2 == 0 and idx:
                row += 1
            box = tk.Frame(self.bloat_body, bg=CARD)
            box.grid(row=row, column=col, sticky="ew", padx=(0, 10), pady=(0, 5))
            var = self.bloat_vars.get(item["id"])
            if var is None:
                var = tk.BooleanVar(value=bool(item.get("recommend")))
                var.trace_add("write", lambda *_a: self.update_summary())
                self.bloat_vars[item["id"]] = var
            ttk.Checkbutton(box, text=item["name"], variable=var).pack(anchor="w")
            tk.Label(box, text=item["desc"], bg=CARD, fg=MUTED, font=F_SMALL, anchor="w").pack(anchor="w", padx=(22, 0))

    def set_bloat(self, mode):
        for item in self.bloat_items:
            var = self.bloat_vars.get(item["id"])
            if var is None:
                continue
            if mode == "all":
                var.set(True)
            elif mode == "none":
                var.set(False)
            else:
                var.set(bool(item.get("recommend")))
        self.update_summary()

    # ------------------------------------------------------------ 요약
    def selected_apps(self):
        ids = [pid for pid, var in self.prog_vars.items() if var.get()]
        ordered = [p for p in self.programs if p["id"] in set(ids)]
        return core.apps_for_build([p["id"] for p in ordered], self.programs,
                                   self.prog_modes, self.prog_args)

    def selected_bloat(self):
        return [b for b in self.bloat_items if self.bloat_vars.get(b["id"]) and self.bloat_vars[b["id"]].get()]

    def update_summary(self):
        if not getattr(self, "ready", False):
            return
        o = self.opts
        iso = self.v_iso.get()
        name = os.path.basename(iso) if iso else "(고르지 않음)"
        kind = {"win11": "Windows 11", "win10": "Windows 10"}.get(self.iso_kind, "판별 안 됨")
        iso_size = 0
        if iso and os.path.exists(iso):
            iso_size = os.path.getsize(iso)
        apps = self.selected_apps()
        bloat = self.selected_bloat()
        need_dl = [a for a in apps if a.get("kind") == "download"]
        total = core.estimate_total_size(iso_size, apps)
        lines = [
            "원본: %s" % name,
            "판: %s · 계정: %s · 컴퓨터 이름: %s" % (
                kind + (" (" + self.v_edition.get() + ")" if self.v_edition.get() != "ask" else " (설치 때 선택)"),
                self.v_account.get() or "User", self.v_computer.get() or "자동"),
            "디스크: %s" % PARTITION_LABELS.get(self.v_partition.get(), ""),
            "추가 프로그램 %d개 · 정리 항목 %d개" % (len(apps), len(bloat)),
            "예상 ISO 크기: 약 %s" % core.human_size(total),
            self.network_summary_line(),
        ]
        if need_dl:
            lines.append("내려받아야 할 유틸: %d개 (약 %s) — 만들 때 자동으로 받습니다"
                         % (len(need_dl), core.human_size(sum(int(a.get("size") or 0) for a in need_dl))))
        gh_selected = [i for i in core.github_best_items() if self._github_var(i).get()]
        if gh_selected:
            lines.append("GitHub 베스트: %d개 (%s)" % (
                len(gh_selected), ", ".join(i["name"] for i in gh_selected[:3]))
                + (" 외" if len(gh_selected) > 3 else ""))
        if not apps:
            lines.append("※ 추가 프로그램이 없습니다 — 윈도우만 설치됩니다.")
        if not bloat:
            lines.append("(기본 앱은 그대로 둡니다)")
        self.v_summary.set("\n".join(lines))
        self.v_status.set("폴더: %s · ISO %d개 · 프로그램 %d개" % (HERE, len(self.isos), len(apps)))

    def network_summary_line(self):
        opts = self.opts
        if not opts.get("manual_ip"):
            return "네트워크: 자동 IP(DHCP)"
        mask = opts.get("subnet_mask") or core.DEFAULT_SUBNET_MASK
        problems = core.validate_network(opts)
        text = "네트워크: 수동 IP %s (마스크 %s / 게이트웨이 %s)" % (
            opts.get("ip_address") or "?", mask, opts.get("gateway") or "?")
        if problems:
            text += "\n  ※ 고칠 것: " + problems[0]
        return text

    def on_option_changed(self):
        self.opts["edition"] = self.v_edition.get()
        self.opts["account"] = self.v_account.get()
        self.opts["computer_name"] = self.v_computer.get()
        self.opts["partition"] = self.v_partition.get()
        self.opts["auto_logon"] = bool(self.v_autologon.get())
        self.opts["bypass_tpm"] = bool(self.v_tpm.get())
        self.opts["bypass_nro"] = bool(self.v_nro.get())
        self.opts["auto_reboot"] = bool(self.v_reboot.get())
        self.opts["extra_usb"] = bool(self.v_extra_usb.get())
        self.opts["out_dir"] = self.v_out_dir.get()
        self.opts["iso_name"] = self.v_iso_name.get()
        self.opts["work_dir"] = self.v_work_dir.get()
        self.opts["manual_ip"] = bool(self.v_manual_ip.get())
        self.opts["ip_address"] = self.v_ip.get().strip()
        self.opts["subnet_mask"] = self.v_mask.get().strip()
        self.opts["gateway"] = self.v_gateway.get().strip()
        self.opts["dns_primary"] = self.v_dns1.get().strip()
        self.opts["dns_secondary"] = self.v_dns2.get().strip()
        self.update_summary()

    # ------------------------------------------------------------ 상태 배지
    def update_badges(self):
        if os.name != "nt":
            self.v_badge_admin.set("관리자 권한 확인은 윈도우에서")
            self.l_badge_admin.configure(bg="#eef1f6", fg=MUTED)
        elif core.is_admin():
            self.v_badge_admin.set("관리자 권한 ✔")
            self.l_badge_admin.configure(bg="#e9f7ee", fg="#1f7a3d")
        else:
            self.v_badge_admin.set("관리자 권한 아님 — 실행.bat 으로 여세요")
            self.l_badge_admin.configure(bg="#fff4e5", fg=WARN)
        tool = core.find_oscdimg()
        if tool:
            self.v_badge_tool.set("ISO 도구 ✔")
            self.l_badge_tool.configure(bg="#e9f7ee", fg="#1f7a3d")
        else:
            self.v_badge_tool.set("ISO 도구 없음 (ADK 자동 설치)")
            self.l_badge_tool.configure(bg="#fff4e5", fg=WARN)

    # ------------------------------------------------------------ 프리셋
    def refresh_presets(self):
        self.preset_files = core.preset_paths()
        names = [p.stem for p in self.preset_files]
        self.cb_preset["values"] = names
        if names and self.v_preset.get() not in names:
            self.v_preset.set(names[0])

    def on_preset_pick(self):
        name = self.v_preset.get()
        path = next((p for p in self.preset_files if p.stem == name), None)
        if not path:
            return
        try:
            data = core.load_preset(path)
        except Exception as exc:
            messagebox.showerror("프리셋", "불러오지 못했습니다: %s" % exc)
            return
        o = data["options"]
        self.v_edition.set(o.get("edition", "Pro"))
        self.v_account.set(o.get("account", "User"))
        self.v_computer.set(o.get("computer_name", ""))
        self.v_partition.set(o.get("partition", "manual"))
        self.v_autologon.set(bool(o.get("auto_logon", True)))
        self.v_tpm.set(bool(o.get("bypass_tpm", True)))
        self.v_nro.set(bool(o.get("bypass_nro", True)))
        self.v_reboot.set(bool(o.get("auto_reboot", True)))
        self.v_extra_usb.set(bool(o.get("extra_usb", True)))
        self.v_iso_name.set(o.get("iso_name", "Windows11_Custom.iso"))
        self.v_out_dir.set(o.get("out_dir", str(HERE)))
        self.v_work_dir.set(o.get("work_dir", "C:\\WinBuild"))
        self.v_manual_ip.set(bool(o.get("manual_ip")))
        self.v_ip.set(o.get("ip_address", ""))
        self.v_mask.set(o.get("subnet_mask") or core.DEFAULT_SUBNET_MASK)
        self.v_gateway.set(o.get("gateway", ""))
        self.v_dns1.set(o.get("dns_primary", ""))
        self.v_dns2.set(o.get("dns_secondary", ""))
        self.on_manual_ip_toggle()
        if o.get("source_iso") and os.path.exists(o["source_iso"]):
            self.v_iso.set(o["source_iso"])
        wanted_prog = set(data.get("programs", []))
        modes = data.get("program_modes") or {}
        argmap = data.get("program_args") or {}
        for pid in list(self.prog_modes.keys()):
            self.prog_modes[pid] = modes.get(pid, self.prog_modes.get(pid, "auto"))
        for pid in list(self.prog_args.keys()):
            self.prog_args[pid] = argmap.get(pid, self.prog_args.get(pid, ""))
        for pid, var in self.prog_vars.items():
            var.set(pid in wanted_prog)
        self._render_programs(set(wanted_prog))
        wanted_bloat = set(data.get("bloat", []))
        for bid, var in self.bloat_vars.items():
            var.set(bid in wanted_bloat)
        wanted_dl = set(data.get("downloads", []))
        for did, var in self.dl_vars.items():
            var.set(did in wanted_dl) if wanted_dl else None
        self.log("프리셋을 불러왔습니다: %s" % name)
        self.update_summary()

    def save_current_preset(self):
        name = simpledialog.askstring("프리셋 저장", "프리셋 이름 (예: 사무용_추천)",
                                      initialvalue=self.v_preset.get() or "내_설정")
        if not name:
            return
        name = name.strip().replace("/", "_").replace("\\", "_")
        path = core.preset_dir() / (name + ".json")
        core.preset_dir().mkdir(parents=True, exist_ok=True)
        programs = [pid for pid, var in self.prog_vars.items() if var.get()]
        bloat = [bid for bid, var in self.bloat_vars.items() if var.get()]
        downloads = [did for did, var in self.dl_vars.items() if var.get()]
        modes = dict((pid, self.program_mode(pid)) for pid in programs)
        argmap = dict((pid, self.prog_args.get(pid, "")) for pid in programs if self.prog_args.get(pid))
        self.on_option_changed()
        core.save_preset(path, name, self.opts, programs, bloat, downloads,
                         program_modes=modes, program_args=argmap)
        self.refresh_presets()
        self.v_preset.set(name)
        self.log("프리셋을 저장했습니다: %s" % path)

    def delete_current_preset(self):
        name = self.v_preset.get()
        path = next((p for p in self.preset_files if p.stem == name), None)
        if not path:
            return
        if not messagebox.askyesno("프리셋 삭제", "%s 프리셋을 지울까요?" % name):
            return
        try:
            path.unlink()
            self.refresh_presets()
            self.log("프리셋을 지웠습니다: %s" % name)
        except Exception as exc:
            messagebox.showerror("프리셋", str(exc))

    # ------------------------------------------------------------ 빌드
    def gather_options(self):
        self.on_option_changed()
        iso = self.v_iso.get()
        if not iso or not os.path.exists(iso):
            messagebox.showwarning("원본 ISO", "원본 윈도우 ISO 를 먼저 골라 주세요.")
            return None
        apps = self.selected_apps()
        if self.v_edition.get() not in ("Pro", "Home", "ask"):
            messagebox.showwarning("윈도우 판", "윈도우 판을 골라 주세요.")
            return None
        account = core.safe_account(self.v_account.get())
        if account != (self.v_account.get() or ""):
            self.v_account.set(account)
        opts = dict(self.opts)
        opts.update({
            "source_iso": iso,
            "iso_kind": self.iso_kind,
            "edition": self.v_edition.get(),
            "account": account,
            "computer_name": core.safe_computer(self.v_computer.get()),
            "partition": self.v_partition.get(),
            "auto_logon": bool(self.v_autologon.get()),
            "bypass_tpm": bool(self.v_tpm.get()),
            "bypass_nro": bool(self.v_nro.get()),
            "auto_reboot": bool(self.v_reboot.get()),
            "extra_usb": bool(self.v_extra_usb.get()),
            "out_dir": self.v_out_dir.get() or str(HERE),
            "iso_name": self.v_iso_name.get() or "Windows11_Custom.iso",
            "work_dir": self.v_work_dir.get() or "C:\\WinBuild",
            "install_adk": True,
            "manual_ip": bool(self.v_manual_ip.get()),
            "ip_address": self.v_ip.get().strip(),
            "subnet_mask": self.v_mask.get().strip(),
            "gateway": self.v_gateway.get().strip(),
            "dns_primary": self.v_dns1.get().strip(),
            "dns_secondary": self.v_dns2.get().strip(),
        })
        if not opts["iso_name"].lower().endswith(".iso"):
            opts["iso_name"] += ".iso"
        net_problems = core.validate_network(opts)
        if net_problems:
            messagebox.showwarning(
                "네트워크 설정",
                "ISO를 만들기 전에 네트워크 설정을 고쳐 주세요.\n\n· " + "\n· ".join(net_problems))
            return None
        return opts, apps, self.selected_bloat()

    def make_files_only(self):
        got = self.gather_options()
        if not got:
            return
        opts, apps, bloat = got
        missing = [a for a in apps if a.get("kind") == "download"]
        if missing:
            apps = [a for a in apps if a.get("kind") != "download"]
            self.log("내려받기 전인 유틸은 이번 점검에서 뺐습니다: " + ", ".join(a["name"] for a in missing))
        try:
            result = core.prepare_stage(opts, apps, bloat)
        except Exception as exc:
            messagebox.showerror("준비 실패", str(exc))
            return
        self.log("===== 설정 점검용 파일을 만들었습니다")
        for key, path in result["files"].items():
            self.log("  %s: %s" % (key, path))
        self.log("  (ISO 는 만들지 않았습니다 — [▶ 커스텀 ISO 제작 시작]을 누르면 이 파일로 ISO 를 만듭니다.)")
        messagebox.showinfo("준비 완료",
                            "무인 설치 파일과 스크립트를 만들었습니다.\n%s\n\n"
                            "메모장으로 열어 확인해 볼 수 있습니다." % result["stage"])
        try:
            os.startfile(str(result["stage"]))  # type: ignore[attr-defined]
        except Exception:
            pass

    def start_build(self):
        if self.building:
            messagebox.showinfo("진행 중", "이미 ISO 를 만들고 있습니다. 끝날 때까지 기다려 주세요.")
            return
        got = self.gather_options()
        if not got:
            return
        opts, apps, bloat = got
        if not apps:
            if not messagebox.askyesno("프로그램 없음", "추가 프로그램이 하나도 선택되지 않았습니다.\n윈도우만 설치하는 ISO 를 만들까요?"):
                return
        if os.name != "nt":
            messagebox.showerror("윈도우 전용", "ISO 제작은 윈도우 PC 에서만 됩니다. (지금은 설정 점검만 가능합니다)")
            return
        if not core.is_admin():
            messagebox.showwarning(
                "관리자 권한 필요",
                "ISO 를 만들려면 관리자 권한이 필요합니다.\n\n"
                "· WinCustomBuilder.exe — 마우스 오른쪽 클릭 → ‘관리자 권한으로 실행’\n"
                "· 실행.bat (파이썬 판) — 창을 닫고 실행.bat 을 다시 더블클릭해 [예]\n\n"
                "(윈도우가 묻는 ‘예’를 누르면 관리자 권한으로 다시 열립니다.)")
            return
        need_dl = [a for a in apps if a.get("kind") == "download"]
        if need_dl:
            size = sum(int(a.get("size") or 0) for a in need_dl)
            if not messagebox.askokcancel(
                    "유틸 내려받기",
                    "체크한 유틸 %d개가 아직 내려받기 전입니다 (약 %s).\n"
                    "ISO 를 만들기 전에 공식 사이트에서 자동으로 내려받습니다.\n\n계속할까요?"
                    % (len(need_dl), core.human_size(size))):
                return

        if not messagebox.askokcancel(
                "ISO 제작 시작",
                "다음 설정으로 ISO 를 만듭니다.\n\n%s\n\n프로그램 %d개 · 정리 %d개\n"
                "20~50분 걸릴 수 있습니다. 창을 닫지 마세요.\n\n시작할까요?"
                % (self.v_summary.get(), len(apps), len(bloat))):
            return

        self.clear_log()
        self.building = True
        self.b_build.state(["disabled"])
        self.pb["value"] = 0
        self.v_progress.set("시작하는 중…")
        self.log("===== ISO 제작 준비 완료")
        self.log("  설정: %s" % self.v_summary.get().replace("\n", " / "))
        self.log("  원본: %s" % opts["source_iso"])
        self.log("  프로그램 %d개 / 정리 %d개" % (len(apps), len(bloat)))
        self.log("===== 빌드 로그")
        self.log_pos = 0
        threading.Thread(target=self._build_worker, args=(opts, apps, bloat), daemon=True).start()

    def _build_worker(self, opts, apps, bloat):
        # 1) 아직 내려받지 않은 유틸 먼저 받기
        resolved = []
        for app in apps:
            if app.get("kind") != "download":
                resolved.append(app)
                continue
            item = next((d for d in core.DOWNLOADS if d["id"] == app.get("download_id")), None)
            if item is None:
                continue
            self.q.put(("log", "▶ %s 내려받기…" % item["name"]))

            def progress(got, total, name=item["name"]):
                self.q.put(("dl", "%s 내려받는 중… %s / %s" % (
                    name, core.human_size(got), core.human_size(total) if total else "?")))

            try:
                info = core.download_utility(item, progress=progress)
                new_app = core.app_from_download(item, Path(info["path"]))
                # 화면에서 고른 설치 방식·무인 옵션을 내려받은 파일에도 그대로 쓴다
                if app.get("mode"):
                    new_app["mode"] = app["mode"]
                if app.get("args"):
                    new_app["args"] = app["args"]
                resolved.append(new_app)
                self.q.put(("log", "  ✔ %s → %s (%s)" % (item["name"], info["filename"],
                                                          core.human_size(info["size"]))))
            except Exception as exc:
                fallback = core.find_winget_fallback(item["id"])
                if fallback is None:
                    self.q.put(("build_error", "%s 내려받기 실패: %s" % (item["name"], exc)))
                    return
                resolved.append(fallback)
                self.q.put(("log", "  ! %s 내려받기 실패 (%s)" % (item["name"], exc)))
                self.q.put(("log", "    → 설치할 때 winget(%s) 으로 설치합니다." % fallback["winget_id"]))

        # 2) 무인 설치 파일 만들기
        try:
            result = core.prepare_stage(opts, resolved, bloat)
        except Exception as exc:
            self.q.put(("build_error", "빌드 준비 실패: %s" % exc))
            return
        config = result["files"]["config"]
        self.q.put(("log", "빌드 준비 완료 — ISO 제작을 시작합니다"))

        # 3) ISO 제작
        cmd = core.build_command(config, no_prompt=True)
        self.q.put(("log", "실행: %s" % " ".join('"%s"' % c if " " in c else c for c in cmd)))
        log_path = HERE / "build_log.txt"
        try:
            self.proc = subprocess.Popen(cmd, cwd=str(HERE), stdout=subprocess.PIPE,
                                         stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                                         errors="replace")
        except Exception as exc:
            self.q.put(("build_error", "PowerShell 을 실행하지 못했습니다: %s" % exc))
            return

        done_path, error = "", ""
        while True:
            code = self.proc.poll()
            # 로그 파일의 새 줄을 읽어 화면에 옮긴다
            try:
                if log_path.exists():
                    with open(log_path, "r", encoding="utf-8-sig", errors="replace") as f:
                        f.seek(self.log_pos)
                        chunk = f.read()
                        self.log_pos = f.tell()
                    for line in chunk.splitlines():
                        if line.startswith("##PERCENT|"):
                            try:
                                self.q.put(("percent", int(line.split("|", 1)[1])))
                            except Exception:
                                pass
                        elif line.startswith("##STEP|"):
                            parts = line.split("|", 3)
                            if len(parts) >= 4:
                                self.q.put(("step", "%s/%s  %s" % (parts[1], parts[2], parts[3])))
                        elif line.startswith("##DONE|"):
                            done_path = line.split("|", 1)[1]
                        elif line.startswith("##ERROR|"):
                            error = line.split("|", 1)[1]
                        elif line.strip():
                            self.q.put(("log", line))
            except Exception:
                pass

            if code is not None:
                break
            time.sleep(0.35)

        try:
            out = self.proc.stdout.read() if self.proc.stdout else ""
            if out:
                for line in out.splitlines()[-20:]:
                    self.q.put(("log", line))
        except Exception:
            pass

        self.q.put(("build_done", {"code": code, "path": done_path, "error": error}))

    def on_build_error(self, message):
        self.building = False
        try:
            self.b_build.state(["!disabled"])
        except Exception:
            pass
        self.v_progress.set("실패: %s" % message)
        self.log("===== 실패: %s" % message)
        self.refresh_programs()
        messagebox.showerror("ISO 제작 실패", message)

    def on_build_done(self, info):
        self.building = False
        try:
            self.b_build.state(["!disabled"])
        except Exception:
            pass
        code = info.get("code")
        self.refresh_programs()
        if info.get("path"):
            self.pb["value"] = 100
            self.v_progress.set("완료: %s" % info["path"])
            self.log("===== 완료: %s" % info["path"])
            try:
                os.startfile(str(Path(info["path"]).parent))  # type: ignore[attr-defined]
            except Exception:
                pass
            messagebox.showinfo("ISO 완성", "커스텀 ISO 를 만들었습니다.\n\n%s\n\n폴더를 열었습니다. USB(16GB 이상)에 구우세요." % info["path"])
        else:
            msg = info.get("error") or ("oscdimg/PowerShell 오류 (종료 코드 %s)" % code)
            self.v_progress.set("실패: %s" % msg)
            self.log("===== 실패: %s" % msg)
            messagebox.showerror("ISO 제작 실패", "%s\n\nbuild_log.txt 를 확인해 주세요." % msg)

    # ------------------------------------------------------------ 로그 · 큐
    def log(self, text):
        try:
            self.logbox.configure(state="normal")
            self.logbox.insert("end", str(text) + "\n")
            self.logbox.see("end")
            self.logbox.configure(state="disabled")
        except Exception:
            pass

    def clear_log(self):
        try:
            self.logbox.configure(state="normal")
            self.logbox.delete("1.0", "end")
            self.logbox.configure(state="disabled")
        except Exception:
            pass

    def pump(self):
        try:
            while True:
                kind, payload = self.q.get_nowait()
                if kind == "log":
                    self.log(payload)
                elif kind == "percent":
                    self.pb["value"] = payload
                elif kind == "step":
                    self.v_progress.set(payload)
                elif kind == "dl":
                    self.v_dl.set(payload)
                elif kind == "downloads_done":
                    self.on_downloads_done(*payload)
                elif kind == "build_done":
                    self.on_build_done(payload)
                elif kind == "build_error":
                    self.on_build_error(payload)
        except queue.Empty:
            pass
        self.root.after(120, self.pump)

    # ------------------------------------------------------------ 열기 · 저장
    def open_url(self, url):
        try:
            webbrowser.open(url)
        except Exception as exc:
            messagebox.showerror("브라우저", "주소를 열지 못했습니다: %s\n%s" % (url, exc))

    def open_path(self, path):
        try:
            if os.name == "nt":
                os.startfile(str(path))  # type: ignore[attr-defined]
            else:
                subprocess.Popen(["xdg-open", str(path)])
        except Exception as exc:
            messagebox.showerror("폴더 열기", str(exc))

    def open_out_dir(self):
        d = Path(self.v_out_dir.get() or HERE)
        d.mkdir(parents=True, exist_ok=True)
        self.open_path(d)

    def pick_out_dir(self):
        d = filedialog.askdirectory(title="ISO 를 저장할 폴더", initialdir=self.v_out_dir.get() or str(HERE))
        if d:
            self.v_out_dir.set(d)

    def _load_state(self):
        self.refresh_presets()
        data = {}
        if STATE_FILE.exists():
            try:
                data = json.loads(STATE_FILE.read_text(encoding="utf-8-sig"))
            except Exception:
                data = {}
        if data:
            o = data.get("options", {})
            for key in ("edition", "account", "computer_name", "partition", "auto_logon", "bypass_tpm",
                        "bypass_nro", "auto_reboot", "extra_usb", "iso_name", "out_dir", "work_dir",
                        "manual_ip", "ip_address", "subnet_mask", "gateway", "dns_primary", "dns_secondary"):
                if key in o:
                    self.opts[key] = o[key]
            self.v_edition.set(self.opts["edition"])
            self.v_account.set(self.opts["account"])
            self.v_computer.set(self.opts["computer_name"])
            self.v_partition.set(self.opts["partition"])
            self.v_autologon.set(bool(self.opts["auto_logon"]))
            self.v_tpm.set(bool(self.opts["bypass_tpm"]))
            self.v_nro.set(bool(self.opts["bypass_nro"]))
            self.v_reboot.set(bool(self.opts["auto_reboot"]))
            self.v_extra_usb.set(bool(self.opts["extra_usb"]))
            self.v_iso_name.set(self.opts["iso_name"])
            self.v_out_dir.set(self.opts["out_dir"])
            self.v_work_dir.set(self.opts["work_dir"])
            self.v_manual_ip.set(bool(self.opts.get("manual_ip")))
            self.v_ip.set(self.opts.get("ip_address", ""))
            self.v_mask.set(self.opts.get("subnet_mask") or core.DEFAULT_SUBNET_MASK)
            self.v_gateway.set(self.opts.get("gateway", ""))
            self.v_dns1.set(self.opts.get("dns_primary", ""))
            self.v_dns2.set(self.opts.get("dns_secondary", ""))
            self.on_manual_ip_toggle()
        # 다운로드·정리 목록 기본값 (프로그램 목록은 __init__ 뒤쪽에서 채워진다)
        self.sync_download_vars()
        self._render_downloads()
        self.update_dl_summary()
        self._render_bloat()
        # 저장해 둔 프로그램별 설치 방식·무인 옵션 (프로그램 목록은 __init__ 뒤에 채워진다)
        for pid, mode in (data.get("program_modes") or {}).items():
            if mode in core.INSTALL_MODES:
                self.prog_modes[pid] = mode
        for pid, arg in (data.get("program_args") or {}).items():
            self.prog_args[pid] = str(arg or "")
        self.v_preset.set(self.preset_files[0].stem if self.preset_files else "")

    def save_state(self):
        try:
            self.on_option_changed()
            payload = {
                "options": self.opts,
                "programs": [pid for pid, var in self.prog_vars.items() if var.get()],
                "program_modes": dict((pid, self.program_mode(pid)) for pid in self.prog_vars),
                "program_args": dict((pid, arg) for pid, arg in self.prog_args.items() if arg),
                "bloat": [bid for bid, var in self.bloat_vars.items() if var.get()],
                "downloads": [did for did, var in self.dl_vars.items() if var.get()],
            }
            STATE_FILE.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass

    def on_close(self):
        if self.building and self.proc and self.proc.poll() is None:
            if not messagebox.askyesno("제작 중", "아직 ISO 를 만들고 있습니다. 그래도 닫을까요?\n"
                                                 "(닫으면 빌드가 중간에 멈출 수 있습니다)"):
                return
        self.save_state()
        self.root.destroy()


def main():
    if relaunch_as_admin():
        return                        # 관리자 권한으로 다시 열었으니 이 창은 끝낸다
    root = tk.Tk()
    try:
        root.geometry("1280x900")
        root.minsize(1120, 720)
    except Exception:
        pass
    try:
        WinBuilderApp(root)
    except Exception:
        err = traceback.format_exc()
        try:
            (HERE / "오류기록.txt").write_text(err, encoding="utf-8")
        except Exception:
            pass
        messagebox.showerror("시작 오류", err[-1500:])
        raise
    root.mainloop()


if __name__ == "__main__":
    main()
