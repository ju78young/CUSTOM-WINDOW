# -*- coding: utf-8 -*-
""".exe 빌드 준비물 점검 — build_exe.bat · WinCustomBuilder.spec · build_check.py

윈도우 PC 없이도 '빌드가 가능한 상태인지'를 확인한다.
  · 파일이 다 있는지
  · build_exe.bat 이 ASCII 만 쓰는지 (한글 배치 파일은 cmd 에서 깨진다)
  · spec 이 배포 폴더에 필요한 파일을 복사하도록 되어 있는지
  · build_check.py 가 빠진 파일을 제대로 잡아내는지 (가짜 dist 폴더로 시험)
"""
import ast
import importlib.util
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

PKG = Path(__file__).resolve().parents[1]


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestFiles(unittest.TestCase):
    def test_required_files_exist(self):
        for name in ("build_exe.bat", "WinCustomBuilder.spec", "build_check.py",
                     "WinBuilder.pyw", "win_builder_core.py", "_build_iso.ps1",
                     "실행.bat", "사용법.txt", "사용_조건_및_면책.txt",
                     "THIRD_PARTY_LICENSES.txt", "README_배포안내.txt",
                     "후원_QR.png", "아이콘.ico", "아이콘.png", "build_config.ini",
                     "network.ini.sample"):
            self.assertTrue((PKG / name).is_file(), name)
        for name in ("setup/app_lib.ps1", "setup/extra_apps.ps1", "setup/set_network.ps1"):
            self.assertTrue((PKG / name).is_file(), name)
        for name in ("setup", "프리셋", "추가설치", "tools"):
            self.assertTrue((PKG / name).is_dir(), name)
        self.assertGreaterEqual(len(list((PKG / "프리셋").glob("*.json"))), 2)

    def test_icon_is_real_ico(self):
        data = (PKG / "아이콘.ico").read_bytes()
        self.assertEqual(data[:4], b"\x00\x00\x01\x00")     # ICO 헤더
        self.assertGreater(len(data), 5000)

    def test_powershell_files_have_bom(self):
        """한글이 든 .ps1 은 UTF-8 BOM 이 있어야 PowerShell 5.1 이 제대로 읽는다."""
        for name in ("setup/app_lib.ps1", "setup/extra_apps.ps1", "setup/set_network.ps1",
                     "_build_iso.ps1"):
            data = (PKG / name).read_bytes()
            self.assertTrue(data.startswith(b"\xef\xbb\xbf"), name)
            self.assertIn(b"\r\n", data, name)        # 윈도우 메모장에서도 줄이 붙지 않게

    def test_powershell_syntax(self):
        """tree-sitter 로 .ps1 문법 검사 (라이브러리가 없으면 건너뜀)"""
        try:
            sys.path.insert(0, str(PKG / "tests"))
            import check_ps
        except Exception as exc:            # tree_sitter 가 없는 환경
            self.skipTest("check_ps 를 쓸 수 없습니다: %s" % exc)
        for name in ("setup/app_lib.ps1", "setup/extra_apps.ps1", "setup/set_network.ps1",
                     "_build_iso.ps1"):
            errors = check_ps.check(PKG / name)
            self.assertEqual(errors, [], name)


class TestBuildBat(unittest.TestCase):
    def setUp(self):
        self.path = PKG / "build_exe.bat"
        self.data = self.path.read_bytes()
        self.text = self.data.decode("ascii")

    def test_ascii_only(self):
        """cmd.exe 는 배치 파일의 한글을 잘못 읽는다 → ASCII 만 쓴다."""
        bad = [b for b in self.data if b > 127]
        self.assertEqual(bad, [], "non-ASCII byte in build_exe.bat")

    def test_steps(self):
        for word in ("pyinstaller", "WinCustomBuilder.spec", "build_check.py",
                     "dist\\WinCustomBuilder\\WinCustomBuilder.exe",
                     "Win_Custom_GUI_Builder_Public.zip", ":findpy"):
            self.assertIn(word, self.text, word)

    def test_crlf(self):
        self.assertIn(b"\r\n", self.data)

    def test_installs_python_when_missing(self):
        """파이썬이 없는 PC 에서 멈추지 않고, 공식 설치 파일을 무인 설치한 뒤 빌드까지 간다."""
        for word in ("call :installpy", ":installpy", ":download_installer",
                     "python.org/ftp/python/%PYVER%/python-%PYVER%-amd64.exe",
                     "/quiet InstallAllUsers=0 PrependPath=1",
                     "Include_pip=1 Include_tcltk=1",
                     "winget install --id Python.Python.3.12",
                     "3.12.10", "3.12.8", "3.11.9"):
            self.assertIn(word, self.text, word)
        # 설치 시도가 빌드 단계보다 먼저 와야 한다
        self.assertLess(self.text.index("call :installpy"), self.text.index("[2/5]"))
        # 설치 뒤에는 설치된 python.exe 를 직접 찾아 쓴다 (PATH 갱신을 기다리지 않음)
        for word in (r"%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe",
                     r"%ProgramFiles%\Python%%V\python.exe"):
            self.assertIn(word, self.text, word)
        # 3.12(테스트한 버전)를 먼저 찾는다
        self.assertIn("for %%V in (312 311 313 310)", self.text)

    def test_labels_are_defined(self):
        """모든 goto/call 대상 라벨이 파일 안에 있어야 한다 (없으면 배치가 멈춘다)."""
        labels = set()
        for line in self.text.splitlines():
            line = line.strip()
            if line.startswith(":") and not line.startswith("::"):
                labels.add(line[1:].split()[0].lower())
        targets = set()
        import re
        for m in re.finditer(r"\b(?:goto|call)\s+:?([A-Za-z_][\w]*)", self.text):
            targets.add(m.group(1).lower())
        missing = sorted(t for t in targets if t not in labels and t != "eof")
        self.assertEqual(missing, [], "정의되지 않은 라벨: %r" % (missing,))


class TestSpec(unittest.TestCase):
    def setUp(self):
        self.text = (PKG / "WinCustomBuilder.spec").read_text(encoding="utf-8")

    def test_syntax(self):
        ast.parse(self.text)          # 파이썬 문법으로 읽힌다

    def test_settings(self):
        for word in ('APP_NAME = "WinCustomBuilder"', "console=False", "uac_admin=True",
                     "WinBuilder.pyw", "_build_iso.ps1", "setup", "프리셋", "추가설치",
                     "tools", "후원_QR.png", "사용법.txt"):
            self.assertIn(word, self.text, word)
        self.assertIn("win_builder_core", self.text)     # hiddenimports


class TestBuildCheck(unittest.TestCase):
    def setUp(self):
        self.mod = load_module("build_check_public", PKG / "build_check.py")
        self.tmp = Path(tempfile.mkdtemp())
        self.dist = self.tmp / "dist"
        self._make_dist(self.dist)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _make_dist(self, dist: Path):
        dist.mkdir(parents=True, exist_ok=True)
        for name in self.mod.REQUIRED_FILES:
            (dist / name).write_bytes(b"x" * 2000 if name == "후원_QR.png" else b"x")
        for name in self.mod.REQUIRED_DIRS:
            (dist / name).mkdir(parents=True, exist_ok=True)
        for name in self.mod.REQUIRED_SETUP:
            (dist / "setup" / name).write_text("x")
        (dist / "프리셋" / "사무용_추천.json").write_text("{}")

    def test_complete_folder_passes(self):
        r = self.mod.check(self.dist)
        self.assertEqual(r["missing"], [])
        self.assertTrue(r["ok"])

    def test_missing_exe_and_setup(self):
        (self.dist / "WinCustomBuilder.exe").unlink()
        (self.dist / "setup" / "app_lib.ps1").unlink()
        r = self.mod.check(self.dist)
        self.assertFalse(r["ok"])
        self.assertIn("WinCustomBuilder.exe", r["missing"])
        self.assertIn("setup/app_lib.ps1", r["missing"])

    def test_warns_about_build_files(self):
        (self.dist / "build_exe.bat").write_text("x")
        r = self.mod.check(self.dist)
        self.assertTrue(any("build_exe.bat" in w for w in r["warnings"]))
        self.assertTrue(r["ok"])          # 경고일 뿐 실패는 아님


def batch_problems(text: str):
    """배치 파일의 괄호·따옴표 짝이 맞는지 (윈도우 없이 확인)."""
    depth = 0
    problems = []
    for no, line in enumerate(text.splitlines(), 1):
        low = line.strip().lower()
        if low.startswith("rem ") or low == "rem":
            continue
        is_echo = low.startswith("echo")
        in_quote = False
        i = 0
        while i < len(line):
            ch = line[i]
            if ch == "^":            # ^( ^) 는 글자 그대로
                i += 2
                continue
            if ch == '"':
                in_quote = not in_quote
            elif not in_quote and not is_echo:
                if ch == "(":
                    depth += 1
                elif ch == ")":
                    depth -= 1
                    if depth < 0:
                        problems.append((no, "짝 없는 )"))
                        depth = 0
            i += 1
        if in_quote:
            problems.append((no, "닫히지 않은 따옴표"))
    if depth:
        problems.append((0, "닫히지 않은 ( (깊이 %d)" % depth))
    return problems


class TestBatchSyntax(unittest.TestCase):
    def test_parentheses_and_quotes(self):
        for name in ("build_exe.bat", "실행.bat", "build_custom_win11_iso.bat"):
            text = (PKG / name).read_bytes().decode("utf-8-sig").replace("\r\n", "\n")
            self.assertEqual(batch_problems(text), [], name)

    def test_no_dead_block_after_exit(self):
        """exit /b 뒤에 남은 실행 안 되는 echo 블록이 없어야 한다(헷갈림 방지)."""
        text = (PKG / "실행.bat").read_bytes().decode("utf-8-sig")
        self.assertNotIn("창을 닫고 실행.bat 을 다시 더블클릭해 주세요.", text)


class TestDocs(unittest.TestCase):
    def test_usage_mentions_key_features(self):
        text = (PKG / "사용법.txt").read_text(encoding="utf-8")
        for word in ("WinCustomBuilder.exe", "♥ 제작자 후원", "Buy Me a Coffee",
                     "카카오페이", "송금 링크", "GitHub 베스트", "Trending",
                     "PowerToys", "LocalSend", "ShareX", "Flow Launcher",
                     "QuickLook", "EarTrumpet", "UniGetUI", "NanaZip",
                     "Jang Juyoung"):
            self.assertIn(word, text, word)

    def test_readme_has_build_and_donate(self):
        text = (PKG / "README_배포안내.txt").read_text(encoding="utf-8")
        for word in ("build_exe.bat", "https://buymeacoffee.com/ju78young",
                     "https://qr.kakaopay.com/281006011000015568749138", "GITHUB_BEST"):
            self.assertIn(word, text, word)

    def test_launcher_installs_python(self):
        """실행.bat 도 파이썬이 없으면 공식 설치 파일로 무인 설치를 시도한다."""
        text = (PKG / "실행.bat").read_text(encoding="utf-8", errors="replace")
        for word in ("call :INSTALL_PY 3.12.10", ":INSTALL_PY",
                     "python.org/ftp/python/%PYVER%/python-%PYVER%-amd64.exe",
                     "/quiet InstallAllUsers=0 PrependPath=1 Include_pip=1 Include_tcltk=1"):
            self.assertIn(word, text, word)
        labels = {line.strip()[1:].split()[0].upper()
                  for line in text.splitlines() if line.strip().startswith(":")}
        self.assertIn("INSTALL_PY", labels)
        self.assertIn("NOPYTHON", labels)

    def test_launcher_prefers_exe(self):
        text = (PKG / "실행.bat").read_text(encoding="utf-8", errors="replace")
        self.assertIn("WinCustomBuilder.exe", text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
