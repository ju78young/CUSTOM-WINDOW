# -*- coding: utf-8 -*-
"""윈도우 커스텀 빌더 — 창 프로그램 (실행.bat 또는 WinCustomBuilder.exe 로 여세요)

화면 (v1.2.0 — 초보자 단계별 마법사)
  위   : 프로그램 이름·버전, 프리셋, 관리자 권한·ISO 도구 상태, [♥ 후원하기]
  단계 : [1. 방식·원본] → [2. 프로그램 고르기] → [3. 윈도우·IP 설정] → [4. 요약·제작]
         (위 단계 버튼을 눌러 아무 단계로나 바로 갈 수 있습니다)
  각 단계 위에는 ‘지금 무엇을 하면 되는지’ 쉬운 안내 상자가 있고,
  아래에는 [← 이전 단계] [다음 단계 →] 단추가 있습니다.
  마지막 단계의 [🚀 제작 시작] 하나로 끝납니다.

1단계는 두 가지 방식 중 하나를 고릅니다
  ⚡ Ventoy USB 1분 컷 (추천) — Ventoy USB 에 순정 ISO 만 넣어 두고, 설정·유틸만 1분 만에 USB 에 넣습니다.
  💿 전체 커스텀 ISO 만들기 — 원본 ISO 를 풀어 새 ISO 파일을 만듭니다(느림).

이 프로그램은 무료로 배포하며, 후원은 자발적입니다(후원하지 않아도 모든 기능을 쓴다).
회사·조직 전용 프로그램이나 제품키는 들어 있지 않다. 모든 추천 유틸은 오픈소스다.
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


def pick_font_family(root=None) -> str:
    """윈도우에서는 맑은 고딕, 다른 OS 에서는 있는 한글 글꼴을 쓴다"""
    preferred = ["맑은 고딕", "Malgun Gothic", "Noto Sans CJK KR", "Noto Sans KR",
                 "NanumGothic", "Nanum Gothic", "Apple SD Gothic Neo"]
    try:
        families = set(root.tk.call("font", "families")) if root is not None else set()
    except Exception:
        families = set()
    for name in preferred:
        if not families or name in families:
            return name
    return "TkDefaultFont"


FONT_NAME = "맑은 고딕"          # main() 에서 실제 글꼴로 바꾼다
F_BODY = (FONT_NAME, 12)
F_BOLD = (FONT_NAME, 12, "bold")
F_HEAD = (FONT_NAME, 13, "bold")
F_STEP = (FONT_NAME, 13, "bold")
F_SMALL = (FONT_NAME, 10)
F_TINY = (FONT_NAME, 9)
F_INPUT = (FONT_NAME, 12)
F_GO = (FONT_NAME, 16, "bold")
F_APP = (FONT_NAME, 18, "bold")
F_GUIDE = (FONT_NAME, 12)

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
OK = "#1f7a3d"
GUIDE_BG = "#eaf3ff"
GUIDE_LINE = "#b9d4f5"
DONATE_BG = "#fff6ef"
DONATE_LINE = "#f0c9a6"
DONATE_HEAD = "#b3300b"
BMC = "#ffdd00"
KAKAO = "#fee500"
STEP_IDLE = "#dde3ec"
STEP_DONE = "#dff0e5"

EDITION_LABELS = {"Pro": "Pro (일반)", "Home": "Home (기본)", "ask": "설치할 때 고르기"}
PARTITION_LABELS = {"manual": "직접 고르기 (안전)", "auto": "디스크 0번 자동 포맷 (고급)"}

STEP_TITLES = ["1. 방식·원본", "2. 프로그램 고르기", "3. 윈도우·IP 설정", "4. 요약·제작"]
STEP_SHORT = ["방식·원본", "프로그램", "윈도우·IP", "요약·제작"]

GUIDE_1 = ("▶ 지금 할 일 — USB 하나만 꽂으면 됩니다. ① [⚡ Ventoy USB 1분 컷 (추천)]을 고르고 ② USB 를 고르면 "
           "프로그램이 USB 안을 스스로 확인합니다. ③ [다음 단계]를 누르세요.")
GUIDE_1_ISO = ("▶ 지금 할 일 — 원본 윈도우 ISO 파일을 하나 고르세요. 아래 목록에 없으면 [찾아보기]로 고릅니다. "
               "ISO 가 없으면 [Windows 11 공식 다운로드]에서 받으세요.")
GUIDE_2 = ("▶ 지금 할 일 — 설치할 프로그램을 고르세요. 처음이면 [⭐ 추천 필수 유틸 한 번에 선택]만 눌러도 충분합니다. "
           "(추천은 모두 오픈소스입니다)  회사 프로그램은 [추가설치 폴더 열기]에 넣으면 목록에 나타납니다.")
GUIDE_3 = ("▶ 지금 할 일 — 윈도우 판·계정 이름을 확인하고, 필요하면 [수동 IP]를 켜서 주소를 넣으세요. "
           "처음이면 그대로 두고 [다음 단계]를 누르면 됩니다.")
GUIDE_4 = ("▶ 지금 할 일 — 아래 요약을 한 번 보고 [🚀 제작 시작]을 누르세요. "
           "Ventoy 방식은 1분 안에, 전체 ISO 방식은 10~30분 걸립니다.")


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
        self.opts["mode"] = "ventoy"
        self.opts["usb_root"] = ""
        self.opts["usb_iso_name"] = ""
        self.step = 1
        self.programs = []
        self.isos = []
        self.iso_kind = ""
        self.usb = {}
        self.usb_drives = []
        self.folder_hits = {}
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
        self.step_buttons = []

        self.q = queue.Queue()
        self.building = False
        self.proc = None
        self.log_pos = 0
        self._wrap_left = []
        self._wrap_right = []
        self._wrap_targets = []          # (라벨, 여백) — 창 폭에 맞춰 wraplength 를 다시 잡는다
        self.preset_files = core.preset_paths()

        self._make_vars()
        self._styles()
        self._build_window()
        self._load_state()
        self.refresh_isos()
        self.refresh_programs(keep_checked=False)
        self.refresh_usb_drives(quiet=True)
        self.update_badges()
        self.show_step(1)

        self.ready = True
        self.update_summary()
        self.root.after(80, self.pump)
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    # ------------------------------------------------------------ 변수
    def _make_vars(self):
        o = self.opts
        self.v_mode = tk.StringVar(value=o.get("mode") or "ventoy")
        self.v_usb = tk.StringVar(value=o.get("usb_root") or "")
        self.v_usb_iso = tk.StringVar(value=o.get("usb_iso_name") or "")
        self.v_usb_check1 = tk.StringVar(value="① Ventoy 준비: 확인 전")
        self.v_usb_check2 = tk.StringVar(value="② 순정 윈도우 ISO: 확인 전")
        self.v_usb_check3 = tk.StringVar(value="③ 준비 완료: 확인 전")
        self.v_usb_info = tk.StringVar(value="USB 를 꽂고 [새로고침]을 누르세요")
        self.v_ventoy = tk.StringVar(value="")
        self.v_conflict = tk.StringVar(value="")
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
        style.configure("Star.TButton", font=(FONT_NAME, 13, "bold"), padding=(16, 9),
                        background="#f6b93b", foreground="#3b2a00", bordercolor="#e0a92a",
                        focusthickness=0)
        style.map("Star.TButton", background=[("active", "#f0ad1f")])
        style.configure("TEntry", fieldbackground="#ffffff", padding=(7, 6), bordercolor=LINE)
        style.configure("TCombobox", fieldbackground="#ffffff", padding=(7, 5), bordercolor=LINE)
        style.configure("TCheckbutton", background=CARD, foreground=TEXT, font=F_BODY, focuscolor=CARD)
        style.map("TCheckbutton", background=[("active", CARD)])
        style.configure("TRadiobutton", background=CARD, foreground=TEXT, font=F_BODY, focuscolor=CARD)
        style.map("TRadiobutton", background=[("active", CARD)])
        style.configure("TProgressbar", background=ACCENT, troughcolor="#dfe5ee", bordercolor=LINE,
                        lightcolor=ACCENT, darkcolor=ACCENT, thickness=18)

    # ------------------------------------------------------------ 공통 조각
    def card(self, parent, title, hint=None):
        outer = tk.Frame(parent, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        outer.pack(fill="x", padx=2, pady=(0, 9))
        head = tk.Frame(outer, bg=CARD)
        head.pack(fill="x", padx=14, pady=(10, 0))
        tk.Label(head, text="■ " + title, bg=CARD, fg=HEAD, font=F_HEAD).pack(side="left")
        if hint:
            hl = tk.Label(head, text=hint, bg=CARD, fg=MUTED, font=F_SMALL)
            hl.pack(side="left", padx=(10, 0))
            self._wrap_left.append(hl)
            self._register_wrap(hl, 300)
        body = tk.Frame(outer, bg=CARD)
        body.pack(fill="x", padx=14, pady=(8, 13))
        body.grid_columnconfigure(1, weight=1)
        return body

    def guide(self, parent, text, var=None):
        """단계마다 맨 위에 붙는 ‘지금 뭘 하면 되는지’ 안내 상자"""
        box = tk.Frame(parent, bg=GUIDE_BG, highlightbackground=GUIDE_LINE, highlightthickness=1)
        box.pack(fill="x", padx=2, pady=(0, 10))
        lb = tk.Label(box, text=text if var is None else None, textvariable=var,
                      bg=GUIDE_BG, fg="#123a63", font=F_GUIDE, anchor="w", justify="left",
                      padx=14, pady=11)
        lb.pack(fill="x")
        self._wrap_left.append(lb)
        self._register_wrap(lb, 40)
        return lb

    def hint(self, body, r, text, row_span=1):
        lb = tk.Label(body, text=text, bg=CARD, fg=MUTED, font=F_SMALL, anchor="w", justify="left")
        lb.grid(row=r, column=0, columnspan=8, rowspan=row_span, sticky="ew", pady=(0, 2))
        self._wrap_left.append(lb)
        self._register_wrap(lb, 40)
        return lb

    def label(self, body, r, text):
        tk.Label(body, text=text, bg=CARD, fg=TEXT, font=F_BOLD, anchor="w", justify="left").grid(
            row=r, column=0, sticky="w", padx=(0, 12), pady=5)

    def _register_wrap(self, label, margin=46):
        self._wrap_targets.append((label, margin))
        return label

    def _apply_wraps(self, width):
        for label, margin in self._wrap_targets:
            try:
                label.configure(wraplength=max(240, int(width) - margin))
            except Exception:
                pass

    def _scroller(self, parent):
        """넘치는 단계 내용을 굴려 볼 수 있게 (마우스 휠 포함)"""
        holder = tk.Frame(parent, bg=BG)
        holder.pack(fill="both", expand=True, padx=10, pady=(8, 4))
        canvas = tk.Canvas(holder, bg=BG, highlightthickness=0, bd=0)
        sb = ttk.Scrollbar(holder, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        inner = tk.Frame(canvas, bg=BG)
        win = canvas.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: self._on_canvas_resize(canvas, win, e))
        self._bind_wheel(inner, canvas)
        return inner

    def _on_canvas_resize(self, canvas, window_id, event):
        try:
            canvas.itemconfigure(window_id, width=event.width)
        except Exception:
            pass
        self._apply_wraps(event.width)

    # ------------------------------------------------------------ 화면
    def _build_window(self):
        self._topbar()
        self._stepbar()
        self._footer()

        wrap = tk.Frame(self.root, bg=BG)
        wrap.pack(fill="both", expand=True)
        wrap.grid_rowconfigure(0, weight=1)
        wrap.grid_columnconfigure(0, weight=1)
        self.steps = {}
        for n in (1, 2, 3, 4):
            frame = tk.Frame(wrap, bg=BG)
            frame.grid(row=0, column=0, sticky="nsew")
            self.steps[n] = frame
        self._step1(self.steps[1])
        self._step2(self.steps[2])
        self._step3(self.steps[3])
        self._step4(self.steps[4])

    def _topbar(self):
        bar = tk.Frame(self.root, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        bar.pack(fill="x", side="top")

        right = tk.Frame(bar, bg=CARD)
        right.pack(side="right", padx=14, pady=8)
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

        left = tk.Frame(bar, bg=CARD)
        left.pack(side="left", padx=14, pady=9)
        tk.Label(left, text="🖥️ 윈도우 커스텀 빌더", bg=CARD, fg=HEAD, font=F_APP).pack(side="left")
        tk.Label(left, text="v" + core.VERSION, bg=CARD, fg="#8b96a2", font=(FONT_NAME, 12, "bold")).pack(
            side="left", padx=(6, 10), pady=(9, 0))
        tk.Label(left, text="프리셋", bg=CARD, fg=TEXT, font=F_BOLD).pack(side="left")
        self.cb_preset = ttk.Combobox(left, textvariable=self.v_preset, width=13, state="readonly", font=F_BODY)
        self.cb_preset.pack(side="left", padx=(8, 6))
        self.cb_preset.bind("<<ComboboxSelected>>", lambda _e: self.on_preset_pick())
        ttk.Button(left, text="저장", command=self.save_current_preset).pack(side="left", padx=2)
        ttk.Button(left, text="프리셋 삭제", command=self.delete_current_preset).pack(side="left", padx=2)


    def _stepbar(self):
        bar = tk.Frame(self.root, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        bar.pack(fill="x", side="top")
        inner = tk.Frame(bar, bg=CARD)
        inner.pack(fill="x", padx=12, pady=(8, 9))
        self.step_buttons = []
        for idx, title in enumerate(STEP_TITLES):
            b = tk.Button(inner, text=title, font=F_STEP, relief="flat", bd=0, cursor="hand2",
                          padx=18, pady=9, background=STEP_IDLE, foreground=MUTED,
                          activebackground="#cfd9e6", command=lambda n=idx + 1: self.goto_step(n))
            b.pack(side="left", padx=(0, 8))
            self.step_buttons.append(b)
            if idx < 3:
                tk.Label(inner, text="›", bg=CARD, fg="#9aa3ad", font=(FONT_NAME, 16, "bold")).pack(
                    side="left", padx=(0, 8))

    def _footer(self):
        bar = tk.Frame(self.root, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        bar.pack(fill="x", side="bottom")
        tk.Label(bar, textvariable=self.v_status, bg=CARD, fg=MUTED, font=F_SMALL, anchor="w").pack(
            side="left", padx=12, pady=7)
        self.b_next = ttk.Button(bar, text="다음 단계 →", style="Blue.TButton", command=self.next_step)
        self.b_next.pack(side="right", padx=(6, 12), pady=7)
        self.b_prev = ttk.Button(bar, text="← 이전 단계", command=self.prev_step)
        self.b_prev.pack(side="right", pady=7)
        tk.Label(bar, text="%s · Python %d.%d" % (core.CREDIT, sys.version_info[0], sys.version_info[1]),
                 bg=CARD, fg=MUTED, font=F_SMALL).pack(side="right", padx=12, pady=7)

    # ------------------------------------------------------------ 단계 이동
    def show_step(self, n):
        n = max(1, min(4, int(n)))
        self.step = n
        try:
            self.steps[n].tkraise()
        except Exception:
            pass
        for idx, b in enumerate(self.step_buttons):
            num = idx + 1
            if num == n:
                b.configure(background=ACCENT, foreground="#ffffff", activebackground="#0d47a1")
            elif num < n:
                b.configure(background=STEP_DONE, foreground="#1f6b3f", activebackground="#cde8d8")
            else:
                b.configure(background=STEP_IDLE, foreground=MUTED, activebackground="#cfd9e6")
        try:
            self.b_prev.state(["disabled"] if n == 1 else ["!disabled"])
            self.b_next.state(["disabled"] if n == 4 else ["!disabled"])
        except Exception:
            pass
        self.update_summary()

    def goto_step(self, n):
        self.show_step(n)

    def prev_step(self):
        self.show_step(self.step - 1)

    def next_step(self):
        """지금 단계에서 꼭 해야 할 일이 남아 있으면 다음으로 넘어가지 않는다"""
        ok, message = self.step_ready(self.step)
        if not ok:
            messagebox.showwarning("아직 준비가 덜 됐습니다", message)
            return
        self.show_step(self.step + 1)

    def step_ready(self, n):
        """(넘어가도 되는지, 안 되면 안내 문장)"""
        if n == 1:
            if self.mode() == "ventoy":
                root = str(self.v_usb.get() or "").strip()
                if not root or not os.path.isdir(root):
                    return False, ("USB 드라이브를 먼저 골라 주세요.\n\n"
                                   "· 컴퓨터에 USB(16GB 이상)를 꽂고 [USB 새로고침]을 누르면 목록에 나옵니다.")
                if not self.usb.get("ready"):
                    return False, ("USB 점검 결과가 아직 ‘준비 완료’가 아닙니다.\n\n%s"
                                   % "\n".join(self.usb.get("messages") or []))
            else:
                iso = str(self.v_iso.get() or "")
                if not iso or not os.path.exists(iso):
                    return False, "원본 윈도우 ISO 를 먼저 골라 주세요."
            return True, ""
        if n == 3:
            opts = dict(self.opts, **{"manual_ip": bool(self.v_manual_ip.get()),
                                      "ip_address": self.v_ip.get().strip(),
                                      "subnet_mask": self.v_mask.get().strip(),
                                      "gateway": self.v_gateway.get().strip(),
                                      "dns_primary": self.v_dns1.get().strip(),
                                      "dns_secondary": self.v_dns2.get().strip()})
            problems = core.validate_network(opts)
            if problems:
                return False, "네트워크 설정을 고쳐 주세요.\n\n· " + "\n· ".join(problems)
        return True, ""

    def mode(self) -> str:
        return str(self.v_mode.get() or "ventoy")

    def set_mode(self, mode):
        if mode not in ("ventoy", "iso"):
            return
        self.v_mode.set(mode)
        self.opts["mode"] = mode
        self.on_mode_change()

    def on_mode_change(self):
        self.opts["mode"] = self.mode()
        if hasattr(self, "ventoy_panel"):
            if self.mode() == "ventoy":
                self.ventoy_panel.pack(fill="x", padx=2, pady=(0, 9))
                self.iso_panel.pack_forget()
            else:
                self.iso_panel.pack(fill="x", padx=2, pady=(0, 9))
                self.ventoy_panel.pack_forget()
        if hasattr(self, "guide1"):
            self.guide1.configure(text=GUIDE_1 if self.mode() == "ventoy" else GUIDE_1_ISO)
        if hasattr(self, "part_radios"):
            if self.mode() == "ventoy":
                for rb in self.part_radios:
                    rb.state(["disabled"])
                self.l_part_note.configure(text="※ Ventoy 방식은 설치 화면에서 디스크를 직접 고릅니다(안전).")
            else:
                for rb in self.part_radios:
                    rb.state(["!disabled"])
                self.l_part_note.configure(text="")
        for key, card in getattr(self, "mode_cards", {}).items():
            active = key == self.mode()
            card.configure(highlightbackground=ACCENT if active else LINE,
                           highlightthickness=2 if active else 1,
                           bg="#f5faff" if active else CARD)
            for child in card.winfo_children():
                try:
                    child.configure(bg="#f5faff" if active else CARD)
                except Exception:
                    pass
        self.update_summary()

    # ------------------------------------------------------------ 1단계
    def _step1(self, parent):
        body = self._scroller(parent)
        self.guide1 = self.guide(body, GUIDE_1)

        modes = tk.Frame(body, bg=BG)
        modes.pack(fill="x", padx=2, pady=(0, 9))
        modes.grid_columnconfigure(0, weight=1, uniform="m")
        modes.grid_columnconfigure(1, weight=1, uniform="m")
        self.mode_cards = {}

        for idx, (key, title, desc) in enumerate((
                ("ventoy", "⚡ Ventoy USB 1분 컷 (추천)",
                 "Ventoy USB 에 순정 윈도우 ISO 만 한 번 넣어두면,\n설정·유틸만 1분 만에 USB 에 쏙 넣을 수 있어요."),
                ("iso", "💿 전체 커스텀 ISO 만들기",
                 "원본 ISO 를 풀어 프로그램까지 넣은 새 ISO 파일을 만듭니다.\n(USB 에 굽기 전 단계 · 10~30분 걸립니다)"))):
            card = tk.Frame(modes, bg=CARD, highlightbackground=LINE, highlightthickness=1)
            card.grid(row=0, column=idx, sticky="nsew", padx=(2 if idx == 0 else 6, 2 if idx == 0 else 0))
            ttk.Radiobutton(card, text=title, value=key, variable=self.v_mode,
                            command=self.on_mode_change).pack(anchor="w", padx=12, pady=(10, 2))
            dl = tk.Label(card, text=desc, bg=CARD, fg=MUTED, font=F_SMALL, anchor="w", justify="left")
            dl.pack(fill="x", padx=(34, 12), pady=(0, 11))
            self._wrap_left.append(dl)
            self.mode_cards[key] = card

        self._ventoy_panel(body)
        self._iso_panel(body)
        self.on_mode_change()

    def _ventoy_panel(self, parent):
        panel = tk.Frame(parent, bg=BG)
        self.ventoy_panel = panel

        # --- 안내 3단계 ---
        body = self.card(panel, "Ventoy USB 준비 3단계", "처음 한 번만 하면 됩니다")
        rows = [
            ("①", "Ventoy2Disk.exe 실행 → USB 선택 → [Install(설치)]", "USB 에 Ventoy 를 설치합니다(USB 안이 지워집니다)."),
            ("②", "USB 에 순정 윈도우 .iso 파일을 그대로 복사", "압축을 풀지 말고 .iso 그대로 넣으세요."),
            ("③", "이 프로그램에서 프로그램·설정을 고르고 [USB에 바로 넣기]",
             "1분 만에 끝납니다. 부팅할 때 Ventoy 화면에서 ISO 를 고르고 [Boot in normal mode]를 누르세요."),
        ]
        for i, (num, title, desc) in enumerate(rows):
            line = tk.Frame(body, bg=CARD)
            line.grid(row=i, column=0, columnspan=3, sticky="ew", pady=(0, 6))
            tk.Label(line, text=num, bg=CARD, fg=ACCENT, font=(FONT_NAME, 14, "bold")).pack(side="left")
            box = tk.Frame(line, bg=CARD)
            box.pack(side="left", fill="x", expand=True, padx=(8, 0))
            tk.Label(box, text=title, bg=CARD, fg=TEXT, font=F_BOLD, anchor="w").pack(fill="x")
            lb = tk.Label(box, text=desc, bg=CARD, fg=MUTED, font=F_SMALL, anchor="w", justify="left")
            lb.pack(fill="x")
            self._wrap_left.append(lb)

        vrow = tk.Frame(body, bg=CARD)
        vrow.grid(row=4, column=0, columnspan=3, sticky="ew", pady=(6, 0))
        ttk.Button(vrow, text="↓ Ventoy 공식 최신판 받아서 실행", style="Blue.TButton",
                   command=self.install_ventoy).pack(side="left")
        ttk.Button(vrow, text="Ventoy 홈페이지", command=lambda: self.open_url(core.VENTOY_PAGE)).pack(
            side="left", padx=(8, 0))
        lb = tk.Label(vrow, textvariable=self.v_ventoy, bg=CARD, fg=ACCENT, font=F_SMALL,
                      anchor="w", justify="left")
        lb.pack(side="left", padx=(12, 0), fill="x", expand=True)
        self._wrap_left.append(lb)

        # --- USB 자동 점검 ---
        body = self.card(panel, "USB 자동 점검", "USB 를 고르면 프로그램이 USB 안을 스스로 확인합니다")
        row = tk.Frame(body, bg=CARD)
        row.grid(row=0, column=0, columnspan=3, sticky="ew")
        tk.Label(row, text="USB 드라이브", bg=CARD, fg=TEXT, font=F_BOLD).pack(side="left")
        self.cb_usb = ttk.Combobox(row, textvariable=self.v_usb, font=F_INPUT, state="readonly", width=34)
        self.cb_usb.pack(side="left", padx=(10, 6), fill="x", expand=True)
        self.cb_usb.bind("<<ComboboxSelected>>", lambda _e: self.on_usb_pick())
        ttk.Button(row, text="새로고침", width=8, command=self.refresh_usb_drives).pack(side="left")
        ttk.Button(row, text="폴더 직접 고르기", command=self.browse_usb).pack(side="left", padx=(6, 0))

        checks = tk.Frame(body, bg=CARD)
        checks.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(10, 2))
        self.l_usb1 = tk.Label(checks, textvariable=self.v_usb_check1, bg=CARD, fg=TEXT,
                               font=F_BOLD, anchor="w", justify="left")
        self.l_usb1.pack(fill="x")
        self.l_usb2 = tk.Label(checks, textvariable=self.v_usb_check2, bg=CARD, fg=TEXT,
                               font=F_BOLD, anchor="w", justify="left")
        self.l_usb2.pack(fill="x")
        self.l_usb3 = tk.Label(checks, textvariable=self.v_usb_check3, bg=CARD, fg=TEXT,
                               font=F_BOLD, anchor="w", justify="left")
        self.l_usb3.pack(fill="x")

        iso_row = tk.Frame(body, bg=CARD)
        iso_row.grid(row=2, column=0, columnspan=3, sticky="ew", pady=(8, 0))
        tk.Label(iso_row, text="USB 안의 순정 ISO", bg=CARD, fg=TEXT, font=F_BOLD).pack(side="left")
        self.cb_usb_iso = ttk.Combobox(iso_row, textvariable=self.v_usb_iso, font=F_INPUT, width=32)
        self.cb_usb_iso.pack(side="left", padx=(10, 6), fill="x", expand=True)
        self.cb_usb_iso.bind("<<ComboboxSelected>>", lambda _e: self.on_usb_iso_pick())
        ttk.Button(iso_row, text="윈도우 11 ISO 받기", command=lambda: self.open_url(core.WIN11_PAGE)).pack(side="left")
        ttk.Button(iso_row, text="윈도우 10 ISO 받기", command=lambda: self.open_url(core.WIN10_PAGE)).pack(
            side="left", padx=(6, 0))

        lb = tk.Label(body, textvariable=self.v_usb_info, bg=CARD, fg=ACCENT, font=F_SMALL,
                      anchor="w", justify="left")
        lb.grid(row=3, column=0, columnspan=3, sticky="ew", pady=(8, 0))
        self._wrap_left.append(lb)
        self.hint(body, 4, "USB 안에 [Recovery] 폴더나 [ventoy] 폴더가 보이면 정상입니다. "
                           "ISO 는 USB 맨 위에 두는 것이 가장 확실합니다(폴더 안에 있어도 찾습니다).\n"
                           "USB 를 포맷하면 안의 파일이 모두 지워집니다 — Ventoy 설치 전에 필요한 파일을 백업하세요.")

    def _iso_panel(self, parent):
        panel = tk.Frame(parent, bg=BG)
        self.iso_panel = panel
        body = self.card(panel, "원본 윈도우 ISO", "Windows 11 / 10 설치 ISO")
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

    # ------------------------------------------------------------ USB
    def refresh_usb_drives(self, quiet=False):
        self.usb_drives = core.list_usb_drives()
        labels = []
        for drive in self.usb_drives:
            name = drive["root"]
            try:
                label = Path(name).name
            except Exception:
                label = ""
            labels.append("%s %s" % (name, label))
        self.cb_usb["values"] = labels or ["(USB 를 찾지 못했습니다 — [폴더 직접 고르기])"]
        current = str(self.v_usb.get() or "").strip()
        if current and os.path.isdir(current):
            for idx, drive in enumerate(self.usb_drives):
                if os.path.normcase(drive["root"]) == os.path.normcase(current):
                    self.cb_usb.current(idx)
                    break
        elif self.usb_drives:
            self.cb_usb.current(0)
            self.v_usb.set(self.usb_drives[0]["root"])
        if not quiet:
            self.check_usb()
        else:
            self.check_usb()

    def browse_usb(self):
        path = filedialog.askdirectory(title="USB 드라이브(또는 Ventoy 를 넣을 폴더) 고르기")
        if not path:
            return
        self.v_usb.set(path)
        self.check_usb()

    def on_usb_pick(self):
        idx = -1
        try:
            idx = self.cb_usb.current()
        except Exception:
            idx = -1
        if 0 <= idx < len(self.usb_drives):
            self.v_usb.set(self.usb_drives[idx]["root"])
        self.check_usb()

    def check_usb(self):
        """USB 안을 확인해 세 가지 상태(① Ventoy ② 순정 ISO ③ 준비 완료)를 보여 준다"""
        root = str(self.v_usb.get() or "").strip()
        self.usb = core.inspect_usb(root) if root else {"exists": False, "ventoy": False, "isos": [],
                                                        "ready": False, "messages": ["USB 를 골라 주세요"]}
        usb = self.usb
        self.v_usb_check1.set(("☑ " if usb.get("ventoy") else "☐ ") + "① Ventoy 준비: " +
                              (usb.get("ventoy_note") or "확인 전"))
        self.l_usb1.configure(fg=OK if usb.get("ventoy") else WARN)
        if usb.get("isos"):
            first = usb["isos"][0]
            self.v_usb_check2.set("☑ ② 순정 윈도우 ISO: %s (%s)" % (first["name"], core.human_size(first["size"])))
            self.l_usb2.configure(fg=OK)
        else:
            self.v_usb_check2.set("☐ ② 순정 윈도우 ISO: 없음 — .iso 파일을 이 USB 에 복사해 주세요")
            self.l_usb2.configure(fg=WARN)
        if usb.get("ready"):
            self.v_usb_check3.set("☑ ③ 준비 끝! [다음 단계]를 눌러 설치할 프로그램을 고르세요")
            self.l_usb3.configure(fg=GO)
        else:
            self.v_usb_check3.set("☐ ③ 준비 완료: 위 두 가지가 확인되면 다음 단계로 갑니다")
            self.l_usb3.configure(fg=MUTED)

        names = [i["name"] for i in usb.get("isos") or []]
        self.cb_usb_iso["values"] = names
        picked = core.pick_usb_iso(usb, self.v_usb_iso.get())
        if picked:
            self.v_usb_iso.set(Path(picked).name)
            self.opts["usb_iso_name"] = Path(picked).name
            self.opts["usb_iso_path"] = picked
            self.opts["iso_kind"] = core.detect_iso_kind(Path(picked).name, picked)
        elif names:
            self.v_usb_iso.set(names[0])
            first = core.pick_usb_iso(usb, names[0])
            if first:
                self.opts["usb_iso_path"] = first
                self.opts["iso_kind"] = core.detect_iso_kind(Path(first).name, first)
        else:
            self.v_usb_iso.set("")
        if usb.get("exists"):
            self.v_usb_info.set("USB: %s · ISO %d개 · Ventoy %s" % (
                root, len(usb.get("isos") or []), "있음" if usb.get("ventoy") else "없음"))
        else:
            self.v_usb_info.set("USB 를 찾지 못했습니다 — [새로고침] 또는 [폴더 직접 고르기]를 눌러 주세요.")
        self.opts["usb_root"] = root
        self.update_summary()

    def on_usb_iso_pick(self):
        name = str(self.v_usb_iso.get() or "")
        path = core.pick_usb_iso(self.usb, name)
        if path:
            self.opts["usb_iso_name"] = Path(path).name
            self.opts["usb_iso_path"] = path
            self.opts["iso_kind"] = core.detect_iso_kind(Path(path).name, path)
        self.update_summary()

    def install_ventoy(self):
        """Ventoy 공식 최신판을 받아 풀고 Ventoy2Disk.exe 를 실행한다"""
        self.v_ventoy.set("Ventoy 최신판을 확인하는 중…")
        threading.Thread(target=self._ventoy_download_worker, daemon=True).start()

    def _ventoy_download_worker(self):
        try:
            info = core.download_ventoy(progress=lambda got, total: self.q.put(
                ("ventoy", "Ventoy 내려받는 중… %s / %s" % (core.human_size(got),
                                                          core.human_size(total) if total else "?"))))
            self.q.put(("ventoy", "Ventoy %s 준비됨 — 설치 창을 엽니다" % (info.get("version") or "")))
            self.q.put(("ventoy_ready", info))
        except Exception as exc:
            self.q.put(("ventoy", "Ventoy 내려받기 실패: %s" % exc))

    def on_ventoy_ready(self, info):
        self.v_ventoy.set("Ventoy %s · %s" % (info.get("version") or "", info.get("dir") or ""))
        exe = info.get("exe") or ""
        if not exe:
            messagebox.showwarning("Ventoy", "Ventoy2Disk.exe 를 찾지 못했습니다.\n받은 폴더를 직접 열어 실행해 주세요.")
            return
        if os.name != "nt":
            messagebox.showinfo("Ventoy", "받은 파일:\n%s\n\n윈도우에서 Ventoy2Disk.exe 를 실행해 USB 에 설치하세요." % exe)
            return
        if not messagebox.askokcancel(
                "Ventoy 설치",
                "Ventoy2Disk.exe 를 지금 실행합니다.\n\n"
                "· USB 를 고르고 [Install]을 누르면 그 USB 안의 내용이 모두 지워집니다.\n"
                "· Ventoy·윈도우 ISO 는 공식 배포판(GPL-3.0)입니다."):
            return
        try:
            os.startfile(exe)      # type: ignore[attr-defined]
        except Exception as exc:
            messagebox.showerror("Ventoy", "실행하지 못했습니다: %s" % exc)

    # ------------------------------------------------------------ 2단계
    def _step2(self, parent):
        body = self._scroller(parent)
        self.guide(body, GUIDE_2)

        bar_holder = tk.Frame(body, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        bar_holder.pack(fill="x", padx=2, pady=(0, 9))
        bar = tk.Frame(bar_holder, bg=CARD)
        bar.pack(fill="x", padx=12, pady=10)
        ttk.Button(bar, text="⭐ 추천 필수 유틸 한 번에 선택", style="Star.TButton",
                   command=self.recommended_select).pack(side="left")
        ttk.Button(bar, text="전체 해제", command=lambda: self.set_all_programs(False)).pack(
            side="left", padx=(10, 0))
        ttk.Button(bar, text="＋ 프로그램 추가", command=self.add_program_file).pack(side="left", padx=(10, 0))
        ttk.Button(bar, text="추가설치 폴더 열기", command=self.open_extra_folder).pack(side="left", padx=(10, 0))
        tk.Label(bar, text="회사 프로그램도 이 폴더에 넣으면 같이 등록돼요", bg=CARD, fg=MUTED,
                 font=F_SMALL).pack(side="left", padx=(12, 0))

        conflict = tk.Label(body, textvariable=self.v_conflict, bg="#fff4e5", fg=WARN, font=F_SMALL,
                            anchor="w", justify="left", padx=12, pady=8)
        self._conflict_label = conflict

        self.prog_body = tk.Frame(body, bg=BG)
        self.prog_body.pack(fill="x", padx=2)
        self.prog_body.grid_columnconfigure(0, weight=1, uniform="p")
        self.prog_body.grid_columnconfigure(1, weight=1, uniform="p")

        # 미리 내려받기 (선택한 유틸만)
        dlcard = tk.Frame(body, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        dlcard.pack(fill="x", padx=2, pady=(9, 9))
        head = tk.Frame(dlcard, bg=CARD)
        head.pack(fill="x", padx=12, pady=(10, 0))
        tk.Label(head, text="■ 유틸 미리 내려받기", bg=CARD, fg=HEAD, font=F_HEAD).pack(side="left")
        tk.Label(head, text="저작권 걱정 없는 오픈소스·프리웨어만 · 받은 파일은 추가설치 폴더로",
                 bg=CARD, fg=MUTED, font=F_SMALL).pack(side="left", padx=(10, 0))
        ttk.Button(head, text="↓ 선택한 유틸 지금 내려받기 (병렬)", style="Blue.TButton",
                   command=self.start_downloads).pack(side="right")
        self.dl_body = tk.Frame(dlcard, bg=CARD)
        self.dl_body.pack(fill="x", padx=12, pady=(8, 4))
        self.dl_body.grid_columnconfigure(0, weight=1, uniform="d")
        self.dl_body.grid_columnconfigure(1, weight=1, uniform="d")
        tk.Label(dlcard, textvariable=self.v_dl, bg=CARD, fg=ACCENT, font=F_SMALL, anchor="w",
                 justify="left", padx=12, pady=6).pack(fill="x")

        ttk.Checkbutton(body, text="USB 로 구운 뒤에도 USB 루트 ExtraApps 폴더의 프로그램을 자동 설치",
                        variable=self.v_extra_usb).pack(anchor="w", padx=4, pady=(0, 6))
        lb = tk.Label(body, text="체크한 것만 설치됩니다. 프로그램마다 [자동 설치 / 직접 설치 / 복사만] 을 고를 수 있어요.\n"
                                 "방식이 확실치 않은 파일은 ‘직접 설치’가 기본이며 바탕 화면 ‘직접 설치’ 폴더로 복사만 됩니다.",
                      bg=BG, fg=MUTED, font=F_SMALL, anchor="w", justify="left")
        lb.pack(fill="x", padx=4, pady=(0, 6))
        self._wrap_left.append(lb)

        # GitHub 베스트
        gh = tk.Frame(body, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        gh.pack(fill="x", padx=2, pady=(6, 9))
        ghead = tk.Frame(gh, bg=CARD)
        ghead.pack(fill="x", padx=12, pady=(10, 0))
        tk.Label(ghead, text="■ GitHub 베스트 오픈소스", bg=CARD, fg=HEAD, font=F_HEAD).pack(side="left")
        tk.Label(ghead, text="실제 GitHub 릴리스 주소로 내려받아 자동 설치", bg=CARD, fg=MUTED,
                 font=F_SMALL).pack(side="left", padx=(10, 0))
        ttk.Button(ghead, text="베스트 전체 선택", command=lambda: self.set_github(True)).pack(side="right")
        ttk.Button(ghead, text="전체 해제", command=lambda: self.set_github(False)).pack(side="right", padx=(0, 6))
        ttk.Button(ghead, text="GitHub 인기 저장소(Trending) 보러가기",
                   command=lambda: self.open_url(core.GITHUB_TRENDING)).pack(side="right", padx=(0, 6))
        self.gh_body = tk.Frame(gh, bg=CARD)
        self.gh_body.pack(fill="x", padx=12, pady=(8, 6))
        self.gh_body.grid_columnconfigure(0, weight=1, uniform="g")
        self.gh_body.grid_columnconfigure(1, weight=1, uniform="g")
        lb = tk.Label(gh, text="체크한 것만 ISO·USB 에 들어가 윈도우 설치 후 조용히 설치됩니다. 위 프로그램 목록과 같은 체크입니다.\n"
                               "설치 파일이 있는 것은 미리 내려받고(PowerToys·ShareX·LocalSend·Flow Launcher·QuickLook·UniGetUI), "
                               "Store 전용인 EarTrumpet·NanaZip 은 설치할 때 winget 으로 받습니다.",
                      bg=CARD, fg=MUTED, font=F_SMALL, anchor="w", justify="left", padx=12, pady=4)
        lb.pack(fill="x")
        self._wrap_left.append(lb)
        self._render_github()

    def recommended_select(self):
        """⭐ 추천 필수 유틸 — 오픈소스만, 역할이 겹치지 않게 한 번에 선택"""
        ids = core.recommended_ids()
        for pid, var in self.prog_vars.items():
            var.set(pid in ids)
        names = [p["name"] for p in self.programs if p["id"] in set(ids)]
        self.log("⭐ 추천 필수 유틸 %d개를 선택했습니다: %s" % (len(names), ", ".join(names)))
        self.update_summary()

    def refresh_programs(self, keep_checked=True):
        checked = set(k for k, v in self.prog_vars.items() if v.get())
        defaults = core.find_default_programs()
        extras = core.scan_extra_files()
        cloud = core.find_winget_programs()
        catalog = core.find_catalog_programs(core.DOWNLOADS, extras)
        self.folder_hits = core.folder_matches(extras)
        self.programs = defaults + extras + catalog + cloud
        for item in self.programs:
            if item.get("kind") == "extra":
                item.setdefault("category", "추가 설치 파일")
            elif item.get("kind") == "default":
                item.setdefault("category", core.PROGRAM_META.get(item["id"], (core.CATEGORY_DEFAULT, ""))[0])
            elif item.get("kind") == "download":
                cat_item = core.catalog_item(item.get("download_id") or "")
                item.setdefault("category", (cat_item or {}).get("category") or core.CATEGORY_DEFAULT)
            elif item.get("kind") == "winget":
                item.setdefault("category", core.PROGRAM_META.get(item["id"].replace("winget:", ""),
                                                                 ("클라우드·기타", ""))[0])
        self.prog_vars = {}
        new_checked = set()
        for item in self.programs:
            if not item.get("found"):
                continue
            keep = (item["id"] in checked) if keep_checked else False
            if not keep_checked:
                if item.get("kind") in ("default", "winget") or (item.get("kind") == "download" and item.get("default_on")):
                    keep = True
            if keep:
                new_checked.add(item["id"])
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

    def _program_status(self, item) -> str:
        """목록에 보여 줄 상태 문구 — 중복 방지 안내까지"""
        kind = item.get("kind")
        did = item.get("download_id") or ""
        if did and did in self.folder_hits:
            return "✓ 추가설치 폴더에 이미 있음 (%s)" % self.folder_hits[did]
        if kind == "download":
            return "↓ 내려받기 필요 (%s) · 최신판 자동" % core.human_size(item.get("size", 0))
        if kind == "winget":
            return "인터넷에서 받아 설치 (winget)"
        if kind == "extra":
            name = Path(item.get("path") or "").name.lower()
            for dl in self.dl_items:
                pattern = (dl.get("glob") or "").lower()
                if pattern and name and __import__("fnmatch").fnmatch(name, pattern):
                    return "✓ 추가설치 폴더에 이미 있음 (%s)" % Path(item.get("path")).name
            return "추가설치 폴더 · %s" % core.human_size(item.get("size", 0))
        if kind == "default":
            return "이 폴더의 설치 파일 · %s" % core.human_size(item.get("size", 0)) if item.get("found") \
                else "파일 없음"
        return core.human_size(item.get("size", 0))

    def _render_programs(self, checked):
        for child in list(self.prog_body.winfo_children()):
            child.destroy()
        self.prog_mode_vars = {}
        self.prog_arg_vars = {}
        shown = [p for p in self.programs if p.get("found")]
        missing = [p for p in self.programs if not p.get("found")]
        groups = {}
        for item in shown:
            groups.setdefault(item.get("category") or core.CATEGORY_DEFAULT, []).append(item)
        order = [c for c in core.category_order() if c in groups] + \
                [c for c in groups if c not in core.category_order()]
        row = 0
        for cat in order:
            head = tk.Frame(self.prog_body, bg=BG)
            head.grid(row=row, column=0, columnspan=2, sticky="ew", pady=(6, 3))
            tk.Label(head, text="■ " + cat, bg=BG, fg=HEAD, font=F_HEAD).pack(side="left")
            if core.CATEGORY_HINTS.get(cat):
                tk.Label(head, text=core.CATEGORY_HINTS[cat], bg=BG, fg=MUTED, font=F_SMALL).pack(
                    side="left", padx=(8, 0))
            row += 1
            for idx, item in enumerate(groups[cat]):
                col = idx % 2
                if idx and col == 0:
                    row += 1
                cell = tk.Frame(self.prog_body, bg=CARD, highlightbackground=LINE, highlightthickness=1)
                cell.grid(row=row, column=col, sticky="nsew", padx=(0, 8), pady=(0, 6))
                self._program_row(cell, item)
            row += 1

        if missing:
            head = tk.Frame(self.prog_body, bg=BG)
            head.grid(row=row, column=0, columnspan=2, sticky="ew", pady=(6, 2))
            tk.Label(head, text="■ 이 폴더에서 찾지 못한 프로그램", bg=BG, fg=HEAD, font=F_HEAD).pack(side="left")
            row += 1
            for item in missing:
                tk.Label(self.prog_body, text="%s — 파일 없음" % item["name"], bg=BG, fg="#9aa3ad",
                         font=F_SMALL, anchor="w").grid(row=row, column=0, columnspan=2, sticky="w", padx=(10, 0))
                row += 1
        if not shown and not missing:
            tk.Label(self.prog_body, text="추가할 프로그램이 없습니다 — [＋ 프로그램 추가]로 넣으세요",
                     bg=BG, fg=MUTED, font=F_SMALL, anchor="w").grid(row=0, column=0, columnspan=2, sticky="w")

    def _program_row(self, cell, item):
        pid = item["id"]
        item = core.mark_program(item)
        var = self.prog_vars.get(pid)
        if var is None:
            var = tk.BooleanVar(value=False)
            self.prog_vars[pid] = var

        top = tk.Frame(cell, bg=CARD)
        top.pack(fill="x", padx=10, pady=(8, 0))
        ttk.Checkbutton(top, text=item["name"], variable=var).pack(side="left")
        badge = "오픈소스" if item.get("open") else (
            "프리웨어" if item.get("license") else
            ("스토어" if item.get("kind") == "winget" else "내 파일"))
        bcolor = "#1f7a3d" if item.get("open") else WARN
        tk.Label(top, text=badge, bg=CARD, fg=bcolor, font=F_TINY).pack(side="left", padx=(8, 0))
        mode_var = tk.StringVar(value=core.INSTALL_MODE_LABELS.get(self.program_mode(pid), "자동 설치"))
        self.prog_mode_vars[pid] = mode_var
        combo = ttk.Combobox(top, textvariable=mode_var, width=9, font=F_SMALL, state="readonly",
                             values=[core.INSTALL_MODE_LABELS[m] for m in core.INSTALL_MODES])
        combo.pack(side="right")
        combo.bind("<<ComboboxSelected>>", lambda _e, p=pid: self.set_program_mode(p))

        status = self._program_status(item)
        fg = OK if status.startswith("✓") else MUTED
        lb = tk.Label(cell, text=status, bg=CARD, fg=fg, font=F_SMALL, anchor="w", justify="left")
        lb.pack(fill="x", padx=(30, 10), pady=(1, 0))
        self._wrap_left.append(lb)
        self._register_wrap(lb, 360)

        desc = item.get("desc") or ""
        if desc:
            lb2 = tk.Label(cell, text=desc, bg=CARD, fg=MUTED, font=F_TINY, anchor="w", justify="left")
            lb2.pack(fill="x", padx=(30, 10))
            self._wrap_left.append(lb2)
            self._register_wrap(lb2, 360)

        argrow = tk.Frame(cell, bg=CARD)
        argrow.pack(fill="x", padx=(30, 10), pady=(3, 8))
        tk.Label(argrow, text="무인 옵션", bg=CARD, fg=MUTED, font=F_TINY).pack(side="left")
        arg_var = tk.StringVar(value=self.prog_args.get(pid, ""))
        self.prog_arg_vars[pid] = arg_var
        ttk.Entry(argrow, textvariable=arg_var, font=F_TINY, width=14).pack(
            side="left", fill="x", expand=True, padx=(6, 0))
        arg_var.trace_add("write", lambda *_a, p=pid: self.on_program_args_changed(p))

    def set_all_programs(self, value):
        for _pid, var in self.prog_vars.items():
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

    # ------------------------------------------------------------ 내려받기
    def set_dl(self, mode):
        """유틸 미리 내려받기 목록의 전체 선택/해제 (GitHub 베스트는 따로 고른다)"""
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
        """내려받기 목록의 체크박스와 프로그램 목록 체크박스를 같은 상태로 묶는다."""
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
        items = [i for i in self.dl_items if i.get("group") != "github"]
        row = 0
        for idx, item in enumerate(items):
            col = idx % 2
            if idx % 2 == 0 and idx:
                row += 1
            box = tk.Frame(self.dl_body, bg=CARD)
            box.grid(row=row, column=col, sticky="ew", padx=(0, 10), pady=(0, 4))
            var = self.dl_vars.get(item["id"])
            if var is None:
                var = tk.BooleanVar(value=bool(item.get("default_on")))
                var.trace_add("write", lambda *_a: self.update_dl_summary())
                self.dl_vars[item["id"]] = var
            hit = self.folder_hits.get(item["id"])
            ttk.Checkbutton(box, text=item["name"], variable=var).pack(side="left")
            note = "✓ 이미 있음" if hit else "%.0f MB" % (int(item.get("size_hint") or 0) / 1024 / 1024)
            fg = OK if hit else MUTED
            tk.Label(box, text=note, bg=CARD, fg=fg, font=F_TINY).pack(side="left", padx=(6, 0))
            lic = "오픈소스" if item.get("open") else "프리웨어"
            tk.Label(box, text=lic, bg=CARD, fg="#1f7a3d" if item.get("open") else WARN,
                     font=F_TINY).pack(side="right")

    def update_dl_summary(self):
        chosen = [i for i in self.dl_items if self.dl_vars.get(i["id"]) and self.dl_vars[i["id"]].get()]
        size = sum(int(i.get("size_hint") or 0) for i in chosen)
        cached = sum(1 for i in chosen if i["id"] in self.folder_hits)
        self.v_dl.set("선택 %d개 · 약 %s · 이미 있음 %d개 · 받을 곳: %s"
                      % (len(chosen), core.human_size(size), cached, core.extra_dir().name))

    def start_downloads(self):
        chosen = [i for i in self.dl_items if self.dl_vars.get(i["id"]) and self.dl_vars[i["id"]].get()]
        if not chosen:
            messagebox.showinfo("내려받기", "내려받을 유틸리티를 먼저 체크해 주세요.")
            return
        size = sum(int(i.get("size_hint") or 0) for i in chosen)
        if not messagebox.askokcancel("유틸리티 내려받기",
                                      "선택 %d개 (약 %s)를 %s 폴더에 내려받습니다.\n"
                                      "이미 있는 파일은 건너뜁니다. 인터넷 연결이 필요합니다."
                                      % (len(chosen), core.human_size(size), core.extra_dir().name)):
            return
        self.log("===== 유틸리티 내려받기 시작 (병렬 %d개)" % len(chosen))
        threading.Thread(target=self._download_worker, args=(chosen,), daemon=True).start()

    def _download_worker(self, chosen):
        def progress(name, got, total):
            pct = int(got * 100 / total) if total else 0
            self.q.put(("dl", "%s  %s / %s (%d%%)" % (
                name, core.human_size(got), core.human_size(total) if total else "?", pct)))

        results = core.download_utilities(chosen, progress=progress)
        ok, failed = [], []
        for item in chosen:
            info = results.get(item["id"]) or {}
            if info.get("error"):
                fallback = core.find_winget_fallback(item["id"])
                if fallback is not None:
                    self.q.put(("log", "  ! %s 내려받기 실패: %s" % (item["name"], info["error"])))
                    self.q.put(("log", "    → 만들 때 winget(%s) 으로 설치합니다." % fallback["winget_id"]))
                else:
                    self.q.put(("log", "  ✖ %s 내려받기 실패: %s" % (item["name"], info["error"])))
                failed.append(item["name"])
            else:
                if info.get("cached"):
                    self.q.put(("log", "  ✔ %s — 이미 있어서 건너뜀 (%s)" % (item["name"], info.get("filename"))))
                else:
                    self.q.put(("log", "  ✔ %s → %s (%s)" % (item["name"], info.get("filename"),
                                                            core.human_size(info.get("size") or 0))))
                ok.append(info.get("filename"))
        self.q.put(("downloads_done", (ok, failed)))

    def on_downloads_done(self, ok, failed):
        self.refresh_programs()
        self.sync_download_vars()
        self._render_downloads()
        for name in ok:
            pid = "file:" + str(name).lower()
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

    # ------------------------------------------------------------ 3단계
    def _step3(self, parent):
        body = self._scroller(parent)
        self.guide(body, GUIDE_3)

        wbody = self.card(body, "윈도우 설정", "설치할 판·계정·파티션")
        row = tk.Frame(wbody, bg=CARD)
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
        self.part_radios = []
        for key in ("manual", "auto"):
            rb = ttk.Radiobutton(c2, text=PARTITION_LABELS[key], variable=self.v_partition, value=key)
            rb.pack(anchor="w", pady=1)
            self.part_radios.append(rb)
        self.l_part_note = tk.Label(c2, text="", bg=CARD, fg=WARN, font=F_TINY, anchor="w", justify="left")
        self.l_part_note.pack(fill="x")

        opt = tk.Frame(wbody, bg=CARD)
        opt.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(10, 0))
        ttk.Checkbutton(opt, text="첫 로그온 자동 로그인", variable=self.v_autologon).pack(side="left", padx=(0, 16))
        ttk.Checkbutton(opt, text="TPM·RAM·보안부팅 검사 우회", variable=self.v_tpm).pack(side="left", padx=(0, 16))
        ttk.Checkbutton(opt, text="MS 계정 우회(BypassNRO)", variable=self.v_nro).pack(side="left", padx=(0, 16))
        ttk.Checkbutton(opt, text="설치 후 자동 재부팅", variable=self.v_reboot).pack(side="left")

        self.hint(wbody, 2, "‘직접 고르기’는 기존 데이터를 지우지 않도록 설치 화면에서 디스크를 직접 선택합니다. "
                            "‘디스크 0번 자동 포맷’은 그 디스크를 전부 지우고 UEFI 방식으로 설치합니다 — 처음 PC에만 쓰세요.")

        # 네트워크
        nbody = self.card(body, "네트워크 설정", "유선 랜 · IPv4 · PC마다 다르면 USB의 network.ini")
        top = tk.Frame(nbody, bg=CARD)
        top.grid(row=0, column=0, columnspan=3, sticky="ew")
        ttk.Checkbutton(top, text="수동 IP 사용 (유선 랜)", variable=self.v_manual_ip,
                        command=self.on_manual_ip_toggle).pack(side="left")
        tk.Label(top, text="끄면 자동 IP(DHCP) 그대로 둡니다", bg=CARD, fg=MUTED,
                 font=F_SMALL).pack(side="left", padx=(10, 0))

        grid = tk.Frame(nbody, bg=CARD)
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

        self.hint(nbody, 2, "형식이 틀리거나 IP와 게이트웨이가 다른 대역이면 ISO를 만들기 전에 알려 드립니다.\n"
                            "USB 루트에 network.ini(network.ini.sample 을 메모장으로 고침)를 두면 프로그램이 넣은 값보다 먼저 적용됩니다.\n"
                            "실패하면 자동 IP(DHCP)로 되돌리며 설치를 멈추지 않습니다. 결과: C:\\SetupLogs\\network.log")
        self.on_manual_ip_toggle()

        # 기본 앱 정리
        bbody = self.card(body, "윈도우 기본 프로그램 정리", "체크한 항목만 제거합니다")
        bar = tk.Frame(bbody, bg=CARD)
        bar.grid(row=0, column=0, columnspan=3, sticky="ew", pady=(0, 6))
        ttk.Button(bar, text="추천 선택", command=lambda: self.set_bloat("recommend")).pack(side="left")
        ttk.Button(bar, text="모두 선택", command=lambda: self.set_bloat("all")).pack(side="left", padx=(6, 0))
        ttk.Button(bar, text="모두 해제", command=lambda: self.set_bloat("none")).pack(side="left", padx=(6, 0))
        tk.Label(bar, text="설치 직후 한 번 정리하고 로그를 남깁니다", bg=CARD, fg=MUTED,
                 font=F_SMALL).pack(side="left", padx=(10, 0))
        self.bloat_body = tk.Frame(bbody, bg=CARD)
        self.bloat_body.grid(row=1, column=0, columnspan=3, sticky="ew")
        self.bloat_body.grid_columnconfigure(0, weight=1, uniform="b")
        self.bloat_body.grid_columnconfigure(1, weight=1, uniform="b")
        self.hint(bbody, 2, "Edge 앱 본체는 마이크로소프트가 삭제를 막아 두었습니다 — ‘Edge 정리’는 바로가기·자동 실행만 "
                            "정리하고, ‘제거 시도’를 함께 체크하면 한 번 더 시도합니다. 지운 앱은 스토어에서 다시 설치할 수 있습니다.")

    def on_manual_ip_toggle(self):
        state = "normal" if self.v_manual_ip.get() else "disabled"
        for entry in getattr(self, "net_entries", []):
            try:
                entry.configure(state=state)
            except Exception:
                pass
        self.update_summary()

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
            tk.Label(box, text=item["desc"], bg=CARD, fg=MUTED, font=F_SMALL, anchor="w").pack(
                anchor="w", padx=(22, 0))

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

    # ------------------------------------------------------------ 4단계
    def _step4(self, parent):
        body = self._scroller(parent)
        self.guide(body, GUIDE_4)

        sbody = self.card(body, "선택 요약", "이대로 만들면 됩니다")
        self.l_summary = tk.Label(sbody, textvariable=self.v_summary, bg=CARD, fg=TEXT,
                                  font=(FONT_NAME, 11), anchor="w", justify="left")
        self.l_summary.grid(row=0, column=0, columnspan=3, sticky="ew")
        self._wrap_right.append(self.l_summary)

        obody = self.card(body, "결과물", "어디에 만들지")
        r0 = tk.Frame(obody, bg=CARD)
        r0.grid(row=0, column=0, columnspan=3, sticky="ew", pady=(0, 4))
        tk.Label(r0, text="저장 폴더", bg=CARD, fg=TEXT, font=F_BOLD).pack(side="left")
        ttk.Entry(r0, textvariable=self.v_out_dir, font=F_INPUT).pack(side="left", fill="x", expand=True, padx=(10, 6))
        ttk.Button(r0, text="찾기", width=6, command=self.pick_out_dir).pack(side="left")

        r1 = tk.Frame(obody, bg=CARD)
        r1.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(0, 4))
        tk.Label(r1, text="ISO 이름", bg=CARD, fg=TEXT, font=F_BOLD).pack(side="left")
        ttk.Entry(r1, textvariable=self.v_iso_name, font=F_INPUT).pack(side="left", fill="x", expand=True, padx=(10, 6))

        r2 = tk.Frame(obody, bg=CARD)
        r2.grid(row=2, column=0, columnspan=3, sticky="ew")
        tk.Label(r2, text="작업 폴더", bg=CARD, fg=TEXT, font=F_BOLD).pack(side="left")
        ttk.Entry(r2, textvariable=self.v_work_dir, font=F_INPUT).pack(side="left", fill="x", expand=True, padx=(10, 0))
        self.hint(obody, 3, "Ventoy 방식은 USB 드라이브를 고르면 그 USB 로 바로 복사합니다(ISO 이름·작업 폴더는 쓰지 않습니다). "
                            "전체 ISO 방식의 작업 폴더는 원본 ISO 두 개 크기만큼 여유가 필요합니다 (경로에 공백 없이).")

        bholder = tk.Frame(body, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        bholder.pack(fill="x", padx=2, pady=(0, 9))
        bbody = tk.Frame(bholder, bg=CARD)
        bbody.pack(fill="x", padx=14, pady=12)
        self.b_build = ttk.Button(bbody, text="🚀 제작 시작", style="Go.TButton", command=self.start_build)
        self.b_build.pack(fill="x")
        ttk.Button(bbody, text="설정만 점검 (파일 만들기 — ISO·USB 는 만들지 않음)",
                   command=self.make_files_only).pack(fill="x", pady=(8, 0))
        self.pb = ttk.Progressbar(bbody, mode="determinate", maximum=100)
        self.pb.pack(fill="x", pady=(12, 4))
        tk.Label(bbody, textvariable=self.v_progress, bg=CARD, fg=MUTED, font=F_SMALL,
                 anchor="w").pack(fill="x")

        lholder = tk.Frame(body, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        lholder.pack(fill="both", expand=True, padx=2, pady=(0, 9))
        lhead = tk.Frame(lholder, bg=CARD)
        lhead.pack(fill="x", padx=14, pady=(10, 0))
        tk.Label(lhead, text="■ 진행 기록", bg=CARD, fg=HEAD, font=F_HEAD).pack(side="left")
        ttk.Button(lhead, text="기록 지우기", width=9, command=self.clear_log).pack(side="right")
        ttk.Button(lhead, text="저장 폴더 열기", width=11, command=self.open_out_dir).pack(side="right", padx=(0, 6))
        self.logbox = ScrolledText(lholder, height=12, font=(FONT_NAME, 10), state="disabled", wrap="word",
                                   bg="#12161c", fg="#d8e2ef", insertbackground="#d8e2ef",
                                   relief="flat", padx=8, pady=6)
        self.logbox.pack(fill="both", expand=True, padx=12, pady=(8, 12))

        self._card_donate(body)

    # ------------------------------------------------------------ 후원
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

    # ------------------------------------------------------------ 스크롤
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

    # ------------------------------------------------------------ GitHub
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
            tk.Label(box, text="%s · %s · 오픈소스" % (item["repo"], item["license"]), bg=CARD, fg=ACCENT,
                     font=F_TINY, anchor="w").pack(fill="x", padx=(22, 0))
            how = ("내려받기 필요 (%s)" % core.human_size(item.get("size_hint") or 0)
                   if item.get("src") else "설치할 때 winget 으로 받아 설치")
            lb = tk.Label(box, text="%s · %s" % (item.get("desc", ""), how), bg=CARD, fg=MUTED,
                          font=F_TINY, anchor="w", justify="left")
            lb.pack(fill="x", padx=(22, 0))
            self._wrap_left.append(lb)
            self._register_wrap(lb, 370)

    # ------------------------------------------------------------ 요약
    def selected_apps(self):
        ids = [pid for pid, var in self.prog_vars.items() if var.get()]
        ordered = [p for p in self.programs if p["id"] in set(ids)]
        return core.apps_for_build([p["id"] for p in ordered], self.programs,
                                   self.prog_modes, self.prog_args)

    def selected_bloat(self):
        return [b for b in self.bloat_items if self.bloat_vars.get(b["id"]) and self.bloat_vars[b["id"]].get()]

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

    def update_summary(self):
        if not getattr(self, "ready", False) and not hasattr(self, "l_summary"):
            return
        mode = self.mode()
        iso = self.v_iso.get() if mode == "iso" else str(self.opts.get("usb_iso_path") or "")
        name = os.path.basename(iso) if iso else "(고르지 않음)"
        shown_kind = self.iso_kind if mode == "iso" else str(self.opts.get("iso_kind") or "")
        kind = {"win11": "Windows 11", "win10": "Windows 10"}.get(shown_kind, "판별 안 됨")
        iso_size = 0
        if iso and os.path.exists(iso):
            try:
                iso_size = os.path.getsize(iso)
            except OSError:
                iso_size = 0
        apps = self.selected_apps()
        bloat = self.selected_bloat()
        need_dl = [a for a in apps if a.get("kind") == "download"]
        total = core.estimate_total_size(iso_size, apps)
        lines = [
            "방식: %s" % ("⚡ Ventoy USB 1분 컷" if mode == "ventoy" else "💿 전체 커스텀 ISO"),
            "원본: %s%s" % (name, "" if mode == "iso" else "  (USB: %s)" % (self.v_usb.get() or "?")) if iso else "원본: (고르지 않음)",
            "판: %s · 계정: %s · 컴퓨터 이름: %s" % (
                kind + ((" (" + self.v_edition.get() + ")") if self.v_edition.get() != "ask" else " (설치 때 선택)"),
                self.v_account.get() or "User", self.v_computer.get() or "자동"),
            "디스크: %s" % PARTITION_LABELS.get(self.v_partition.get(), ""),
            "추가 프로그램 %d개 · 정리 항목 %d개" % (len(apps), len(bloat)),
            self.network_summary_line(),
        ]
        if mode == "iso":
            lines.append("예상 ISO 크기: 약 %s" % core.human_size(total))
        else:
            lines.append("USB 에 넣을 양: 약 %s (설정·유틸만 · 1분컷)" % core.human_size(
                sum(int(a.get("size") or 0) for a in apps) + 2 * 1024 * 1024))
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
        conflicts = core.conflict_warning_text(apps)
        if hasattr(self, "v_conflict"):
            self.v_conflict.set(conflicts)
            if hasattr(self, "_conflict_label") and hasattr(self, "prog_body"):
                if conflicts:
                    self._conflict_label.pack(fill="x", padx=2, pady=(0, 8), before=self.prog_body)
                else:
                    self._conflict_label.pack_forget()
        self.v_status.set("방식: %s · 폴더: %s · ISO %d개 · 프로그램 %d개"
                          % ("Ventoy" if mode == "ventoy" else "전체 ISO", HERE, len(self.isos), len(apps)))

    def on_option_changed(self):
        self.opts["mode"] = self.mode()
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
        self.opts["usb_root"] = self.v_usb.get().strip()
        self.opts["usb_iso_name"] = self.v_usb_iso.get().strip()
        self.update_summary()

    # ------------------------------------------------------------ 상태 배지
    def update_badges(self):
        if os.name != "nt":
            self.v_badge_admin.set("권한 확인은 윈도우에서")
            self.l_badge_admin.configure(bg="#eef1f6", fg=MUTED)
        elif core.is_admin():
            self.v_badge_admin.set("관리자 권한 ✔")
            self.l_badge_admin.configure(bg="#e9f7ee", fg=OK)
        else:
            self.v_badge_admin.set("관리자 권한 아님 — 실행.bat")
            self.l_badge_admin.configure(bg="#fff4e5", fg=WARN)
        tool = core.find_oscdimg()
        if tool:
            self.v_badge_tool.set("ISO 도구 ✔")
            self.l_badge_tool.configure(bg="#e9f7ee", fg=OK)
        else:
            self.v_badge_tool.set("ISO 도구 없음 (ADK 자동)")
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
        self.v_mode.set(o.get("mode", self.v_mode.get()) or "ventoy")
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
        self.on_mode_change()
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
            if wanted_dl:
                var.set(did in wanted_dl)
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

    # ------------------------------------------------------------ 제작
    def gather_options(self):
        self.on_option_changed()
        mode = self.mode()
        opts = dict(self.opts)
        if mode == "ventoy":
            root = str(self.v_usb.get() or "").strip()
            if not root or not os.path.isdir(root):
                messagebox.showwarning("USB 드라이브", "USB 드라이브를 먼저 골라 주세요.")
                return None
            usb = core.inspect_usb(root)
            iso_path = core.pick_usb_iso(usb, self.v_usb_iso.get())
            if not iso_path:
                messagebox.showwarning("순정 ISO", "USB 안에 순정 윈도우 .iso 파일이 없습니다.\n"
                                                   ".iso 파일을 USB 에 복사한 뒤 [새로고침]을 눌러 주세요.")
                return None
            iso_name = os.path.basename(iso_path)
            opts.update({
                "mode": "ventoy", "usb_root": root, "usb_iso_name": iso_name, "usb_iso_path": iso_path,
                "source_iso": iso_path, "partition": "manual",
                "iso_kind": core.detect_iso_kind(iso_name, iso_path),
            })
        else:
            iso = self.v_iso.get()
            if not iso or not os.path.exists(iso):
                messagebox.showwarning("원본 ISO", "원본 윈도우 ISO 를 먼저 골라 주세요.")
                return None
            opts.update({"mode": "iso", "source_iso": iso, "iso_kind": self.iso_kind,
                         "partition": self.v_partition.get()})
        if self.v_edition.get() not in ("Pro", "Home", "ask"):
            messagebox.showwarning("윈도우 판", "윈도우 판을 골라 주세요.")
            return None
        account = core.safe_account(self.v_account.get())
        if account != (self.v_account.get() or ""):
            self.v_account.set(account)
        opts.update({
            "edition": self.v_edition.get(),
            "account": account,
            "computer_name": core.safe_computer(self.v_computer.get()),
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
            "bloat_items": self.selected_bloat(),
        })
        if not opts["iso_name"].lower().endswith(".iso"):
            opts["iso_name"] += ".iso"
        net_problems = core.validate_network(opts)
        if net_problems:
            messagebox.showwarning(
                "네트워크 설정",
                "만들기 전에 네트워크 설정을 고쳐 주세요.\n\n· " + "\n· ".join(net_problems))
            return None
        return opts, self.selected_apps(), self.selected_bloat()

    def make_files_only(self):
        got = self.gather_options()
        if not got:
            return
        opts, apps, bloat = got
        pending = [a for a in apps if a.get("kind") == "download"]
        if pending:
            apps = [a for a in apps if a.get("kind") != "download"]
            self.log("내려받기 전인 유틸은 이번 점검에서 뺐습니다: " + ", ".join(a["name"] for a in pending))
        try:
            if opts.get("mode") == "ventoy":
                result = core.prepare_ventoy_stage(opts, apps, usb_root=opts.get("usb_root"),
                                                   iso_name=opts.get("usb_iso_name") or "")
            else:
                result = core.prepare_stage(opts, apps, bloat)
        except Exception as exc:
            messagebox.showerror("준비 실패", str(exc))
            return
        self.log("===== 설정 점검용 파일을 만들었습니다")
        for key, path in result["files"].items():
            self.log("  %s: %s" % (key, path))
        self.log("  (ISO·USB 는 만들지 않았습니다 — [🚀 제작 시작]을 누르면 이 파일로 만듭니다.)")
        messagebox.showinfo("준비 완료",
                            "무인 설치 파일과 스크립트를 만들었습니다.\n%s\n\n"
                            "메모장으로 열어 확인해 볼 수 있습니다." % result["stage"])
        try:
            if os.name == "nt":
                os.startfile(str(result["stage"]))  # type: ignore[attr-defined]
        except Exception:
            pass

    def start_build(self):
        if self.building:
            messagebox.showinfo("진행 중", "이미 만들고 있습니다. 끝날 때까지 기다려 주세요.")
            return
        got = self.gather_options()
        if not got:
            return
        opts, apps, bloat = got
        if opts.get("mode") == "ventoy":
            self.start_ventoy_build(opts, apps, bloat)
            return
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
        if not messagebox.askokcancel(
                "ISO 제작 시작",
                "다음 설정으로 ISO 를 만듭니다.\n\n%s\n\n프로그램 %d개 · 정리 %d개\n"
                "10~30분 걸릴 수 있습니다. 창을 닫지 마세요.\n\n시작할까요?"
                % (self.v_summary.get(), len(apps), len(bloat))):
            return
        self.show_step(4)
        self.clear_log()
        self.building = True
        try:
            self.b_build.state(["disabled"])
        except Exception:
            pass
        self.pb["value"] = 0
        self.v_progress.set("시작하는 중…")
        self.log("===== ISO 제작 준비 완료")
        self.log("  설정: %s" % self.v_summary.get().replace("\n", " / "))
        self.log("  원본: %s" % opts["source_iso"])
        self.log("  프로그램 %d개 / 정리 %d개" % (len(apps), len(bloat)))
        self.log("===== 빌드 로그")
        self.log_pos = 0
        threading.Thread(target=self._build_worker, args=(opts, apps, bloat), daemon=True).start()

    def _resolve_downloads(self, apps):
        """내려받기 전인 유틸을 병렬로 받아 실제 파일 항목으로 바꾼다"""
        waiting = [a for a in apps if a.get("kind") == "download"]
        resolved = [a for a in apps if a.get("kind") != "download"]
        if not waiting:
            return resolved
        items = []
        for app in waiting:
            item = next((d for d in core.DOWNLOADS if d["id"] == app.get("download_id")), None)
            if item is not None:
                items.append(item)
        self.q.put(("log", "▶ 유틸 %d개를 병렬로 내려받습니다 (이미 있으면 건너뜀)…" % len(items)))

        def progress(name, got, total):
            self.q.put(("dl", "%s 내려받는 중… %s / %s" % (
                name, core.human_size(got), core.human_size(total) if total else "?")))

        results = core.download_utilities(items, progress=progress)
        for app in waiting:
            item = next((d for d in core.DOWNLOADS if d["id"] == app.get("download_id")), None)
            if item is None:
                continue
            info = results.get(item["id"]) or {}
            if info.get("error"):
                fallback = core.find_winget_fallback(item["id"])
                if fallback is None:
                    self.q.put(("build_error", "%s 내려받기 실패: %s" % (item["name"], info["error"])))
                    return None
                resolved.append(fallback)
                self.q.put(("log", "  ! %s 내려받기 실패 (%s)" % (item["name"], info["error"])))
                self.q.put(("log", "    → 설치할 때 winget(%s) 으로 설치합니다." % fallback["winget_id"]))
                continue
            new_app = core.app_from_download(item, Path(info["path"]))
            if app.get("mode"):
                new_app["mode"] = app["mode"]
            if app.get("args"):
                new_app["args"] = app["args"]
            resolved.append(new_app)
            self.q.put(("log", "  ✔ %s → %s (%s)%s" % (item["name"], info.get("filename"),
                                                      core.human_size(info.get("size") or 0),
                                                      " (이미 있어서 건너뜀)" if info.get("cached") else "")))
        return resolved

    def start_ventoy_build(self, opts, apps, bloat):
        if not messagebox.askokcancel(
                "Ventoy USB 1분 컷",
                "USB(%s)에 설정과 프로그램을 넣습니다.\n\n%s\n\n프로그램 %d개 · 정리 %d개\n"
                "USB 안의 기존 파일은 그대로 두고, 필요한 파일만 더합니다.\n\n시작할까요?"
                % (opts.get("usb_root"), self.v_summary.get(), len(apps), len(bloat))):
            return
        self.show_step(4)
        self.clear_log()
        self.building = True
        try:
            self.b_build.state(["disabled"])
        except Exception:
            pass
        self.pb["value"] = 0
        self.v_progress.set("USB 에 넣는 중…")
        self.log("===== Ventoy USB 1분 컷 시작")
        self.log("  USB: %s" % opts.get("usb_root"))
        self.log("  ISO: %s" % opts.get("usb_iso_name"))
        threading.Thread(target=self._ventoy_worker, args=(opts, apps, bloat), daemon=True).start()

    def _ventoy_worker(self, opts, apps, bloat):
        resolved = self._resolve_downloads(apps)
        if resolved is None:
            return
        try:
            stage = core.prepare_ventoy_stage(opts, resolved, usb_root=opts.get("usb_root"),
                                              iso_name=opts.get("usb_iso_name") or "")
        except Exception as exc:
            self.q.put(("build_error", "준비 실패: %s" % exc))
            return
        self.q.put(("log", "  준비 폴더: %s" % stage["stage"]))
        self.q.put(("percent", 45))
        result = core.copy_ventoy_stage_to_usb(stage["stage"], opts.get("usb_root"),
                                               progress=lambda name, total: self.q.put(
                                                   ("dl", "USB 에 복사 중… %s" % name)))
        self.q.put(("percent", 100))
        if result["errors"]:
            self.q.put(("build_error", "USB 복사 중 문제: " + "; ".join(result["errors"][:3])))
            return
        self.q.put(("ventoy_done", {"usb": opts.get("usb_root"), "files": result["copied"],
                                    "bytes": result["bytes"], "stage": str(stage["stage"])}))

    def on_ventoy_done(self, info):
        self.building = False
        try:
            self.b_build.state(["!disabled"])
        except Exception:
            pass
        self.pb["value"] = 100
        self.v_progress.set("완료: %s (파일 %d개 · %s)" % (info["usb"], len(info["files"]),
                                                          core.human_size(info["bytes"])))
        self.log("===== 완료! USB 에 %d개 파일(%s)을 넣었습니다" % (len(info["files"]),
                                                              core.human_size(info["bytes"])))
        self.log("  부팅: USB 로 부팅 → Ventoy 화면에서 ISO 선택 → [Boot in normal mode]")
        self.log("  설치 후 첫 로그온에 프로그램과 IP 설정이 저절로 됩니다.")
        self.log("  (첫 로그온이 끝날 때까지 USB 를 꽂아 두세요 — 설치 파일을 USB 에서 읽습니다)")
        try:
            if os.name == "nt" and info.get("usb"):
                os.startfile(str(info["usb"]))  # type: ignore[attr-defined]
        except Exception:
            pass
        messagebox.showinfo("Ventoy USB 완성",
                            "1분 컷 완료!\n\n%s\n파일 %d개 (%s)\n\n"
                            "이제 USB 로 부팅해 윈도우를 설치하면 됩니다.\n"
                            "Ventoy 화면에서 ISO 를 고르고 [Boot in normal mode]를 누르세요.\n\n"
                            "※ 윈도우 설치 뒤 첫 로그온이 끝날 때까지 USB 를 꽂아 두세요."
                            % (info["usb"], len(info["files"]), core.human_size(info["bytes"])))

    def _build_worker(self, opts, apps, bloat):
        resolved = self._resolve_downloads(apps)
        if resolved is None:
            return
        try:
            result = core.prepare_stage(opts, resolved, bloat)
        except Exception as exc:
            self.q.put(("build_error", "빌드 준비 실패: %s" % exc))
            return
        config = result["files"]["config"]
        self.q.put(("log", "빌드 준비 완료 — ISO 제작을 시작합니다"))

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
        messagebox.showerror("제작 실패", message)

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
                if os.name == "nt":
                    os.startfile(str(Path(info["path"]).parent))  # type: ignore[attr-defined]
            except Exception:
                pass
            messagebox.showinfo("ISO 완성", "커스텀 ISO 를 만들었습니다.\n\n%s\n\n폴더를 열었습니다. USB(16GB 이상)에 구우세요."
                                % info["path"])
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
                elif kind == "ventoy":
                    self.v_ventoy.set(payload)
                elif kind == "ventoy_ready":
                    self.on_ventoy_ready(payload)
                elif kind == "ventoy_done":
                    self.on_ventoy_done(payload)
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
                        "manual_ip", "ip_address", "subnet_mask", "gateway", "dns_primary", "dns_secondary",
                        "mode", "usb_root"):
                if key in o:
                    self.opts[key] = o[key]
            self.v_mode.set(self.opts.get("mode") or "ventoy")
            self.v_usb.set(self.opts.get("usb_root") or "")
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
        self.sync_download_vars()
        self._render_downloads()
        self.update_dl_summary()
        self._render_bloat()
        for pid, mode in (data.get("program_modes") or {}).items():
            if mode in core.INSTALL_MODES:
                self.prog_modes[pid] = mode
        for pid, arg in (data.get("program_args") or {}).items():
            self.prog_args[pid] = str(arg or "")
        self.v_preset.set(self.preset_files[0].stem if self.preset_files else "")
        self.on_mode_change()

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
            if not messagebox.askyesno("제작 중", "아직 만들고 있습니다. 그래도 닫을까요?\n"
                                                 "(닫으면 작업이 중간에 멈출 수 있습니다)"):
                return
        self.save_state()
        self.root.destroy()


def main():
    global FONT_NAME, F_BODY, F_BOLD, F_HEAD, F_STEP, F_SMALL, F_TINY, F_INPUT, F_GO, F_APP, F_GUIDE
    if relaunch_as_admin():
        return                        # 관리자 권한으로 다시 열었으니 이 창은 끝낸다
    root = tk.Tk()
    FONT_NAME = pick_font_family(root)
    F_BODY = (FONT_NAME, 12)
    F_BOLD = (FONT_NAME, 12, "bold")
    F_HEAD = (FONT_NAME, 13, "bold")
    F_STEP = (FONT_NAME, 13, "bold")
    F_SMALL = (FONT_NAME, 10)
    F_TINY = (FONT_NAME, 9)
    F_INPUT = (FONT_NAME, 12)
    F_GO = (FONT_NAME, 16, "bold")
    F_APP = (FONT_NAME, 18, "bold")
    F_GUIDE = (FONT_NAME, 12)
    try:
        root.geometry("1280x940")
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
