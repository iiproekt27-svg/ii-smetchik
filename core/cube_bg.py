"""Фон страниц «ИИ-сметчик» и «Параметры»: видео с вращающимся кубом и луч лампы.

Видео static/cube.webm / cube.mp4 (куб из светящихся частиц, перекрашен в сине-фиолетовые цвета главного экрана)
крутится по кругу на тёмном фоне. Сверху справа светит лампа: широкий луч падает по диагонали вниз-влево.
Видео вставляется за содержимым страницы скриптом в родительском окне (одно на вкладку браузера);
оно показывается только пока на странице есть метка .cube-bg-on, поэтому на главной и при входе его нет.
Если JavaScript не сработал, остаётся просто тёмный фон с лучом — страница работает как обычно.
"""
import json

import streamlit as st
import streamlit.components.v1 as components

# Цвет света лампы (лавандово-белый, под палитру главного экрана)
LIGHT = "232, 228, 255"

_CSS = """
<style>
/* тёмный фон вместо фото, приложение — поверх холста с кубом */
body { background: radial-gradient(1300px 900px at 55% 60%, #16123d 0%, #0b0a1e 45%, #05050b 100%) fixed; }
body .stApp { background: transparent !important; }
.cube-bg-on { display: none; }

/* стекло над кубом размываем слабее, чтобы куб читался сквозь панели */
[data-testid="stTabs"] [role="tabpanel"]::before {
  background: linear-gradient(160deg, rgba(255, 255, 255, .10), rgba(255, 255, 255, .03));
  backdrop-filter: blur(1.5px) saturate(1.1) !important;
  -webkit-backdrop-filter: blur(1.5px) saturate(1.1) !important;
}
[data-testid="stTabs"] [role="tablist"] {
  backdrop-filter: blur(1.5px) !important;
  -webkit-backdrop-filter: blur(1.5px) !important;
}

/* луч лампы: из-за правого верхнего угла вниз-влево */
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
      rgba(__L__, .24) 218deg,
      rgba(__L__, .32) 232deg,
      rgba(__L__, .26) 244deg,
      rgba(__L__, .18) 250deg,
      rgba(__L__, .06) 253.5deg,
      transparent 255deg 360deg);
  -webkit-mask-image: radial-gradient(circle at calc(100% + 140px) -130px, #000 0, #000 50%, rgba(0, 0, 0, .55) 95%, transparent 135%);
  mask-image: radial-gradient(circle at calc(100% + 140px) -130px, #000 0, #000 50%, rgba(0, 0, 0, .55) 95%, transparent 135%);
  mix-blend-mode: screen;
  filter: blur(7px);
  animation: lamp-flicker 7s ease-in-out infinite;
}
/* плафон лампы, выглядывающий из угла, и горячее пятно у лампочки */
[data-testid="stAppViewContainer"]::before {
  content: "";
  position: fixed;
  top: -46px;
  right: -40px;
  width: 210px;
  height: 170px;
  z-index: 999979;
  pointer-events: none;
  background: url("data:image/svg+xml;utf8,__LAMP__") center / contain no-repeat;
  filter: drop-shadow(0 0 26px rgba(__L__, .55));
}
@keyframes lamp-flicker { 0%, 100% { opacity: 1; } 48% { opacity: .93; } 52% { opacity: .98; } }
@media (prefers-reduced-motion: reduce) { [data-testid="stAppViewContainer"]::after { animation: none; } }
</style>
<span class="cube-bg-on"></span>
"""

# Плафон: тёмный металлический конус, повёрнутый раструбом вниз-влево, светящийся край и лампочка
_LAMP_SVG = """<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 210 170'>
<defs>
<linearGradient id='m' x1='0' y1='0' x2='1' y2='1'><stop offset='0' stop-color='#3a3a4c'/>
<stop offset='.55' stop-color='#1b1b26'/><stop offset='1' stop-color='#0c0c12'/></linearGradient>
<radialGradient id='b' cx='.5' cy='.5' r='.5'><stop offset='0' stop-color='#ffffff'/>
<stop offset='.45' stop-color='#ece8ff'/><stop offset='1' stop-color='#b9b0ff' stop-opacity='0'/></radialGradient>
</defs>
<g transform='rotate(-38 140 70)'>
<path d='M118 -10 L162 -10 L196 70 L84 70 Z' fill='url(#m)' stroke='#4a4a62' stroke-width='1.5'/>
<ellipse cx='140' cy='70' rx='56' ry='11' fill='#f4f1ff' opacity='.95'/>
<ellipse cx='140' cy='72' rx='30' ry='9' fill='url(#b)'/>
</g>
</svg>"""

_CUBE_JS = r"""
(function () {
  if (window.__cubeBg) return;
  window.__cubeBg = true;
  const doc = document;
  const v = doc.createElement("video");
  v.id = "cube-bg";
  for (const [src, type] of [["app/static/cube.webm", "video/webm"], ["app/static/cube.mp4", "video/mp4"]]) {
    const el = doc.createElement("source"); el.src = src; el.type = type; v.appendChild(el);
  }
  v.muted = true; v.loop = true; v.autoplay = true; v.playsInline = true;
  v.setAttribute("muted", ""); v.setAttribute("playsinline", ""); v.setAttribute("aria-hidden", "true");
  // Чёрный фон видео растворяется в тёмном фоне страницы (screen), виден только светящийся куб
  v.style.cssText = "position:fixed;left:60%;top:56%;width:min(82vh,70vw);height:auto;" +
                    "transform:translate(-50%,-50%);z-index:-1;pointer-events:none;mix-blend-mode:screen;" +
                    "-webkit-mask-image:radial-gradient(closest-side,#000 72%,transparent 100%);" +
                    "mask-image:radial-gradient(closest-side,#000 72%,transparent 100%);" +
                    "opacity:0;transition:opacity .8s ease";
  doc.body.insertBefore(v, doc.body.firstChild);
  function check() {
    const on = !!doc.querySelector(".cube-bg-on");
    v.style.opacity = on ? "1" : "0";
    if (on && v.paused) v.play().catch(() => {});
    if (!on && !v.paused) v.pause();
  }
  setInterval(check, 300);
  check();
})();
"""

_LOADER = """<script>
(function () {
  try {
    const w = window.parent, d = w.document;
    if (w.__cubeBg) return;
    const s = d.createElement("script");
    s.textContent = %s;
    d.head.appendChild(s);
  } catch (e) {}
})();
</script>"""


def _lamp_uri() -> str:
    svg = _LAMP_SVG.replace("\n", "")
    return svg.replace("%", "%25").replace("#", "%23").replace("<", "%3C").replace(">", "%3E")


def cube_background() -> None:
    """Подключает фон с кубом и луч лампы на текущей странице."""
    st.html(_CSS.replace("__L__", LIGHT).replace("__LAMP__", _lamp_uri()))
    components.html(_LOADER % json.dumps(_CUBE_JS), height=0)
