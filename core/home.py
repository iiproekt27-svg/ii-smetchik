"""Шапка с разделами и главная страница после входа.

Разделы переключаются только стилями: рабочая область (вкладки и боковая панель) строится при каждом
запуске, даже когда не видна, поэтому введённые данные не теряются при переходах.
"""
from html import escape
from pathlib import Path

import streamlit as st

from core import calculate, load_rates
from core.brand import MARK, NAME, TAGLINE
from core.dxf_reader import read_dxf
from core.estimate import EstimateParams
from core.panorama import panorama_html
from core.persist import logout
from core.room_view import room_html
from core.style import HIDE_SIDEBAR_CSS

HIDE_RATES_CSS = ".st-key-rates_page { display: none !important; }"
RATES_CSS = HIDE_SIDEBAR_CSS + ".st-key-workspace { display: none !important; }"

TABS = [":material/upload_file: 1. Исходные данные",
        ":material/home_work: 2. Объект",
        ":material/receipt_long: 3. Ведомость и смета",
        ":material/view_in_ar: 4. 3D-модель",
        ":material/fact_check: 5. ИИ-проверка",
        ":material/history: 6. История"]
TAB_INPUT, TAB_OBJECT, TAB_ESTIMATE, TAB_3D, TAB_AI, TAB_HISTORY = TABS

NAV = (("home", "Главная"), ("app", "Смета"), ("model", "3D-модель"), ("rates", "Расценки"),
       ("history", "История"), ("params", "Параметры"))

SAMPLE = Path(__file__).resolve().parent.parent / "samples" / "квартира_2к.dxf"
# отделка для примера на главной: (пол, стены, мокрая зона)
_SAMPLE_FINISH = {"Кухня": ("porcelain_tile", "wallpaper", False), "Санузел": ("porcelain_tile", "tile", True)}
_ROOM_FINISH = ("laminate", "paint", False)

HOME_CSS = HIDE_SIDEBAR_CSS + """
.st-key-workspace { display: none !important; }
.eyebrow { margin: 40px 0 18px; font: 400 .75rem var(--mono); letter-spacing: .09em; color: var(--ash); }
.hero h1 {
  margin: 0 0 20px; padding: 0; font-size: clamp(2.3rem, 4.4vw, 4rem); font-weight: 400; line-height: 1.08;
  letter-spacing: -.03em; color: var(--ink);
}
.hero h1 em { font-style: normal; color: var(--ember); }
.hero p { max-width: 480px; margin: 0 0 8px; font: 400 1.25rem/1.5 var(--serif); color: var(--ash); }

.sheet {
  margin-top: 40px; overflow: hidden; border: 1px solid var(--stone); border-radius: 22px;
  background: linear-gradient(160deg, rgba(20, 18, 18, .38), rgba(20, 18, 18, .22));
  backdrop-filter: blur(10px); -webkit-backdrop-filter: blur(10px);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, .10), 0 30px 70px rgba(5, 6, 12, .45);
  color: var(--ink); text-shadow: 0 1px 3px rgba(0, 0, 0, .6);
  transition: transform .35s cubic-bezier(.34, 1.3, .64, 1), box-shadow .35s;
}
.sheet:hover { transform: translateY(-4px); box-shadow: inset 0 1px 0 rgba(255, 255, 255, .12), 0 40px 80px rgba(5, 6, 12, .55); }
.sheet header, .sheet footer {
  display: flex; justify-content: space-between; gap: 16px; padding: 14px 20px; align-items: baseline;
}
.sheet header { border-bottom: 1px solid var(--stone); font: 400 .74rem var(--mono); color: var(--ash); }
.sheet .row {
  display: grid; grid-template-columns: 1fr auto; gap: 2px 16px; padding: 13px 20px;
  border-bottom: 1px solid var(--stone); background: var(--paper); transition: background .2s;
}
.sheet .row:hover { background: rgba(255, 255, 255, .12); }
.sheet .row b { font-weight: 500; font-size: .92rem; }
.sheet .row i { font-style: normal; font-size: .92rem; text-align: right; white-space: nowrap; }
.sheet .row code {
  grid-column: 1 / -1; padding: 0; background: none; font: 400 .74rem var(--mono); color: var(--ash);
}
.sheet footer span { font: 400 .74rem var(--mono); color: var(--ash); }
.sheet footer strong { font-size: 1.7rem; font-weight: 400; letter-spacing: -.02em; white-space: nowrap; }

.st-key-features { margin-top: 56px; border-top: 1px solid var(--stone); }
.feature { padding-top: 18px; }
.feature small { font: 400 .74rem var(--mono); color: var(--ember); }
.feature h3 { margin: 8px 0 6px; padding: 0; font-size: 1.15rem; font-weight: 500; }
.feature p { min-height: 3.1em; margin: 0; font: 400 1.04rem/1.45 var(--serif); color: var(--ash); }
.legal {
  margin-top: 48px; padding-top: 16px; border-top: 1px solid var(--stone);
  font: 400 .74rem/1.6 var(--mono); color: var(--ash);
}

/* панорама: на весь экран позади содержимого, клики проходят сквозь неё */
html, body { background: #151620; }
.stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"], [data-testid="stHeader"] {
  background: transparent !important;
}
[data-testid="stMainBlockContainer"] { position: relative; z-index: 1; }
.st-key-pano { position: fixed !important; inset: 0; z-index: -1; pointer-events: none; overflow: hidden; }
.st-key-pano iframe {
  position: fixed; inset: 0; width: 100vw !important; height: 100vh !important; height: 100lvh !important;
  border: 0; pointer-events: none;
}

/* текст поверх тёмной панорамы — светлый, пример сметы — на матовом стекле */
.hero, .feature, .legal, .eyebrow, .st-key-header { text-shadow: 0 1px 14px rgba(8, 9, 16, .55); }
.hero h1, .feature h3, .brand b { color: #fbfaf6; }
.hero h1 em, .feature small { color: #ff8a4c; }
.hero p, .feature p { color: rgba(251, 250, 246, .84); }
.eyebrow, .legal, .brand span, .user { color: rgba(251, 250, 246, .7); }
.st-key-header, .st-key-features, .legal, .brand span { border-color: rgba(251, 250, 246, .22); }
.st-key-nav [data-testid="stBaseButton-tertiary"], .st-key-nav [data-testid="stBaseButton-tertiary"] p {
  color: #fbfaf6;
}
"""


# Раздел «Смета» (и «Параметры» — та же страница с боковой панелью): живое фото гостиной позади содержимого.
# Общей панели нет: надписи и кнопки лежат прямо на фото.
ROOM_CSS = """
html, body { background: #ecebe6; }
.stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"], [data-testid="stHeader"] {
  background: transparent !important;
}
[data-testid="stMainBlockContainer"] {
  position: relative; z-index: 1;
}
/* надписи на фото лежат на светлых плашках по размеру текста — чётко, без размытого ореола */
[data-testid="stMainBlockContainer"] :is(h1, h2, h3) {
  display: inline-block; padding: .08em .4em .12em; margin-left: -.4em; border-radius: 4px;
  background: rgba(250, 250, 247, .82);
}
[data-testid="stMainBlockContainer"] :is([data-testid="stCaptionContainer"] p, [data-testid="stWidgetLabel"] p,
  [data-testid="stCheckbox"] p, .user) {
  display: inline; padding: .12em .35em; border-radius: 4px; line-height: 1.9;
  background: rgba(250, 250, 247, .9); -webkit-box-decoration-break: clone; box-decoration-break: clone;
}
[data-testid="stMainBlockContainer"] [data-testid="stTabs"] [role="tablist"] {
  padding: 0 6px; border-radius: 4px; background: rgba(250, 250, 247, .78);
}
[data-testid="stMainBlockContainer"] .brand {
  padding: 4px 10px 4px 4px; margin-left: -4px; border-radius: 4px; background: rgba(250, 250, 247, .78);
  width: fit-content;
}
/* карточки и поля полупрозрачные, серые пояснения темнее */
[data-testid="stMainBlockContainer"] [data-testid="stCaptionContainer"] p { color: #26251e; font-weight: 500; }
[data-testid="stMainBlockContainer"] .user, [data-testid="stMainBlockContainer"] .brand span { color: #3b3a33; }
[data-testid="stMetric"], [data-testid="stFileUploaderDropzone"], [data-testid="stTextAreaRootElement"],
[data-testid="stTextInputRootElement"], [data-testid="stNumberInputContainer"], [data-testid="stExpander"] details {
  background: rgba(247, 247, 244, .55) !important;
}
[data-testid="stMainBlockContainer"] [data-testid="stBaseButton-secondary"] { background: rgba(247, 247, 244, .7); }
/* разделы вверху: чёткий тёмный текст на светлой подложке, без ореола */
[data-testid="stMainBlockContainer"] .st-key-nav button { background: rgba(250, 250, 247, .78); }
[data-testid="stMainBlockContainer"] .st-key-nav [data-testid="stBaseButton-secondary"] {
  background: #fafaf7; border-color: rgba(38, 37, 30, .28);
}
[data-testid="stMainBlockContainer"] .st-key-nav p { color: #26251e; }
[data-testid="stMainBlockContainer"] .st-key-header, [data-testid="stTabs"] [role="tablist"] {
  border-color: rgba(38, 37, 30, .18);
}
@media (max-width: 1100px) { [data-testid="stMainBlockContainer"] .user { display: none !important; } }
.st-key-room { position: fixed !important; inset: 0; z-index: -2; pointer-events: none; overflow: hidden; }
.st-key-room iframe {
  position: fixed; inset: 0; width: 100vw !important; height: 100vh !important; height: 100lvh !important;
  border: 0; pointer-events: none;
}
"""


def go(page: str, tab: str | None = None) -> None:
    st.session_state.page = page
    if tab:
        st.session_state.tab = tab


def _open(item: str) -> None:
    if item == "model":
        go("app", TAB_3D)
    elif item == "history":
        go("app", TAB_HISTORY)
    elif item == "app":
        # из 3D-модели и истории кнопка «Смета» возвращает к вводу данных
        go("app", TAB_INPUT if st.session_state.get("tab") in (TAB_3D, TAB_HISTORY) else None)
    else:
        go(item)


def _active() -> str:
    ss = st.session_state
    if ss.page == "app" and ss.get("tab") in (TAB_3D, TAB_HISTORY):
        return "model" if ss.tab == TAB_3D else "history"
    return ss.page


def _header() -> None:
    with st.container(key="header"):
        brand, nav, user = st.columns([2.3, 5.4, 1.6], vertical_alignment="center")
        with brand:
            st.html(f'<div class="brand">{MARK}<b>{NAME}</b><span>{TAGLINE}</span></div>')
        with nav, st.container(key="nav", horizontal=True, horizontal_alignment="center", gap="xsmall"):
            active = _active()
            for item, label in NAV:
                st.button(label, key=f"nav_{item}", type="secondary" if item == active else "tertiary",
                          on_click=_open, args=(item,))
        login = st.session_state.get("auth_user")
        if login:
            with user, st.container(key="userbox", horizontal=True, horizontal_alignment="right",
                                    vertical_alignment="center"):
                st.html(f'<span class="user">{escape(login)}</span>', width="content")
                if st.button("Выйти", key="logout_top"):
                    logout()
                    st.rerun()


def _money(v: float) -> str:
    return f"{v:,.0f} ₸".replace(",", " ")


@st.cache_data(show_spinner=False)
def sample_estimate() -> tuple[list[dict], float]:
    """Пример для главной: тот же расчёт, что в рабочей области, по чертежу из samples/."""
    spec = read_dxf(SAMPLE, ceiling_height=2.8)
    for room in spec.rooms:
        room.floor_finish, room.wall_finish, room.wet = _SAMPLE_FINISH.get(room.name, _ROOM_FINISH)
        room.ceiling_finish, room.screed, room.plaster_walls = "stretch", True, True
    qty, est, _ = calculate(spec, load_rates(), EstimateParams())
    rows = qty[qty.room == "Гостиная"].drop_duplicates("rate_code").head(4)
    return rows[["name", "unit", "quantity", "formula"]].to_dict("records"), float(est.total)


def _sheet() -> str:
    rows, total = sample_estimate()
    body = "".join(f'<div class="row"><b>{escape(r["name"])}</b><i>{r["quantity"]:g} {escape(r["unit"])}</i>'
                   f'<code>{escape(r["formula"])}</code></div>' for r in rows)
    return (f'<div class="sheet"><header><span>{SAMPLE.name}</span><span>Гостиная</span></header>{body}'
            f'<footer><span>Вся квартира по примеру, с накладными и НДС</span>'
            f'<strong>{_money(total)}</strong></footer></div>')


def _home(prices: int) -> None:
    left, right = st.columns([5, 4.4], gap="large")
    with left:
        st.html('<div class="hero"><div class="eyebrow">СМЕТА РЕМОНТА · КАЗАХСТАН</div>'
                '<h1>Смета, в которой видно <em>каждое число</em></h1>'
                f'<p>Опишите объект или загрузите чертёж. «{NAME}» составит ведомость объёмов работ и '
                'предварительную смету — с формулой в каждой строке и источником каждой цены.</p></div>')
        with st.container(horizontal=True, gap="small"):
            st.button("Начать расчёт", key="start", type="primary", icon=":material/arrow_forward:",
                      on_click=go, args=("app", TAB_INPUT))
            st.button("Настроить параметры", key="home_params", on_click=go, args=("params",))
    with right:
        st.html(_sheet())

    features = (
        ("input", "Исходные данные", "Текст, чертёж DXF, PDF или фото плана.", TAB_INPUT),
        ("estimate", "Ведомость и смета", f"Расценок в справочнике: {prices}. Выгрузка в Excel и PDF.", TAB_ESTIMATE),
        ("model", "3D-модель", "Площади, отделка и стоимость по каждой поверхности.", TAB_3D),
        ("ai", "Проверка ИИ", "Замечания к смете и уточняющие вопросы.", TAB_AI),
    )
    with st.container(key="features"):
        for number, (column, (key, title, text, tab)) in enumerate(zip(st.columns(4, gap="medium"), features), 1):
            with column:
                st.html(f'<div class="feature"><small>0{number}</small><h3>{title}</h3><p>{text}</p></div>')
                st.button("Открыть", key=f"feat_{key}", icon=":material/north_east:", on_click=go,
                          args=("app", tab))
    st.html('<div class="legal">Команда Ctrl+C Ctrl+V · группа РПЗС 25-7<br>'
            'Смета предварительная и не заменяет проектно-сметную документацию.</div>')


def show_navigation(prices: int) -> None:
    """Шапка и главная страница. Вызывается после боковой панели и до рабочей области."""
    page = st.session_state.setdefault("page", "home")
    extra = {"home": HOME_CSS, "app": HIDE_SIDEBAR_CSS + ROOM_CSS, "params": ROOM_CSS,
             "rates": RATES_CSS}.get(page, "")
    if page != "rates":
        extra += HIDE_RATES_CSS
    st.html(f"<style>{extra}</style>")
    _header()
    # блок создаётся всегда, чтобы виджеты рабочей области не пересоздавались при переходах
    home = st.container(key="home")
    if page == "home":
        with home:
            with st.container(key="pano"):
                st.iframe(panorama_html(), height=1)
            _home(prices)
    elif page in ("app", "params"):
        with home, st.container(key="room"):
            st.iframe(room_html(), height=1)
