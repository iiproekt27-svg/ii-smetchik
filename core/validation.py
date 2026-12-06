"""Проверка данных объекта перед расчётом и автозаполнение площади и периметра.

check() находит отрицательные и нулевые размеры, помещения без размеров, повторяющиеся названия, проёмы
с несуществующим помещением и т. п. sanitize() убирает из расчёта то, что посчитать нельзя (отрицательная
длина дала бы отрицательную стоимость), а autofill() дописывает площадь и периметр по длине и ширине.
"""
from __future__ import annotations

from collections import Counter
from typing import List, Optional, Tuple

from .models import ObjectSpec, Room

ROOM_NUMS = {"length": "длина", "width": "ширина", "area": "площадь", "perimeter": "периметр",
             "height": "высота"}
H_MIN, H_MAX = 2.0, 6.0


def _f(v: float) -> str:
    return f"{v:g}".replace(".", ",")


def check(spec: ObjectSpec, rate_codes=None) -> Tuple[List[str], List[str]]:
    """(ошибки, предупреждения). Ошибки — то, что не попадёт в смету или посчитается неверно."""
    errors: List[str] = []
    warns: List[str] = []
    if not spec.rooms:
        warns.append("Нет ни одного помещения: добавьте строку в таблицу «Помещения» (кнопка «+» под таблицей).")
    names = Counter(r.name.strip().lower() for r in spec.rooms)
    for name, n in names.items():
        if n > 1:
            shown = next(r.name for r in spec.rooms if r.name.strip().lower() == name)
            warns.append(f"Помещение «{shown}» встречается {n} раза — в разбивке по помещениям и на 3D-модели они "
                         f"сольются. Переименуйте, например «{shown} 2».")
    for r in spec.rooms:
        for field, label in ROOM_NUMS.items():
            v = getattr(r, field)
            if v is not None and v <= 0:
                errors.append(f"«{r.name}»: {label} {_f(v)} — должна быть больше нуля, значение не учтено.")
        ok = lambda v: v is not None and v > 0
        has_lw = ok(r.length) and ok(r.width)
        if not has_lw and not ok(r.area):
            if ok(r.length) or ok(r.width):
                errors.append(f"«{r.name}»: задана только {'длина' if ok(r.length) else 'ширина'} — "
                              "добавьте вторую сторону или площадь, иначе помещение не попадёт в смету.")
            else:
                errors.append(f"«{r.name}»: нет ни длины с шириной, ни площади — помещение не попадёт в смету.")
        if ok(r.height) and not H_MIN <= r.height <= H_MAX:
            warns.append(f"«{r.name}»: высота {_f(r.height)} м — проверьте (обычно {_f(H_MIN)}–{_f(H_MAX)} м).")
        if has_lw and ok(r.area) and abs(r.area - r.length * r.width) > 0.1 * r.length * r.width:
            warns.append(f"«{r.name}»: площадь {_f(r.area)} м² не сходится с {_f(r.length)}×{_f(r.width)} = "
                         f"{_f(round(r.length * r.width, 2))} м². В расчёт идёт заданная площадь.")
    room_names = {r.name.strip().lower() for r in spec.rooms}
    for o in spec.openings:
        what = {"door": "Дверь", "entrance_door": "Входная дверь", "window": "Окно"}.get(o.kind, "Проём")
        if o.width <= 0 or o.height <= 0:
            errors.append(f"{what} {_f(o.width)}×{_f(o.height)}: размеры должны быть больше нуля — проём не учтён.")
        if o.count < 1:
            errors.append(f"{what} {_f(o.width)}×{_f(o.height)}: количество {o.count} — должно быть 1 или больше.")
        if o.room and o.room.strip().lower() not in room_names:
            warns.append(f"{what} {_f(o.width)}×{_f(o.height)} привязан к помещению «{o.room}», а такого нет в "
                         "таблице — выберите помещение из списка.")
    for p in spec.partitions:
        if p.length <= 0:
            errors.append(f"Перегородка длиной {_f(p.length)} м: длина должна быть больше нуля — не учтена.")
        if p.height is not None and p.height <= 0:
            errors.append(f"Перегородка: высота {_f(p.height)} м — должна быть больше нуля, взята общая высота.")
    for e in spec.extra_works:
        if e.quantity <= 0:
            errors.append(f"Доп. работа {e.rate_code}: количество {_f(e.quantity)} — должно быть больше нуля, "
                          "не учтена.")
        if rate_codes is not None and e.rate_code not in rate_codes:
            errors.append(f"Доп. работа {e.rate_code}: такого кода нет в справочнике — выберите код из списка.")
    return errors, warns


def sanitize(spec: ObjectSpec) -> ObjectSpec:
    """Копия без значений, которые нельзя посчитать: размеры ≤ 0 → пусто, такие проёмы и работы — убраны."""
    new = spec.model_copy(deep=True)
    for r in new.rooms:
        for field in ROOM_NUMS:
            v = getattr(r, field)
            if v is not None and v <= 0:
                setattr(r, field, None)
    new.openings = [o for o in new.openings if o.width > 0 and o.height > 0 and o.count >= 1]
    for p in new.partitions:
        if p.height is not None and p.height <= 0:
            p.height = None
    new.partitions = [p for p in new.partitions if p.length > 0]
    new.extra_works = [e for e in new.extra_works if e.quantity > 0]
    return new


def _auto(l: Optional[float], w: Optional[float]) -> Tuple[Optional[float], Optional[float]]:
    if l and w and l > 0 and w > 0:
        return round(l * w, 2), round(2 * (l + w), 2)
    return None, None


def autofill(rooms: List[Room], old: List[Room]) -> Tuple[List[Room], List[str]]:
    """Площадь и периметр по длине и ширине.

    Пустое поле заполняется. Заполненное раньше автоматически (оно совпадает с прежними длиной × шириной)
    пересчитывается, когда длину или ширину поменяли. Значение, которое ввели вручную, не трогается.
    Возвращает (помещения, названия помещений, где что-то дописано)."""
    before = {}
    for r in old:
        before.setdefault(r.name, r)
    out, changed = [], []
    for r in rooms:
        a, p = _auto(r.length, r.width)
        if a is None:
            out.append(r)
            continue
        prev = before.get(r.name)
        pa, pp = _auto(prev.length, prev.width) if prev else (None, None)
        moved = prev is not None and (prev.length, prev.width) != (r.length, r.width)
        upd = {}
        if r.area is None or (moved and pa is not None and r.area == prev.area and abs(r.area - pa) < 0.006):
            if r.area != a:
                upd["area"] = a
        if r.perimeter is None or (moved and pp is not None and r.perimeter == prev.perimeter
                                   and abs(r.perimeter - pp) < 0.006):
            if r.perimeter != p:
                upd["perimeter"] = p
        if upd:
            changed.append(r.name)
            r = r.model_copy(update=upd)
        out.append(r)
    return out, changed
