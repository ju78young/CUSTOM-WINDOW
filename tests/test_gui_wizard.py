# -*- coding: utf-8 -*-
"""v1.2.0 화면 시험 — 4단계 마법사·USB 자동 점검·추천 선택·Ventoy 1분컷.

진짜 창 없이 대역(fake tkinter)으로 화면 코드를 끝까지 돌린다.
"""
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
import unittest.mock as mock
from importlib.machinery import SourceFileLoader
from pathlib import Path

TESTS = Path(__file__).resolve().parent
PKG = TESTS.parent
sys.path.insert(0, str(TESTS / "fake_tk"))
sys.path.insert(0, str(PKG))

import tkinter as tk  # noqa: E402  (가짜 모듈)
import tkinter.messagebox as mb  # noqa: E402
import win_builder_core as core  # noqa: E402


def load_gui():
    loader = SourceFileLoader("win_builder_gui_wizard", str(PKG / "WinBuilder.pyw"))
    spec = importlib.util.spec_from_loader("win_builder_gui_wizard", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


gui = load_gui()


def labels_of(widget):
    out = []
    for child in widget.winfo_children():
        text = child.cget("text")
        if text:
            out.append(str(text))
        out.extend(labels_of(child))
    return out


class WizardTest(unittest.TestCase):
    def setUp(self):
        mb.CALLS.clear()
        mb.ANSWERS.update({"askokcancel": True, "askyesno": True})
        self.tmp = Path(tempfile.mkdtemp())
        self.usb = self.tmp / "usb"
        self.usb.mkdir()
        self.extra = self.tmp / "extra"              # 실제 추가설치 폴더 대신 임시 폴더
        self.extra.mkdir()
        self._patch = mock.patch.object(gui.core, "extra_dir", lambda: self.extra)
        self._patch.start()
        self.root = tk.Tk()
        self.app = gui.WinBuilderApp(self.root)

    def tearDown(self):
        self._patch.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)
        shutil.rmtree(PKG / core.STAGE_DIR_NAME, ignore_errors=True)
        shutil.rmtree(PKG / "Ventoy준비", ignore_errors=True)
        (PKG / "창설정.json").unlink(missing_ok=True)
        for f in self.extra.glob("FakeSetup-*.exe"):
            f.unlink(missing_ok=True)
        for f in self.extra.glob("테스트유틸-*.exe"):
            f.unlink(missing_ok=True)

    # ------------------------------------------------------------ 단계 이동
    def test_step_bar_and_buttons(self):
        self.assertEqual(len(self.app.step_buttons), 4)
        texts = [b.cget("text") for b in self.app.step_buttons]
        for idx, title in enumerate(gui.STEP_TITLES):
            self.assertEqual(texts[idx], title)
        self.assertEqual(self.app.step, 1)
        self.assertIn("disabled", self.app.b_prev.state())
        self.app.goto_step(4)
        self.assertEqual(self.app.step, 4)
        self.assertIn("disabled", self.app.b_next.state())
        self.app.prev_step()
        self.assertEqual(self.app.step, 3)

    def test_each_step_has_guide(self):
        for n in (1, 2, 3, 4):
            texts = " | ".join(labels_of(self.app.steps[n]))
            self.assertIn("지금 할 일", texts, n)

    def test_guide_texts_match_steps(self):
        self.assertIn("Ventoy", gui.GUIDE_1)
        self.assertIn("추천 필수 유틸", gui.GUIDE_2)
        self.assertIn("수동 IP", gui.GUIDE_3)
        self.assertIn("제작 시작", gui.GUIDE_4)

    def test_mode_switch_shows_panel(self):
        self.app.set_mode("ventoy")
        self.assertTrue(self.app.ventoy_panel._packed)
        self.app.set_mode("iso")
        self.assertFalse(self.app.ventoy_panel._packed)
        self.assertTrue(self.app.iso_panel._packed)
        self.assertEqual(self.app.opts["mode"], "iso")

    # ------------------------------------------------------------ 1단계: USB 점검
    def _ready_usb(self):
        (self.usb / "ventoy").mkdir(exist_ok=True)
        (self.usb / "Windows11_ko-kr.iso").write_bytes(b"0" * 5000)
        return self.usb

    def test_usb_check_empty(self):
        self.app.set_mode("ventoy")
        self.app.v_usb.set(str(self.usb))
        self.app.check_usb()
        self.assertIn("☐", self.app.v_usb_check1.get())
        self.assertIn("☐", self.app.v_usb_check2.get())
        ok, message = self.app.step_ready(1)
        self.assertFalse(ok)
        self.assertIn("ISO", message)

    def test_usb_check_ready(self):
        root = self._ready_usb()
        self.app.set_mode("ventoy")
        self.app.v_usb.set(str(root))
        self.app.check_usb()
        self.assertIn("☑", self.app.v_usb_check1.get())
        self.assertIn("☑", self.app.v_usb_check2.get())
        self.assertIn("준비 끝", self.app.v_usb_check3.get())
        self.assertEqual(self.app.v_usb_iso.get(), "Windows11_ko-kr.iso")
        ok, _ = self.app.step_ready(1)
        self.assertTrue(ok)

    def test_next_step_blocks_until_usb_ready(self):
        self.app.set_mode("ventoy")
        self.app.v_usb.set(str(self.usb))
        self.app.check_usb()
        mb.CALLS.clear()
        self.app.next_step()
        self.assertEqual(self.app.step, 1)
        self.assertIn("showwarning", [c[0] for c in mb.CALLS])

        (self.usb / "ventoy").mkdir()
        (self.usb / "Windows11.iso").write_bytes(b"0" * 100)
        self.app.check_usb()
        self.app.next_step()
        self.assertEqual(self.app.step, 2)

    def test_ventoy_guide_has_three_steps(self):
        texts = " | ".join(labels_of(self.app.ventoy_panel))
        self.assertIn("Ventoy2Disk.exe 실행", texts)
        self.assertIn("Boot in normal mode", texts)
        self.assertIn("Ventoy 공식 최신판 받아서 실행", texts)
        self.assertIn("윈도우 11 ISO 받기", texts)

    # ------------------------------------------------------------ 2단계: 추천
    def test_recommended_button_selects_open_source_only(self):
        self.app.set_all_programs(False)
        self.app.recommended_select()
        chosen = [a for a in self.app.selected_apps()]
        names = {a["name"] for a in chosen}
        for want in ("ONLYOFFICE Desktop Editors", "Notepad++", "VLC 미디어 플레이어",
                     "ImageGlass", "7-Zip", "Microsoft PowerToys", "LocalSend"):
            self.assertIn(want, names)
        for bad in ("팟플레이어 64비트", "Everything", "Google Drive"):
            self.assertNotIn(bad, names)
        self.assertEqual(self.app.v_conflict.get(), "")

    def test_recommended_is_seven_items(self):
        self.app.recommended_select()
        self.assertEqual(len(self.app.selected_apps()), len(core.RECOMMENDED_IDS))

    def test_conflict_warning_shows_and_clears(self):
        self.app.set_all_programs(False)
        self.app.prog_vars["dl:7zip"].set(True)
        self.app.prog_vars["winget:nanazip"].set(True)
        self.assertIn("NanaZip", self.app.v_conflict.get())
        self.assertIn("7-Zip", self.app.v_conflict.get())
        self.app.recommended_select()
        self.assertEqual(self.app.v_conflict.get(), "")

    def test_programs_grouped_by_category(self):
        texts = " | ".join(labels_of(self.app.prog_body))
        for cat in ("문서·오피스", "미디어", "사진 편집", "최적화·유틸"):
            self.assertIn(cat, texts, cat)
        self.assertIn("PDF Arranger", texts)
        self.assertIn("LibreOffice", texts)
        self.assertIn("GIMP", texts)
        self.assertIn("BleachBit", texts)

    def test_open_source_badges(self):
        texts = " | ".join(labels_of(self.app.prog_body))
        self.assertIn("오픈소스", texts)
        self.assertIn("프리웨어", texts)     # 팟플레이어·Everything 은 프리웨어로 표시

    def test_folder_status_marked(self):
        """폴더에 이미 있는 앱은 ‘이미 있음’으로 보이고, 목록에 두 번 나오지 않는다"""
        f = self.extra / "7z2606-x64.exe"
        f.write_bytes(b"MZ" + b"0" * 100)
        try:
            self.app.refresh_programs()
            prog_texts = " | ".join(labels_of(self.app.prog_body))
            dl_texts = " | ".join(labels_of(self.app.dl_body))
            self.assertIn("추가설치 폴더에 이미 있음", prog_texts)
            self.assertIn("이미 있음", dl_texts)
            # 같은 앱이 내려받기 목록(dl:7zip)과 파일 목록에 두 번 나오지 않는다
            self.assertNotIn("dl:7zip", self.app.prog_vars)
            self.assertIn("file:7z2606-x64.exe", self.app.prog_vars)
        finally:
            f.unlink(missing_ok=True)

    def test_recommended_picks_file_already_present(self):
        f = self.extra / "vlc-3.0.21-win64.exe"
        f.write_bytes(b"MZ" + b"0" * 100)
        try:
            self.app.refresh_programs()
            self.app.set_all_programs(False)
            self.app.recommended_select()
            ids = [a["id"] for a in self.app.selected_apps()]
            self.assertIn("file:vlc-3.0.21-win64.exe", ids)
            self.assertNotIn("dl:vlc", ids)
        finally:
            f.unlink(missing_ok=True)

    # ------------------------------------------------------------ 4단계: 제작
    def _wait(self, seconds=8):
        deadline = time.time() + seconds
        while time.time() < deadline:
            self.app.pump()
            if not self.app.building:
                return True
            time.sleep(0.05)
        return False

    def test_ventoy_build_end_to_end(self):
        """1분컷: USB 에 autounattend·Setup·ExtraApps·ventoy.json 이 들어간다"""
        root = self._ready_usb()
        payload = self.extra / "FakeSetup-1.0.exe"
        payload.write_bytes(b"MZ" + b"0" * 3000)
        try:
            self.app.refresh_programs()
            self.app.set_mode("ventoy")
            self.app.v_usb.set(str(root))
            self.app.check_usb()
            self.app.set_all_programs(False)
            self.app.prog_vars["file:fakesetup-1.0.exe"].set(True)
            self.app.start_build()
            self.assertTrue(self._wait(), "1분컷이 끝나지 않았습니다")
            self.assertTrue((root / "autounattend.xml").is_file())
            self.assertTrue((root / "Setup" / "install_apps.ps1").is_file())
            self.assertTrue((root / "Setup" / "bootstrap.ps1").is_file())
            self.assertTrue((root / "ExtraApps" / "FakeSetup-1.0.exe").is_file())
            self.assertTrue((root / "ventoy" / "ventoy.json").is_file())
            self.assertTrue((root / "network.ini").is_file())
            data = json.loads((root / "ventoy" / "ventoy.json").read_text(encoding="utf-8"))
            self.assertEqual(data["auto_install"][0]["image"], "/Windows11_ko-kr.iso")
            xml = (root / "autounattend.xml").read_text(encoding="utf-8")
            self.assertIn("bootstrap.ps1", xml)
            log = self.app.logbox.get("1.0", "end")
            self.assertIn("완료", log)
            self.assertIn("Boot in normal mode", log)
        finally:
            payload.unlink(missing_ok=True)

    def test_ventoy_build_keeps_existing_usb_files(self):
        root = self._ready_usb()
        (root / "ventoy" / "theme").mkdir()
        (root / "ventoy" / "theme" / "keep.txt").write_text("keep", encoding="utf-8")
        self.app.set_mode("ventoy")
        self.app.v_usb.set(str(root))
        self.app.check_usb()
        self.app.set_all_programs(False)
        self.app.start_build()
        self.assertTrue(self._wait())
        self.assertTrue((root / "ventoy" / "theme" / "keep.txt").is_file())

    def test_summary_shows_usb_amount_in_ventoy_mode(self):
        self.app.set_mode("ventoy")
        self.assertIn("USB 에 넣을 양", self.app.v_summary.get())
        self.app.set_mode("iso")
        self.assertIn("예상 ISO", self.app.v_summary.get())

    def test_iso_mode_still_needs_source(self):
        self.app.set_mode("iso")
        self.app.v_iso.set("")
        mb.CALLS.clear()
        self.assertIsNone(self.app.gather_options())
        self.assertIn("showwarning", [c[0] for c in mb.CALLS])


if __name__ == "__main__":
    unittest.main(verbosity=2)
