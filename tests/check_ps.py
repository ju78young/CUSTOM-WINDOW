# -*- coding: utf-8 -*-
"""PowerShell 문법 검사 — tree-sitter-powershell 파서로 ERROR 노드를 찾는다."""
import sys
from pathlib import Path

from tree_sitter import Language, Parser
import tree_sitter_powershell as tsp

LANG = Language(tsp.language())
parser = Parser(LANG)


import re

SIZE_RE = re.compile(rb"(\d(?:\.\d+)?)\s*(GB|MB|KB|TB|PB)\b")


def check(path: Path):
    data = path.read_bytes()
    # tree-sitter-powershell 파서는 대문자 배수 표기(1GB)를 못 읽는다 → 소문자로 바꿔 검사
    orig = data
    # 길이를 그대로 두고 숫자로 바꿔(1GB → 100) 위치가 어긋나지 않게 한다
    def _num(m):
        return b"1" + b"0" * (len(m.group(0)) - 1)
    data = SIZE_RE.sub(_num, data)
    tree = parser.parse(data)
    errors = []

    def walk(node):
        if node.type == "ERROR" or node.is_missing:
            text = orig[node.start_byte:node.end_byte].decode("utf-8", "replace")[:120]
            errors.append((node.start_point[0] + 1, node.type, text.replace("\n", " ")))
        for child in node.children:
            walk(child)

    walk(tree.root_node)
    # 위치는 원본과 같게 유지된다(치환은 길이를 바꾸지 않음: 'GB'→'gb', 공백 추가 없음)

    return errors


def main(paths):
    bad = 0
    for p in paths:
        p = Path(p)
        errs = check(p)
        if errs:
            bad += 1
            print("FAIL", p)
            for line, kind, text in errs[:10]:
                print("   line %d %s: %s" % (line, kind, text))
        else:
            print("OK  ", p)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
