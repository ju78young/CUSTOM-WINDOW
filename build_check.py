# -*- coding: utf-8 -*-
"""배포 폴더 점검 — build_exe.bat 이 빌드 끝에 부릅니다.

  사용:  python build_check.py [폴더]
         (기본: dist\\WinCustomBuilder)

  확인하는 것
    · WinCustomBuilder.exe 가 있는지
    · 프로그램이 실행 중에 읽는 파일(_build_iso.ps1, setup\\, 프리셋\\, 추가설치\\, tools\\)이
      exe 옆에 있는지
    · 안내문·사용 조건·오픈소스 고지가 있는지
    · network.ini.sample(수동 IP 예시)과 setup\\set_network.ps1 이 있는지
    · 후원 QR 그림(후원_QR.png)이 있는지           ← 후원 창에 필요
    · 배포본에 빌드 파일(스펙·배치)이 섞이지 않았는지
"""

from __future__ import annotations

import sys
from pathlib import Path

REQUIRED_FILES = [
    "WinCustomBuilder.exe",
    "_build_iso.ps1",
    "build_config.ini",
    "사용법.txt",
    "사용_조건_및_면책.txt",
    "THIRD_PARTY_LICENSES.txt",
    "후원_QR.png",
    "network.ini.sample",
]
REQUIRED_DIRS = ["setup", "프리셋", "추가설치", "tools"]
REQUIRED_SETUP = ["app_lib.ps1", "extra_apps.ps1", "set_network.ps1"]
NOT_FOR_USERS = ["build_exe.bat", "WinCustomBuilder.spec", "build_check.py", "tests"]


def check(folder: Path) -> dict:
    out = {"folder": str(folder), "missing": [], "warnings": [], "ok": True, "files": 0}
    if not folder.is_dir():
        out["missing"].append(str(folder))
        out["ok"] = False
        return out

    for name in REQUIRED_FILES:
        if not (folder / name).is_file():
            out["missing"].append(name)
    for name in REQUIRED_DIRS:
        if not (folder / name).is_dir():
            out["missing"].append(name + "/")
    for name in REQUIRED_SETUP:
        if not (folder / "setup" / name).is_file():
            out["missing"].append("setup/" + name)
    for name in NOT_FOR_USERS:
        if (folder / name).exists():
            out["warnings"].append("%s 는 배포본에 필요 없습니다 (지워도 됩니다)." % name)

    presets = list((folder / "프리셋").glob("*.json")) if (folder / "프리셋").is_dir() else []
    if not presets:
        out["warnings"].append("프리셋 폴더에 기본 프리셋이 없습니다.")
    qr = (folder / "후원_QR.png")
    if not qr.is_file() or qr.stat().st_size < 1000:
        out["warnings"].append("후원 QR 그림이 없거나 너무 작습니다 — 후원 창에 QR 대신 안내 문구가 나옵니다.")

    out["preset_count"] = len(presets)
    out["files"] = sum(1 for p in folder.rglob("*") if p.is_file())
    out["ok"] = not out["missing"]
    return out


def main(argv: list[str]) -> int:
    folder = Path(argv[1]) if len(argv) > 1 else Path("dist") / "WinCustomBuilder"
    r = check(folder)
    print("=" * 62)
    print("배포 폴더 점검: %s" % r["folder"])
    print("  파일 %d개 · 프리셋 %d개" % (r.get("files", 0), r.get("preset_count", 0)))
    if r["missing"]:
        print("  [X] 빠진 것:")
        for name in r["missing"]:
            print("     - %s" % name)
    if r["warnings"]:
        print("  [!] 확인할 것:")
        for msg in r["warnings"]:
            print("     - %s" % msg)
    if r["ok"]:
        print("  [OK] 필요한 파일이 모두 있습니다. (이 zip 을 그대로 올리면 됩니다)")
    print("=" * 62)
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
