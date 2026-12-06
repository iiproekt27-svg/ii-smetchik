"""Действия, которые меняют объект или переход по разделам: из 3D-модели, истории и справочника.

Все функции — обработчики (callbacks) Streamlit: они выполняются до перерисовки страницы, поэтому могут
переключать раздел и вкладку и менять значения виджетов.
"""
from __future__ import annotations

import streamlit as st

from . import feedback, history
from .home import TAB_ESTIMATE, TAB_OBJECT
from .models import CEILING_LABELS, FLOOR_LABELS, WALL_LABELS, ObjectSpec

ss = st.session_state


def set_spec(spec: ObjectSpec, action: str | None = None):
    ss.spec = spec
    ss.ver += 1
    ss.review = None
    feedback.clear("object")   # сообщение о прошлом объекте больше не относится к делу
    if action:
        history.note(action)


def start_empty(ceiling: float):
    """«Начать с пустого объекта»: пустой объект и сразу вкладка «2. Объект» с подсказкой, что делать дальше."""
    had = ss.get("spec") is not None and bool(ss.spec.rooms)
    set_spec(ObjectSpec(ceiling_height=ceiling), "Начат пустой объект")
    ss.spec_current = ss.spec
    ss.page, ss.tab = "app", TAB_OBJECT
    ss._flash = "Создан пустой объект — открыта вкладка «2. Объект»"
    feedback.notice("object", "success",
                    "Создан пустой объект." + (" Прежний объект сохранён во вкладке «6. История» — его можно "
                                                "открыть снова." if had else ""),
                    hint="нажмите «+» под таблицей «Помещения», впишите название, длину и ширину — площадь и "
                         "периметр посчитаются сами. Затем выберите отделку пола, стен и потолка; итог — на "
                         "вкладке «3. Ведомость и смета».")


def current_spec() -> ObjectSpec | None:
    """Данные объекта с последними правками в таблицах (их собирает вкладка «Объект»)."""
    if ss.get("spec") is None:
        return None
    return ss.get("spec_current") or ss.spec


ALL_ROOMS = "Все помещения"
FINISH_LABELS = {"floor_finish": FLOOR_LABELS, "wall_finish": WALL_LABELS, "ceiling_finish": CEILING_LABELS}
FLAG_LABELS = {"screed": "стяжка", "wet": "гидроизоляция", "plaster_walls": "штукатурка стен"}


def go_to(where: str, room: str = "", rate: str | None = None):
    if where == "estimate":
        ss.page, ss.tab, ss.est_room = "app", TAB_ESTIMATE, room or ALL_ROOMS
    elif where == "object":
        ss.page, ss.tab = "app", TAB_OBJECT
        ss._flash = f"«{room}» — строка в таблице «Помещения» ниже"
    elif where == "rates":
        ss.page = "rates"
        ss.rates_q, ss.rates_src, ss.rates_sec, ss.rates_used = rate or "", "Все", [], False


def on_model3d():
    """Действие на 3D-модели: выбор в окне по щелчку или сохранённая планировка."""
    ev = ss.get("model3d")
    if not isinstance(ev, dict) or ev.get("nonce") == ss.get("_m3d_nonce"):
        return
    ss._m3d_nonce = ev.get("nonce")
    cur = current_spec()
    if cur is None:
        return
    if ev.get("type") == "apply":
        name = str(ev.get("room", ""))
        idx = next((i for i, r in enumerate(cur.rooms) if r.name == name), None)
        changes, said = {}, []
        if idx is not None and ev.get("changed"):
            room = cur.rooms[idx]
            field, value = ev.get("field"), ev.get("value")
            if field in FINISH_LABELS and value in FINISH_LABELS[field] and getattr(room, field) != value:
                changes[field] = value
                said.append(f"{FINISH_LABELS[field][getattr(room, field)]} → {FINISH_LABELS[field][value]}")
            for key, on in (ev.get("flags") or {}).items():
                if key in FLAG_LABELS and bool(getattr(room, key)) != bool(on):
                    changes[key] = bool(on)
                    said.append(f"{FLAG_LABELS[key]}: {'да' if on else 'нет'}")
        if changes:
            new = cur.model_copy(deep=True)
            new.rooms[idx] = new.rooms[idx].model_copy(update=changes)
            text = f"3D-модель: {name} — " + ", ".join(said)
            set_spec(new, text)
            ss._flash = text + ". Смета пересчитана."
        go_to(str(ev.get("goto", "stay")), name, ev.get("rate"))
    elif ev.get("type") == "layout":
        placed = {str(r.get("name")): r for r in ev.get("rooms") or [] if isinstance(r, dict)}
        if not placed:
            return
        x0 = min(float(r["x"]) for r in placed.values())
        y0 = min(float(r["y"]) for r in placed.values())
        new = cur.model_copy(deep=True)
        for room in new.rooms:
            p = placed.get(room.name)
            if not p:
                continue
            room.x, room.y = round(float(p["x"]) - x0, 2), round(float(p["y"]) - y0, 2)
            if room.length and room.width and {round(p["l"], 3), round(p["w"], 3)} == {round(room.length, 3),
                                                                                       round(room.width, 3)}:
                room.length, room.width = float(p["l"]), float(p["w"])
        set_spec(new, "Планировка: помещения расставлены по плану")
        ss._flash = "Планировка сохранена: X и Y помещений — в таблице «Объект»."


def reset_layout():
    cur = current_spec()
    if cur is not None:
        new = cur.model_copy(deep=True)
        for room in new.rooms:
            room.x = room.y = None
        set_spec(new, "Планировка сброшена на условную")


PARAM_KEYS = {"overhead_pct": "p_overhead", "profit_pct": "p_profit", "contingency_pct": "p_cont",
              "vat_enabled": "p_vat_on", "vat_pct": "p_vat", "ceiling": "p_ceiling"}


def open_version(spec: ObjectSpec, params: dict, entry: dict):
    """Открыть версию из истории: данные объекта и параметры сметы, как были."""
    for name, key in PARAM_KEYS.items():
        if name in params:
            ss[key] = params[name]
    set_spec(spec, f"Открыта версия от {history.when(entry['ts'])}")
    ss.page, ss.tab = "app", TAB_ESTIMATE
    ss._flash = f"Открыта версия от {history.when(entry['ts'])}: {entry['action']}"
