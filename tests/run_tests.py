# -*- coding: utf-8 -*-
"""윈도우 커스텀 빌더 — 자동 테스트 전체

  python3 tests/run_tests.py            인터넷 없이 (엔진·화면·빌드 파일·문서)
  python3 tests/run_tests.py --online   내려받기 주소·winget ID 까지 실제 확인

윈도우 PC 없이도 돌 수 있도록, 화면은 fake_tk(대역)로 검사한다.
"""
import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))


def main(argv):
    online = "--online" in argv
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    names = ["test_core_public", "test_gui_standin", "test_v120_features",
             "test_gui_wizard", "test_build_files"]
    if online:
        names.append("test_github_best_online")
        names.append("test_v120_online")
    for name in names:
        suite.addTests(loader.loadTestsFromName(name))
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    print()
    print("=" * 62)
    print("테스트 %d개 · 실패 %d · 오류 %d%s" % (
        result.testsRun, len(result.failures), len(result.errors),
        "" if online else "  (온라인 확인은 --online)"))
    print("=" * 62)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
