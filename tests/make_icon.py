# -*- coding: utf-8 -*-
"""WinCustomBuilder 아이콘 만들기 (아이콘.ico · 아이콘.png)

  python3 tests/make_icon.py

파란 창(윈도우) + 초록 체크(설치 완료) 모양을 직접 그립니다.
저작권 걱정 없는 자체 제작 아이콘이라 배포에 그대로 넣을 수 있습니다.
"""
from pathlib import Path

from PIL import Image, ImageDraw

PKG = Path(__file__).resolve().parents[1]
S = 512  # 크게 그린 뒤 줄여서 부드럽게


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def draw(size=S):
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # 둥근 사각형 배경 (위→아래 파란 그라데이션)
    top, bottom = (21, 101, 192), (10, 44, 84)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle([(0, 0), (size - 1, size - 1)], radius=size // 6, fill=255)
    grad = Image.new("RGBA", (size, size))
    gd = ImageDraw.Draw(grad)
    for y in range(size):
        gd.line([(0, y), (size, y)], fill=lerp(top, bottom, y / (size - 1)) + (255,))
    img.paste(grad, (0, 0), mask)

    # 창(윈도우) 모양
    left, right = int(size * 0.16), int(size * 0.84)
    top_y, bottom_y = int(size * 0.20), int(size * 0.78)
    frame = [left, top_y, right, bottom_y]
    d.rounded_rectangle(frame, radius=size // 22, fill=(255, 255, 255, 235))

    # 창 안쪽(파란 작업 영역) + 제목 줄
    pad = int(size * 0.035)
    inner = [left + pad, top_y + int(size * 0.10), right - pad, bottom_y - pad]
    d.rectangle(inner, fill=(13, 60, 107, 255))
    d.line([(left + 2, top_y + int(size * 0.10)), (right - 2, top_y + int(size * 0.10))],
           fill=(200, 214, 231, 255), width=max(2, size // 90))

    # 창 속 네 칸 (윈도우 로고 느낌) — 왼쪽 두 칸은 밝게
    w = inner[2] - inner[0]
    h = inner[3] - inner[1]
    gx = int(w * 0.06)
    gy = int(h * 0.09)
    cell_w = (w - gx * 3) // 2
    cell_h = (h - gy * 3) // 2
    colors = [(255, 255, 255, 235), (255, 255, 255, 150), (255, 255, 255, 150), (255, 255, 255, 90)]
    k = 0
    for r in range(2):
        for c in range(2):
            x0 = inner[0] + gx + c * (cell_w + gx)
            y0 = inner[1] + gy + r * (cell_h + gy)
            d.rounded_rectangle([x0, y0, x0 + cell_w, y0 + cell_h], radius=size // 90, fill=colors[k])
            k += 1

    # 초록 체크 배지 (설치 완료)
    r_badge = int(size * 0.20)
    cx, cy = int(size * 0.79), int(size * 0.79)
    d.ellipse([cx - r_badge, cy - r_badge, cx + r_badge, cy + r_badge], fill=(23, 128, 61, 255),
              outline=(255, 255, 255, 255), width=max(3, size // 64))
    d.line([(cx - r_badge * 0.46, cy + r_badge * 0.02),
            (cx - r_badge * 0.10, cy + r_badge * 0.38),
            (cx + r_badge * 0.48, cy - r_badge * 0.36)],
           fill=(255, 255, 255, 255), width=max(6, size // 30), joint="curve")
    return img


def main():
    big = draw()
    png = PKG / "아이콘.png"
    big.save(png)
    sizes = [(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (24, 24), (16, 16)]
    big.save(PKG / "아이콘.ico", sizes=sizes)
    print("saved:", png)
    print("saved:", PKG / "아이콘.ico")


if __name__ == "__main__":
    main()
