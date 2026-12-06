"""Рисует static/logo.svg: изометрический куб из трёх граней с зазорами.

Верх — чернила, левая грань — уголь (акцент), правая — только контур: «объём, который ещё
предстоит посчитать». Запуск из корня проекта:  python tools/logo.py
"""
from pathlib import Path

INK, EMBER, PAPER = "#26251e", "#f54e00", "#f7f7f4"
C, R = (20.0, 20.5), 14.2          # центр куба и радиус шестиугольника
SHRINK = 0.72                      # грани ужимаются к своему центру — получаются зазоры
ROUND = 2.2                        # скругление углов (обводка того же цвета)

c30, s30 = 0.8660254, 0.5
top = (C[0], C[1] - R)
ur, lr = (C[0] + R * c30, C[1] - R * s30), (C[0] + R * c30, C[1] + R * s30)
bottom = (C[0], C[1] + R)
ll, ul = (C[0] - R * c30, C[1] + R * s30), (C[0] - R * c30, C[1] - R * s30)


def face(points):
    cx = sum(p[0] for p in points) / len(points)
    cy = sum(p[1] for p in points) / len(points)
    pts = [(cx + (x - cx) * SHRINK, cy + (y - cy) * SHRINK) for x, y in points]
    return " ".join(f"{x:.2f},{y:.2f}" for x, y in pts)


svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 40" width="40" height="40">
  <rect width="40" height="40" rx="8" fill="{PAPER}"/>
  <g stroke-linejoin="round">
    <polygon points="{face([top, ur, C, ul])}" fill="{INK}" stroke="{INK}" stroke-width="{ROUND}"/>
    <polygon points="{face([ul, C, bottom, ll])}" fill="{EMBER}" stroke="{EMBER}" stroke-width="{ROUND}"/>
    <polygon points="{face([C, ur, lr, bottom])}" fill="none" stroke="{INK}" stroke-width="1.7"/>
  </g>
</svg>
"""
out = Path(__file__).resolve().parent.parent / "static" / "logo.svg"
out.write_text(svg, encoding="utf-8")
print(svg)
