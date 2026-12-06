"""История смет: каждая заметная правка объекта сохраняется версией с итогом, её можно открыть снова.

Записи появляются сами: после распознавания, ручного старта, правок в таблицах, изменений из 3D-модели,
рекомендаций ИИ, своих цен. Быстрые правки подряд в таблицах (в пределах MERGE_S секунд) склеиваются
в одну запись, чтобы история не разрасталась от каждой ячейки. Можно и сохранить версию вручную с подписью.
"""
from __future__ import annotations

import hashlib
import json
import time
from datetime import datetime, timedelta, timezone

import pandas as pd
import streamlit as st

from . import storage
from .models import ObjectSpec

KZ = timezone(timedelta(hours=5))  # Казахстан с 2024 года живёт по UTC+5
MERGE_S = 600
EDIT = "Правка данных объекта"


def user() -> str:
    return st.session_state.get("auth_user") or "гость"


def note(action: str) -> None:
    """Подпись для следующей записи истории (её сделает track после пересчёта)."""
    st.session_state._hist_action = action


def when(ts: float) -> str:
    return datetime.fromtimestamp(ts, KZ).strftime("%d.%m.%Y %H:%M")


def _money(v: float) -> str:
    return f"{v:,.0f} ₸".replace(",", " ")


def _signature(spec_json: str, params: dict, overrides: dict) -> str:
    raw = spec_json + json.dumps(params, sort_keys=True) + json.dumps(overrides, sort_keys=True)
    return hashlib.sha1(raw.encode()).hexdigest()


def track(spec: ObjectSpec, total: float, floor_area: float, params: dict) -> None:
    """Вызывается после каждого пересчёта: пишет новую версию, если объект, параметры или цены изменились."""
    ss = st.session_state
    spec_json = spec.model_dump_json()
    sig = _signature(spec_json, params, ss.get("rate_overrides", {}))
    action = ss.pop("_hist_action", None)
    if sig == ss.get("_hist_sig") and not action:
        return
    first = ss.get("_hist_sig") is None and not action
    ss._hist_sig = sig
    if first:  # первый расчёт после входа/обновления страницы: это не правка
        action = "Открыт объект"
    args = dict(object_name=spec.object_name, total=float(total), rooms=len(spec.rooms),
                area=round(float(floor_area), 2), spec_json=spec_json, params=params)
    now = time.time()
    last_id = ss.get("_hist_last_id")
    if (not action and last_id and ss.get("_hist_last_kind") == "edit"
            and now - ss.get("_hist_last_ts", 0) < MERGE_S):
        storage.update_history(last_id, EDIT, **args)
    else:
        ss._hist_last_id = storage.add_history(user(), action or EDIT, kind="event" if action else "edit", **args)
    ss._hist_last_kind = "event" if action else "edit"
    ss._hist_last_ts = now


def save_manual(spec: ObjectSpec, total: float, floor_area: float, params: dict, label: str) -> None:
    ss = st.session_state
    ss._hist_last_id = storage.add_history(
        user(), "Сохранено вручную" + (f": {label.strip()}" if label.strip() else ""), spec.object_name,
        float(total), len(spec.rooms), round(float(floor_area), 2), spec.model_dump_json(), params, kind="manual")
    ss._hist_last_kind = "manual"
    ss._hist_last_ts = time.time()


def frame(entries: list) -> pd.DataFrame:
    rows = []
    for i, e in enumerate(entries):
        prev = entries[i + 1]["total"] if i + 1 < len(entries) else None
        delta = (e["total"] - prev) if prev is not None else None
        rows.append({"id": e["id"], "Когда": when(e["ts"]), "Действие": e["action"], "Объект": e["object_name"],
                     "Помещений": e["rooms"], "Площадь, м²": e["area"], "Итого, ₸": round(e["total"]),
                     "Изменение, ₸": None if delta is None else round(delta)})
    return pd.DataFrame(rows, columns=["id", "Когда", "Действие", "Объект", "Помещений", "Площадь, м²",
                                       "Итого, ₸", "Изменение, ₸"])


def show(spec: ObjectSpec | None, total: float | None, floor_area: float, params: dict, on_open) -> None:
    """Вкладка «История». on_open(spec, params, entry) открывает выбранную версию."""
    st.caption("Каждая версия сметы сохраняется на сервере вместе с данными объекта и параметрами: её можно "
               "открыть снова, даже после выхода и повторного входа. Время — по Казахстану (UTC+5).")
    c1, c2 = st.columns([3, 1], vertical_alignment="bottom")
    label = c1.text_input("Подпись к версии", key="hist_label", placeholder="например: вариант с паркетом")
    if c2.button("Сохранить версию", icon=":material/bookmark_add:", disabled=spec is None or total is None,
                 width="stretch"):
        save_manual(spec, total, floor_area, params, label)
        st.toast("Версия сохранена в истории")

    entries = storage.list_history(user())
    if not entries:
        st.info("История пока пуста: она появится после первого расчёта сметы.")
        return
    df = frame(entries)
    if len(df) >= 2:
        import altair as alt
        chart_df = pd.DataFrame({"Когда": [datetime.fromtimestamp(e["ts"], KZ).replace(tzinfo=None)
                                           for e in entries],
                                 "Итого, ₸": [e["total"] for e in entries],
                                 "Действие": [e["action"] for e in entries]})
        st.altair_chart(alt.Chart(chart_df).mark_line(point=True).encode(
            x=alt.X("Когда:T", title=None, axis=alt.Axis(format="%d.%m %H:%M", labelAngle=0, tickCount=6)), y=alt.Y("Итого, ₸:Q", title="Итого по смете, ₸"),
            tooltip=[alt.Tooltip("Когда:T", format="%d.%m %H:%M"), "Действие",
                     alt.Tooltip("Итого, ₸:Q", format=",.0f")]).properties(height=200), width="stretch")
    st.caption(f"Записей: {len(df)} (хранятся последние {storage.HISTORY_LIMIT}). Выберите строку, чтобы открыть "
               "или удалить версию.")
    picked = st.dataframe(
        df.drop(columns=["id"]), hide_index=True, width="stretch", key="hist_table", on_select="rerun",
        selection_mode="single-row",
        column_config={"Итого, ₸": st.column_config.NumberColumn(format="localized"),
                       "Изменение, ₸": st.column_config.NumberColumn(format="%+,d"),
                       "Действие": st.column_config.TextColumn(width="large")})
    rows = picked.selection.rows if picked and picked.selection else []
    if rows:
        e = entries[rows[0]]
        st.markdown(f"**{when(e['ts'])} · {e['action']}** — {e['object_name']}, итог {_money(e['total'])}")
        try:
            old = ObjectSpec.model_validate_json(e["spec"])
            st.caption("Помещения: " + (", ".join(r.name for r in old.rooms) or "нет"))
        except ValueError:
            old = None
        b1, b2, _ = st.columns([1.3, 1, 2])
        b1.button("Открыть эту версию", type="primary", icon=":material/history:", disabled=old is None,
                  on_click=on_open, args=(old, e["params"], e))
        if b2.button("Удалить запись", icon=":material/delete:"):
            storage.delete_history(user(), [e["id"]])
            st.rerun()
    d1, d2 = st.columns(2)
    d1.download_button("Скачать историю (CSV)", df.drop(columns=["id"]).to_csv(index=False).encode("utf-8-sig"),
                       file_name="История_смет.csv", mime="text/csv", icon=":material/download:",
                       width="stretch")
    with d2.popover("Очистить всю историю", icon=":material/delete_sweep:", width="stretch"):
        st.write("Удалить все записи истории? Отменить это нельзя.")
        if st.button("Да, удалить всё", type="primary", key="hist_clear"):
            storage.delete_history(user())
            st.session_state.pop("_hist_last_id", None)
            st.rerun()
