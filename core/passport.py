"""Экспликация помещений из технического паспорта квартиры или дома -> список помещений.

В техпаспорте (РК) к поэтажному плану прилагается экспликация: номер помещения на плане, назначение,
площадь (общая, жилая, подсобная), высота. Таблицу можно скопировать из PDF/Excel или набрать вручную —
по строке на помещение, колонки через пробел, табуляцию или «;»:

    1  Коридор          6,8   2,70
    2  Жилая комната   17,3  17,3   2,70
    3  Кухня            9,1
    4  Санузел          2,5×1,8

Число вида «5×4» — длина и ширина. Первое отдельное число после названия — площадь, последнее число от 2 до
4,5 м в строке из нескольких чисел — высота. Номер на плане пишется в начало названия: «2. Жилая комната».
Положение комнат на плане задаётся потом на 3D-модели (кнопка «Планировка») или колонками X и Y.
"""
from __future__ import annotations

import re
from typing import List, Tuple

from .models import Room

WET = re.compile(r"ванн|санузел|с/у|туалет|уборн|душ", re.I)
_NUM = r"\d+(?:[.,]\d+)?"
SIZE = re.compile(rf"({_NUM})\s*[×xх*]\s*({_NUM})", re.I)
NUM = re.compile(_NUM)
HEAD = re.compile(r"назначени|наименовани|площад|экспликац|итого|всего", re.I)


def _f(s: str) -> float:
    return float(s.replace(",", "."))


def parse_explication(text: str) -> Tuple[List[Room], List[str]]:
    """Возвращает помещения и замечания по строкам, которые не удалось разобрать."""
    rooms: List[Room] = []
    notes: List[str] = []
    for raw in (text or "").splitlines():
        line = raw.strip().replace("\t", " ").replace(";", " ").replace("|", " ")
        if not line or HEAD.search(line) and not SIZE.search(line):
            continue
        m = re.match(r"^\s*(\d{1,3})\s*[.)]?\s+(?=\D)", line)
        no = m.group(1) if m else ""
        rest = line[m.end():] if m else line
        name_m = re.match(r"^([^\d]+?)\s*(?=\d|$)", rest)
        name = (name_m.group(1) if name_m else "").strip(" .,:-")
        tail = rest[name_m.end():] if name_m else rest
        if not name:
            notes.append(f"Не понял строку: «{raw.strip()}» — нет названия помещения")
            continue
        length = width = area = height = None
        size = SIZE.search(tail)
        if size:
            length, width = _f(size.group(1)), _f(size.group(2))
            tail = tail[:size.start()] + " " + tail[size.end():]
        nums = [_f(x) for x in NUM.findall(tail)]
        if nums and not size:
            area = nums[0]
        if len(nums) >= 2 and 2.0 <= nums[-1] <= 4.5 and nums[-1] != area:
            height = nums[-1]
        elif size and len(nums) == 1 and 2.0 <= nums[0] <= 4.5:
            height = nums[0]
        if not (area or (length and width)):
            notes.append(f"«{name}»: нет площади или размеров — помещение добавлено, заполните размеры")
        label = f"{no}. {name}" if no else name
        if any(r.name == label for r in rooms):
            label = f"{label} ({len(rooms) + 1})"
        rooms.append(Room(name=label, length=length, width=width, area=area, height=height,
                          wet=bool(WET.search(name)),
                          source="техпаспорт, экспликация" + (f", помещение №{no}" if no else "")))
    return rooms, notes
