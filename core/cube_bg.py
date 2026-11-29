"""Фон страниц «ИИ-сметчик» и «Параметры»: светящийся куб из частиц и луч лампы.

Куб медленно вращается на тёмном фоне, цвета — как у главного экрана (сине-фиолетовые). Сверху справа
светит лампа: широкий луч падает по диагонали вниз-влево на разделы страницы.
Куб рисуется на <canvas> за содержимым страницы скриптом в родительском окне (один на вкладку браузера);
он показывается только пока на странице есть метка .cube-bg-on, поэтому на главной и при входе его нет.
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
  backdrop-filter: blur(5px) saturate(1.2);
  -webkit-backdrop-filter: blur(5px) saturate(1.2);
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
  const cv = doc.createElement("canvas");
  cv.id = "cube-bg";
  cv.setAttribute("aria-hidden", "true");
  cv.style.cssText = "position:fixed;inset:0;width:100vw;height:100vh;z-index:-1;pointer-events:none;" +
                     "opacity:0;transition:opacity .8s ease";
  doc.body.insertBefore(cv, doc.body.firstChild);
  const ctx = cv.getContext("2d");
  const reduce = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;

  // Цвета главного экрана: #6f74e6, #7d6ff0, #5a4fd0 и светлые блики
  const EDGE = "196, 188, 255", VIOLET = "125, 111, 240", BLUE = "111, 116, 230", WHITE = "236, 232, 255";

  // Вершины и рёбра куба [-1, 1]^3
  const V = [];
  for (let i = 0; i < 8; i++) V.push([i & 1 ? 1 : -1, i & 2 ? 1 : -1, i & 4 ? 1 : -1]);
  const E = [];
  for (let a = 0; a < 8; a++) for (let b = a + 1; b < 8; b++) {
    const d = V[a].reduce((s, v, k) => s + (v !== V[b][k]), 0);
    if (d === 1) E.push([a, b]);
  }
  const F = [[0, 1, 3, 2], [4, 5, 7, 6], [0, 1, 5, 4], [2, 3, 7, 6], [0, 2, 6, 4], [1, 3, 7, 5]];

  // Частицы: на рёбрах (плотно), «пыль» вокруг рёбер и редкие на гранях
  const rnd = (a, b) => a + Math.random() * (b - a);
  const gauss = () => (Math.random() + Math.random() + Math.random() - 1.5) / 1.5;
  const P = [];
  function lerp(p, q, t) { return [p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t, p[2] + (q[2] - p[2]) * t]; }
  for (const [a, b] of E) {
    for (let i = 0; i < 140; i++) P.push({p: lerp(V[a], V[b], Math.random()), j: 0.015, s: rnd(.8, 1.8), c: 0, ph: rnd(0, 6.3)});
    for (let i = 0; i < 260; i++) {
      const base = lerp(V[a], V[b], Math.random());
      const off = [gauss() * .22, gauss() * .22, gauss() * .22];
      P.push({p: [base[0] + off[0], base[1] + off[1], base[2] + off[2]], j: .05, s: rnd(.6, 1.4), c: 1, ph: rnd(0, 6.3)});
    }
  }
  for (const f of F) for (let i = 0; i < 420; i++) {
    const u = Math.random(), v = Math.random();
    const p = lerp(lerp(V[f[0]], V[f[1]], u), lerp(V[f[3]], V[f[2]], u), v);
    P.push({p, j: .02, s: rnd(.6, 1.3), c: 2, ph: rnd(0, 6.3)});
  }
  const COL = [[EDGE, .7], [VIOLET, .5], [BLUE, .42]];

  let W = 0, H = 0, dpr = 1;
  function resize() {
    dpr = Math.min(window.devicePixelRatio || 1, 1.5);
    W = innerWidth; H = innerHeight;
    cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr);
  }
  addEventListener("resize", resize);
  resize();

  function rot(p, ax, ay, az) {
    let [x, y, z] = p;
    let c = Math.cos(ax), s = Math.sin(ax); [y, z] = [y * c - z * s, y * s + z * c];
    c = Math.cos(ay); s = Math.sin(ay); [x, z] = [x * c + z * s, -x * s + z * c];
    c = Math.cos(az); s = Math.sin(az); [x, y] = [x * c - y * s, x * s + y * c];
    return [x, y, z];
  }

  let drawnStatic = false;
  function frame(t) {
    const on = !!doc.querySelector(".cube-bg-on");
    cv.style.opacity = on ? "1" : "0";
    if (on && !(reduce && drawnStatic)) { draw(reduce ? 4000 : t); drawnStatic = true; }
    requestAnimationFrame(frame);
  }

  function draw(t) {
    const ax = t * 0.00021 + 0.5, ay = t * 0.00033, az = t * 0.00009 + 0.3;
    const size = Math.min(W, H) * 0.16, cx = W * 0.6, cy = H * 0.58, cam = 4.2;
    const proj = p => { const k = cam / (cam - p[2]); return [cx + p[0] * size * k, cy + p[1] * size * k, k]; };
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, W, H);
    ctx.globalCompositeOperation = "lighter";

    // мягкое свечение за кубом
    const g = ctx.createRadialGradient(cx, cy, 0, cx, cy, size * 2.6);
    g.addColorStop(0, "rgba(" + VIOLET + ", .30)"); g.addColorStop(.45, "rgba(" + BLUE + ", .10)");
    g.addColorStop(1, "rgba(" + BLUE + ", 0)");
    ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);

    const RV = V.map(v => rot(v, ax, ay, az)), PV = RV.map(proj);
    // стеклянные грани
    for (const f of F) {
      ctx.beginPath();
      f.forEach((i, k) => k ? ctx.lineTo(PV[i][0], PV[i][1]) : ctx.moveTo(PV[i][0], PV[i][1]));
      ctx.closePath();
      const fg = ctx.createRadialGradient(cx, cy, 0, cx, cy, size * 1.6);
      fg.addColorStop(0, "rgba(" + VIOLET + ", .16)"); fg.addColorStop(1, "rgba(" + BLUE + ", .07)");
      ctx.fillStyle = fg; ctx.fill();
    }
    // светящиеся рёбра: три прохода от широкого к тонкому
    for (const [w, a, col] of [[18, .07, VIOLET], [7, .16, VIOLET], [2.2, .32, EDGE], [1, .6, WHITE]]) {
      ctx.lineWidth = w; ctx.strokeStyle = "rgba(" + col + "," + a + ")"; ctx.lineCap = "round";
      ctx.beginPath();
      for (const [a1, b1] of E) { ctx.moveTo(PV[a1][0], PV[a1][1]); ctx.lineTo(PV[b1][0], PV[b1][1]); }
      ctx.stroke();
    }
    // частицы
    const ts = t * 0.001;
    for (let c = 0; c < 3; c++) {
      ctx.fillStyle = "rgba(" + COL[c][0] + "," + COL[c][1] + ")";
      for (const q of P) {
        if (q.c !== c) continue;
        const wob = q.j * Math.sin(ts * 1.3 + q.ph);
        const r = rot([q.p[0] + wob, q.p[1] + wob * .7, q.p[2] - wob * .5], ax, ay, az);
        const [x, y, k] = proj(r);
        const s = q.s * k;
        ctx.fillRect(x - s / 2, y - s / 2, s, s);
      }
    }
    ctx.globalCompositeOperation = "source-over";
  }
  requestAnimationFrame(frame);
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
