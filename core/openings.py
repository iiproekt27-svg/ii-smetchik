"""Привязка проёмов к помещениям.

Без помещения проём не вычитается из площади стен и не виден на 3D-модели. ИИ иногда возвращает проёмы
одной строкой («4 двери 0,9×2,1») без помещения — тогда раскладываем их по типовым правилам и пишем об
этом допущение, чтобы пользователь мог поправить привязку в таблице «Проёмы».
"""
from __future__ import annotations

from collections import Counter
from typing import Dict, List, Optional

from .models import ObjectSpec, Opening, Room

WET = ("санузел", "ванн", "туалет", "с/у", "уборн", "душев")
HALL = ("коридор", "прихож", "холл", "тамбур")
KITCHEN = ("кухн",)
STORE = ("кладов", "гардероб", "балкон", "лоджи", "постироч")
KIND_TEXT = {"door": "межкомнатная дверь", "entrance_door": "входная дверь", "window": "окно"}


def _kind(room: Room) -> str:
    n = room.name.lower()
    if room.wet or any(w in n for w in WET):
        return "wet"
    if any(w in n for w in HALL):
        return "hall"
    if any(w in n for w in KITCHEN):
        return "kitchen"
    if any(w in n for w in STORE):
        return "store"
    return "living"


def _area(room: Room) -> float:
    if room.length and room.width:
        return room.length * room.width
    return room.area or 0.0


def _match(name: Optional[str], rooms: List[Room]) -> Optional[str]:
    """Имя помещения из rooms для имени проёма: точное, без регистра или по началу слова."""
    if not name or not name.strip():
        return None
    key = name.strip().lower()
    for r in rooms:
        if r.name.strip().lower() == key:
            return r.name
    for r in rooms:
        rn = r.name.strip().lower()
        if rn.startswith(key) or key.startswith(rn):
            return r.name
    return None


def link_openings(spec: ObjectSpec) -> ObjectSpec:
    """Возвращает копию spec, где у каждого проёма есть помещение. Существующие привязки не трогает."""
    if not spec.rooms or not spec.openings:
        return spec
    rooms = sorted(spec.rooms, key=_area, reverse=True)
    by_kind: Dict[str, List[str]] = {}
    for r in rooms:
        by_kind.setdefault(_kind(r), []).append(r.name)

    def pool(*kinds: str) -> List[str]:
        out = [n for k in kinds for n in by_kind.get(k, [])]
        return out or [r.name for r in rooms]

    targets = {"window": pool("living", "kitchen"),
               "door": pool("living", "kitchen", "wet", "store"),
               "entrance_door": pool("hall") if by_kind.get("hall") else [rooms[0].name]}
    used: Counter = Counter()  # (помещение, тип проёма) -> сколько уже стоит
    for o in spec.openings:
        name = _match(o.room, spec.rooms)
        if name:
            used[(name, o.kind)] += max(o.count, 1)
    out: List[Opening] = []
    notes: List[str] = []
    for o in spec.openings:
        exact = _match(o.room, spec.rooms)
        if exact:
            out.append(o if exact == o.room else o.model_copy(update={"room": exact}))
            continue
        cands = targets[o.kind]
        got: Counter = Counter()
        for _ in range(max(o.count, 1)):
            # меньше всего проёмов этого типа -> туда; при равенстве — помещение побольше (порядок в cands)
            name = min(cands, key=lambda n: (used[(n, o.kind)], cands.index(n)))
            used[(name, o.kind)] += 1
            got[name] += 1
        for name in cands:
            if got[name]:
                out.append(o.model_copy(update={"room": name, "count": got[name]}))
        where = ", ".join(f"{n} — {got[n]} шт" if got[n] > 1 else n for n in cands if got[n])
        was = f" (указано «{o.room}», такого помещения нет)" if o.room and o.room.strip() else ""
        notes.append(f"{KIND_TEXT[o.kind].capitalize()} {o.width:g}×{o.height:g} м, {o.count} шт{was}: "
                     f"помещение не указано, привязано условно — {where}. Проверьте в таблице «Проёмы».")
    if not notes:
        return spec
    return spec.model_copy(update={"openings": out, "assumptions": list(spec.assumptions) + notes})
