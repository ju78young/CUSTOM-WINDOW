# -*- coding: utf-8 -*-
"""온라인 확인 — 프로그램 목록의 실제 주소가 지금 열리는지 (python3 tests/run_tests.py --online)

· 내려받기 항목마다 최신 설치 파일 주소를 실제로 확인하고 200 응답인지 본다.
· 파일 이름이 glob 규칙과 맞는지도 함께 본다 (설치 스크립트가 그 파일을 찾는다).
· Ventoy 공식 ZIP 주소도 확인한다.
인터넷이 필요한 시험이라 기본 실행에서는 빠진다.
"""
import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
PKG = TESTS.parent
sys.path.insert(0, str(PKG))

import win_builder_core as core  # noqa: E402


class CatalogOnlineTest(unittest.TestCase):
    def _resolve(self, item):
        """GitHub 호출 제한(403 rate limit)이면 gh 명령(로그인됨)으로 대신 확인한다."""
        try:
            return core.resolve_download(item), ""
        except Exception as exc:
            message = str(exc)
            if "rate limit" not in message.lower() and "403" not in message:
                raise
            src = item.get("src") or {}
            if src.get("type") != "github":
                raise
            import json
            import subprocess
            out = subprocess.run(["gh", "api", "repos/%s/releases/latest" % src["repo"]],
                                 capture_output=True, text=True, timeout=60)
            if out.returncode != 0:
                raise
            import re
            data = json.loads(out.stdout)
            pattern = re.compile(src["asset"])
            assets = [a for a in data.get("assets", []) if pattern.match(a.get("name", ""))]
            if not assets:
                raise RuntimeError("최신 릴리스에 설치 파일이 없습니다 (%s)" % src["repo"])
            assets.sort(key=lambda a: a.get("size", 0), reverse=True)
            asset = assets[0]
            return ({"url": asset["browser_download_url"], "filename": asset["name"],
                     "size": int(asset.get("size") or 0), "version": data.get("tag_name", "")},
                    " (gh 로 확인)")

    def test_every_download_resolves(self):
        failures = []
        checked = 0
        for item in core.DOWNLOADS:
            try:
                info, _how = self._resolve(item)
            except Exception as exc:
                failures.append("%s: %s" % (item["id"], exc))
                continue
            self.assertTrue(info["url"].startswith("http"), item["id"])
            self.assertTrue(info["filename"], item["id"])
            ok, detail = core.url_ok(info["url"])
            checked += 1
            if not ok:
                failures.append("%s (%s): %s" % (item["id"], info["url"], detail))
        self.assertGreaterEqual(checked, len(core.DOWNLOADS) - 1)
        self.assertEqual(failures, [], "\n".join(failures))

    def test_new_programs_match_glob(self):
        import fnmatch
        for did in ("libreoffice", "pdfarranger", "pdfsam", "gimp", "pinta", "bleachbit"):
            item = core.catalog_item(did)
            info, _how = self._resolve(item)
            self.assertTrue(fnmatch.fnmatch(info["filename"].lower(), item["glob"].lower()),
                            "%s: %s vs %s" % (did, info["filename"], item["glob"]))

    def test_every_item_has_winget_fallback(self):
        """내려받기가 막힌 네트워크에서도 winget 으로 설치할 수 있어야 한다"""
        missing = [d["id"] for d in core.DOWNLOADS
                   if not core.winget_fallback_app(core.catalog_item(d["id"]))]
        self.assertEqual(missing, [], ", ".join(missing))

    def test_ventoy_zip_available(self):
        info = core.ventoy_release()
        self.assertIn("windows.zip", info["filename"])
        ok, detail = core.url_ok(info["url"])
        self.assertTrue(ok, detail)


if __name__ == "__main__":
    unittest.main(verbosity=2)
