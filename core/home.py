"""Главный экран после входа и верхнее меню сайта.

Верхнее меню — «таблетки»: отдельная кнопка входа в ИИ-сметчик, рядом «Параметры» и «3D модель».
Главный экран — тёмная рамка: слева логотип и сведения о проекте, в центре большая сине-фиолетовая
карточка с заголовком, справа карточки-переходы. Здесь только оформление и переходы между
страницами: расчёт сметы и вход на сайт не меняются.
"""
from __future__ import annotations

import base64
import math
from typing import Callable

import streamlit as st

PAGES = {"home": "Главная", "estimator": "ИИ-сметчик", "params": "Параметры", "3d": "3D модель"}

LOGO = """<svg viewBox="0 0 64 64" width="{s}" height="{s}" aria-hidden="true">
<defs><linearGradient id="lg{s}" x1="0" y1="0" x2="1" y2="1">
<stop offset="0" stop-color="#ffffff"/><stop offset="1" stop-color="#c9c2ff"/></linearGradient></defs>
<path d="M8 30 L32 10 L56 30" fill="none" stroke="url(#lg{s})" stroke-width="6" stroke-linecap="round"
 stroke-linejoin="round"/>
<path d="M15 28 V52 H49 V28" fill="none" stroke="url(#lg{s})" stroke-width="6" stroke-linejoin="round"/>
<path d="M24 52 V44 M32 52 V40 M40 52 V44" stroke="url(#lg{s})" stroke-width="4" stroke-linecap="round"/>
<path d="M50 6 l2.2 5 5 2.2 -5 2.2 -2.2 5 -2.2 -5 -5 -2.2 5 -2.2z" fill="#fff"/>
</svg>"""

# ---------------------------------------------------------------- стили
_NAV_CSS = """
<style>
/* После входа всё управление — в верхнем меню, боковая панель не нужна */
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"],
[data-testid="stExpandSidebarButton"] { display: none; }

.st-key-topnav [data-testid="stHorizontalBlock"] { align-items: center; }
.st-key-topnav button {
  min-height: 40px;
  padding: 0 20px;
  border-radius: 999px !important;
  font-size: .86rem;
  white-space: nowrap;
}
/* «таблетки» меню: прозрачные с белой обводкой */
.st-key-topnav [class*="st-key-nav_"] button {
  background: rgba(255, 255, 255, .06) !important;
  border: 1.5px solid rgba(255, 255, 255, .78) !important;
  color: #fff !important;
  box-shadow: none;
}
.st-key-topnav [class*="st-key-nav_"] button:hover {
  background: rgba(255, 255, 255, .18) !important;
  transform: translateY(-1px);
}
/* отдельная кнопка входа в ИИ-сметчик: тёмная, со светящимся краем */
.st-key-topnav .st-key-nav_estimator button {
  background: linear-gradient(180deg, #2b2b3a, #15151f) !important;
  border: 1.5px solid rgba(190, 176, 255, .9) !important;
  box-shadow: 0 0 0 3px rgba(150, 130, 255, .18), 0 6px 18px rgba(20, 10, 60, .45);
  font-weight: 600;
}
.st-key-topnav .st-key-nav_estimator button:hover {
  background: linear-gradient(180deg, #34344a, #191926) !important;
  box-shadow: 0 0 0 4px rgba(150, 130, 255, .3), 0 8px 22px rgba(20, 10, 60, .5);
}
/* слева — логотип-кнопка «на главную» */
.st-key-topnav .st-key-go_home button {
  background: transparent !important;
  border: 0 !important;
  padding: 0 6px;
  color: #fff !important;
  font-weight: 700;
  font-size: 1.05rem;
  box-shadow: none;
  backdrop-filter: none;
  -webkit-backdrop-filter: none;
}
.st-key-topnav .st-key-go_home button::before {
  content: "";
  width: 30px;
  height: 30px;
  margin-right: 8px;
  flex-shrink: 0;
  background: url("data:image/svg+xml;utf8,__LOGO__") center / contain no-repeat;
}
/* справа — пользователь и выход */
.st-key-topnav .user-chip {
  display: flex; align-items: center; justify-content: center; gap: 8px;
  height: 40px; padding: 0 16px; border-radius: 999px;
  border: 1.5px solid rgba(255, 255, 255, .85); background: #0b0b12; color: #fff;
  font-size: .86rem; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.st-key-topnav .st-key-logout_top button {
  background: #b9b3f5 !important;
  border: 0 !important;
  color: #17162a !important;
  font-weight: 600;
}
.st-key-topnav .st-key-logout_top button:hover { background: #d4cffd !important; }

/* на телефоне меню не растягивается в столбик: кнопки по две-три в строке */
@media (max-width: 640px) {
  .st-key-topnav [data-testid="stHorizontalBlock"] { flex-wrap: wrap; gap: 8px; }
  .st-key-topnav [data-testid="stColumn"] { flex: 1 1 30%; min-width: 0; width: auto; }
  .st-key-topnav [data-testid="stColumn"]:empty { display: none; }
  .st-key-topnav button { padding: 0 8px; font-size: .8rem; }
  .st-key-topnav [class*="st-key-nav_"] button [data-testid="stIconMaterial"] { display: none; }
}

</style>
"""

_HOME_CSS = """
<style>
.stApp {
  background:
    radial-gradient(900px 600px at 12% 8%, rgba(160, 170, 255, .55), transparent 60%),
    radial-gradient(900px 700px at 95% 100%, rgba(120, 80, 230, .55), transparent 60%),
    linear-gradient(135deg, #6f74e6 0%, #7d6ff0 45%, #5a4fd0 100%);
}
[data-testid="stMainBlockContainer"] { padding-top: 2.2rem; padding-bottom: 2rem; max-width: 1380px; }
[data-testid="stMain"] h1 { text-shadow: none; }

/* тёмная скруглённая рамка */
.st-key-home_frame {
  background: #07070d;
  border-radius: 40px;
  padding: 22px 22px 22px 30px;
  box-shadow: 0 30px 80px rgba(20, 10, 70, .55), inset 0 0 0 1px rgba(255, 255, 255, .06);
}
.st-key-home_left { min-height: 100%; justify-content: space-between; }

.home-logo { padding: 10px 0 0 4px; }
.home-about h3 { color: #fff; font-size: 1.55rem; font-weight: 700; margin: 0 0 14px; padding: 0; }
.home-about p { color: rgba(255, 255, 255, .72); font-size: .82rem; margin: 0 0 7px; line-height: 1.35; }
.home-about .chips { display: flex; gap: 8px; margin-top: 14px; flex-wrap: wrap; }
.home-about .chips span {
  width: 34px; height: 34px; border-radius: 50%; background: #fff; color: #0b0b12;
  display: inline-flex; align-items: center; justify-content: center; font-size: .68rem; font-weight: 800;
}

/* большая карточка с заголовком */
.hero {
  position: relative;
  height: 500px;
  border-radius: 34px;
  overflow: hidden;
  isolation: isolate;
  background:
    radial-gradient(420px 320px at 78% 30%, rgba(170, 150, 255, .85), transparent 70%),
    radial-gradient(380px 300px at 30% 85%, rgba(60, 90, 255, .8), transparent 70%),
    radial-gradient(300px 260px at 92% 92%, rgba(210, 120, 255, .55), transparent 70%),
    linear-gradient(150deg, #3b46d8 0%, #4d3fd0 40%, #2a2a9e 100%);
  box-shadow: inset 0 0 0 1px rgba(255, 255, 255, .22), inset 0 1px 30px rgba(255, 255, 255, .12);
}
.hero::before {          /* мягкие «лепестки» света */
  content: ""; position: absolute; inset: -20%; z-index: -1;
  background:
    conic-gradient(from 210deg at 62% 48%, transparent 0 20deg, rgba(255, 255, 255, .22) 40deg,
                   transparent 70deg 140deg, rgba(150, 180, 255, .25) 170deg, transparent 200deg 360deg);
  filter: blur(26px);
  animation: hero-spin 28s linear infinite;
}
@keyframes hero-spin { to { transform: rotate(360deg); } }
.hero img.plan { position: absolute; right: -3%; top: -1%; width: 72%; height: auto; opacity: .95; }
.hero .txt { position: absolute; left: 38px; bottom: 40px; max-width: 64%; z-index: 2; }
.hero h1 {
  color: #fff; font-size: 2.45rem; line-height: 1.12; font-weight: 800; margin: 0 0 14px; padding: 0;
  text-shadow: 0 4px 30px rgba(10, 0, 60, .45);
}
.hero p { color: rgba(255, 255, 255, .86); font-size: .95rem; line-height: 1.45; margin: 0; max-width: 420px; }
.hero .tag {
  display: inline-block; margin-bottom: 16px; padding: 5px 12px; border-radius: 999px;
  border: 1px solid rgba(255, 255, 255, .45); color: #fff; font-size: .72rem; letter-spacing: .04em;
  background: rgba(255, 255, 255, .1);
}

/* карточки справа */
[class*="st-key-card_"] {
  position: relative;
  border-radius: 28px;
  padding: 18px 18px 14px 20px;
  background: linear-gradient(160deg, rgba(118, 126, 255, .92), rgba(78, 66, 214, .92));
  box-shadow: inset 0 0 0 1px rgba(255, 255, 255, .22), inset 0 1px 24px rgba(255, 255, 255, .12);
  gap: 6px;
}
.st-key-card_ai { background: linear-gradient(160deg, rgba(92, 112, 255, .95), rgba(58, 64, 200, .95)); }
.st-key-card_3d { background: linear-gradient(160deg, rgba(134, 110, 255, .95), rgba(84, 60, 210, .95)); }
.card h4 { color: #fff; font-size: 1.25rem; font-weight: 700; margin: 0 0 6px; padding: 0; line-height: 1.2; }
.card h4.big { font-size: 1.9rem; }
.card p { color: rgba(255, 255, 255, .82); font-size: .78rem; line-height: 1.35; margin: 0; }
.card .faces { display: flex; margin: 4px 0 2px; }
.card .faces span {
  width: 46px; height: 46px; border-radius: 50%; margin-right: -8px; border: 2px solid rgba(255, 255, 255, .9);
  display: inline-flex; align-items: center; justify-content: center; color: #fff; font-weight: 800;
  font-size: .72rem; background: linear-gradient(160deg, #2f2b8f, #5b4fe0);
}
.card .faces span:nth-child(2) { background: linear-gradient(160deg, #3a54d8, #6a7bff); }
.card .faces span:nth-child(3) { background: linear-gradient(160deg, #6a3fd0, #a173ff); }
.card .faces span:nth-child(4) { background: linear-gradient(160deg, #23206e, #4140b8); }

/* круглая кнопка-стрелка в углу карточки */
[class*="st-key-card_"] [class*="st-key-open_"] { align-self: flex-end; width: auto !important; }
[class*="st-key-card_"] [class*="st-key-open_"] button {
  width: 42px; height: 42px; min-height: 42px; padding: 0; border-radius: 50% !important;
  background: transparent !important; border: 1.5px solid rgba(255, 255, 255, .85) !important; color: #fff !important;
}
[class*="st-key-card_"] [class*="st-key-open_"] button:hover { background: rgba(255, 255, 255, .2) !important; }
[class*="st-key-card_"] [class*="st-key-open_"] button [data-testid="stMarkdownContainer"] { display: none; }

/* широкая кнопка «Начать расчёт» внизу слева */
.st-key-go_start button {
  height: 64px;
  border-radius: 999px !important;
  background: #07070d !important;
  border: 1.5px solid rgba(255, 255, 255, .9) !important;
  color: #fff !important;
  font-size: .95rem;
  justify-content: center;
  position: relative;
}
.st-key-go_start button [data-testid="stIconMaterial"] {
  position: absolute; left: 8px; width: 48px; height: 48px; border-radius: 50%;
  border: 1.5px solid rgba(255, 255, 255, .9);
  display: inline-flex; align-items: center; justify-content: center; font-size: 1.3rem;
}
.st-key-go_start button:hover { background: #15151f !important; box-shadow: 0 0 0 4px rgba(170, 160, 255, .25); }

@media (max-width: 900px) {
  .st-key-home_frame { border-radius: 26px; padding: 14px; }
  .hero { height: 440px; }
  .hero .txt { left: 22px; top: auto; bottom: 26px; max-width: 88%; }
  .hero h1 { font-size: 1.8rem; }
  .hero img.plan { width: 100%; right: -8%; top: 0; opacity: .7; }
}
@media (prefers-reduced-motion: reduce) { .hero::before { animation: none; } }
</style>
"""


def _img(svg: str, cls: str, alt: str = "") -> str:
    """SVG как картинка: st.html вырезает встроенный <svg>, а <img> с data-URI пропускает."""
    if "xmlns=" not in svg:
        svg = svg.replace("<svg ", '<svg xmlns="http://www.w3.org/2000/svg" ', 1)
    data = base64.b64encode(svg.encode()).decode()
    return f'<img class="{cls}" alt="{alt}" src="data:image/svg+xml;base64,{data}">'


def _logo_uri() -> str:
    svg = LOGO.format(s=30).replace("\n", "").replace("<svg ", '<svg xmlns="http://www.w3.org/2000/svg" ', 1)
    return (svg.replace("%", "%25").replace("#", "%23").replace('"', "'")
            .replace("<", "%3C").replace(">", "%3E"))


# ---------------------------------------------------------------- рисунок на главной карточке
def _plan_svg() -> str:
    """Изометрический план квартиры: три помещения, стены, площади — как превью 3D-модели."""
    s, cx, cy = 36.0, 268.0, 112.0
    c, k = math.cos(math.pi / 6), math.sin(math.pi / 6)

    def p(x, y, z=0.0):
        return f"{cx + (x - y) * c * s:.1f},{cy + (x + y) * k * s - z * s:.1f}"

    def poly(pts, **attrs):
        a = " ".join(f'{key.replace("_", "-")}="{val}"' for key, val in attrs.items())
        return f'<polygon points="{" ".join(p(*q) for q in pts)}" {a}/>'

    h = 2.7
    rooms = [((0, 0), (5, 6), "30 м²"), ((5, 0), (8, 3.5), "10,5 м²"), ((5, 3.5), (8, 6), "7,5 м²")]
    out = []
    for (x0, y0), (x1, y1), label in rooms:
        out.append(poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], fill="url(#floor)",
                        stroke="rgba(255,255,255,.55)", stroke_width="1.2"))
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        tx, ty = p(mx, my).split(",")
        out.append(f'<text x="{tx}" y="{ty}" class="lbl">{label}</text>')
    walls = [((0, 0), (8, 0)), ((0, 0), (0, 6)), ((5, 0), (5, 6)), ((5, 3.5), (8, 3.5))]
    for (x0, y0), (x1, y1) in walls:
        out.append(poly([(x0, y0, 0), (x1, y1, 0), (x1, y1, h), (x0, y0, h)], fill="url(#wall)",
                        stroke="url(#edge)", stroke_width="1.6", filter="url(#glow)"))
    # проём двери в перегородке и окно на дальней стене
    out.append(poly([(5, 1.2, 0), (5, 2.1, 0), (5, 2.1, 2.1), (5, 1.2, 2.1)], fill="rgba(20,20,70,.55)",
                    stroke="#fff", stroke_width="1.2"))
    out.append(poly([(1.5, 0, .9), (3.5, 0, .9), (3.5, 0, 2.3), (1.5, 0, 2.3)], fill="rgba(200,220,255,.35)",
                    stroke="#fff", stroke_width="1.2"))
    # передний контур пола (стены срезаны, как в разрезе)
    out.append(poly([(0, 6), (8, 6), (8, 0)], fill="none", stroke="rgba(255,255,255,.8)", stroke_width="2",
                    stroke_dasharray="0"))
    # размерная линия
    a, b = p(0, 6.7), p(5, 6.7)
    ax, ay = a.split(",")
    bx, by = b.split(",")
    out.append(f'<line x1="{ax}" y1="{ay}" x2="{bx}" y2="{by}" stroke="#fff" stroke-width="1.2" '
               f'marker-start="url(#tick)" marker-end="url(#tick)"/>')
    mx, my = p(2.5, 7.3).split(",")
    out.append(f'<text x="{mx}" y="{my}" class="dim">5,0 м</text>')
    return f"""<svg viewBox="0 0 600 470" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
<defs>
 <linearGradient id="floor" x1="0" y1="0" x2="1" y2="1">
  <stop offset="0" stop-color="#c8c4ff" stop-opacity=".42"/><stop offset="1" stop-color="#6f7bff" stop-opacity=".18"/>
 </linearGradient>
 <linearGradient id="wall" x1="0" y1="0" x2="0" y2="1">
  <stop offset="0" stop-color="#ffffff" stop-opacity=".38"/><stop offset="1" stop-color="#8f86ff" stop-opacity=".12"/>
 </linearGradient>
 <linearGradient id="edge" x1="0" y1="0" x2="1" y2="0">
  <stop offset="0" stop-color="#ffffff"/><stop offset="1" stop-color="#d9c8ff"/>
 </linearGradient>
 <filter id="glow" x="-20%" y="-20%" width="140%" height="140%">
  <feGaussianBlur stdDeviation="3" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
 </filter>
 <marker id="tick" viewBox="0 0 10 10" refX="5" refY="5" markerWidth="6" markerHeight="6">
  <line x1="5" y1="0" x2="5" y2="10" stroke="#fff" stroke-width="2"/>
 </marker>
 <style>
  .lbl {{ fill: #fff; font: 700 19px sans-serif; text-anchor: middle; }}
  .dim {{ fill: #fff; font: 600 16px sans-serif; text-anchor: middle; opacity: .9; }}
 </style>
</defs>
{''.join(out)}
</svg>"""


# ---------------------------------------------------------------- меню
def top_nav(page: str, user: str, go: Callable[[str], None], logout: Callable[[], None],
            brand: bool = True) -> None:
    """Верхнее меню. brand=False — без логотипа (на главной логотип стоит в левой колонке)."""
    st.html(_NAV_CSS.replace("__LOGO__", _logo_uri()))
    with st.container(key="topnav"):
        cols = st.columns([1.3, 1.25, 1.05, 1.05, 0.25, 0.95, 0.75] if brand else
                          [1.25, 1.05, 1.05, 0.9, 0.95, 0.75], vertical_alignment="center")
        if brand:
            cols[0].button("Главная", key="go_home", on_click=go, args=("home",))
            cols = cols[1:]
        for col, (key, icon) in zip(cols[:3], [("estimator", ":material/calculate:"),
                                               ("params", ":material/tune:"),
                                               ("3d", ":material/view_in_ar:")]):
            with col:
                st.button(PAGES[key], key=f"nav_{key}", icon=icon, width="stretch", on_click=go, args=(key,))
        cols[4].html(f'<div class="user-chip">👤 {user}</div>')
        cols[5].button("Выйти", key="logout_top", width="stretch", on_click=logout)
    _mark_active(page, bar=brand)


def _mark_active(page: str, bar: bool) -> None:
    # Без JavaScript: выделяем открытую страницу отдельным правилом CSS.
    on = f".st-key-topnav .st-key-nav_{page}"
    css = ""
    if page in ("params", "3d"):
        css += (f"{on} button, {on} button:hover {{ background: #fff !important; color: #17162a !important; "
                f"border-color: #fff !important; }}")
    elif page == "estimator":
        css += (f"{on} button {{ border-color: #fff !important; "
                f"box-shadow: 0 0 0 3px rgba(255,255,255,.35), 0 6px 18px rgba(20,10,60,.45) !important; }}")
    if bar:
        css += (".st-key-topnav { padding: 10px 14px; margin-bottom: 10px; border-radius: 30px; "
                "background: rgba(10, 10, 18, .78); border: 1px solid rgba(255, 255, 255, .16); "
                "backdrop-filter: blur(14px); -webkit-backdrop-filter: blur(14px); }")
    st.html(f"<style>{css}</style>")


# ---------------------------------------------------------------- главный экран
def home_page(user: str, n_rates: int, go: Callable[[str], None], logout: Callable[[], None]) -> None:
    st.html(_HOME_CSS)
    with st.container(key="home_frame"):
        left, right = st.columns([1, 3.1], gap="medium")
        with left:
            with st.container(key="home_left", height="stretch"):
                st.html(f'<div class="home-logo">{_img(LOGO.format(s=78), "logo", "ИИ-сметчик")}</div>')
                st.html("""<div class="home-about">
<h3>О проекте</h3>
<p>Команда Ctrl+C Ctrl+V, группа РПЗС 25-7</p>
<p>Дисциплина «Основы ИИ», 2026</p>
<p>Цены: рынок Казахстана, ноябрь 2026, в тенге</p>
<p>ИИ: Gemini, Groq, OpenCode</p>
</div>""")
                st.button("Начать расчёт", key="go_start", icon=":material/arrow_forward:", width="stretch",
                          on_click=go, args=("estimator",))
        with right:
            top_nav("home", user, go, logout, brand=False)
            hero, side = st.columns([1.75, 1], gap="small")
            with hero:
                st.html(f"""<div class="hero">{_img(_plan_svg(), "plan")}
<div class="txt"><span class="tag">ИИ-СМЕТЧИК · РЕМОНТ КВАРТИРЫ</span>
<h1>Смета ремонта<br>за минуты<br>с помощью ИИ</h1>
<p>Опишите квартиру словами или загрузите чертёж. ИИ посчитает объёмы работ, стоимость в тенге
и построит 3D-модель.</p></div></div>""")
            with side:
                with st.container(key="card_rates"):
                    st.html(f"""<div class="card"><h4 class="big">{n_rates} расценок</h4>
<p>Рыночные цены Казахстана на ноябрь 2026, у каждой цены указан источник.</p></div>""")
                    st.button("Открыть параметры", key="open_params", icon=":material/arrow_forward:",
                              on_click=go, args=("params",))
                with st.container(key="card_ai"):
                    st.html("""<div class="card"><h4>Что понимает ИИ</h4>
<div class="faces"><span>DXF</span><span>PDF</span><span>JPG</span><span>Aa</span></div></div>""")
                    st.button("Открыть ИИ-сметчик", key="open_est", icon=":material/arrow_forward:",
                              on_click=go, args=("estimator",))
                with st.container(key="card_3d"):
                    st.html("""<div class="card"><h4>3D-модель квартиры</h4>
<p>Квартира в объёме: наведите на стену или пол и увидите площадь, отделку, работы и их стоимость.</p></div>""")
                    st.button("Открыть 3D модель", key="open_3d", icon=":material/arrow_forward:",
                              on_click=go, args=("3d",))
