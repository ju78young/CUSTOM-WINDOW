# -*- coding: utf-8 -*-
"""엔진 테스트 — python3 tests/run_tests.py  (또는 python3 tests/test_core_public.py)

공개 배포판 기준
  · 특정 기관·단체 전용 항목이 없는지
  · 무인 설치 응답 파일(autounattend.xml)과 스크립트가 올바로 만들어지는지
  · GitHub 베스트 목록(8종)이 실제 설치 방식과 연결되는지
  · 후원 링크·QR 이 준비되어 있는지
를 확인한다. 인터넷 없이 돈다.
"""
import json
import shutil
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

PKG = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PKG))
import win_builder_core as core  # noqa: E402

NS = {"u": "urn:schemas-microsoft-com:unattend"}


def opts(**kw):
    o = core.default_options()
    o.update({"iso_kind": "win11", "source_iso": r"C:\Win\Windows11.iso"})
    o.update(kw)
    return o


def text_of(path) -> str:
    return Path(path).read_text(encoding="utf-8", errors="replace")


class TestAutounattend(unittest.TestCase):
    def test_parse_and_basic(self):
        xml = core.build_autounattend(opts(edition="Pro", account="User"))
        root = ET.fromstring(xml)
        passes = [s.get("pass") for s in root.findall("u:settings", NS)]
        self.assertEqual(passes, ["windowsPE", "specialize", "oobeSystem"])
        self.assertIn("__IMAGE_INDEX__", xml)
        self.assertIn("<Name>User</Name>", xml)
        self.assertIn("Korea Standard Time", xml)
        cmds = root.findall(".//u:FirstLogonCommands/u:SynchronousCommand", NS)
        self.assertEqual(len(cmds), 3)
        # 네트워크 설정이 프로그램 설치보다 먼저 와야 한다
        self.assertIn("set_network.ps1", cmds[0].find("u:CommandLine", NS).text)
        self.assertIn("remove_bloat.ps1", cmds[1].find("u:CommandLine", NS).text)
        self.assertIn("install_apps.ps1", cmds[2].find("u:CommandLine", NS).text)
        self.assertEqual([c.find("u:Order", NS).text for c in cmds], ["1", "2", "3"])
        self.assertIn(core.CREDIT, xml)          # 만든 사람 표기

    def test_manual_partition_has_no_diskconfig(self):
        xml = core.build_autounattend(opts(partition="manual"))
        self.assertNotIn("<DiskConfiguration>", xml)
        self.assertNotIn("<InstallTo>", xml)

    def test_auto_partition(self):
        xml = core.build_autounattend(opts(partition="auto"))
        root = ET.fromstring(xml)
        self.assertIsNotNone(root.find(".//u:DiskConfiguration", NS))
        self.assertEqual(root.find(".//u:InstallTo/u:DiskID", NS).text, "0")
        self.assertEqual(root.find(".//u:InstallTo/u:PartitionID", NS).text, "3")

    def test_edition_ask(self):
        xml = core.build_autounattend(opts(edition="ask"))
        self.assertNotIn("<InstallFrom>", xml)
        self.assertIn("<WillShowUI>AlwaysShow</WillShowUI>", xml)

    def test_bypass_flags(self):
        on = core.build_autounattend(opts(bypass_tpm=True, bypass_nro=True))
        off = core.build_autounattend(opts(bypass_tpm=False, bypass_nro=False))
        self.assertIn("BypassTPMCheck", on)
        self.assertIn("BypassNRO", on)
        self.assertNotIn("BypassTPMCheck", off)
        self.assertNotIn("BypassNRO", off)

    def test_win10_wording(self):
        xml = core.build_autounattend(opts(iso_kind="win10"))
        self.assertIn("Windows 10 커스텀 무인 설치", xml)

    def test_account_sanitize(self):
        self.assertEqual(core.safe_account("장 주영!"), "장주영")
        self.assertEqual(core.safe_account(""), "User")
        self.assertEqual(core.safe_computer("test pc"), "TEST-PC")
        xml = core.build_autounattend(opts(account="A&B"))
        self.assertIn("<Name>AB</Name>", xml)
        ET.fromstring(xml)


class TestScripts(unittest.TestCase):
    def apps(self):
        return [
            {"id": "obs", "name": "OBS Studio", "target": "OBS-Studio-setup.exe",
             "pattern": "OBS-Studio*.exe", "args": "/S", "fallbacks": [],
             "timeout": 20, "verify": ["(Join-Path $env:ProgramFiles 'obs-studio')"], "desc": "녹화"},
            {"id": "folder_app", "name": "폴더형 프로그램", "target": "AppFolder", "is_dir": True,
             "inner_installer": "Install\\Setup.exe", "args": "/S", "fallbacks": [],
             "timeout": 40, "workdir_sub": "AppFolder", "verify": [], "desc": "폴더 설치"},
            {"id": "winget:icloud", "name": "iCloud (Apple)", "kind": "winget",
             "winget_id": "9PKTQ5699M62", "source": "msstore",
             "desc": "Apple 공식 무료 · Store 최신판 자동 설치"},
            {"id": "winget:eartrumpet", "name": "EarTrumpet", "kind": "winget",
             "winget_id": "File-New-Project.EarTrumpet", "source": "winget", "desc": "볼륨"},
            {"id": "file:rufus-4.16.exe", "name": "rufus-4.16", "target": "rufus-4.16.exe",
             "args": "", "portable": True, "path": r"C:\x\rufus.exe", "desc": "USB"},
        ]

    def test_install_apps_ps1(self):
        ps = core.build_install_apps_ps1(opts(auto_reboot=False), self.apps())
        self.assertIn("Invoke-AppInstall", ps)
        self.assertIn("'OBS Studio'", ps)
        self.assertIn("-Arguments '/S'", ps)
        self.assertIn("-WorkingDirectory (Join-Path $AppsDir 'AppFolder')", ps)
        self.assertIn("Invoke-WingetInstall -Name 'iCloud (Apple)' -Id '9PKTQ5699M62' -Source 'msstore'", ps)
        self.assertIn("Invoke-WingetInstall -Name 'EarTrumpet' -Id 'File-New-Project.EarTrumpet' -Source 'winget'", ps)
        self.assertIn("Invoke-PortableCopy", ps)
        self.assertIn("$AutoReboot = $false", ps)
        self.assertIn("Invoke-ExtraApps", ps)
        self.assertIn("- OBS Studio", ps)

    def test_install_apps_empty(self):
        ps = core.build_install_apps_ps1(opts(), [])
        self.assertIn("선택한 기본 프로그램 없음", ps)
        self.assertIn("exit 0", ps)
        self.assertNotIn("$r = Invoke-AppInstall `\n\n", ps)

    def test_bloat_ps1(self):
        items = [b for b in core.BLOAT_ITEMS
                 if b["id"] in ("onedrive", "xbox", "ads", "searchweb", "copilot", "widgets", "edge_cleanup")]
        ps = core.build_remove_bloat_ps1(opts(), items)
        self.assertIn("Remove-AppxByPattern 'Microsoft.Xbox*'", ps)
        self.assertIn("Remove-AppxPackage -Package $pkg.PackageFullName -AllUsers", ps)
        self.assertIn("OneDriveSetup.exe", ps)
        self.assertIn("Remove-AppxProvisionedPackage", ps)
        self.assertIn("TurnOffWindowsCopilot", ps)
        self.assertIn("TaskbarDa", ps)
        self.assertIn("SubscribedContent-338388Enabled", ps)
        self.assertIn("DisableSearchBoxSuggestions", ps)
        self.assertIn("C:\\SetupLogs", ps)

    def test_bloat_ps1_none(self):
        ps = core.build_remove_bloat_ps1(opts(), [])
        self.assertIn("정리할 항목이 선택되지 않았습니다", ps)

    def test_all_bloat_items_generate(self):
        ps = core.build_remove_bloat_ps1(opts(), core.BLOAT_ITEMS)
        for item in core.BLOAT_ITEMS:
            self.assertIn(item["name"], ps)

    def test_manifest(self):
        man = core.build_manifest(self.apps())
        self.assertEqual(len(man["apps"]), 5)
        winget_entry = [a for a in man["apps"] if a["winget"]][0]
        self.assertEqual(winget_entry["source"], "")
        json.dumps(man)


class TestStage(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_prepare_stage(self):
        src = self.tmp / "SumatraPDF-3.6.1-64-install.exe"
        src.write_bytes(b"MZ" + b"0" * 1000)
        apps = [{"id": "sumatra", "name": "SumatraPDF", "path": str(src),
                 "target": "SumatraPDF-setup.exe", "args": "-install -silent -all-users",
                 "fallbacks": [], "timeout": 10, "verify": [], "found": True}]
        bloat = [b for b in core.BLOAT_ITEMS if b["id"] == "onedrive"]
        result = core.prepare_stage(opts(), apps, bloat, stage_dir=self.tmp / "stage")
        for key in ("autounattend", "setupcomplete", "install_apps", "remove_bloat",
                    "manifest", "config", "app_lib.ps1", "set_network.ps1",
                    "network_ini", "network_sample"):
            self.assertTrue(Path(result["files"][key]).exists(), key)
        xml = Path(result["files"]["autounattend"]).read_text(encoding="utf-8")
        ET.fromstring(xml.replace("__IMAGE_INDEX__", "6"))
        data = Path(result["files"]["install_apps"]).read_bytes()
        self.assertTrue(data.startswith(b"\xef\xbb\xbf"))   # UTF-8 BOM + CRLF
        self.assertIn(b"\r\n", data)
        ini = Path(result["files"]["config"]).read_text(encoding="utf-8")
        self.assertIn("STAGE_DIR=", ini)
        self.assertIn("SOURCE_ISO=", ini)

    def test_estimate(self):
        total = core.estimate_total_size(8 * 1024 ** 3, [{"size": 100 * 1024 ** 2}])
        self.assertGreater(total, 8 * 1024 ** 3 + 100 * 1024 ** 2)


class TestScan(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_detect_kind(self):
        self.assertEqual(core.detect_iso_kind("Windows11_Client_x64_ko-kr_26300_9457.iso"), "win11")
        self.assertEqual(core.detect_iso_kind("Win10_22H2_Korean_x64v1.iso"), "win10")
        self.assertEqual(core.detect_iso_kind("backup.iso"), "unknown")

    def test_scan_isos_and_programs(self):
        (self.tmp / "Windows11_Client.iso").write_bytes(b"0" * 100)
        (self.tmp / "OBS-Studio-33.0.1-Windows-x64-Installer.exe").write_bytes(b"MZ" + b"0" * 50)
        (self.tmp / "SumatraPDF-3.6.1-64-install.exe").write_bytes(b"MZ")
        found = core.scan_isos([self.tmp])
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["kind"], "win11")
        by_id = {p["id"]: p for p in core.find_default_programs([self.tmp])}
        self.assertTrue(by_id["obs"]["found"])
        self.assertTrue(by_id["sumatra"]["found"])
        self.assertFalse(by_id["whale"]["found"])

    def test_scan_extra(self):
        extra = self.tmp / "추가설치"
        extra.mkdir()
        (extra / "7z2606-x64.exe").write_bytes(b"MZ")
        (extra / "ImageGlass.msi").write_bytes(b"\xd0\xcf\x11\xe0")
        (extra / "readme.txt").write_text("x")
        files = core.scan_extra_files(extra)
        names = sorted(f["name"] for f in files)
        self.assertEqual(names, ["7z2606-x64", "ImageGlass"])
        self.assertEqual(files[[f["name"] for f in files].index("7z2606-x64")]["args"], "/S")

    def test_apps_for_build_includes_winget(self):
        programs = core.find_winget_programs() + [
            {"id": "obs", "found": True, "path": "C:\\obs.exe", "name": "OBS"}]
        chosen = core.apps_for_build(["winget:icloud", "obs", "nope"], programs)
        self.assertEqual([a["id"] for a in chosen], ["winget:icloud", "obs"])


class TestCatalogPrograms(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.extra = self.tmp / "추가설치"
        self.extra.mkdir()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_every_download_is_selectable(self):
        entries = core.find_catalog_programs(core.DOWNLOADS, [])
        ids = {e["download_id"] for e in entries}
        self.assertEqual(ids, {d["id"] for d in core.DOWNLOADS})
        for e in entries:
            self.assertTrue(e["found"])
            self.assertEqual(e["kind"], "download")
            self.assertTrue(e["name"])

    def test_downloaded_file_replaces_catalog_entry(self):
        (self.extra / "7z2606-x64.exe").write_bytes(b"MZ")
        (self.extra / "PowerToysSetup-0.102.3101.0-x64.exe").write_bytes(b"MZ")
        extras = core.scan_extra_files(self.extra)
        ids = {e["download_id"] for e in core.find_catalog_programs(core.DOWNLOADS, extras)}
        self.assertNotIn("7zip", ids)
        self.assertNotIn("powertoys", ids)

    def test_only_checked_items_in_stage(self):
        obs = self.tmp / "OBS-Studio-33.0.1-Windows-x64-Installer.exe"
        obs.write_bytes(b"MZ")
        programs = [
            {"id": "obs", "name": "OBS Studio", "path": str(obs), "target": "OBS-setup.exe",
             "args": "/S", "fallbacks": [], "timeout": 20, "verify": [], "found": True, "kind": "default"},
            {"id": "whale", "name": "네이버 웨일", "path": str(self.tmp / "WhaleSetup.exe"),
             "target": "WhaleSetup.exe", "args": "/silent", "found": True, "kind": "default"},
        ] + core.find_winget_programs()
        chosen = core.apps_for_build(["obs", "winget:eartrumpet"], programs)
        self.assertEqual([a["id"] for a in chosen], ["obs", "winget:eartrumpet"])
        bloat = [b for b in core.BLOAT_ITEMS if b["id"] == "xbox"]
        result = core.prepare_stage(opts(), chosen, bloat, stage_dir=self.tmp / "stage")
        install_ps = Path(result["files"]["install_apps"]).read_text(encoding="utf-8-sig")
        bloat_ps = Path(result["files"]["remove_bloat"]).read_text(encoding="utf-8-sig")
        manifest = json.loads(Path(result["files"]["manifest"]).read_text(encoding="utf-8"))
        self.assertIn("'OBS Studio'", install_ps)
        self.assertIn("Invoke-WingetInstall", install_ps)
        self.assertNotIn("네이버 웨일", install_ps)
        self.assertIn("Xbox", bloat_ps)
        self.assertNotIn("OneDrive", bloat_ps)
        self.assertEqual([a["name"] for a in manifest["apps"]], ["OBS Studio", "EarTrumpet"])


class TestPresets(unittest.TestCase):
    def test_default_presets_valid(self):
        presets = core.default_presets()
        self.assertIn("사무용_추천", presets)
        self.assertIn("순정_최소설치", presets)
        bloat_ids = {b["id"] for b in core.BLOAT_ITEMS}
        prog_ids = {p["id"] for p in core.DEFAULT_PROGRAMS}
        for name, data in presets.items():
            self.assertTrue(set(data["bloat"]).issubset(bloat_ids), name)
            self.assertTrue(set(data["programs"]).issubset(prog_ids), name)
            json.dumps(data, ensure_ascii=False)

    def test_package_preset_files(self):
        files = list((PKG / "프리셋").glob("*.json"))
        self.assertGreaterEqual(len(files), 2)
        for f in files:
            data = core.load_preset(f)
            self.assertIn("options", data)
            self.assertTrue(data["name"])


class TestPublicSafety(unittest.TestCase):
    """공개 배포판이면 반드시 지켜야 하는 것들."""

    # 이 파일은 공개 저장소에 그대로 올라가므로, 점검할 낱말은 글자 그대로 적지 않고
    # 코드값으로 조립한다(같은 낱말이 공개되는 것을 막기 위해서다).
    _WORD_CODES = (
        (85, 66, 67), (117, 98, 99),                        # 회사 이름 약자(대·소문자)
        (54620, 52980), (72, 97, 110, 99, 111, 109),        # 오피스 제품 이름
        (72, 79, 102, 102, 105, 99, 101),
        (50872, 49328), (49324, 45236), (54924, 49324, 50857),
    )
    FORBIDDEN = ["".join(map(chr, codes)) for codes in _WORD_CODES]

    def test_no_company_traces(self):
        """코드·설정·안내문 어디에도 회사 전용 표시가 없어야 한다."""
        problems = []
        skip = {"tests", "build", "dist", ".git", "__pycache__", "빌드준비"}
        for path in PKG.rglob("*"):
            if not path.is_file():
                continue
            if skip & set(path.relative_to(PKG).parts):
                continue          # 검사 코드·빌드 산출물은 검사 대상이 아니다
            if path.suffix.lower() not in (".py", ".pyw", ".ps1", ".bat", ".txt", ".json", ".ini", ".md"):
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            for word in self.FORBIDDEN:
                if word in text:
                    problems.append("%s: %s" % (path.relative_to(PKG), word))
        self.assertEqual(problems, [])

    def test_default_programs_are_generic(self):
        ids = {p["id"] for p in core.DEFAULT_PROGRAMS}
        self.assertEqual(ids, {"sumatra", "obs", "whale"})

    def test_window_title_credit(self):
        self.assertEqual(core.CREDIT, "제작자 Jang Juyoung")
        self.assertEqual(core.APP_NAME, "WinCustomBuilder")

    def test_donate_links_and_qr(self):
        self.assertEqual(core.DONATE_URLS["bmc"], "https://buymeacoffee.com/ju78young")
        self.assertEqual(core.DONATE_URLS["kakaopay"],
                         "https://qr.kakaopay.com/281006011000015568749138")
        qr = core.donate_qr_path()
        self.assertTrue(qr.exists(), qr)
        head = qr.read_bytes()[:8]
        self.assertEqual(head, b"\x89PNG\r\n\x1a\n")     # 진짜 PNG 인지
        self.assertGreater(qr.stat().st_size, 1000)

    def test_github_trending_link(self):
        self.assertEqual(core.GITHUB_TRENDING, "https://github.com/trending")


class TestGithubBest(unittest.TestCase):
    WANTED = ["PowerToys", "LocalSend", "ShareX", "Flow Launcher", "QuickLook",
              "EarTrumpet", "UniGetUI", "NanaZip"]

    def test_eight_items(self):
        self.assertEqual(len(core.GITHUB_BEST), 8)
        names = " ".join(i["name"] for i in core.GITHUB_BEST)
        for want in self.WANTED:
            self.assertIn(want, names, want)

    def test_each_item_complete(self):
        for item in core.GITHUB_BEST:
            for key in ("id", "name", "repo", "license", "desc"):
                self.assertTrue(item.get(key), (item.get("id"), key))
            self.assertRegex(item["repo"], r"^[\w.\-]+/[\w.\-]+$", item["id"])
            if item.get("src"):
                self.assertEqual(item["src"]["type"], "github")
                self.assertTrue(item["src"]["asset"], item["id"])
                self.assertTrue(item.get("glob"), item["id"])
                self.assertRegex(item["glob"], r"\.(exe|msi)$", item["id"])
            else:
                self.assertTrue(item.get("winget_id"), item["id"])

    def test_rows_map_to_program_ids(self):
        programs = core.find_catalog_programs(core.DOWNLOADS, []) + core.find_winget_programs()
        ids = {p["id"] for p in programs}
        for row in core.github_best_items():
            self.assertIn(row["program_id"], ids, row["id"])
            self.assertTrue(row["url"].startswith("https://github.com/"), row["id"])
            self.assertIn(row["how"], ("download", "winget"))

    def test_no_duplicate_ids(self):
        ids = [d["id"] for d in core.DOWNLOADS]
        self.assertEqual(len(ids), len(set(ids)))
        winget_ids = [w["id"] for w in core.WINGET_APPS]
        self.assertEqual(len(winget_ids), len(set(winget_ids)))

    def test_winget_items_became_winget_apps(self):
        apps = {a["id"]: a for a in core.find_winget_programs()}
        self.assertEqual(apps["winget:eartrumpet"]["winget_id"], "File-New-Project.EarTrumpet")
        self.assertEqual(apps["winget:nanazip"]["winget_id"], "M2Team.NanaZip")
        self.assertEqual(apps["winget:eartrumpet"]["source"], "winget")

    def test_find_github_item(self):
        self.assertEqual(core.find_github_item("powertoys")["repo"], "microsoft/PowerToys")
        self.assertEqual(core.find_github_item("LocalSend")["id"], "localsend")
        self.assertIsNone(core.find_github_item("없는것"))

    def test_winget_fallback_when_download_fails(self):
        """GitHub API 가 막혀도(403 등) ISO 제작이 멈추지 않고 winget 으로 넘어간다."""
        item = core.find_github_item("powertoys")
        fb = core.winget_fallback_app(item)
        self.assertEqual(fb["winget_id"], "Microsoft.PowerToys")
        self.assertEqual(fb["kind"], "winget")
        self.assertEqual(fb["source"], "winget")
        self.assertEqual(core.find_winget_fallback("powertoys")["winget_id"], "Microsoft.PowerToys")
        self.assertEqual(core.find_winget_fallback("eartrumpet")["winget_id"],
                         "File-New-Project.EarTrumpet")
        self.assertEqual(core.find_winget_fallback("7zip")["winget_id"], "7zip.7zip")
        self.assertEqual(core.find_winget_fallback("libreoffice")["winget_id"],
                         "TheDocumentFoundation.LibreOffice")
        self.assertIsNone(core.find_winget_fallback("없는프로그램"))
        ps = core.build_install_apps_ps1(opts(), [fb])
        self.assertIn("Invoke-WingetInstall -Name 'Microsoft PowerToys' -Id 'Microsoft.PowerToys'", ps)


class TestInstallerMatching(unittest.TestCase):
    """[1] 여러 프로그램을 골라도 각자 자기 설치 파일을 찾는지.

    예전 버그: pattern 이 없는 항목(내려받은 유틸·추가설치 파일)은 '*.exe' 로 찾아서
    늘 첫 번째 파일 하나만 실행됐다.
    """

    def apps(self):
        return [
            {"id": "file:setupa.exe", "name": "프로그램 A", "target": "SetupA.exe",
             "path": r"C:\\x\\SetupA.exe", "args": "/S", "fallbacks": [], "timeout": 10,
             "verify": [], "installer": "inno", "mode": "auto"},
            {"id": "file:setupb.exe", "name": "프로그램 B", "target": "SetupB.exe",
             "path": r"C:\\x\\SetupB.exe", "args": "", "fallbacks": [], "timeout": 10,
             "verify": [], "installer": "nsis", "mode": "auto"},
        ]

    def test_patterns_are_exact_file_names(self):
        for app in self.apps():
            patterns = core.installer_patterns(app)
            self.assertEqual(patterns[0], app["target"])
            self.assertNotIn("*.exe", patterns)

    def test_each_program_finds_its_own_file(self):
        import fnmatch
        import re
        folder = ["7z2606-x64.exe", "SetupA.exe", "SetupB.exe", "node.exe"]
        ps = core.build_install_apps_ps1(opts(), self.apps())
        blocks = re.findall(r"-Patterns @\(([^)]*)\)", ps)
        self.assertEqual(len(blocks), 2)
        for idx, pattern_text in enumerate(blocks):
            patterns = [x.strip().strip("'") for x in pattern_text.split(",")]
            matches = [f for f in folder if any(fnmatch.fnmatch(f.lower(), p.lower()) for p in patterns)]
            self.assertEqual(matches, [self.apps()[idx]["target"]], pattern_text)
        self.assertNotIn("-Patterns @('*.exe')", ps)

    def test_pattern_falls_back_to_wildcard_only_without_target(self):
        self.assertEqual(core.installer_patterns({"name": "x"}), ["*.exe"])
        self.assertEqual(core.installer_patterns({"target": "a.exe", "pattern": "a*.exe"}),
                         ["a.exe", "a*.exe"])

    def test_same_name_files_do_not_cross(self):
        """두 프로그램의 파일 이름이 서로 달라도 섞이지 않는지 (정확한 이름 우선)"""
        apps = self.apps()
        apps[1]["pattern"] = "Setup*.exe"
        patterns = core.installer_patterns(apps[1])
        self.assertEqual(patterns[0], "SetupB.exe")
        self.assertEqual(patterns[1], "Setup*.exe")


class TestInstallModes(unittest.TestCase):
    """[4] 설치 파일 종류 판별과 자동/직접/복사 선택"""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_decide_mode(self):
        self.assertEqual(core.decide_install_mode("msi"), "auto")
        self.assertEqual(core.decide_install_mode("inno"), "auto")
        self.assertEqual(core.decide_install_mode("nsis"), "auto")
        self.assertEqual(core.decide_install_mode("unknown", ""), "manual")
        self.assertEqual(core.decide_install_mode("unknown", "/S"), "auto")
        self.assertEqual(core.decide_install_mode("unknown", "", True), "copy")

    def test_detect_kind(self):
        inno = self.tmp / "AppInnoSetup.exe"
        inno.write_bytes(b"MZ" + b"\x00" * 500 + b"Inno Setup Setup Data (6.2.0)")
        nsis = self.tmp / "AppNsis.exe"
        nsis.write_bytes(b"MZ" + b"\x00" * 500 + b"NullsoftInst")
        plain = self.tmp / "AppPlain.exe"
        plain.write_bytes(b"MZ" + b"\x00" * 500)
        msi = self.tmp / "App.msi"
        msi.write_bytes(b"\xd0\xcf\x11\xe0" + b"\x00" * 100)
        self.assertEqual(core.detect_installer_kind(inno), "inno")
        self.assertEqual(core.detect_installer_kind(nsis), "nsis")
        self.assertEqual(core.detect_installer_kind(plain), "unknown")
        self.assertEqual(core.detect_installer_kind(msi), "msi")
        self.assertEqual(core.detect_installer_kind(self.tmp / "rufus-4.6.exe"), "portable")
        self.assertEqual(core.installer_kind_label("inno"), "Inno Setup")

    def test_extra_files_default_mode(self):
        extra = self.tmp / "추가설치"
        extra.mkdir()
        (extra / "MyOwnSetup.exe").write_bytes(b"MZ" + b"\x00" * 100)
        (extra / "7z2606-x64.exe").write_bytes(b"MZ" + b"\x00" * 100)
        items = {f["target"]: f for f in core.scan_extra_files(extra)}
        self.assertEqual(items["MyOwnSetup.exe"]["installer"], "unknown")
        self.assertEqual(items["MyOwnSetup.exe"]["mode"], "manual")   # 알 수 없음 → 직접 설치
        self.assertEqual(items["7z2606-x64.exe"]["mode"], "auto")     # 무인 옵션을 아는 파일

    def test_manual_mode_generates_copy_block(self):
        apps = [{"id": "file:mysetup.exe", "name": "내 프로그램", "target": "MySetup.exe",
                 "path": r"C:\\x\\MySetup.exe", "args": "", "fallbacks": [], "timeout": 10,
                 "installer": "unknown", "mode": "manual", "size": 1000}]
        ps = core.build_install_apps_ps1(opts(), apps)
        self.assertIn("Copy-InstallerForManual -Name '내 프로그램'", ps)
        self.assertIn("Get-ManualInstallDir", ps)
        self.assertNotIn("Invoke-AppInstall -Name '내 프로그램'", ps)
        self.assertIn("- 내 프로그램  → 직접 설치", ps)

    def test_no_runonce_reopen_of_installer(self):
        apps = [{"id": "a", "name": "A", "target": "a.exe", "path": r"C:\\x\\a.exe",
                 "args": "/S", "fallbacks": [], "timeout": 10, "verify": []}]
        ps = core.build_install_apps_ps1(opts(), apps)
        self.assertNotIn("Register-InteractiveRetry", ps)
        self.assertNotIn("ZZSetup_", ps)          # RunOnce 재시도 예약 이름
        self.assertNotIn("다시 열기 예약", ps)
        self.assertIn("Show-ManualInstallFolder -AutoReboot $AutoReboot", ps)

    def test_timeout_minutes(self):
        self.assertEqual(core.install_timeout(5 * 1024 ** 2), 10)
        self.assertEqual(core.install_timeout(300 * 1024 ** 2), 20)
        self.assertEqual(core.install_timeout(0, long=True), 20)
        apps = [{"id": "big", "name": "큰 프로그램", "target": "big.exe", "path": r"C:\\x\\big.exe",
                 "args": "/S", "fallbacks": [], "timeout": core.install_timeout(300 * 1024 ** 2),
                 "verify": []}]
        ps = core.build_install_apps_ps1(opts(), apps)
        self.assertIn("-TimeoutMinutes 20", ps)

    def test_apps_for_build_applies_mode_and_args(self):
        programs = [{"id": "a", "name": "A", "found": True, "path": r"C:\\x\\a.exe",
                     "kind": "extra", "args": "/S", "installer": "inno", "mode": "auto"},
                    {"id": "b", "name": "B", "found": True, "path": r"C:\\x\\b.exe",
                     "kind": "extra", "args": "", "installer": "unknown", "mode": "manual"}]
        chosen = core.apps_for_build(["a", "b"], programs,
                                    modes={"a": "manual", "b": "auto"},
                                    args_map={"a": "/VERYSILENT"})
        self.assertEqual([c["mode"] for c in chosen], ["manual", "auto"])
        self.assertEqual(chosen[0]["args"], "/VERYSILENT")
        self.assertEqual(chosen[1]["args"], "")
        man = core.build_manifest(chosen)
        self.assertEqual([a["mode"] for a in man["apps"]], ["manual", "auto"])


class TestNetworkSettings(unittest.TestCase):
    """[2] 수동 IP 설정·점검·network.ini"""

    def good(self, **kw):
        data = {"manual_ip": True, "ip_address": "192.168.0.10", "subnet_mask": "255.255.255.0",
                "gateway": "192.168.0.1", "dns_primary": "168.126.63.1", "dns_secondary": ""}
        data.update(kw)
        o = core.default_options()
        o.update(data)
        return o

    def test_default_off(self):
        self.assertFalse(core.default_options()["manual_ip"])
        self.assertEqual(core.validate_network(core.default_options()), [])

    def test_valid(self):
        self.assertEqual(core.validate_network(self.good()), [])
        self.assertEqual(core.validate_network(self.good(dns_secondary="8.8.8.8")), [])

    def test_bad_ip(self):
        problems = core.validate_network(self.good(ip_address="192.168.0.999"))
        self.assertTrue(any("IP 주소 형식" in p for p in problems), problems)

    def test_missing_fields(self):
        problems = core.validate_network(self.good(ip_address="", gateway=""))
        self.assertTrue(any("IP 주소를 입력" in p for p in problems))
        self.assertTrue(any("게이트웨이를 입력" in p for p in problems))

    def test_bad_mask(self):
        problems = core.validate_network(self.good(subnet_mask="255.0.255.0"))
        self.assertTrue(any("서브넷 마스크 형식" in p for p in problems), problems)

    def test_gateway_other_subnet(self):
        problems = core.validate_network(self.good(gateway="10.0.0.1"))
        self.assertTrue(any("게이트웨이" in p and "대역" in p for p in problems), problems)

    def test_gateway_differs_from_ip_network(self):
        problems = core.validate_network(self.good(ip_address="192.168.1.10"))
        self.assertTrue(any("게이트웨이" in p and "대역" in p for p in problems), problems)

    def test_cannot_use_network_address(self):
        problems = core.validate_network(self.good(ip_address="192.168.0.0"))
        self.assertTrue(any("쓸 수 없는 주소" in p for p in problems), problems)

    def test_bad_dns(self):
        problems = core.validate_network(self.good(dns_primary="168.126.63.999"))
        self.assertTrue(any("기본 DNS" in p for p in problems), problems)

    def test_prefix_length(self):
        self.assertEqual(core.network_prefix_length("255.255.255.0"), 24)
        self.assertEqual(core.network_prefix_length("255.255.0.0"), 16)
        self.assertEqual(core.network_prefix_length("255.255.255.192"), 26)

    def test_network_ini_text(self):
        text = core.build_network_ini(self.good(dns_secondary="168.126.63.2"))
        self.assertIn("ENABLED=1", text)
        self.assertIn("IP=192.168.0.10", text)
        self.assertIn("MASK=255.255.255.0", text)
        self.assertIn("GATEWAY=192.168.0.1", text)
        self.assertIn("DNS1=168.126.63.1", text)
        self.assertIn("DNS2=168.126.63.2", text)
        off = core.build_network_ini(core.default_options())
        self.assertIn("ENABLED=0", off)
        self.assertIn("IP=\n", off)

    def test_sample_file(self):
        sample = PKG / core.NETWORK_INI_SAMPLE_NAME
        self.assertTrue(sample.is_file(), sample)
        text = sample.read_text(encoding="utf-8-sig")
        for word in ("ENABLED=1", "IP=", "MASK=", "GATEWAY=", "DNS1=", "USB"):
            self.assertIn(word, text)
        self.assertIn("network.ini", core.NETWORK_INI_SAMPLE)

    def test_stage_puts_network_files(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            result = core.prepare_stage(self.good(), [], [], stage_dir=tmp / "stage")
            ini = Path(result["files"]["network_ini"])
            self.assertEqual(ini.parent.name, "Setup")
            self.assertIn("ENABLED=1", ini.read_text(encoding="utf-8"))
            script = tmp / "stage" / "Setup" / "set_network.ps1"
            self.assertTrue(script.is_file())
            self.assertTrue(script.read_bytes().startswith(b"\xef\xbb\xbf"))
            self.assertTrue((tmp / "stage" / core.NETWORK_INI_SAMPLE_NAME).is_file())
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_set_network_script_contents(self):
        text = (PKG / "setup" / "set_network.ps1").read_text(encoding="utf-8-sig")
        # 유선만 대상 · 어댑터 이름을 '이더넷'으로 고정하지 않음 · 실패하면 DHCP 로
        self.assertIn("Get-NetAdapter", text)
        self.assertIn("802.3", text)
        self.assertNotIn("'이더넷'", text)
        self.assertIn("Reset-ToDhcp", text)
        self.assertIn("Set-NetIPInterface", text)
        self.assertIn("Remove-NetRoute", text)
        self.assertIn("Remove-NetIPAddress", text)
        self.assertIn("network.ini", text)
        self.assertIn("네트워크 다시 설정.lnk", text)
        self.assertIn("C:\\SetupLogs", text)
        self.assertIn("Test-Connection", text)
        self.assertIn("Resolve-DnsName", text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
