"""Оформление «тёплая бумага» (правила — в DESIGN.md).

Цвета, шрифты и скругления заданы темой в .streamlit/config.toml, здесь только то, чего тема не умеет.
"""
import streamlit as st

# В тексте <style> не должно быть «<» перед буквой: st.html молча выбросит весь блок.
CSS = """
@import url("https://fonts.googleapis.com/css2?family=EB+Garamond:ital,wght@0,400;0,500;1,400&display=swap");
:root {
  --paper: #f7f7f4; --bone: #f0efe9; --linen: #e6e5e0; --stone: #dcdbd4; --ash: #6f6e68; --ink: #26251e;
  --ember: #f54e00;
  --serif: "EB Garamond", "Palatino Linotype", Georgia, serif;
  --mono: "JetBrains Mono", Consolas, monospace;
}
[data-testid="stHeader"] { background: transparent; }
[data-testid="stMainBlockContainer"] { max-width: 1240px; padding-top: 3.2rem; padding-bottom: 3rem; }
[data-testid="stMain"] h1, [data-testid="stMain"] h2, [data-testid="stMain"] h3 { letter-spacing: -.018em; }

/* шапка: знак, разделы, пользователь */
.st-key-header { padding-bottom: 14px; margin-bottom: 8px; border-bottom: 1px solid var(--stone); }
.brand { display: flex; align-items: center; gap: 10px; color: var(--ink); white-space: nowrap; }
.brand .mark { width: 34px; height: 34px; flex: 0 0 34px; }
.brand b { font-size: 1.35rem; font-weight: 500; letter-spacing: -.02em; }
.brand span { padding-left: 10px; border-left: 1px solid var(--stone); font: 400 .72rem var(--mono); color: var(--ash); }
.st-key-nav { flex-wrap: nowrap !important; }   /* разделы всегда в одну строку */
.st-key-nav button { min-height: 36px; padding: 4px 14px; }
.st-key-nav button p { white-space: nowrap; font-size: .92rem; font-weight: 500; }
@media (max-width: 1100px) {
  .st-key-nav button { padding: 4px 9px; }
  .brand span, .user { display: none; }
}
@media (max-width: 760px) {
  /* на телефоне строка разделов прокручивается пальцем, а не переносится и не расширяет страницу */
  .st-key-nav { overflow-x: auto; justify-content: flex-start !important; scrollbar-width: none; }
  .st-key-nav::-webkit-scrollbar { display: none; }
  .st-key-nav button { flex: 0 0 auto; }
}
.st-key-userbox button { min-height: 36px; }
.user { font: 400 .8rem var(--mono); color: var(--ash); white-space: nowrap; }

/* рабочая область */
.st-key-workspace [data-testid="stCaptionContainer"] p { font-family: var(--serif); font-size: 1.08rem; }
[data-testid="stMetric"] {
  padding: 16px 18px; background: var(--bone); border: 1px solid var(--stone); border-radius: 4px;
}
[data-testid="stMetricValue"] { font-size: 1.65rem; letter-spacing: -.02em; }
[data-testid="stTabs"] [data-testid="stTab"] { padding: 10px 4px; margin-right: 14px; }

/* страница входа: карточка скрыта, пока лампа не сообщила, включена ли она (без вспышки при открытии).
   Правило здесь, а не в core/login_lamp.py: этот стиль подключается первым. Если скрипт лампы не сработал,
   через 3 секунды карточка появится сама — войти можно всегда. */
body:not(.lamp-on):not(.lamp-off) .st-key-login_box { opacity: 0; animation: lamp-failsafe .6s ease 3s forwards; }
@keyframes lamp-failsafe { to { opacity: 1; } }

@media (max-width: 640px) {
  .brand span { display: none; }
  .st-key-nav { gap: 2px; }
  .st-key-nav button { padding: 4px 7px; }
  .st-key-nav button p { font-size: .84rem; }
}
"""

# боковая панель с параметрами видна только в разделе «Параметры»
HIDE_SIDEBAR_CSS = """
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"],
[data-testid="stExpandSidebarButton"] { display: none !important; }
"""


def apply_style() -> None:
    st.html(f"<style>{CSS}</style>")
