"""Название и логотип сайта. Правила оформления — в DESIGN.md."""
from base64 import b64encode
from pathlib import Path

NAME = "Өлшем"
TAGLINE = "ИИ-сметчик"
_LOGO = Path(__file__).resolve().parent.parent / "static" / "logo.svg"
ICON = str(_LOGO)

# картинкой, а не встроенным <svg>: такой тег st.html вырезает
MARK = f'<img class="mark" alt="" src="data:image/svg+xml;base64,{b64encode(_LOGO.read_bytes()).decode()}">'
