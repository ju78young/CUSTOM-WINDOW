# -*- coding: utf-8 -*-
"""GitHub 베스트 — 실제 주소 검증 (인터넷 필요)

  python3 tests/test_github_best_online.py

확인하는 것
  · 설치 파일이 있는 6종: 최신 릴리스에서 asset 이름이 정규식과 맞게 찾아지는지,
    그 주소가 실제로 열리는지(HTTP 200, 크기), .exe/.msi 인지
  · winget 8종 전부: microsoft/winget-pkgs 에 매니페스트가 있고 PackageIdentifier 가
    이 프로그램이 쓰는 값과 같은지 (EarTrumpet·NanaZip 은 이걸로 설치한다)
"""
import json
import sys
import unittest
import urllib.error
import urllib.request
from pathlib import Path

PKG = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PKG))
import win_builder_core as core  # noqa: E402


def _is_rate_limit(exc) -> bool:
    """GitHub API 시간당 호출 제한(403)인지 — 이때는 실패가 아니라 '나중에 다시'."""
    return isinstance(exc, urllib.error.HTTPError) and exc.code in (403, 429)


class TestGithubAssets(unittest.TestCase):
    def test_download_items_resolve_and_open(self):
        problems = []
        for item in core.GITHUB_BEST:
            if not item.get("src"):
                continue
            with self.subTest(item=item["id"]):
                try:
                    info = core.resolve_download(item)
                except Exception as exc:                  # noqa: BLE001
                    if _is_rate_limit(exc):
                        self.skipTest("GitHub API 호출 제한(403) — 한 시간 뒤 다시 실행하세요")
                    raise
                self.assertTrue(info["url"].startswith("https://"), info["url"])
                self.assertRegex(info["filename"], r"\.(exe|msi)$")
                self.assertGreater(info["size"], 500 * 1024, (item["id"], info["size"]))
                ok, detail = core.url_ok(info["url"])
                if not ok:
                    problems.append((item["id"], info["url"], detail))
                print("  %-12s %-42s %s" % (item["id"], info["filename"],
                                            core.human_size(info["size"])))
        self.assertEqual(problems, [], "열리지 않는 주소: %r" % (problems,))

    def test_winget_manifests_exist(self):
        """winget 으로 설치하는 항목은 winget-pkgs 매니페스트로 ID 를 확인한다."""
        missing = []
        for item in core.GITHUB_BEST:
            pid = item.get("winget_id")
            self.assertTrue(pid, item["id"])
            publisher, _, package = pid.partition(".")
            path = "manifests/%s/%s/%s" % (publisher[0].lower(), publisher, package)
            url = "https://api.github.com/repos/microsoft/winget-pkgs/contents/" + path
            try:
                req = urllib.request.Request(url, headers={"User-Agent": core.UA,
                                                           "Accept": "application/vnd.github+json"})
                with urllib.request.urlopen(req, timeout=30) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(data, (item["id"], path))
                print("  %-12s winget id %-38s %d개 버전" % (item["id"], pid, len(data)))
            except Exception as exc:                      # noqa: BLE001
                if _is_rate_limit(exc):
                    self.skipTest("GitHub API 호출 제한(403) — 한 시간 뒤 다시 실행하세요")
                missing.append((item["id"], pid, str(exc)))
        self.assertEqual(missing, [], "winget 매니페스트를 찾지 못함: %r" % (missing,))

    def test_winget_only_items_use_winget_source(self):
        apps = {a["id"]: a for a in core.find_winget_programs()}
        for iid in ("eartrumpet", "nanazip"):
            app = apps["winget:" + iid]
            self.assertEqual(app["source"], "winget")
            self.assertTrue(app["winget_id"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
