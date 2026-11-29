"""Фон страниц «ИИ-сметчик» и «Параметры» в стиле главного экрана и разноцветный луч света.

Фон — те же сине-фиолетовые цвета, что на главном экране, только темнее, чтобы читались таблицы, и
крупный контурный план квартиры из главной карточки. Из-за правого верхнего угла по диагонали вниз-влево
падает луч света; его цвет, как у лампы на странице входа, плавно переходит по кругу: зелёный, голубой,
фиолетовый, розовый, янтарный. Только CSS: на главной, на странице 3D и при входе этого стиля нет.
"""
import base64
import re

import streamlit as st

from core.home import _plan_svg

# Начальный цвет луча — зелёный, как у лампы на странице входа; дальше цвет меняет hue-rotate
LIGHT = "125, 220, 90"

_CSS = """
<style>
body .stApp {
  background:
    url("data:image/svg+xml;base64,__PLAN__") right -6vw bottom -4vh / min(78vw, 1150px) auto no-repeat fixed,
    radial-gradient(900px 600px at 12% 8%, rgba(160, 170, 255, .30), transparent 60%),
    radial-gradient(900px 700px at 95% 100%, rgba(150, 100, 255, .38), transparent 60%),
    linear-gradient(135deg, #3a3e9c 0%, #3c3196 45%, #241d6b 100%) fixed !important;
}

/* луч света: из-за правого верхнего угла вниз-влево, цвет плавно меняется по кругу */
[data-testid="stAppViewContainer"]::after {
  content: "";
  position: fixed;
  inset: 0;
  z-index: 999980;
  pointer-events: none;
  background:
    conic-gradient(from 0deg at calc(100% + 140px) -130px,
      transparent 0deg 211deg,
      rgba(__L__, .10) 213deg,
      rgba(__L__, .30) 218deg,
      rgba(__L__, .42) 232deg,
      rgba(__L__, .32) 244deg,
      rgba(__L__, .18) 250deg,
      rgba(__L__, .06) 253.5deg,
      transparent 255deg 360deg);
  -webkit-mask-image: radial-gradient(circle at calc(100% + 140px) -130px, #000 0, #000 50%, rgba(0, 0, 0, .55) 95%, transparent 135%);
  mask-image: radial-gradient(circle at calc(100% + 140px) -130px, #000 0, #000 50%, rgba(0, 0, 0, .55) 95%, transparent 135%);
  mix-blend-mode: screen;
  filter: blur(7px) hue-rotate(0deg);
  animation: light-colors 13s linear infinite;
}
@keyframes light-colors {
  from { filter: blur(7px) hue-rotate(0deg); }
  to { filter: blur(7px) hue-rotate(360deg); }
}
@media (prefers-reduced-motion: reduce) { [data-testid="stAppViewContainer"]::after { animation: none; } }
</style>
"""


def cube_background() -> None:
    """Подключает фон в стиле главного экрана и разноцветный луч света на текущей странице."""
    # План с главной карточки, но тише: без подписей и размерной линии, полупрозрачный
    svg = re.sub(r"<text[^>]*>.*?</text>|<line[^>]*/>", "", _plan_svg())
    svg = svg.replace("</defs>", '</defs><g opacity=".38">', 1).replace("</svg>", "</g></svg>")
    plan = base64.b64encode(svg.encode()).decode()
    st.html(_CSS.replace("__L__", LIGHT).replace("__PLAN__", plan))
