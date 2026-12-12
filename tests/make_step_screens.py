# -*- coding: utf-8 -*-
"""Xvfb 에서 4단계 화면을 실제로 띄워 스크린샷을 저장하고, 글자 잘림·겹침을 점검한다.

  xvfb 스크린(1280x1000)에서 창을 (0,0) 에 놓고 Xvfb 의 framebuffer(-fbdir)를 읽어 PNG 로 저장.
  · 결과: screenshots/step1.png … step4.png
  · 점검: 글자가 칸보다 커서 잘리는 위젯이 있는지 (winfo_reqwidth > winfo_width)
          위젯 오른쪽 끝이 부모 칸을 넘어가는지
"""
from __future__ import annotations

import ctypes
import ctypes.util
import json
import os
import struct
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PKG = HERE.parent
OUT = Path(os.environ.get("SHOT_DIR") or (PKG / "screenshots"))
FB = Path(os.environ.get("FB_DIR") or "/tmp/fb")

sys.path.insert(0, str(PKG))
sys.path.insert(0, str(HERE))

from PIL import Image  # noqa: E402

import tkinter as tk  # noqa: E402


def load_gui():
    from importlib.machinery import SourceFileLoader
    import importlib.util
    loader = SourceFileLoader("win_builder_gui_shots", str(PKG / "WinBuilder.pyw"))
    spec = importlib.util.spec_from_loader("win_builder_gui_shots", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


class _XImage(ctypes.Structure):
    _fields_ = [
        ("width", ctypes.c_int), ("height", ctypes.c_int),
        ("xoffset", ctypes.c_int), ("format", ctypes.c_int),
        ("data", ctypes.c_void_p),
        ("byte_order", ctypes.c_int), ("bitmap_unit", ctypes.c_int),
        ("bitmap_bit_order", ctypes.c_int), ("bitmap_pad", ctypes.c_int),
        ("depth", ctypes.c_int), ("bytes_per_line", ctypes.c_int),
        ("bits_per_pixel", ctypes.c_int), ("red_mask", ctypes.c_ulong),
        ("green_mask", ctypes.c_ulong), ("blue_mask", ctypes.c_ulong),
        ("obdata", ctypes.c_void_p),
    ]


def _x11():
    path = os.environ.get("X11_LIB") or ctypes.util.find_library("X11") or "libX11.so.6"
    lib = ctypes.CDLL(path)
    lib.XOpenDisplay.restype = ctypes.c_void_p
    lib.XOpenDisplay.argtypes = [ctypes.c_char_p]
    lib.XRootWindow.restype = ctypes.c_ulong
    lib.XRootWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
    lib.XGetImage.restype = ctypes.POINTER(_XImage)
    lib.XGetImage.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_int,
                              ctypes.c_uint, ctypes.c_uint, ctypes.c_ulong, ctypes.c_int]
    return lib


def grab_screen(width: int, height: int) -> Image.Image:
    """X 화면을 그대로 읽어 PIL 이미지로 (libX11 XGetImage)"""
    lib = _x11()
    display = lib.XOpenDisplay(os.environ.get("DISPLAY", ":99").encode())
    if not display:
        raise RuntimeError("X 화면을 열지 못했습니다")
    root = lib.XRootWindow(display, 0)
    img = lib.XGetImage(display, root, 0, 0, width, height, 0xFFFFFFFFFFFFFFFF, 2)
    if not img:
        raise RuntimeError("화면을 읽지 못했습니다")
    im = img.contents
    buf = ctypes.string_at(im.data, im.bytes_per_line * im.height)
    rawmode = "BGRX" if im.byte_order == 0 else "XRGB"
    return Image.frombytes("RGB", (im.width, im.height), buf, "raw", rawmode, im.bytes_per_line)


def crop_window(img: Image.Image, w: int, h: int) -> Image.Image:
    return img.crop((0, 0, min(w, img.width), min(h, img.height)))


def walk(widget, out):
    try:
        out.append(widget)
        for child in widget.winfo_children():
            walk(child, out)
    except Exception:
        pass


def clipping_report(root) -> dict:
    """글자가 잘리거나 칸을 넘는 위젯 찾기"""
    widgets = []
    walk(root, widgets)
    clipped, overflow = [], []
    for w in widgets:
        try:
            if not w.winfo_ismapped():
                continue
            text = ""
            try:
                text = str(w.cget("text") or "")
            except Exception:
                text = ""
            rw, rh = w.winfo_reqwidth(), w.winfo_reqheight()
            aw, ah = w.winfo_width(), w.winfo_height()
            if text and (rw > aw + 1 or rh > ah + 1):
                clipped.append({"class": w.winfo_class(), "text": text[:60],
                                "req": [rw, rh], "actual": [aw, ah]})
            parent = w.master
            if parent is not None and hasattr(parent, "winfo_width"):
                pw = parent.winfo_width()
                if pw > 1 and w.winfo_x() + aw > pw + 1:
                    overflow.append({"class": w.winfo_class(), "text": text[:60],
                                     "right": w.winfo_x() + aw, "parent_width": pw})
        except Exception:
            continue
    return {"clipped": clipped, "overflow": overflow, "widgets": len(widgets)}


def main():
    gui = load_gui()
    OUT.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp())
    usb = tmp / "USB"
    (usb / "ventoy").mkdir(parents=True)
    (usb / "Windows11_23H2_ko-kr.iso").write_bytes(b"0" * (5 * 1024 * 1024))
    extra = tmp / "extra"
    extra.mkdir()
    (extra / "7z2606-x64.exe").write_bytes(b"MZ" + b"0" * 2000)

    gui.core.extra_dir = lambda: extra          # 실제 폴더 대신 임시 폴더
    root = tk.Tk()
    gui.FONT_NAME = gui.pick_font_family(root)
    for name, size, style in (("F_BODY", 12, ""), ("F_BOLD", 12, "bold"), ("F_HEAD", 13, "bold"),
                              ("F_STEP", 13, "bold"), ("F_SMALL", 10, ""), ("F_TINY", 9, ""),
                              ("F_INPUT", 12, ""), ("F_GO", 16, "bold"), ("F_APP", 19, "bold"),
                              ("F_GUIDE", 12, "")):
        setattr(gui, name, (gui.FONT_NAME, size, style) if style else (gui.FONT_NAME, size))
    root.geometry("1280x1000+0+0")
    app = gui.WinBuilderApp(root)

    # 1단계: USB 점검 결과를 실제처럼 보여 준다
    app.set_mode("ventoy")
    app.v_usb.set(str(usb))
    app.check_usb()
    app.refresh_programs()

    report = {}
    for step in (1, 2, 3, 4):
        app.show_step(step)
        if step == 4:
            app.recommended_select()
        root.update_idletasks()
        root.update()
        time.sleep(0.4)
        root.update()
        img = grab_screen(root.winfo_width(), root.winfo_height())
        shot = crop_window(img, root.winfo_width(), root.winfo_height())
        shot.save(OUT / ("step%d.png" % step))
        report["step%d" % step] = clipping_report(root)
        print("STEP %d · %dx%d · clipped=%d overflow=%d" % (
            step, root.winfo_width(), root.winfo_height(),
            len(report["step%d" % step]["clipped"]), len(report["step%d" % step]["overflow"])))

    # Ventoy 점검 전(⬜) 화면도 한 장
    app.show_step(1)
    empty = tmp / "EMPTY"
    empty.mkdir()
    app.v_usb.set(str(empty))
    app.check_usb()
    root.update()
    time.sleep(0.3)
    img = grab_screen(root.winfo_width(), root.winfo_height())
    shot = crop_window(img, root.winfo_width(), root.winfo_height())
    shot.save(OUT / "step1_empty.png")
    report["step1_empty"] = clipping_report(root)
    print("STEP 1(empty) clipped=%d overflow=%d" % (
        len(report["step1_empty"]["clipped"]), len(report["step1_empty"]["overflow"])))

    (OUT / "layout_check.json").write_text(json.dumps(report, ensure_ascii=False, indent=2),
                                           encoding="utf-8")
    total_clipped = sum(len(v["clipped"]) for v in report.values())
    total_overflow = sum(len(v["overflow"]) for v in report.values())
    print("TOTAL clipped=%d overflow=%d" % (total_clipped, total_overflow))
    for key, val in report.items():
        for row in val["clipped"][:5]:
            print("  clipped", key, row)
        for row in val["overflow"][:5]:
            print("  overflow", key, row)
    root.destroy()
    return 0 if total_clipped == 0 and total_overflow == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
