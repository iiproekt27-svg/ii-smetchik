"""Сообщения пользователю: что произошло после нажатия кнопки, подсказки по шагам и понятный текст ошибок ИИ.

Сообщение после действия (notice) хранится в состоянии и показывается в своём месте страницы, пока его не
заменит следующее действие или пользователь не закроет его. Так «сохранено / посчитано / ошибка» не исчезает
при первом же щелчке по другой кнопке, как обычный st.success.
"""
from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone

import streamlit as st

KZ = timezone(timedelta(hours=5))
KINDS = ("success", "info", "warning", "error")

# Подсказка в начале каждой вкладки: что здесь делать и что дальше.
STEPS = {
    "input": "**Шаг 1 из 6.** Вставьте описание объекта (или нажмите «Подставить пример»), при желании добавьте "
             "чертёж DXF, PDF или фото и нажмите «Распознать с ИИ». Без ИИ: «Начать с пустого объекта» и "
             "заполните помещения вручную.",
    "object": "**Шаг 2 из 6.** Проверьте и поправьте таблицы: помещения, проёмы, перегородки. Достаточно длины и "
              "ширины — площадь и периметр заполнятся сами. Смета пересчитывается после каждой правки.",
    "estimate": "**Шаг 3 из 6.** Здесь итог, ведомость объёмов с формулами и смета. Скачайте смету кнопками "
                "**Excel** или **PDF**. Строки с ценой «оценка» отмечены — у них нет открытого источника.",
    "model": "**Шаг 4 из 6.** Объёмная модель объекта по данным вкладки «2. Объект»: помогает проверить, что "
             "комнаты, окна и двери распознаны верно.",
    "ai": "**Шаг 5 из 6.** ИИ проверяет ведомость: находит ошибки и пропуски, предлагает позиции (добавляются "
          "одной кнопкой) и задаёт уточняющие вопросы.",
    "history": "**Шаг 6 из 6.** Все версии сметы: можно открыть любую или выбрать две и сравнить.",
}


def step(name: str) -> None:
    st.caption(STEPS[name])


def notice(area: str, kind: str, text: str, hint: str = "", details: str = "",
           goto: tuple[str, str] | None = None) -> None:
    """Запомнить сообщение для места area: kind — success / info / warning / error.
    goto — (подпись кнопки, вкладка), куда перейти дальше."""
    assert kind in KINDS
    st.session_state[f"_notice_{area}"] = {"kind": kind, "text": text, "hint": hint, "details": details,
                                          "ts": time.time(), "goto": list(goto) if goto else None}


def _go(tab: str) -> None:
    st.session_state.page, st.session_state.tab = "app", tab


def clear(area: str) -> None:
    st.session_state.pop(f"_notice_{area}", None)


def get(area: str) -> dict | None:
    return st.session_state.get(f"_notice_{area}")


def show(area: str) -> None:
    """Показать последнее сообщение места area (если есть) с временем и кнопкой «Скрыть»."""
    n = get(area)
    if not n:
        return
    icons = {"success": ":material/check_circle:", "info": ":material/info:", "warning": ":material/warning:",
             "error": ":material/error:"}
    at = datetime.fromtimestamp(n["ts"], KZ).strftime("%H:%M")
    body = f"{n['text']}"
    if n.get("hint"):
        body += f"  \n**Что делать:** {n['hint']}"
    body += f"  \n:gray[{at}]"
    box = st.container(key=f"notice_{area}")
    with box:
        c1, c2 = st.columns([12, 1], vertical_alignment="center")
        getattr(c1, n["kind"])(body, icon=icons[n["kind"]])
        c2.button("", icon=":material/close:", key=f"notice_close_{area}", help="Скрыть сообщение",
                  on_click=clear, args=(area,))
        if n.get("goto"):
            label, tab = n["goto"]
            st.button(label, icon=":material/arrow_forward:", key=f"notice_go_{area}", on_click=_go, args=(tab,))
        if n.get("details"):
            with st.expander("Подробности ошибки"):
                st.code(n["details"], language=None)


# ---------------------------------------------------------------- ошибки ИИ простыми словами
_RULES = [
    (("лимит", "429", "413", "quota", "rate limit"),
     "ИИ упёрся в лимит бесплатных запросов.",
     "подождите 1–2 минуты и нажмите кнопку ещё раз. Всё, что уже введено, сохранено."),
    (("api_key", "не задан", "неверный ключ", "ключ ии"),
     "ИИ не подключён: ключ API на сервере не задан или неверный.",
     "работайте без ИИ: «Начать с пустого объекта» или загрузите чертёж DXF — расчёт сметы работает и так."),
    (("средств", "баланс"),
     "У ИИ-сервиса закончился баланс.",
     "повторите позже — сайт попробует запасной ИИ; пока можно заполнить объект вручную."),
    (("оборван",),
     "Ответ ИИ оказался слишком длинным и оборвался.",
     "сократите описание или разбейте объект на части (например, по этажам) и распознайте их по очереди."),
    (("не по схеме", "не вернул ответ"),
     "ИИ ответил в неверном формате.",
     "нажмите кнопку ещё раз — обычно со второй попытки получается."),
    (("pdf",),
     "Этот ИИ не читает PDF.",
     "сохраните страницу чертежа как PNG или JPG и загрузите картинку."),
    (("интернет", "нет ответа", "таймаут", "timeout", "connect"),
     "ИИ-сервис не ответил вовремя.",
     "проверьте интернет и повторите через минуту."),
    (("перегруж", "503", "500", "504", "временно"),
     "Серверы ИИ сейчас перегружены.",
     "это временно: повторите через минуту."),
]


def ai_error(e: Exception) -> tuple[str, str, str]:
    """(что случилось, что делать, подробности) для ошибки ИИ."""
    raw = str(e) or type(e).__name__
    low = raw.lower()
    for keys, text, hint in _RULES:
        if any(k in low for k in keys):
            return text, hint, raw
    return ("ИИ не смог выполнить запрос.",
            "повторите через минуту или продолжите вручную на вкладке «2. Объект».", raw)


def failure(e: Exception, what: str) -> tuple[str, str, str]:
    """Не ошибка ИИ, а сбой обработки (например, испорченный файл)."""
    return (f"Не удалось {what}.",
            "проверьте файл (DXF сохраните в формате AutoCAD 2010–2018, картинку — в PNG/JPG) и повторите; "
            "или введите данные вручную.",
            f"{type(e).__name__}: {e}")
