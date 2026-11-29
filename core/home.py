"""Главный экран после входа и верхние кнопки перехода между разделами.

Разделы переключаются только стилями: рабочая область (вкладки и боковая панель) строится при каждом
запуске, даже когда не видна, поэтому введённые данные не теряются при переходах.
"""
import streamlit as st

TABS = [":material/upload_file: 1. Исходные данные",
        ":material/home_work: 2. Объект",
        ":material/receipt_long: 3. Ведомость и смета",
        ":material/view_in_ar: 4. 3D-модель",
        ":material/fact_check: 5. ИИ-проверка"]
TAB_INPUT, TAB_OBJECT, TAB_ESTIMATE, TAB_3D, TAB_AI = TABS

NAV = (("home", "Главная"), ("app", "ИИ-сметчик"), ("params", "Параметры"), ("model", "3D-модель"))

_COMMON_CSS = """
[data-testid="stMainBlockContainer"] { padding-top: 3.4rem; }  /* кнопки разделов у самого верха */

/* верхние кнопки: активная тёмная, остальные прозрачные с контуром */
.st-key-nav [data-testid^="stBaseButton"] {
  min-height: 44px; border-radius: 999px; backdrop-filter: blur(8px); -webkit-backdrop-filter: blur(8px);
}
.st-key-nav [data-testid="stBaseButton-secondary"] {
  background: rgba(255, 255, 255, .06); border: 1.5px solid rgba(255, 255, 255, .78);
}
.st-key-nav [data-testid="stBaseButton-secondary"]:hover { background: rgba(255, 255, 255, .24); border-color: #fff; }
.st-key-nav [data-testid="stBaseButton-primary"] {
  background: rgba(20, 20, 38, .9); border: 1.5px solid rgba(255, 255, 255, .18);
}
.st-key-nav p { font-weight: 600; white-space: nowrap; }

.user-pill {
  display: block; padding: 10px 14px; border-radius: 999px; text-align: center; color: #fff; font-weight: 600;
  background: #55539c; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.st-key-userbox button {
  min-height: 44px; border-radius: 999px; background: rgba(255, 255, 255, .06);
  border: 1.5px solid rgba(255, 255, 255, .7);
}
"""

# боковая панель с параметрами видна только в разделе «Параметры»
_HIDE_SIDEBAR_CSS = """
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"],
[data-testid="stExpandSidebarButton"] { display: none !important; }
"""

_HOME_CSS = _HIDE_SIDEBAR_CSS + """
.st-key-workspace { display: none !important; }
body .stApp { background: linear-gradient(145deg, #3d4580 0%, #6a6fb4 55%, #8b82c9 100%); }
[data-testid="stMainBlockContainer"] { max-width: 1440px; padding: 3.4rem 2rem 1.5rem; }

.st-key-home_frame {
  background: #07070c; border-radius: 36px; padding: 18px; box-shadow: 0 30px 70px rgba(10, 10, 40, .5);
}
.st-key-home_left, .st-key-home_hero, .st-key-home_side {
  min-height: clamp(540px, calc(100vh - 150px), 640px);  /* на невысоком экране ноутбука всё помещается целиком */
}

/* три колонки всегда одной высоты */
.st-key-home_frame [data-testid="stColumn"], .st-key-home_frame [data-testid="stColumn"] > div,
.st-key-home_frame div:has(> .st-key-home_left), .st-key-home_frame div:has(> .st-key-home_hero),
.st-key-home_frame div:has(> .st-key-home_side) { display: flex; flex-direction: column; }
.st-key-home_frame [data-testid="stColumn"] > div,
.st-key-home_frame div:has(> .st-key-home_left), .st-key-home_frame div:has(> .st-key-home_hero),
.st-key-home_frame div:has(> .st-key-home_side),
.st-key-home_left, .st-key-home_hero, .st-key-home_side { flex: 1 0 auto; }

.st-key-home_left { padding: 14px 20px 4px 8px; }
.st-key-start { margin-top: auto; }
.st-key-start button {
  min-height: 62px; border-radius: 999px; background: transparent; border: 1.5px solid rgba(255, 255, 255, .75);
  color: #fff; padding: 8px;
}
.st-key-start button:hover { background: rgba(255, 255, 255, .12); border-color: #fff; color: #fff; }
.st-key-start button div, .st-key-start button > span { width: 100%; justify-content: flex-start; }
.st-key-start button *:has(> [data-testid="stIconMaterial"]) { flex: 0 0 44px; width: 44px; height: 44px; }
.st-key-start button [data-testid="stIconMaterial"] {
  display: flex; flex: 0 0 44px; align-items: center; justify-content: center; box-sizing: border-box;
  width: 44px; height: 44px; margin-right: 14px; border: 1.5px solid #fff; border-radius: 50%;
}
.st-key-start button [data-testid="stMarkdownContainer"] { width: auto; }
.st-key-start p { font-size: 1.05rem; font-weight: 600; white-space: nowrap; }
.brand { color: #fff; }
.brand .mark { font-size: 3.4rem; line-height: 1; }
.brand .name { margin-top: 8px; font-size: 1.35rem; font-weight: 800; letter-spacing: .02em; }
.about { margin-top: clamp(40px, calc(100vh - 600px), 250px); color: #fff; }
.about h4 { margin: 0 0 10px; padding: 0; font-size: 1.35rem; color: #fff; }
.about p { margin: 0 0 8px; font-size: .86rem; line-height: 1.45; color: rgba(255, 255, 255, .72); }

.st-key-home_hero {
  padding: 18px 22px 34px; border-radius: 30px 30px 0 30px; overflow: hidden;
  background:
    linear-gradient(135deg, rgba(48, 56, 168, .78) 0%, rgba(78, 82, 196, .42) 55%, rgba(132, 108, 220, .55) 100%),
    url("app/static/background.jpg?v=2") center / cover no-repeat;
}
.headline { margin-top: auto; padding: clamp(50px, calc(100vh - 740px), 120px) 0 0 22px; color: #fff; text-shadow: 0 2px 18px rgba(10, 10, 50, .65); }
.headline h2 { margin: 0 0 18px; padding: 0; font-size: clamp(2rem, 3.6vw, 3.3rem); line-height: 1.12; color: #fff; }
.headline p { max-width: 440px; margin: 0; font-size: 1.05rem; line-height: 1.5; }
.st-key-home_hero > div:last-child { margin-top: auto; margin-bottom: auto; }

.st-key-home_side { gap: 0; }
.st-key-home_side > div:last-child, .st-key-home_cards > div {
  display: flex; flex: 1 1 auto; flex-direction: column;
}
.st-key-home_user { padding: 0 0 14px 16px; }
.st-key-home_cards {
  flex: 1; gap: 14px; padding: 18px 16px; border-radius: 0 30px 30px 0;
  background: linear-gradient(180deg, #5560c9 0%, #4a55c4 45%, #7a6bc8 100%);
}
[class*="st-key-card_"] {
  flex: 1; gap: 6px; padding: 18px 18px 14px; border-radius: 22px;
  background: linear-gradient(160deg, rgba(40, 82, 235, .92), rgba(45, 70, 200, .62));
}
.card h3 { margin: 0 0 6px; padding: 0; font-size: 1.3rem; line-height: 1.2; color: #fff; }
.card p { margin: 0; font-size: .84rem; line-height: 1.45; color: rgba(255, 255, 255, .82); }
[class*="st-key-card_"] > div:last-child { margin-top: auto; align-self: flex-end; width: auto; }
[class*="st-key-card_"] button {
  width: 42px; height: 42px; min-height: 42px; padding: 0; border-radius: 50%;
  background: transparent; border: 1.5px solid rgba(255, 255, 255, .8); color: #fff;
}
[class*="st-key-card_"] button:hover { background: rgba(255, 255, 255, .2); border-color: #fff; color: #fff; }

@media (max-height: 760px) and (min-width: 641px) {
  [class*="st-key-card_"] { gap: 2px; padding: 12px 16px 10px; }
  .card h3 { font-size: 1.1rem; }
  [class*="st-key-card_"] button { width: 34px; height: 34px; min-height: 34px; }
}

@media (max-width: 640px) {
  .st-key-home_left, .st-key-home_hero, .st-key-home_side { min-height: 0; }
  .about { margin-top: 24px; }
  .headline { padding: 40px 0 10px; }
  .st-key-home_hero, .st-key-home_cards { border-radius: 24px; }
  .st-key-home_user { padding: 12px 0 14px; }
  /* на телефоне сначала кнопки разделов и заголовок, «О проекте» — в конце */
  .st-key-home_frame [data-testid="stColumn"]:first-child { order: 3; }
}
"""


def go(page: str, tab: str | None = None) -> None:
    st.session_state.page = page
    if tab:
        st.session_state.tab = tab


def _open(item: str) -> None:
    if item == "model":
        go("app", TAB_3D)
    elif item == "app":
        # из 3D-модели кнопка «ИИ-сметчик» возвращает к вводу данных
        go("app", TAB_INPUT if st.session_state.get("tab") == TAB_3D else None)
    else:
        go(item)


def _active() -> str:
    ss = st.session_state
    return "model" if ss.page == "app" and ss.get("tab") == TAB_3D else ss.page


def _nav() -> None:
    active = _active()
    with st.container(key="nav", horizontal=True):
        for item, label in NAV:
            st.button(label, key=f"nav_{item}", type="primary" if item == active else "secondary",
                      width="stretch", on_click=_open, args=(item,))


def _user_box() -> None:
    user = st.session_state.get("auth_user")
    if not user:
        return
    with st.container(key="userbox", horizontal=True, vertical_alignment="center"):
        if st.button("Выйти", key="logout_top", width="stretch"):
            st.session_state.clear()
            st.rerun()
        safe = user.replace("&", "&amp;").replace("<", "&lt;")
        st.html(f'<span class="user-pill">{safe}</span>')


def _prices_title(n: int) -> str:
    if n % 10 == 1 and n % 100 != 11:
        return f"{n} расценка"
    return f"{n} расценки" if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else f"{n} расценок"


def _home(prices: int) -> None:
    cards = (
        ("prices", _prices_title(prices),"Рыночные цены Казахстана с источником у каждой. Можно загрузить свою базу.",
         ("params", None)),
        ("model", "3D-модель объекта", "Помещения с отделкой: наведите курсор — площадь, работы и стоимость.",
         ("app", TAB_3D)),
        ("export", "Смета в Excel и PDF", "Ведомость объёмов работ, смета и стоимость по помещениям.",
         ("app", TAB_ESTIMATE)),
    )
    with st.container(key="home_frame"):
        left, hero, side = st.columns([2.2, 5.4, 2.4], gap=None)
        with left, st.container(key="home_left"):
            st.html('<div class="brand"><div class="mark">📐</div><div class="name">ИИ-сметчик</div></div>'
                    '<div class="about"><h4>О проекте</h4><p>Команда Ctrl+C Ctrl+V</p><p>Группа РПЗС 25-7</p>'
                    '<p>Смета предварительная и не заменяет проектно-сметную документацию.</p></div>')
            st.button("Начать расчёт", key="start", icon=":material/arrow_forward:", width="stretch",
                      on_click=go, args=("app", TAB_INPUT))
        with hero, st.container(key="home_hero"):
            _nav()
            st.html('<div class="headline"><h2>Смета ремонта<br>с помощью ИИ</h2>'
                    '<p>Описание объекта или чертёж → ведомость объёмов работ → предварительная смета. '
                    'Каждая строка показывает, откуда взялось число.</p></div>')
        with side, st.container(key="home_side"):
            with st.container(key="home_user"):
                _user_box()
            with st.container(key="home_cards"):
                for key, title, text, target in cards:
                    with st.container(key=f"card_{key}"):
                        st.html(f'<div class="card"><h3>{title}</h3><p>{text}</p></div>')
                        st.button("", key=f"go_{key}", icon=":material/chevron_right:", help=title,
                                  on_click=go, args=target)


def show_navigation(prices: int) -> None:
    """Верхние кнопки и главный экран. Вызывается после боковой панели и до рабочей области."""
    page = st.session_state.setdefault("page", "home")
    extra = {"home": _HOME_CSS, "app": _HIDE_SIDEBAR_CSS}.get(page, "")
    st.html(f"<style>{_COMMON_CSS}{extra}</style>")
    # оба блока создаются всегда, чтобы виджеты рабочей области не пересоздавались при переходах
    top = st.container(key="topbar")
    home = st.container(key="home")
    if page == "home":
        with home:
            _home(prices)
    else:
        with top:
            left, right = st.columns([3.4, 1.3], vertical_alignment="center", gap="large")
            with left:
                _nav()
            with right:
                _user_box()
