"""Точная геометрия из DXF (ezdxf) -> ObjectSpec.

Соглашения по слоям (их можно настроить ниже):
* помещения — замкнутые полилинии на слое с ROOM / ПОМЕЩ / AREA в названии
  (если таких слоёв нет — все замкнутые полилинии площадью > 1 м²);
* название помещения — TEXT/MTEXT внутри контура;
* двери/окна — вставки блоков, в имени которых DOOR/ДВЕР или WIN/ОКН;
  ширина — атрибут W/WIDTH/ШИРИНА или габарит блока;
* новые перегородки — линии/полилинии на слое PARTITION / ПЕРЕГ.
"""
from __future__ import annotations

import math
import re
from typing import List, Optional, Tuple

import ezdxf
from ezdxf import bbox

from .models import ObjectSpec, Opening, Partition, Room

ROOM_LAYER = re.compile(r"room|помещ|area|зона", re.I)
PART_LAYER = re.compile(r"partition|перег", re.I)
DOOR_BLOCK = re.compile(r"door|двер|entr", re.I)
ENTR_BLOCK = re.compile(r"entr|вход", re.I)
WIN_BLOCK = re.compile(r"win|окн|окно", re.I)
UNIT_SCALE = {1: 0.0254, 2: 0.3048, 4: 0.001, 5: 0.01, 6: 1.0}
UNIT_NAMES = {1: "дюймы", 2: "футы", 4: "миллиметры", 5: "сантиметры", 6: "метры"}

Pt = Tuple[float, float]
# В DXF до R2007 символы вне кодовой страницы чертежа записываются как \U+0417 — переводим обратно в буквы
UNICODE_ESC = re.compile(r"\\U\+([0-9A-Fa-f]{4})")
# Площадь в конце подписи («Гостиная 21,84 м2», «Кухня 12 м²») отрезаем, номер комнаты («Спальня 2») — оставляем
AREA_SUFFIX = re.compile(r"\s*(\d+[.,]\d+\s*(м2|м²|m2)?|\d+\s*(м2|м²|m2))\s*$", re.I)


def _area(pts: List[Pt]) -> float:
    return abs(sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]))) / 2


def _perimeter(pts: List[Pt]) -> float:
    return sum(math.dist(a, b) for a, b in zip(pts, pts[1:] + pts[:1]))


def _inside(p: Pt, poly: List[Pt]) -> bool:
    x, y = p
    res = False
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1 + 1e-12) + x1:
            res = not res
    return res


def _dist_to_poly(p: Pt, poly: List[Pt]) -> float:
    best = float("inf")
    for a, b in zip(poly, poly[1:] + poly[:1]):
        ax, ay, bx, by = *a, *b
        dx, dy = bx - ax, by - ay
        t = 0.0 if dx == dy == 0 else max(0, min(1, ((p[0] - ax) * dx + (p[1] - ay) * dy) / (dx * dx + dy * dy)))
        best = min(best, math.dist(p, (ax + t * dx, ay + t * dy)))
    return best


def _poly_points(e) -> Optional[List[Pt]]:
    if e.dxftype() == "LWPOLYLINE" and e.closed:
        return [(x, y) for x, y, *_ in e.get_points()]
    if e.dxftype() == "POLYLINE" and e.is_closed:
        return [(v.dxf.location.x, v.dxf.location.y) for v in e.vertices]
    return None


def _scale(doc, raw_polys: List[List[Pt]]) -> Tuple[float, str]:
    units = doc.header.get("$INSUNITS", 0)
    if units in UNIT_SCALE:
        return UNIT_SCALE[units], f"Единицы чертежа — {UNIT_NAMES[units]} (заданы в настройках чертежа)"
    ext = max((max(x for x, _ in p) - min(x for x, _ in p) for p in raw_polys), default=0)
    if ext > 200:
        return 0.001, "Единицы чертежа не заданы: по масштабу координат приняты миллиметры"
    return 1.0, "Единицы чертежа не заданы: приняты метры"


def _place_on_plan(rooms: List[Room], polys: List[Tuple[str, List[Pt]]]) -> None:
    """Положение помещений на плане, как на чертеже: X — от левого края, Y — от верхнего края, м.
    У прямоугольных контуров заполняются и длина (по горизонтали чертежа) с шириной (по вертикали)."""
    if not polys:
        return
    left = min(x for _, p in polys for x, _ in p)
    top = max(y for _, p in polys for _, y in p)
    for room, (_, pts) in zip(rooms, polys):
        xs, ys = [x for x, _ in pts], [y for _, y in pts]
        bw, bh = max(xs) - min(xs), max(ys) - min(ys)
        room.x, room.y = round(min(xs) - left, 3), round(top - max(ys), 3)
        corners = {(round(x, 3), round(y, 3)) for x, y in pts}
        if len(corners) == 4 and abs(bw * bh - _area(pts)) <= 0.01 * bw * bh:
            room.length, room.width = round(bw, 3), round(bh, 3)


def read_dxf(path, ceiling_height: float = 2.7, door_height: float = 2.1, window_height: float = 1.5) -> ObjectSpec:
    doc = ezdxf.readfile(path)
    msp = doc.modelspace()
    assumptions: List[str] = []

    closed = [(e, pts) for e in msp.query("LWPOLYLINE POLYLINE") if (pts := _poly_points(e))]
    room_polys = [(e, p) for e, p in closed if ROOM_LAYER.search(e.dxf.layer)]
    if not room_polys:
        room_polys = [(e, p) for e, p in closed if not PART_LAYER.search(e.dxf.layer)]
        assumptions.append("Слой помещений (ROOM/ПОМЕЩ) не найден — помещениями считаются все замкнутые полилинии")
    k, note = _scale(doc, [p for _, p in room_polys])
    assumptions.append(note)

    texts = []
    for t in msp.query("TEXT MTEXT"):
        txt = t.plain_text() if t.dxftype() == "MTEXT" else t.dxf.text
        ins = t.dxf.insert
        txt = UNICODE_ESC.sub(lambda m: chr(int(m.group(1), 16)), txt)
        texts.append(((ins.x, ins.y), txt.strip()))

    rooms: List[Room] = []
    polys_m: List[Tuple[str, List[Pt]]] = []
    for i, (e, pts) in enumerate(room_polys, 1):
        pm = [(x * k, y * k) for x, y in pts]
        a = _area(pm)
        if a < 1.0:
            continue
        label = next((txt for p, txt in texts if _inside(p, pts) and txt), f"Помещение {i}")
        name = AREA_SUFFIX.sub("", label).strip() or f"Помещение {i}"
        if any(r.name == name for r in rooms):
            name = f"{name} {i}"
        rooms.append(Room(name=name, area=round(a, 2), perimeter=round(_perimeter(pm), 2),
                          source=f"DXF: слой «{e.dxf.layer}», контур №{i}"))
        polys_m.append((name, pm))
    _place_on_plan(rooms, polys_m)

    openings: List[Opening] = []
    for ins in msp.query("INSERT"):
        bname = ins.dxf.name
        kind = "entrance_door" if ENTR_BLOCK.search(bname) else "door" if DOOR_BLOCK.search(bname) \
            else "window" if WIN_BLOCK.search(bname) else None
        if not kind:
            continue
        width = None
        for att in ins.attribs:
            if att.dxf.tag.upper() in ("W", "WIDTH", "ШИРИНА"):
                try:
                    width = float(att.dxf.text.replace(",", ".")) * k
                except ValueError:
                    pass
        if width is None:
            ext = bbox.extents(doc.blocks[bname])
            if ext.has_data:
                width = max(ext.size.x * abs(ins.dxf.xscale), ext.size.y * abs(ins.dxf.yscale)) * k
        width = round(width or 0.9, 2)
        p = (ins.dxf.insert.x * k, ins.dxf.insert.y * k)
        room = None
        if polys_m:
            inside = [n for n, poly in polys_m if _inside(p, poly)]
            room = inside[0] if inside else min(polys_m, key=lambda np_: _dist_to_poly(p, np_[1]))[0]
        h = window_height if kind == "window" else door_height
        openings.append(Opening(kind=kind, width=width, height=h, room=room))
    if openings:
        assumptions.append(f"Высота дверей принята {door_height} м, окон — {window_height} м (в DXF её нет)")

    partitions: List[Partition] = []
    for e in msp.query("LINE LWPOLYLINE"):
        if not PART_LAYER.search(e.dxf.layer):
            continue
        if e.dxftype() == "LINE":
            length = math.dist((e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y))
        else:
            pts = [(x, y) for x, y, *_ in e.get_points()]
            segs = list(zip(pts, pts[1:] + (pts[:1] if e.closed else [])))
            length = sum(math.dist(a, b) for a, b in segs)
        partitions.append(Partition(length=round(length * k, 2)))

    return ObjectSpec(object_name="Объект из DXF", ceiling_height=ceiling_height, rooms=rooms,
                      openings=openings, partitions=partitions, assumptions=assumptions)
