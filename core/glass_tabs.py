"""«Стеклянное» оформление вкладок: капсула с подсветкой сверху и лучом над активной вкладкой."""
import streamlit as st

# Тёмное полупрозрачное стекло: панель читается и на светлом фото.
_CSS = """
<style>
[data-testid="stTabs"] [role="tablist"] {
  gap: 0;
  height: auto;
  padding: 0 10px;
  border: 1px solid rgba(150, 150, 150, .38);
  border-radius: 28px;
  background: linear-gradient(180deg, rgba(20, 18, 18, .20), rgba(20, 18, 18, .10));
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, .10), 0 10px 30px rgba(0, 0, 0, .18);
  backdrop-filter: blur(3px);
  -webkit-backdrop-filter: blur(3px);
  text-shadow: 0 1px 3px rgba(0, 0, 0, .9), 0 0 10px rgba(0, 0, 0, .55);
}
[data-testid="stTabs"] [role="tablist"]::before,
[data-testid="stTabs"] [role="tablist"]::after { display: none; }

[data-testid="stTabs"] [data-testid="stTab"] {
  flex: 1 1 0;
  min-width: 0;
  height: 76px;
  padding: 8px 4px;
  justify-content: center;
  color: inherit;
  opacity: .85;
  transition: opacity .25s;
}
[data-testid="stTabs"] [data-testid="stTab"]:hover,
[data-testid="stTabs"] [data-testid="stTab"][aria-selected="true"] { opacity: 1; color: inherit; }
[data-testid="stTabs"] [data-testid="stTab"]:focus-visible {
  outline: 2px solid #3fd6b5;
  outline-offset: -6px;
  border-radius: 18px;
}

/* значок над подписью */
[data-testid="stTabs"] [data-testid="stTab"] p {
  position: relative;
  z-index: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  font-size: .78rem;
  line-height: 1.15;
  text-align: center;
  white-space: normal;
}
[data-testid="stTabs"] [data-testid="stTab"] p span[role="img"] {
  font-size: 1.6rem;
  line-height: 1;
  transition: transform .25s, filter .25s;
}
[data-testid="stTabs"] [data-testid="stTab"]:hover p span[role="img"] { transform: translateY(-2px); }
[data-testid="stTabs"] [data-testid="stTab"][aria-selected="true"] p span[role="img"] {
  transform: scale(1.12);
  filter: drop-shadow(0 0 8px rgba(63, 214, 181, .85));
}

/* индикатор Streamlit превращаем в светящуюся полосу сверху и расходящийся луч */
[data-testid="stTabs"] .react-aria-SelectionIndicator {
  top: -1px;
  bottom: 0;
  left: 0;
  width: 100%;
  height: auto;
  background: transparent !important;  /* иначе остаётся красная заливка темы */
  pointer-events: none;
  transition: translate .45s cubic-bezier(.34, 1.3, .64, 1), width .45s;
}
[data-testid="stTabs"] .react-aria-SelectionIndicator::before {
  content: "";
  position: absolute;
  top: 0;
  left: 50%;
  transform: translateX(-50%);
  width: 38px;
  height: 5px;
  border-radius: 0 0 6px 6px;
  background: #3fd6b5;
  box-shadow: 0 0 12px 2px rgba(63, 214, 181, .75);
}
[data-testid="stTabs"] .react-aria-SelectionIndicator::after {
  content: "";
  position: absolute;
  top: 5px;
  left: 50%;
  transform: translateX(-50%);
  width: 84px;
  height: 58px;
  background: linear-gradient(180deg, rgba(63, 214, 181, .42), rgba(63, 214, 181, 0));
  clip-path: polygon(27% 0, 73% 0, 100% 100%, 0 100%);
  filter: blur(1px);
}

@media (prefers-reduced-motion: reduce) {
  [data-testid="stTabs"] .react-aria-SelectionIndicator,
  [data-testid="stTabs"] [data-testid="stTab"] p span[role="img"] { transition: none; }
}
</style>
"""


def glass_tabs():
    """Подключает стили вкладок."""
    st.html(_CSS)
