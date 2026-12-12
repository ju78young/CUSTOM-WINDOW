# -*- coding: utf-8 -*-
"""화면(대역 tkinter) 테스트 — 실제 창 없이 GUI 코드를 끝까지 실행한다.

이 환경에는 Tk 라이브러리가 없어 fake_tk 로 위젯 호출만 받아 준다.
목적
  1) 화면 구성 코드가 오류 없이 끝까지 도는지 (버튼·카드·후원 창 포함)
  2) 버튼 콜백이 실제로 값을 바꾸는지 (선택/해제/프리셋/요약/*파일 만들기*)
  3) 후원 영역·GitHub 베스트 카드가 화면에 실제로 만들어지는지
"""
import importlib.util
import json
import shutil
import sys
import tempfile
import unittest
import unittest.mock as mock
import xml.etree.ElementTree as ET
from importlib.machinery import SourceFileLoader
from pathlib import Path

TESTS = Path(__file__).resolve().parent
PKG = TESTS.parent
sys.path.insert(0, str(TESTS / "fake_tk"))
sys.path.insert(0, str(PKG))

import tkinter as tk  # noqa: E402  (가짜 모듈)
import tkinter.messagebox as mb  # noqa: E402
import tkinter.filedialog as fd  # noqa: E402
import tkinter.simpledialog as sd  # noqa: E402
import win_builder_core as core  # noqa: E402


def load_gui():
    loader = SourceFileLoader("win_builder_gui", str(PKG / "WinBuilder.pyw"))
    spec = importlib.util.spec_from_loader("win_builder_gui", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


gui = load_gui()


def labels_of(widget):
    """위젯 트리에서 글자만 모은다 (버튼/체크박스/라벨)."""
    out = []
    for child in widget.winfo_children():
        text = child.cget("text")
        if text:
            out.append(str(text))
        out.extend(labels_of(child))
    return out


class GuiTest(unittest.TestCase):
    def setUp(self):
        mb.CALLS.clear()
        mb.ANSWERS.update({"askokcancel": True, "askyesno": True})
        self.extra = Path(tempfile.mkdtemp())          # 실제 추가설치 폴더 대신 임시 폴더
        self._patch = mock.patch.object(gui.core, "extra_dir", lambda: self.extra)
        self._patch.start()
        self.root = tk.Tk()
        self.app = gui.WinBuilderApp(self.root)
        # 기본값은 Ventoy(추천) — ISO 쪽 기능을 시험하는 예전 시험은 ISO 방식으로 바꿔 둔다
        self.app.set_mode("iso")

    def tearDown(self):
        self._patch.stop()
        shutil.rmtree(self.extra, ignore_errors=True)
        for p in core.preset_dir().glob("테스트_*.json"):
            p.unlink(missing_ok=True)
        shutil.rmtree(PKG / core.STAGE_DIR_NAME, ignore_errors=True)
        (PKG / "테스트.iso").unlink(missing_ok=True)
        for name in ("테스트유틸-1.0.exe", "7z2606-x64.exe", "PowerToysSetup-1.0-x64.exe"):
            (core.extra_dir() / name).unlink(missing_ok=True)
        (PKG / "창설정.json").unlink(missing_ok=True)

    # ---------------------------------------------------------------- 구성
    def test_window_built(self):
        self.assertTrue(self.app.cb_iso)
        ids = [p["id"] for p in self.app.programs]
        for pid in ("sumatra", "obs", "whale", "winget:icloud"):
            self.assertIn(pid, ids)
        self.assertEqual(len(self.app.bloat_vars), len(core.BLOAT_ITEMS))
        self.assertEqual(len(self.app.dl_vars), len(core.DOWNLOADS))
        self.assertIn("예상 ISO", self.app.v_summary.get())
        self.assertIn("Jang Juyoung", self.root.title())

    def test_donate_area_in_window(self):
        """상단 후원 버튼과 오른쪽 후원 카드가 실제로 만들어졌는지"""
        self.assertEqual(self.app.b_donate.cget("text"), "♥ 후원하기")
        texts = labels_of(self.root)
        joined = " | ".join(texts)
        self.assertIn("♥ 제작자 후원", joined)
        self.assertIn("☕ Buy Me a Coffee", joined)
        self.assertIn("카카오페이 QR 보기", joined)
        self.assertIn("송금 링크 열기", joined)
        self.assertIn("후원하지 않아도 모든 기능을 그대로 씁니다.", joined)

    def test_donate_window_and_qr(self):
        win = self.app.show_donate()
        self.assertIsNotNone(win)
        self.assertIsNotNone(self.app._qr_image)        # QR 그림을 읽었다
        texts = " | ".join(labels_of(win))
        self.assertIn("카카오페이 송금 QR", texts)
        self.assertIn("Buy Me a Coffee", texts)

    def test_donate_opens_urls(self):
        opened = []
        self.app.open_url = lambda url: opened.append(url)
        self.app.show_qr()
        # 카드의 버튼 콜백을 직접 부른다
        self.app.open_url(core.DONATE_URLS["bmc"])
        self.app.open_url(core.DONATE_URLS["kakaopay"])
        self.assertIn("https://buymeacoffee.com/ju78young", opened)
        self.assertIn("https://qr.kakaopay.com/281006011000015568749138", opened)

    def test_github_card(self):
        """GitHub 베스트 카드에 8종이 체크박스로 있고, 저장소·트렌딩 버튼이 있다"""
        texts = " | ".join(labels_of(self.app.gh_body))
        for item in core.GITHUB_BEST:
            self.assertIn(item["name"], texts, item["id"])
        all_texts = " | ".join(labels_of(self.root))
        self.assertIn("GitHub 베스트 오픈소스", all_texts)
        self.assertIn("GitHub 인기 저장소(Trending) 보러가기", all_texts)
        self.assertIn("microsoft/PowerToys", all_texts)
        # 체크박스가 실제 프로그램 선택으로 이어진다
        self.assertIn("dl:powertoys", self.app.prog_vars)
        self.assertIn("winget:eartrumpet", self.app.prog_vars)


    def test_github_checkbox_follows_downloaded_file(self):
        """이미 내려받은 파일이 있으면 GitHub 카드 체크가 그 파일과 하나로 묶인다."""
        f = core.extra_dir() / "PowerToysSetup-1.0-x64.exe"
        f.write_bytes(b"MZ" + b"0" * 200)
        self.app.refresh_programs()
        item = core.find_github_item("powertoys")
        var = self.app._github_var(item)
        self.assertIs(var, self.app.prog_vars["file:" + f.name.lower()])
        var.set(True)
        self.assertIn("file:" + f.name.lower(), [a["id"] for a in self.app.selected_apps()])
        var.set(False)
        self.assertNotIn("file:" + f.name.lower(), [a["id"] for a in self.app.selected_apps()])
        self.assertIn("GitHub 베스트", self.app.v_summary.get())

    def test_github_select_all_and_none(self):
        self.app.set_github(True)
        for row in core.github_best_items():
            self.assertTrue(self.app.prog_vars[row["program_id"]].get(), row["id"])
        selected = [a["id"] for a in self.app.selected_apps()]
        self.assertIn("dl:powertoys", selected)
        self.assertIn("winget:nanazip", selected)
        self.app.set_github(False)
        selected = [a["id"] for a in self.app.selected_apps()]
        self.assertNotIn("dl:powertoys", selected)
        self.assertNotIn("winget:nanazip", selected)

    def test_github_trending_button(self):
        opened = []
        self.app.open_url = lambda url: opened.append(url)
        self.app.open_url(core.GITHUB_TRENDING)
        self.assertEqual(opened, ["https://github.com/trending"])

    def test_downloads_card_excludes_github(self):
        """일반 유틸 카드에는 GitHub 베스트가 중복으로 나오지 않는다"""
        texts = " | ".join(labels_of(self.app.dl_body))
        self.assertIn("7-Zip", texts)
        self.assertNotIn("Microsoft PowerToys", texts)
        # 그렇지만 선택 목록에는 둘 다 있다
        ids = {p["id"] for p in self.app.programs}
        self.assertIn("dl:powertoys", ids)
        self.assertIn("dl:7zip", ids)

    def test_default_selection(self):
        self.assertIn("winget:icloud", self.app.prog_vars)
        self.assertTrue(self.app.prog_vars["winget:icloud"].get())
        for b in core.BLOAT_ITEMS:
            self.assertEqual(self.app.bloat_vars[b["id"]].get(), bool(b["recommend"]), b["id"])

    def test_set_all_programs(self):
        self.app.set_all_programs(False)
        self.assertFalse(any(v.get() for v in self.app.prog_vars.values()))
        self.app.set_all_programs(True)
        self.assertTrue(all(v.get() for v in self.app.prog_vars.values()))

    def test_set_bloat_modes(self):
        self.app.set_bloat("all")
        self.assertTrue(all(v.get() for v in self.app.bloat_vars.values()))
        self.app.set_bloat("none")
        self.assertFalse(any(v.get() for v in self.app.bloat_vars.values()))
        self.app.set_bloat("recommend")
        self.assertEqual(sum(1 for v in self.app.bloat_vars.values() if v.get()),
                         sum(1 for b in core.BLOAT_ITEMS if b["recommend"]))

    def test_set_downloads_scoped_to_general(self):
        self.app.set_github(False)
        self.app.set_dl("none")
        self.assertFalse(any(v.get() for v in self.app.dl_vars.values()))
        self.app.set_dl("open")
        opens = [d for d in core.DOWNLOADS if d.get("open") and d.get("group") != "github"]
        self.assertEqual(sum(1 for v in self.app.dl_vars.values() if v.get()), len(opens))
        self.app.set_dl("all")
        for item in core.DOWNLOADS:
            if item.get("group") == "github":
                continue
            self.assertTrue(self.app.dl_vars[item["id"]].get(), item["id"])
        self.assertIn("선택", self.app.v_dl.get())

    # ---------------------------------------------------------------- 네트워크
    def test_network_card(self):
        """수동 IP 카드 — 체크박스와 다섯 칸, 기본은 꺼짐"""
        texts = " | ".join(labels_of(self.root))
        for word in ("네트워크 설정", "수동 IP 사용 (유선 랜)", "IP 주소", "서브넷 마스크",
                     "게이트웨이", "기본 DNS", "보조 DNS (선택)"):
            self.assertIn(word, texts, word)
        self.assertFalse(self.app.v_manual_ip.get())
        self.assertIn("자동 IP(DHCP)", self.app.v_summary.get())
        self.assertEqual(len(self.app.net_entries), 5)

    def test_network_toggle_and_summary(self):
        self.app.v_manual_ip.set(True)
        self.app.v_ip.set("192.168.0.10")
        self.app.v_gateway.set("192.168.0.1")
        self.app.on_manual_ip_toggle()
        self.assertIn("수동 IP 192.168.0.10", self.app.v_summary.get())

    def test_network_invalid_blocks_build(self):
        self._make_iso()
        self.app.v_manual_ip.set(True)
        self.app.v_ip.set("192.168.0.10")
        self.app.v_gateway.set("10.0.0.1")
        mb.CALLS.clear()
        self.assertIsNone(self.app.gather_options())
        kinds = [c[0] for c in mb.CALLS]
        self.assertIn("showwarning", kinds)

    def test_network_goes_into_network_ini(self):
        self._make_iso()
        self.app.v_manual_ip.set(True)
        self.app.v_ip.set("192.168.0.10")
        self.app.v_gateway.set("192.168.0.1")
        self.app.v_dns1.set("168.126.63.1")
        self.app.make_files_only()
        stage = PKG / core.STAGE_DIR_NAME
        ini = (stage / "Setup" / "network.ini").read_text(encoding="utf-8")
        self.assertIn("ENABLED=1", ini)
        self.assertIn("IP=192.168.0.10", ini)
        self.assertIn("GATEWAY=192.168.0.1", ini)
        self.assertTrue((stage / "Setup" / "set_network.ps1").is_file())
        self.assertTrue((stage / core.NETWORK_INI_SAMPLE_NAME).is_file())
        xml = (stage / "autounattend.xml").read_text(encoding="utf-8")
        self.assertLess(xml.index("set_network.ps1"), xml.index("install_apps.ps1"))

    # ---------------------------------------------------------------- 설치 방식
    def test_program_mode_change(self):
        pid = "winget:icloud"
        self.assertIn(pid, self.app.prog_mode_vars)
        self.assertEqual(self.app.program_mode(pid), "auto")
        self.app.prog_mode_vars[pid].set("직접 설치")
        self.app.set_program_mode(pid)
        self.assertEqual(self.app.prog_modes[pid], "manual")
        chosen = [a for a in self.app.selected_apps() if a["id"] == pid]
        self.assertEqual(chosen[0]["mode"], "manual")

    def test_program_args_edit(self):
        pid = "winget:icloud"
        self.app.prog_arg_vars[pid].set("/Q")
        self.app.on_program_args_changed(pid)
        self.assertEqual(self.app.prog_args[pid], "/Q")

    def test_preset_keeps_network_and_modes(self):
        pid = "winget:icloud"
        self.app.prog_mode_vars[pid].set("직접 설치")
        self.app.set_program_mode(pid)
        self.app.prog_arg_vars[pid].set("/Q")
        self.app.on_program_args_changed(pid)
        self.app.v_manual_ip.set(True)
        self.app.v_ip.set("192.168.0.12")
        self.app.v_gateway.set("192.168.0.1")
        sd.ANSWER["value"] = "테스트_모드프리셋"
        self.app.save_current_preset()

        self.app.prog_mode_vars[pid].set("자동 설치")
        self.app.set_program_mode(pid)
        self.app.v_manual_ip.set(False)
        self.app.v_ip.set("")
        self.app.refresh_presets()
        self.app.v_preset.set("테스트_모드프리셋")
        self.app.on_preset_pick()
        self.assertEqual(self.app.prog_modes[pid], "manual")
        self.assertEqual(self.app.prog_args[pid], "/Q")
        self.assertTrue(self.app.v_manual_ip.get())
        self.assertEqual(self.app.v_ip.get(), "192.168.0.12")

    # ---------------------------------------------------------------- ISO
    def _make_iso(self):
        iso = PKG / "테스트.iso"
        iso.write_bytes(b"0" * 4096)
        self.app.isos.append({"path": str(iso), "name": iso.name, "size": 4096, "kind": "win11"})
        self.app.v_iso.set(str(iso))
        self.app.on_iso_pick()
        return iso

    def test_iso_pick_and_options(self):
        self._make_iso()
        self.assertIn("Windows 11", self.app.v_iso_info.get())
        got = self.app.gather_options()
        self.assertIsNotNone(got)
        opts, apps, bloat = got
        self.assertEqual(opts["source_iso"], str(PKG / "테스트.iso"))
        self.assertTrue(opts["iso_name"].endswith(".iso"))
        self.assertTrue(apps)
        self.assertTrue(bloat)

    def test_make_files_only(self):
        self._make_iso()
        self.app.make_files_only()
        stage = PKG / core.STAGE_DIR_NAME
        self.assertTrue((stage / "autounattend.xml").exists())
        self.assertTrue((stage / "Setup" / "install_apps.ps1").exists())
        self.assertTrue((stage / "Setup" / "remove_bloat.ps1").exists())
        self.assertTrue((stage / "build_config.ini").exists())
        xml = (stage / "autounattend.xml").read_text(encoding="utf-8")
        ET.fromstring(xml.replace("__IMAGE_INDEX__", "6"))
        self.assertTrue(any(c[0] == "showinfo" for c in mb.CALLS))

    def test_build_blocked_without_windows(self):
        self._make_iso()
        self.app.start_build()
        kinds = [c[0] for c in mb.CALLS]
        self.assertIn("showerror", kinds)
        self.assertFalse(self.app.building)

    # ---------------------------------------------------------------- 프리셋
    def test_preset_save_and_load(self):
        self.app.set_bloat("none")
        self.app.v_edition.set("Home")
        sd.ANSWER["value"] = "테스트_프리셋"
        self.app.save_current_preset()
        path = core.preset_dir() / "테스트_프리셋.json"
        self.assertTrue(path.exists())
        self.app.set_bloat("all")
        self.app.refresh_presets()
        self.app.v_preset.set("테스트_프리셋")
        self.app.on_preset_pick()
        self.assertEqual(self.app.v_edition.get(), "Home")
        self.assertFalse(any(v.get() for v in self.app.bloat_vars.values()))

    def test_package_presets_load(self):
        names = [p.stem for p in core.preset_paths()]
        self.assertIn("사무용_추천", names)
        self.app.refresh_presets()
        self.app.v_preset.set("사무용_추천")
        self.app.on_preset_pick()
        self.assertEqual(self.app.v_edition.get(), "Pro")

    # ---------------------------------------------------------------- 다운로드 결과
    def test_downloads_done_checks_program(self):
        f = core.extra_dir() / "테스트유틸-1.0.exe"
        f.write_bytes(b"MZ" + b"0" * 100)
        self.app.refresh_programs()
        self.app.on_downloads_done([f.name], [])
        pid = "file:" + f.name.lower()
        self.assertIn(pid, self.app.prog_vars)
        self.assertTrue(self.app.prog_vars[pid].get())
        self.assertIn("내려받기 완료", self.app.v_dl.get())

    def test_build_worker_uses_only_checked(self):
        """[ISO 제작] 경로에서 체크한 것만 내려받고 스크립트·목록에 반영되는지"""
        f = core.extra_dir() / "7z2606-x64.exe"
        calls = []

        def fake_download(item, target_dir=None, progress=None):
            calls.append(item["id"])
            f.write_bytes(b"MZ" + b"0" * 2000)
            return {"path": str(f), "filename": f.name, "size": f.stat().st_size, "version": "t"}

        self.app.set_all_programs(False)
        iso = self._make_iso()
        self.app.prog_vars["dl:7zip"].set(True)
        apps = self.app.selected_apps()
        bloat = [b for b in self.app.bloat_items if b["id"] == "onedrive"]

        with mock.patch.object(gui.core, "download_utility", fake_download), \
                mock.patch.object(gui.subprocess, "Popen", side_effect=OSError("테스트")):
            self.app._build_worker(dict(self.app.opts, iso_kind="win11", source_iso=str(iso)),
                                   apps, bloat)

        self.assertEqual(calls, ["7zip"])
        stage = PKG / core.STAGE_DIR_NAME
        install_ps = (stage / "Setup" / "install_apps.ps1").read_text(encoding="utf-8-sig")
        bloat_ps = (stage / "Setup" / "remove_bloat.ps1").read_text(encoding="utf-8-sig")
        manifest = json.loads((stage / "apps_manifest.json").read_text(encoding="utf-8"))
        self.assertIn("7-Zip", install_ps)
        self.assertNotIn("OBS", install_ps)
        self.assertNotIn("PowerToys", install_ps)
        self.assertIn("OneDrive", bloat_ps)
        self.assertNotIn("Xbox", bloat_ps)
        self.assertEqual([a["name"] for a in manifest["apps"]], ["7-Zip"])

    def test_build_falls_back_to_winget_when_download_fails(self):
        """GitHub 내려받기가 실패해도 winget 설치로 넘어가 ISO 제작은 계속된다."""
        iso = self._make_iso()
        self.app.set_all_programs(False)
        self.app.prog_vars["dl:powertoys"].set(True)
        apps = self.app.selected_apps()
        bloat = [b for b in self.app.bloat_items if b["id"] == "onedrive"]

        def boom(item, target_dir=None, progress=None):
            raise RuntimeError("HTTP Error 403: rate limit exceeded")

        with mock.patch.object(gui.core, "download_utility", boom), \
                mock.patch.object(gui.subprocess, "Popen", side_effect=OSError("테스트")):
            self.app._build_worker(dict(self.app.opts, iso_kind="win11", source_iso=str(iso)),
                                   apps, bloat)

        stage = PKG / core.STAGE_DIR_NAME
        self.assertTrue((stage / "Setup" / "install_apps.ps1").exists())
        ps = (stage / "Setup" / "install_apps.ps1").read_text(encoding="utf-8-sig")
        self.assertIn("Invoke-WingetInstall", ps)
        self.assertIn("Microsoft.PowerToys", ps)
        self.app.pump()                     # 작업 스레드가 넣은 메시지를 화면으로 옮긴다
        self.assertIn("winget", self.app.logbox.get("1.0", "end"))

    def test_start_build_logs_summary(self):
        """예전 버그(정의되지 않은 config 를 찍다 멈춤)가 다시 생기지 않는지"""
        self._make_iso()
        with mock.patch.object(gui.os, "name", "nt"), \
                mock.patch.object(gui.core, "is_admin", return_value=True), \
                mock.patch.object(gui.core, "download_utilities", lambda *a, **k: {}), \
                mock.patch.object(gui.subprocess, "Popen", side_effect=OSError("테스트")):
            self.app.start_build()
            for _ in range(50):
                self.app.pump()
        self.assertIn("ISO 제작 준비 완료", self.app.logbox.get("1.0", "end"))


class ElevateTest(unittest.TestCase):
    """관리자 권한으로 다시 열기 — 윈도우 밖에서는 절대 건드리지 않는다."""

    class FakeShell32:
        def __init__(self, admin=False, rc=42):
            self.admin = admin
            self.rc = rc
            self.calls = []

        def IsUserAnAdmin(self):
            return self.admin

        def ShellExecuteW(self, *args):
            self.calls.append(args)
            return self.rc

    def _with_shell32(self, shell32, platform, argv=("WinBuilder.pyw",)):
        fake_ctypes = mock.MagicMock()
        fake_ctypes.windll.shell32 = shell32
        with mock.patch.object(gui.sys, "platform", platform), \
                mock.patch.object(gui.sys, "argv", list(argv)), \
                mock.patch.dict(sys.modules, {"ctypes": fake_ctypes}):
            return gui.relaunch_as_admin()

    def test_does_nothing_off_windows(self):
        sh = self.FakeShell32()
        self.assertFalse(self._with_shell32(sh, "linux"))
        self.assertEqual(sh.calls, [])

    def test_skips_when_already_admin(self):
        sh = self.FakeShell32(admin=True)
        self.assertFalse(self._with_shell32(sh, "win32"))
        self.assertEqual(sh.calls, [])

    def test_relaunches_with_runas(self):
        sh = self.FakeShell32(admin=False, rc=42)
        self.assertTrue(self._with_shell32(sh, "win32"))
        self.assertEqual(len(sh.calls), 1)
        args = sh.calls[0]
        self.assertEqual(args[1], "runas")
        self.assertIn("WinBuilder.pyw", args[3])

    def test_stays_open_when_user_declines_uac(self):
        sh = self.FakeShell32(admin=False, rc=5)      # 사용자가 [아니오]
        self.assertFalse(self._with_shell32(sh, "win32"))
        self.assertEqual(len(sh.calls), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
