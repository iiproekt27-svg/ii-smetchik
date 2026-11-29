"""Фон страниц «ИИ-сметчик» и «Параметры»: картинка со светящимися кубами и разноцветный луч света.

Картинка static/cubes.jpg растянута на всю страницу. Из-за правого верхнего угла по диагонали вниз-влево
падает луч света; его цвет, как у лампы на странице входа, плавно переходит по кругу: зелёный, голубой,
фиолетовый, розовый, янтарный. Только CSS: на главной, на странице 3D и при входе этого стиля нет.
"""
import streamlit as st

# Начальный цвет луча — зелёный, как у лампы на странице входа; дальше цвет меняет hue-rotate
LIGHT = "125, 220, 90"

_CSS = """
<style>
body .stApp {
  background:
    linear-gradient(180deg, rgba(4, 4, 12, .30), rgba(4, 4, 12, .45)),
    url("app/static/cubes.jpg") center / cover no-repeat fixed,
    #05050b !important;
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
      rgba(__L__, .26) 218deg,
      rgba(__L__, .36) 232deg,
      rgba(__L__, .28) 244deg,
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
    """Подключает фон с кубами и разноцветный луч света на текущей странице."""
    st.html(_CSS.replace("__L__", LIGHT))
