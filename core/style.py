"""Оформление сайта: тёмное «стекло» поверх фото (правила — в DESIGN.md).

Цвета и шрифты заданы темой в .streamlit/config.toml, здесь — фон, прозрачные панели и анимации.
Меняются только цвета, прозрачность и движение: расположение элементов задают app.py и core/home.py.
"""
import streamlit as st

# В тексте <style> не должно быть «<» перед буквой: st.html молча выбросит весь блок.
CSS = """
@import url("https://fonts.googleapis.com/css2?family=EB+Garamond:ital,wght@0,400;0,500;1,400&display=swap");
:root {
  /* имена остались от «тёплой бумаги», значения — для светлого текста на тёмном стекле */
  --paper: rgba(255, 255, 255, .06); --bone: rgba(255, 255, 255, .11); --linen: rgba(255, 255, 255, .18);
  --stone: rgba(255, 255, 255, .24); --ash: rgba(251, 250, 246, .74); --ink: #fbfaf6;
  --ember: #ff8a4c; --glow: 63, 214, 181; --lime: #7ddc5a;
  --glass-dark: rgba(20, 18, 18, .16); --glass-line: rgba(255, 255, 255, .26);
  --shadow-text: 0 1px 3px rgba(0, 0, 0, .9), 0 0 10px rgba(0, 0, 0, .55);
  --serif: "EB Garamond", "Palatino Linotype", Georgia, serif;
  --mono: "JetBrains Mono", Consolas, monospace;
}

/* фон рабочих разделов — фото гостиной под лёгким затемнением (главная поверх ставит панораму) */
.stApp {
  background:
    linear-gradient(180deg, rgba(18, 15, 14, .52), rgba(18, 15, 14, .36) 45%, rgba(18, 15, 14, .44)),
    url("app/static/background.jpg?v=2") center / cover fixed no-repeat,
    linear-gradient(180deg, #46526b 0%, #8a7a7c 32%, #c4957a 52%, #5d4a45 68%, #231c1a 100%);
}
[data-testid="stHeader"] { background: transparent; }
[data-testid="stMainBlockContainer"] { max-width: 1240px; padding-top: 3.2rem; padding-bottom: 3rem; }
[data-testid="stMain"] h1, [data-testid="stMain"] h2, [data-testid="stMain"] h3 { letter-spacing: -.018em; }
[data-testid="stMain"] h1, [data-testid="stMain"] [data-testid="stCaptionContainer"] {
  text-shadow: 0 1px 12px rgba(0, 0, 0, .55);
}
[data-testid="stMain"] [data-testid="stCaptionContainer"] { color: #fff; opacity: .92; }

/* шапка: знак, разделы, пользователь */
.st-key-header { padding-bottom: 14px; margin-bottom: 8px; border-bottom: 1px solid var(--stone); }
.st-key-header { text-shadow: var(--shadow-text); }
.brand { display: flex; align-items: center; gap: 10px; color: var(--ink); white-space: nowrap; }
.brand .mark { width: 34px; height: 34px; flex: 0 0 34px; transition: transform .45s cubic-bezier(.34, 1.3, .64, 1); }
.brand:hover .mark { transform: rotate(-8deg) scale(1.08); }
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

/* кнопки разделов: прозрачные «таблетки», выбранный раздел — тёмное стекло */
.st-key-nav [data-testid^="stBaseButton"] {
  border-radius: 999px; color: #fff;  /* контур — тенью, чтобы ширина кнопок не менялась */
  transition: background .2s, box-shadow .2s, transform .2s;
}
.st-key-nav [data-testid="stBaseButton-tertiary"]:hover {
  background: rgba(255, 255, 255, .16); box-shadow: inset 0 0 0 1px rgba(255, 255, 255, .45); color: #fff;
  transform: translateY(-1px);
}
.st-key-nav [data-testid="stBaseButton-secondary"] {
  background: rgba(8, 8, 8, .72); box-shadow: inset 0 0 0 1px rgba(255, 255, 255, .24), 0 6px 18px rgba(0, 0, 0, .25);
}
.st-key-nav [data-testid="stBaseButton-secondary"]:hover {
  background: #000; box-shadow: inset 0 0 0 1px var(--lime), 0 6px 18px rgba(0, 0, 0, .25);
}

/* рабочая область */
.st-key-workspace [data-testid="stCaptionContainer"] p { font-family: var(--serif); font-size: 1.08rem; }

/* матовое стекло под содержимым вкладок и раздела «Расценки»: выступает за края, поэтому ничего не сдвигается */
[data-testid="stTabs"] [role="tabpanel"], .st-key-rates_page { position: relative; isolation: isolate; }
[data-testid="stTabs"] [role="tabpanel"]::before, .st-key-rates_page::before, [data-testid="stSidebar"]::before {
  content: ""; position: absolute; z-index: -1;
  background: linear-gradient(160deg, var(--glass-dark), rgba(20, 18, 18, .08));
  backdrop-filter: blur(3px); -webkit-backdrop-filter: blur(3px);
}
[data-testid="stTabs"] [role="tabpanel"]::before, .st-key-rates_page::before {
  inset: 4px -12px -14px; border: 1px solid rgba(255, 255, 255, .22); border-radius: 26px;
}
.st-key-rates_page::before { inset: -14px -12px -14px; }
/* панели прозрачные, поэтому читаемость держится на тени под текстом */
[data-testid="stTabs"] [role="tabpanel"], .st-key-rates_page, [data-testid="stSidebar"] { text-shadow: var(--shadow-text); }
[data-testid="stSidebar"] { background: rgba(25, 21, 20, .12); isolation: isolate; }
[data-testid="stSidebar"]::before { inset: 0; border-right: 1px solid rgba(255, 255, 255, .18); }
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] { color: #fff; opacity: .95; }

/* кнопки: прозрачные «таблетки», главная — тёмная; при наведении приподнимаются */
[data-testid="stBaseButton-secondary"], [data-testid="stBaseButton-primary"],
[data-testid="stBaseButton-secondaryFormSubmit"], [data-testid="stBaseButton-primaryFormSubmit"] {
  border-radius: 999px; backdrop-filter: blur(10px); -webkit-backdrop-filter: blur(10px);
  transition: background .2s, border-color .2s, transform .2s, box-shadow .2s;
}
[data-testid="stBaseButton-secondary"] {
  background: rgba(255, 255, 255, .14); border: 1px solid rgba(255, 255, 255, .32); color: #fff;
}
[data-testid="stBaseButton-secondary"]:hover {
  background: rgba(255, 255, 255, .28); border-color: rgba(255, 255, 255, .6); color: #fff; transform: translateY(-1px);
}
[data-testid="stBaseButton-primary"] {
  background: rgba(8, 8, 8, .82); border: 1px solid rgba(255, 255, 255, .22); color: #fff;
}
[data-testid="stBaseButton-primary"]:hover {
  background: #000; border-color: var(--lime); color: #fff; transform: translateY(-1px);
  box-shadow: 0 8px 24px rgba(125, 220, 90, .18);
}
[data-testid="stBaseButton-secondary"]:active, [data-testid="stBaseButton-primary"]:active { transform: translateY(0); }
[data-testid="stBaseButton-secondary"]:disabled, [data-testid="stBaseButton-primary"]:disabled {
  opacity: .5; transform: none;
}

/* поля ввода, загрузка файла, раскрывающиеся блоки, показатели, сообщения */
[data-testid="stTextAreaRootElement"], [data-testid="stTextInputRootElement"], [data-testid="stNumberInputContainer"],
[data-testid="stFileUploaderDropzone"], [data-testid="stExpander"] details, [data-testid="stMetric"] {
  background: rgba(255, 255, 255, .11); border: 1px solid var(--glass-line); border-radius: 18px;
  transition: border-color .2s, background .2s;
}
[data-testid="stTextAreaRootElement"]:focus-within, [data-testid="stTextInputRootElement"]:focus-within,
[data-testid="stNumberInputContainer"]:focus-within, [data-testid="stFileUploaderDropzone"]:hover {
  border-color: rgba(var(--glow), .75); background: rgba(255, 255, 255, .15);
}
[data-testid="stTextAreaRootElement"] textarea, [data-testid="stTextInputRootElement"] input,
[data-testid="stNumberInputContainer"] input { background: transparent; color: #fff; }
[data-testid="stTextAreaRootElement"] textarea::placeholder { color: rgba(255, 255, 255, .68); }
[data-testid="stNumberInputContainer"] button { background: transparent; }
/* сообщения сохраняют свой оттенок (ошибка, предупреждение), меняется только форма */
[data-testid="stAlertContainer"] { border-radius: 18px; backdrop-filter: blur(6px); -webkit-backdrop-filter: blur(6px); }
[data-testid="stAlertContainer"], [data-testid="stAlertContainer"] p { color: #fff; }
[data-testid="stMetric"] { padding: 16px 18px; }
[data-testid="stMetricValue"] { font-size: 1.65rem; letter-spacing: -.02em; }
[data-testid="stDataFrame"], [data-testid="stVegaLiteChart"] { border-radius: 14px; overflow: hidden; }

/* вкладки: стеклянная капсула, над выбранной — светящаяся полоса и луч, который плавно переезжает */
[data-testid="stTabs"] [role="tablist"] {
  gap: 0; height: auto; padding: 0 10px;
  border: 1px solid rgba(150, 150, 150, .38); border-radius: 28px;
  background: linear-gradient(180deg, rgba(20, 18, 18, .20), rgba(20, 18, 18, .10));
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, .10), 0 10px 30px rgba(0, 0, 0, .18);
  backdrop-filter: blur(3px); -webkit-backdrop-filter: blur(3px);
  text-shadow: var(--shadow-text);
}
[data-testid="stTabs"] [role="tablist"]::before, [data-testid="stTabs"] [role="tablist"]::after { display: none; }
[data-testid="stTabs"] [data-testid="stTab"] {
  flex: 1 1 0; min-width: 0; height: 58px; padding: 10px 4px; margin-right: 0; justify-content: center;
  color: inherit; opacity: .82; transition: opacity .25s;
}
[data-testid="stTabs"] [data-testid="stTab"]:hover,
[data-testid="stTabs"] [data-testid="stTab"][aria-selected="true"] { opacity: 1; color: inherit; }
[data-testid="stTabs"] [data-testid="stTab"]:focus-visible {
  outline: 2px solid rgb(var(--glow)); outline-offset: -6px; border-radius: 18px;
}
[data-testid="stTabs"] [data-testid="stTab"] p { position: relative; z-index: 1; white-space: nowrap; }
[data-testid="stTabs"] [data-testid="stTab"] [data-testid="stIconMaterial"],
[data-testid="stTabs"] [data-testid="stTab"] p span[role="img"] {
  display: inline-block; transition: transform .25s, filter .25s;
}
[data-testid="stTabs"] [data-testid="stTab"]:hover [data-testid="stIconMaterial"],
[data-testid="stTabs"] [data-testid="stTab"]:hover p span[role="img"] { transform: translateY(-2px); }
[data-testid="stTabs"] [data-testid="stTab"][aria-selected="true"] [data-testid="stIconMaterial"],
[data-testid="stTabs"] [data-testid="stTab"][aria-selected="true"] p span[role="img"] {
  transform: scale(1.15); filter: drop-shadow(0 0 8px rgba(var(--glow), .85));
}
/* индикатор Streamlit превращаем в светящуюся полосу сверху и расходящийся луч */
[data-testid="stTabs"] .react-aria-SelectionIndicator {
  top: -1px; bottom: 0; left: 0; width: 100%; height: auto;
  background: transparent !important;  /* иначе остаётся заливка темы */
  pointer-events: none;
  transition: translate .45s cubic-bezier(.34, 1.3, .64, 1), width .45s;
}
[data-testid="stTabs"] .react-aria-SelectionIndicator::before {
  content: ""; position: absolute; top: 0; left: 50%; transform: translateX(-50%);
  width: 38px; height: 5px; border-radius: 0 0 6px 6px;
  background: rgb(var(--glow)); box-shadow: 0 0 12px 2px rgba(var(--glow), .75);
}
[data-testid="stTabs"] .react-aria-SelectionIndicator::after {
  content: ""; position: absolute; top: 5px; left: 50%; transform: translateX(-50%);
  width: 96px; height: 46px;
  background: linear-gradient(180deg, rgba(var(--glow), .42), rgba(var(--glow), 0));
  clip-path: polygon(27% 0, 73% 0, 100% 100%, 0 100%); filter: blur(1px);
}

@media (prefers-reduced-motion: reduce) {
  [data-testid="stTabs"] .react-aria-SelectionIndicator, [data-testid="stTabs"] [data-testid="stTab"] *,
  [data-testid^="stBaseButton"], .brand .mark { transition: none !important; }
}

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
  [data-testid="stTabs"] [data-testid="stTab"] { flex: 0 0 auto; padding: 10px 8px; }
}
"""

# боковая панель с параметрами видна только в разделе «Параметры»
HIDE_SIDEBAR_CSS = """
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"],
[data-testid="stExpandSidebarButton"] { display: none !important; }
"""


def apply_style() -> None:
    st.html(f"<style>{CSS}</style>")
