"""Состояние страницы переживает обновление: всё нужное хранится на сервере по ключу ?sid=… в адресе.

restore() вызывается в самом начале запуска (до любых виджетов), save() — в конце. Сохраняются вход,
раздел и вкладка, описание объекта, данные объекта со всеми правками в таблицах, параметры сметы,
ИИ-проверка, свои цены в справочнике и фильтры. Загруженные файлы (чертежи, своя база расценок) браузер
при обновлении не отдаёт повторно — их нужно выбрать снова, но распознанные из них данные остаются.
"""
from __future__ import annotations

import json

import streamlit as st

from . import storage
from .models import ObjectSpec, Review

# ключи виджетов и состояния, которые переносятся как есть
KEYS = ["auth_user", "page", "tab", "desc", "answers",
        "p_ceiling", "p_overhead", "p_profit", "p_cont", "p_vat_on", "p_vat",
        "rates_q", "rates_sec", "rates_src", "rates_used", "rates_edit", "est_room",
        "rate_overrides", "_hist_sig", "_hist_last_id", "_hist_last_ts", "_hist_last_kind", "passport_text", "passport_mode"]


def sid() -> str:
    return st.session_state.get("_sid", "")


def restore() -> None:
    """Один раз за сеанс браузера: берёт ключ из адреса и загружает сохранённое состояние."""
    ss = st.session_state
    if ss.get("_restored"):
        return
    ss._restored = True
    key = st.query_params.get("sid", "")
    data = storage.load_session(key) if key else None
    if not key:
        key = storage.new_sid()
        st.query_params["sid"] = key
    ss._sid = key
    if not data:
        return
    from .home import TABS
    for k in KEYS:
        if k in data and data[k] is not None:
            ss[k] = data[k]
    if ss.get("tab") not in TABS:          # вкладки могли переименовать с прошлого раза
        ss.pop("tab", None)
    if ss.get("page") not in ("home", "app", "params", "rates"):
        ss.pop("page", None)
    try:
        if data.get("spec"):
            ss.spec = ObjectSpec.model_validate(data["spec"])
            ss.ver = int(data.get("ver", 0)) + 1  # таблицы объекта строятся заново из сохранённых данных
        if data.get("review"):
            ss.review = Review.model_validate(data["review"])
    except ValueError:
        pass
    ss._saved = json.dumps(data, ensure_ascii=False, sort_keys=True)


def snapshot() -> dict:
    ss = st.session_state
    spec = ss.get("spec_current") if ss.get("spec") is not None else None
    spec = spec or ss.get("spec")
    data = {k: ss[k] for k in KEYS if k in ss}
    data["spec"] = spec.model_dump(mode="json") if spec is not None else None
    data["ver"] = ss.get("ver", 0)
    rv = ss.get("review")
    data["review"] = rv.model_dump(mode="json") if rv is not None else None
    return data


def save() -> None:
    """Записывает состояние, если оно изменилось с прошлого раза."""
    ss = st.session_state
    if not ss.get("_sid"):
        return
    data = snapshot()
    try:
        text = json.dumps(data, ensure_ascii=False, sort_keys=True)
    except TypeError:  # в состоянии оказалось что-то несериализуемое — не сохраняем, но и не падаем
        return
    if text == ss.get("_saved"):
        return
    storage.save_session(ss._sid, data)
    ss._saved = text


def logout() -> None:
    """Выход: стираем сохранённый сеанс и ключ в адресе, чтобы обновление страницы не входило снова."""
    if sid():
        storage.drop_session(sid())
    st.session_state.clear()
    st.query_params.clear()
