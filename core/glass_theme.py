"""Фон-интерьер и полупрозрачные «стеклянные» элементы. Меняются только цвета и формы, не расположение."""
import streamlit as st

# Фото берётся из static/background.jpg (server.enableStaticServing). Пока файла нет, виден градиент.
# Фото светлое, поэтому стёкла тёмные — иначе белый текст не читается. ?v= меняется вместе с фото (кэш браузера).
_CSS = """
<style>
.stApp {
  background:
    linear-gradient(180deg, rgba(18, 15, 14, .52), rgba(18, 15, 14, .36) 45%, rgba(18, 15, 14, .44)),
    url("app/static/background.jpg?v=2") center / cover no-repeat,
    linear-gradient(180deg, #46526b 0%, #8a7a7c 32%, #c4957a 52%, #5d4a45 68%, #231c1a 100%);
}
[data-testid="stHeader"] { background: transparent; }

[data-testid="stMain"] h1,
[data-testid="stMain"] [data-testid="stCaptionContainer"] { text-shadow: 0 1px 12px rgba(0, 0, 0, .55); }
[data-testid="stMain"] [data-testid="stCaptionContainer"] { color: #fff; opacity: .92; }

/* матовое стекло под содержимым вкладок: выступает за края, поэтому элементы не сдвигаются */
[data-testid="stTabs"] [role="tabpanel"] { position: relative; isolation: isolate; }
[data-testid="stTabs"] [role="tabpanel"]::before,
[data-testid="stSidebar"]::before {
  content: "";
  position: absolute;
  z-index: -1;
  background: linear-gradient(160deg, rgba(20, 18, 18, .16), rgba(20, 18, 18, .08));
  backdrop-filter: blur(3px);
  -webkit-backdrop-filter: blur(3px);
}
/* панели прозрачные, поэтому читаемость держится на тени под текстом */
[data-testid="stTabs"] [role="tabpanel"],
[data-testid="stSidebar"] { text-shadow: 0 1px 3px rgba(0, 0, 0, .9), 0 0 10px rgba(0, 0, 0, .55); }
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] { color: #fff; opacity: .95; }
[data-testid="stTabs"] [role="tabpanel"]::before {
  inset: 4px -12px -14px;
  border: 1px solid rgba(255, 255, 255, .22);
  border-radius: 26px;
}
[data-testid="stSidebar"] { background: rgba(25, 21, 20, .12); isolation: isolate; }
[data-testid="stSidebar"]::before { inset: 0; border-right: 1px solid rgba(255, 255, 255, .18); }

/* кнопки: прозрачные «таблетки», главная — тёмная, как в образце */
[data-testid="stBaseButton-secondary"],
[data-testid="stBaseButton-primary"] {
  border-radius: 999px;
  backdrop-filter: blur(10px);
  -webkit-backdrop-filter: blur(10px);
  transition: background .2s, border-color .2s, transform .2s;
}
[data-testid="stBaseButton-secondary"] {
  background: rgba(255, 255, 255, .14);
  border: 1px solid rgba(255, 255, 255, .32);
  color: #fff;
}
[data-testid="stBaseButton-secondary"]:hover {
  background: rgba(255, 255, 255, .28);
  border-color: rgba(255, 255, 255, .6);
  color: #fff;
  transform: translateY(-1px);
}
[data-testid="stBaseButton-primary"] {
  background: rgba(8, 8, 8, .82);
  border: 1px solid rgba(255, 255, 255, .22);
  color: #fff;
}
[data-testid="stBaseButton-primary"]:hover {
  background: #000;
  border-color: #7ddc5a;
  color: #fff;
  transform: translateY(-1px);
}
[data-testid="stBaseButton-secondary"]:disabled,
[data-testid="stBaseButton-primary"]:disabled { opacity: .5; transform: none; }

/* поля ввода, загрузка файла, раскрывающиеся блоки, показатели, сообщения */
[data-testid="stTextAreaRootElement"],
[data-testid="stTextInputRootElement"],
[data-testid="stNumberInputContainer"],
[data-testid="stFileUploaderDropzone"],
[data-testid="stExpander"] details,
[data-testid="stMetric"],
[data-testid="stAlertContainer"] {
  background: rgba(255, 255, 255, .11);
  border: 1px solid rgba(255, 255, 255, .26);
  border-radius: 18px;
}
[data-testid="stTextAreaRootElement"] textarea,
[data-testid="stTextInputRootElement"] input,
[data-testid="stNumberInputContainer"] input { background: transparent; color: #fff; }
[data-testid="stTextAreaRootElement"] textarea::placeholder { color: rgba(255, 255, 255, .68); }
[data-testid="stNumberInputContainer"] button { background: transparent; }
[data-testid="stAlertContainer"] { color: #fff; }
[data-testid="stAlertContainer"] p { color: #fff; }
[data-testid="stMetric"] { padding: 10px 12px; }
[data-testid="stMetricValue"] { font-size: 1.55rem; }  /* сумма помещается в карточку */
[data-testid="stDataFrame"],
[data-testid="stVegaLiteChart"] { border-radius: 14px; overflow: hidden; }
</style>
"""


def glass_theme():
    """Подключает фон и стеклянные стили."""
    st.html(_CSS)
