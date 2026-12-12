# -*- coding: utf-8 -*-
"""v1.2.0 새 기능 시험 — 프로그램 분류·추천(오픈소스만)·중복 방지·Ventoy 1분컷·병렬 내려받기.

이 시험은 인터넷 없이도 돈다 (실제 주소 확인은 test_online.py --online).
"""
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

TESTS = Path(__file__).resolve().parent
PKG = TESTS.parent
sys.path.insert(0, str(PKG))

import win_builder_core as core  # noqa: E402


class CatalogTest(unittest.TestCase):
    """프로그램 목록 — 분류·역할·오픈소스 표시"""

    def test_every_item_has_category(self):
        for item in core.DOWNLOADS:
            self.assertIn(item.get("category"), core.CATEGORY_ORDER, item["id"])
            self.assertTrue(item.get("role"), item["id"])
        for item in core.GITHUB_BEST:
            self.assertIn(core.PROGRAM_META.get(item["id"], ("",))[0], core.CATEGORY_ORDER, item["id"])

    def test_new_open_source_programs_present(self):
        want = {
            "libreoffice": "문서·오피스",
            "pdfarranger": "문서·오피스",
            "pdfsam": "문서·오피스",
            "gimp": "사진 편집",
            "pinta": "사진 편집",
            "bleachbit": "최적화·유틸",
        }
        for did, category in want.items():
            item = core.catalog_item(did)
            self.assertIsNotNone(item, did)
            self.assertTrue(item.get("open"), did)          # 오픈소스만
            self.assertEqual(item.get("category"), category, did)
            self.assertTrue(str(item.get("args") or "").strip(), did)   # 무인 설치 옵션
            self.assertTrue(item.get("glob"), did)
            self.assertTrue(item.get("desc"), did)
            self.assertIn("src", item)

    def test_category_hints_cover_all(self):
        for name in core.CATEGORY_ORDER:
            self.assertIn(name, core.CATEGORY_HINTS)

    def test_items_with_src_type_known(self):
        known = {"github", "static", "html", "libreoffice"}
        for item in core.DOWNLOADS:
            self.assertIn(item["src"]["type"], known, item["id"])

    def test_licenses_file_mentions_new_programs(self):
        text = (PKG / "THIRD_PARTY_LICENSES.txt").read_text(encoding="utf-8")
        for name in ("LibreOffice", "GIMP", "Pinta", "BleachBit", "PDF Arranger", "Ventoy"):
            self.assertIn(name, text, name)

    def test_build_speed_options(self):
        ps = (PKG / "_build_iso.ps1").read_text(encoding="utf-8-sig")
        self.assertIn("/MT:16", ps)
        self.assertNotIn("'-o'", ps)                      # oscdimg 중복 검사 옵션 제거


class RecommendedTest(unittest.TestCase):
    """⭐ 추천 필수 유틸 — 전부 오픈소스, 역할 중복 없음"""

    def test_only_open_source(self):
        ids = core.recommended_ids(extra_files=[])
        self.assertTrue(ids)
        for pid in ids:
            did = pid.split(":", 1)[1]
            item = core.catalog_item(did)
            self.assertIsNotNone(item, pid)
            self.assertTrue(item.get("open"), "%s 는 오픈소스가 아니다" % did)

    def test_required_set(self):
        ids = {pid.split(":", 1)[1] for pid in core.recommended_ids(extra_files=[])}
        for did in ("onlyoffice", "notepadpp", "vlc", "imageglass", "7zip", "powertoys", "localsend"):
            self.assertIn(did, ids, did)

    def test_no_proprietary_in_recommended(self):
        ids = {pid.split(":", 1)[1] for pid in core.recommended_ids(extra_files=[])}
        for did in ("potplayer", "everything", "googledrive"):
            self.assertNotIn(did, ids, did)

    def test_recommended_has_no_role_conflict(self):
        programs = core.find_catalog_programs(core.DOWNLOADS, [])
        wanted = set(core.recommended_ids(extra_files=[]))
        chosen = [p for p in programs if p["id"] in wanted]
        self.assertTrue(chosen)
        self.assertEqual(core.role_conflicts(chosen), [])

    def test_recommended_never_picks_two_of_same_role(self):
        # 추천 목록에 역할이 겹치는 것이 실수로 들어가도 하나만 남는다
        original = list(core.RECOMMENDED_IDS)
        try:
            core.RECOMMENDED_IDS = original + ["nanazip", "libreoffice", "pdfsam"]
            ids = core.recommended_ids(extra_files=[])
            roles = [core.role_of(pid.split(":", 1)[1]) for pid in ids]
            self.assertEqual(len(roles), len(set(roles)))
        finally:
            core.RECOMMENDED_IDS = original

    def test_recommended_uses_file_already_in_folder(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            (tmp / "7z2606-x64.exe").write_bytes(b"MZ" + b"0" * 100)
            extras = core.scan_extra_files(tmp)
            ids = core.recommended_ids(extra_files=extras)
            self.assertIn("file:7z2606-x64.exe", ids)
            self.assertNotIn("dl:7zip", ids)      # 이미 있으면 내려받지 않는다
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class DedupTest(unittest.TestCase):
    """중복 자동 방지 — 폴더에 이미 있는 앱, 역할이 겹치는 앱"""

    def test_folder_matches(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            (tmp / "vlc-3.0.21-win64.exe").write_bytes(b"MZ")
            (tmp / "npp.8.7.5.Installer.x64.exe").write_bytes(b"MZ")
            extras = core.scan_extra_files(tmp)
            hits = core.folder_matches(extras)
            self.assertEqual(hits.get("vlc"), "vlc-3.0.21-win64.exe")
            self.assertEqual(hits.get("notepadpp"), "npp.8.7.5.Installer.x64.exe")
            self.assertNotIn("7zip", hits)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_catalog_skips_items_present_in_folder(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            (tmp / "vlc-3.0.21-win64.exe").write_bytes(b"MZ")
            extras = core.scan_extra_files(tmp)
            entries = {e["id"] for e in core.find_catalog_programs(core.DOWNLOADS, extras)}
            self.assertNotIn("dl:vlc", entries)      # 같은 앱이 두 줄로 나오지 않는다
            self.assertIn("dl:7zip", entries)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_every_download_selectable_when_folder_empty(self):
        entries = core.find_catalog_programs(core.DOWNLOADS, [])
        self.assertEqual({e["id"] for e in entries}, {"dl:" + d["id"] for d in core.DOWNLOADS})

    def _prog(self, did):
        item = core.catalog_item(did)
        return {"id": "dl:" + did, "name": item["name"], "download_id": did,
                "role": item.get("role"), "category": item.get("category")}

    def test_conflicts(self):
        rows = core.role_conflicts([self._prog("7zip"), self._prog("nanazip")])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["role"], "archive")
        self.assertEqual(sorted(rows[0]["names"]), ["7-Zip", "NanaZip"])
        text = core.conflict_warning_text([self._prog("7zip"), self._prog("nanazip")])
        self.assertIn("역할이 겹치는", text)
        self.assertIn("7-Zip", text)

    def test_more_conflict_pairs(self):
        pairs = [("vlc", "potplayer"), ("onlyoffice", "libreoffice"),
                 ("pdfarranger", "pdfsam"), ("gimp", "pinta")]
        for a, b in pairs:
            rows = core.role_conflicts([self._prog(a), self._prog(b)])
            self.assertEqual(len(rows), 1, (a, b))

    def test_no_conflict_when_single(self):
        self.assertEqual(core.role_conflicts([self._prog("vlc"), self._prog("7zip")]), [])
        self.assertEqual(core.conflict_warning_text([]), "")


class ParallelDownloadTest(unittest.TestCase):
    """병렬 내려받기 + 이미 받은 파일은 0초 재사용"""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _fake_downloader(self, log, delay=0.15):
        def fake(item, target_dir=None, progress=None):
            log.append((item["id"], time.time()))
            time.sleep(delay)
            path = Path(target_dir) / (item["id"] + "-setup.exe")
            path.write_bytes(b"MZ" + b"0" * 5000)
            return {"path": str(path), "filename": path.name, "size": path.stat().st_size, "version": "t"}
        return fake

    def test_downloads_run_in_parallel(self):
        items = [core.catalog_item(x) for x in ("7zip", "notepadpp", "vlc", "localsend")]
        log = []
        original = core.download_utility
        core.download_utility = self._fake_downloader(log)
        try:
            started = time.time()
            results = core.download_utilities(items, target_dir=self.tmp, max_workers=4)
            elapsed = time.time() - started
        finally:
            core.download_utility = original
        self.assertEqual(len(results), 4)
        self.assertTrue(all(not r["error"] for r in results.values()))
        self.assertLess(elapsed, 0.15 * 4)          # 하나씩 받았다면 0.6초 이상 걸린다

    def test_cached_file_is_not_downloaded_again(self):
        items = [core.catalog_item("7zip"), core.catalog_item("vlc")]
        (self.tmp / "7z2606-x64.exe").write_bytes(b"MZ" + b"0" * 5000)
        log = []
        original = core.download_utility
        core.download_utility = self._fake_downloader(log, delay=0.0)
        try:
            results = core.download_utilities(items, target_dir=self.tmp)
        finally:
            core.download_utility = original
        self.assertTrue(results["7zip"]["cached"])
        self.assertEqual(results["7zip"]["filename"], "7z2606-x64.exe")
        self.assertEqual([row[0] for row in log], ["vlc"])     # 이미 있는 것은 안 받는다
        self.assertFalse(results["vlc"]["cached"])

    def test_failure_does_not_stop_others(self):
        items = [core.catalog_item("7zip"), core.catalog_item("vlc")]

        def boom(item, target_dir=None, progress=None):
            if item["id"] == "7zip":
                raise RuntimeError("네트워크 오류")
            path = Path(target_dir) / "vlc-setup.exe"
            path.write_bytes(b"MZ" + b"0" * 5000)
            return {"path": str(path), "filename": path.name, "size": 5002, "version": ""}

        original = core.download_utility
        core.download_utility = boom
        try:
            results = core.download_utilities(items, target_dir=self.tmp)
        finally:
            core.download_utility = original
        self.assertIn("네트워크 오류", results["7zip"]["error"])
        self.assertFalse(results["vlc"]["error"])


class VentoyTest(unittest.TestCase):
    """Ventoy USB 1분 컷 — USB 점검·설정 합치기·USB 에 넣기"""

    def setUp(self):
        self.usb = Path(tempfile.mkdtemp())
        self.stage = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.usb, ignore_errors=True)
        shutil.rmtree(self.stage, ignore_errors=True)

    # --- USB 점검 ---------------------------------------------------
    def test_inspect_empty_usb(self):
        info = core.inspect_usb(self.usb)
        self.assertTrue(info["exists"])
        self.assertFalse(info["ventoy"])
        self.assertFalse(info["ready"])
        self.assertEqual(info["isos"], [])
        self.assertIn("Ventoy", info["ventoy_note"])
        self.assertEqual(len(info["messages"]), 3)

    def test_inspect_ventoy_only(self):
        (self.usb / "ventoy").mkdir()
        info = core.inspect_usb(self.usb)
        self.assertTrue(info["ventoy"])
        self.assertFalse(info["ready"])          # ISO 가 없으면 아직 준비 아님

    def test_inspect_ready(self):
        (self.usb / "ventoy").mkdir()
        (self.usb / "Windows11_ko-kr.iso").write_bytes(b"0" * 1024)
        info = core.inspect_usb(self.usb)
        self.assertTrue(info["ventoy"])
        self.assertTrue(info["ready"])
        self.assertEqual(info["isos"][0]["kind"], "win11")
        self.assertTrue(any("준비 끝" in m for m in info["messages"]))

    def test_inspect_finds_iso_in_subfolder(self):
        (self.usb / "ventoy").mkdir()
        (self.usb / "ISO").mkdir()
        (self.usb / "ISO" / "win11.iso").write_bytes(b"0" * 10)
        info = core.inspect_usb(self.usb)
        self.assertEqual(len(info["isos"]), 1)
        self.assertEqual(info["isos"][0]["name"], "win11.iso")

    def test_pick_usb_iso_prefers_win11(self):
        usb = {"isos": [{"name": "Win10.iso", "path": "D:/Win10.iso", "kind": "win10"},
                        {"name": "Win11.iso", "path": "D:/Win11.iso", "kind": "win11"}]}
        self.assertEqual(core.pick_usb_iso(usb), "D:/Win11.iso")
        self.assertEqual(core.pick_usb_iso(usb, "Win10.iso"), "D:/Win10.iso")
        self.assertEqual(core.pick_usb_iso({"isos": []}), "")

    def test_ventoy_plan(self):
        plan = core.ventoy_plan({"exists": False}, {})
        self.assertEqual(plan["next"], "usb_refresh")
        plan = core.ventoy_plan({"exists": True, "ventoy": False,
                                 "isos": [{"name": "a.iso", "path": "D:/a.iso", "kind": "win11"}],
                                 "ready": False}, {})
        self.assertEqual(plan["next"], "ventoy_install")
        plan = core.ventoy_plan({"exists": True, "ventoy": True, "ready": True,
                                 "isos": [{"name": "a.iso", "path": "D:/a.iso", "kind": "win11"}]}, {})
        self.assertEqual(plan["next"], "next_step")
        self.assertEqual(plan["iso_name"], "a.iso")

    # --- ventoy.json ------------------------------------------------
    def test_ventoy_json_new(self):
        text = core.ventoy_json_text(None, "Windows11.iso")
        data = json.loads(text)
        self.assertEqual(data["auto_install"][0]["image"], "/Windows11.iso")
        self.assertEqual(data["auto_install"][0]["template"], core.VENTOY_TEMPLATE)

    def test_ventoy_json_preserves_other_settings(self):
        old = json.dumps({"theme": {"file": "/ventoy/theme/a"}, "control": [{"VTOY_DEFAULT_MENU_MODE": "1"}],
                          "auto_install": [{"image": "/Other.iso", "template": "/x.xml"}]})
        data = json.loads(core.ventoy_json_text(old, "Windows11.iso"))
        self.assertEqual(data["theme"]["file"], "/ventoy/theme/a")
        self.assertEqual(data["control"][0]["VTOY_DEFAULT_MENU_MODE"], "1")
        images = [e["image"] for e in data["auto_install"]]
        self.assertIn("/Other.iso", images)          # 다른 ISO 설정 보존
        self.assertIn("/Windows11.iso", images)

    def test_ventoy_json_replaces_same_iso(self):
        old = json.dumps({"auto_install": [{"image": "/Windows11.iso", "template": "/old.xml"}]})
        data = json.loads(core.ventoy_json_text(old, "Windows11.iso"))
        self.assertEqual(len(data["auto_install"]), 1)
        self.assertEqual(data["auto_install"][0]["template"], core.VENTOY_TEMPLATE)

    def test_ventoy_json_broken_file_starts_fresh(self):
        data = json.loads(core.ventoy_json_text("{ 깨진 파일", "Win.iso"))
        self.assertEqual(len(data["auto_install"]), 1)

    # --- 준비 폴더 --------------------------------------------------
    def _apps(self):
        a = self.usb.parent / "FakeSetup-1.0.exe"
        a.write_bytes(b"MZ" + b"0" * 2000)
        b = self.usb.parent / "FakeTool-2.0.msi"
        b.write_bytes(b"\xd0\xcf\x11\xe0" + b"0" * 2000)
        try:
            return [core.app_from_download({"id": "7zip", "name": "7-Zip", "license": "LGPL",
                                            "desc": "압축", "args": "/S"}, a),
                    core.app_from_download({"id": "vlc", "name": "VLC", "license": "GPL",
                                            "desc": "재생", "args": "/S"}, b)]
        finally:
            pass

    def test_prepare_ventoy_stage_layout(self):
        apps = self._apps()
        opts = core.default_options()
        opts.update({"mode": "ventoy", "iso_kind": "win11", "manual_ip": True,
                     "ip_address": "192.168.0.10", "gateway": "192.168.0.1",
                     "bloat_items": [b for b in core.BLOAT_ITEMS if b["id"] == "onedrive"]})
        result = core.prepare_ventoy_stage(opts, apps, stage_dir=self.stage, iso_name="Windows11.iso")
        stage = result["stage"]
        for name in ("autounattend.xml", "network.ini", "Setup/install_apps.ps1",
                     "Setup/remove_bloat.ps1", "Setup/set_network.ps1", "Setup/app_lib.ps1",
                     "Setup/bootstrap.ps1", "Setup/install_config.ini",
                     "ventoy/ventoy.json", "ventoy/autounattend.xml"):
            self.assertTrue((stage / name).is_file(), name)
        extras = sorted(p.name for p in (stage / "ExtraApps").iterdir())
        self.assertEqual(extras, ["FakeSetup-1.0.exe", "FakeTool-2.0.msi"])
        # autounattend 는 USB 의 bootstrap.ps1 을 찾아 실행한다
        xml = (stage / "autounattend.xml").read_text(encoding="utf-8")
        ET.fromstring(xml.replace("__IMAGE_INDEX__", "6"))
        self.assertIn("bootstrap.ps1", xml)
        self.assertIn("Setup", xml)
        # 설치 스크립트는 USB ExtraApps 를 찾고, 이미 설치한 파일은 건너뛴다
        install = (stage / "Setup" / "install_apps.ps1").read_text(encoding="utf-8-sig")
        self.assertIn("Find-ExtraAppsFolder", install)
        self.assertIn("-SkipNames", install)
        self.assertIn("FakeSetup-1.0.exe", install)
        # network.ini 는 USB 루트에도 둔다(설치 스크립트가 USB 루트 값을 먼저 읽는다)
        self.assertIn("IP=192.168.0.10", (stage / "network.ini").read_text(encoding="utf-8"))
        self.assertIn("IP=192.168.0.10", (stage / "Setup" / "network.ini").read_text(encoding="utf-8"))
        # bootstrap.ps1 은 3단계를 순서대로 부른다
        boot = (stage / "Setup" / "bootstrap.ps1").read_text(encoding="utf-8-sig")
        self.assertIn("@('set_network.ps1', 'remove_bloat.ps1', 'install_apps.ps1')", boot)

    def test_prepare_ventoy_stage_merges_existing_json(self):
        (self.usb / "ventoy").mkdir()
        (self.usb / "ventoy" / "ventoy.json").write_text(
            json.dumps({"theme": {"file": "/ventoy/theme/keep"}}), encoding="utf-8")
        opts = core.default_options()
        opts.update({"mode": "ventoy"})
        result = core.prepare_ventoy_stage(opts, [], stage_dir=self.stage, usb_root=self.usb,
                                           iso_name="Windows11.iso")
        data = json.loads((result["stage"] / "ventoy" / "ventoy.json").read_text(encoding="utf-8"))
        self.assertEqual(data["theme"]["file"], "/ventoy/theme/keep")
        self.assertEqual(data["auto_install"][0]["image"], "/Windows11.iso")

    def test_copy_stage_to_usb(self):
        (self.usb / "ventoy").mkdir()
        (self.usb / "ventoy" / "theme").mkdir()
        (self.usb / "ventoy" / "theme" / "keep.txt").write_text("keep", encoding="utf-8")
        (self.stage / "Setup").mkdir()
        (self.stage / "Setup" / "install_apps.ps1").write_text("x", encoding="utf-8")
        (self.stage / "autounattend.xml").write_text("<x/>", encoding="utf-8")
        (self.stage / "ventoy").mkdir()
        (self.stage / "ventoy" / "ventoy.json").write_text("{}", encoding="utf-8")
        result = core.copy_ventoy_stage_to_usb(self.stage, self.usb)
        self.assertEqual(result["errors"], [])
        self.assertTrue((self.usb / "Setup" / "install_apps.ps1").is_file())
        self.assertTrue((self.usb / "autounattend.xml").is_file())
        self.assertTrue((self.usb / "ventoy" / "ventoy.json").is_file())
        # 기존 Ventoy 설정 파일은 그대로 남는다
        self.assertTrue((self.usb / "ventoy" / "theme" / "keep.txt").is_file())

    def test_copy_stage_missing_target(self):
        result = core.copy_ventoy_stage_to_usb(self.stage, self.usb / "없는폴더")
        self.assertTrue(result["errors"])

    def test_iso_mode_autounattend_still_runs_three_steps(self):
        opts = core.default_options()
        opts.update({"mode": "iso", "iso_kind": "win11"})
        xml = core.build_autounattend(opts)
        self.assertEqual(xml.count("<SynchronousCommand"), 3)
        self.assertIn("C:\\Setup\\install_apps.ps1", xml)


class DocumentTest(unittest.TestCase):
    """문서·고지 파일에 새 기능이 적혀 있는지"""

    def test_readme_mentions_wizard(self):
        readme = (PKG / "README.md").read_text(encoding="utf-8")
        for word in ("Ventoy", "추천", "1분"):
            self.assertIn(word, readme)

    def test_usage_mentions_steps(self):
        usage = (PKG / "사용법.txt").read_text(encoding="utf-8-sig")
        for word in ("1단계", "2단계", "3단계", "4단계", "Ventoy"):
            self.assertIn(word, usage)


if __name__ == "__main__":
    unittest.main(verbosity=2)
