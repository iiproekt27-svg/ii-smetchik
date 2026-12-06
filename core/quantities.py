"""ObjectSpec -> ведомость объёмов работ (ВОР).

Расчёт полностью детерминированный: ИИ только извлекает размеры и состав работ,
а арифметику делает этот модуль. У каждой строки есть формула и источник.
"""
from __future__ import annotations

import math
from typing import List, Tuple

from .models import ObjectSpec, QtyLine, Room

FLOOR_CODE = {"laminate": "FLR-04", "porcelain_tile": "FLR-05", "linoleum": "FLR-06", "parquet": "FLR-07"}
PLINTH_FLOORS = {"laminate", "linoleum", "parquet"}
WALL_CODES = {
    "paint": ["WAL-03", "WAL-02", "WAL-04"],
    "wallpaper": ["WAL-03", "WAL-02", "WAL-05"],
    "tile": ["WAL-03", "WAL-06"],
    "decor_plaster": ["WAL-03", "WAL-07"],
}
CEILING_CODES = {"stretch": ["CEI-01"], "gkl_paint": ["CEI-02", "CEI-03"], "paint": ["CEI-03"], "rack": ["CEI-04"]}
PARTITION_CODE = {"gkl": "PRT-01", "gasblock": "PRT-02", "brick": "PRT-03"}
WATERPROOF_UPTURN = 0.2  # заведение гидроизоляции на стены, м


def _r(x: float) -> float:
    return round(float(x), 2)


def room_geometry(room: Room) -> Tuple[float, float, str, List[str]]:
    """Возвращает (площадь, периметр, текст формулы, предупреждения)."""
    warns: List[str] = []
    if room.length and room.width:
        area = room.area or room.length * room.width
        per = room.perimeter or 2 * (room.length + room.width)
        # площадь и периметр, дописанные автоматически по длине и ширине, — это та же формула, а не «задано»
        own_s = room.area and abs(room.area - room.length * room.width) > 0.006
        own_p = room.perimeter and abs(room.perimeter - 2 * (room.length + room.width)) > 0.006
        s_txt = f"S = {room.area} (задано)" if own_s else f"S = {room.length}×{room.width}"
        p_txt = f"P = {room.perimeter} (задан)" if own_p else f"P = 2×({room.length}+{room.width})"
        f = f"{s_txt}; {p_txt}"
    elif room.area:
        area = room.area
        if room.perimeter:
            per = room.perimeter
            f = f"S = {room.area}, P = {room.perimeter} (заданы)"
        else:
            per = 4 * math.sqrt(area)
            f = f"S = {room.area}; P ≈ 4×√S (помещение принято квадратным)"
            warns.append(f"«{room.name}»: периметр не задан, принят 4×√S = {per:.2f} м")
    else:
        area, per, f = 0.0, 0.0, "нет размеров"
        warns.append(f"«{room.name}»: нет ни размеров, ни площади — помещение не посчитано")
    return area, per, f, warns


def build_quantities(spec: ObjectSpec, rates=None) -> Tuple[List[QtyLine], List[str]]:
    lines: List[QtyLine] = []
    warnings: List[str] = []
    room_names = {r.name.strip().lower() for r in spec.rooms}

    def add(code, qty, formula, source, room=""):
        if qty is None or qty <= 0:
            return
        name, unit = code, ""
        if rates is not None and code in rates.index:
            name, unit = rates.loc[code, "name"], rates.loc[code, "unit"]
        elif rates is not None:
            warnings.append(f"Код {code} отсутствует в справочнике расценок")
        lines.append(QtyLine(rate_code=code, name=str(name), unit=str(unit), quantity=_r(qty),
                             formula=formula, source=source, room=room))

    for o in spec.openings:
        if o.room and o.room.strip().lower() not in room_names:
            warnings.append(f"Проём {o.kind} {o.width}×{o.height} привязан к неизвестному помещению «{o.room}» — "
                            f"не вычтен из площади стен")

    total_floor = 0.0
    for room in spec.rooms:
        area, per, geo_f, w = room_geometry(room)
        warnings += w
        if area <= 0:
            continue
        total_floor += area
        h = room.height or spec.ceiling_height
        src = room.source or "исходные данные"
        rname = room.name
        ops = [o for o in spec.openings if o.room and o.room.strip().lower() == rname.strip().lower()]
        op_area = sum(o.width * o.height * o.count for o in ops)
        door_w = sum(o.width * o.count for o in ops if o.kind in ("door", "entrance_door"))
        wall_gross = per * h
        wall_net = max(wall_gross - op_area, 0)
        wall_f = f"{geo_f}; Sстен = P×h − Sпроёмов = {per:.2f}×{h} − {op_area:.2f}"

        if room.screed:
            add("FLR-01", area, f"{geo_f}", src, rname)
        if room.wet:
            add("FLR-03", area + WATERPROOF_UPTURN * per,
                f"S + {WATERPROOF_UPTURN}×P = {area:.2f} + {WATERPROOF_UPTURN}×{per:.2f}", src, rname)
        if room.floor_finish in FLOOR_CODE:
            add(FLOOR_CODE[room.floor_finish], area, geo_f, src, rname)
        if room.floor_finish in PLINTH_FLOORS:
            add("FLR-08", per - door_w, f"P − ширина дверей = {per:.2f} − {door_w:.2f}", src, rname)
        if room.plaster_walls:
            add("WAL-01", wall_net, wall_f, src, rname)
        for code in WALL_CODES.get(room.wall_finish, []):
            add(code, wall_net, wall_f, src, rname)
        for code in CEILING_CODES.get(room.ceiling_finish, []):
            add(code, area, f"Sпотолка = Sпола; {geo_f}", src, rname)

    for o in spec.openings:
        where = f" ({o.room})" if o.room else ""
        if o.kind == "door":
            add("OPN-01", o.count, f"{o.count} шт {o.width}×{o.height}{where}", "проёмы", o.room or "")
            add("OPN-02", o.count, f"{o.count} шт{where}", "проёмы", o.room or "")
        elif o.kind == "entrance_door":
            add("OPN-03", o.count, f"{o.count} шт{where}", "проёмы", o.room or "")
        elif o.kind == "window":
            add("OPN-04", o.width * o.height * o.count, f"{o.width}×{o.height}×{o.count}", "проёмы", o.room or "")
            add("OPN-05", (2 * o.height + o.width) * o.count,
                f"(2×{o.height}+{o.width})×{o.count}", "проёмы", o.room or "")

    for p in spec.partitions:
        h = p.height or spec.ceiling_height
        add(PARTITION_CODE[p.material], p.length * h, f"L×h = {p.length}×{h}", "перегородки", p.room or "")

    cleaning = total_floor > 0 and any(r.floor_finish != "none" or r.wall_finish != "none" for r in spec.rooms)
    # Защита от двойного счёта: работы, которые уже посчитаны по формулам, из «доп. работ» не берём.
    auto_codes = {ln.rate_code for ln in lines} | ({"OTH-01"} if cleaning else set())
    for e in spec.extra_works:
        if e.rate_code in auto_codes:
            warnings.append(f"Доп. работа {e.rate_code} ({e.quantity}) не учтена: эта позиция уже посчитана "
                            f"по формулам из данных помещений. Чтобы изменить объём, поправьте помещения.")
            continue
        add(e.rate_code, e.quantity, e.reason, "дополнительно (ИИ/пользователь)")

    if cleaning:
        add("OTH-01", total_floor, "сумма площадей пола всех помещений", "расчёт")

    return lines, warnings
