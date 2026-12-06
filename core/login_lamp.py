"""Оформление страницы входа: тёмная комната и настольная лампа со шнурком.

Шнурок можно тянуть в любую сторону, он пружинит обратно. Потянуть (или нажать) включает или выключает
лампу: комната подсвечивается, лампа гудит и появляется карточка входа. При каждом включении и выключении
свет берёт новый цвет.
Здесь только оформление: проверка логина остаётся в core/auth.py.
Если JavaScript не сработал, класс lamp-off не ставится и форма видна сразу, так что войти можно всегда.
"""
import json

import streamlit as st
import streamlit.components.v1 as components

from core.brand import MARK, NAME, TAGLINE

# Цвета лампы: при каждом щелчке выбирается другой, вся страница входа перекрашивается.
COLORS = ["125, 220, 90", "64, 200, 255", "168, 110, 255", "255, 92, 170", "255, 176, 64", "255, 90, 80",
          "60, 230, 200", "250, 235, 90"]

_CSS = """
<style>
:root { --lamp: 125, 220, 90; }
body .stApp {
  background:
    radial-gradient(ellipse 60% 70% at 28% 52%, rgba(var(--lamp), 0) 0%, transparent 60%),
    radial-gradient(ellipse at 50% 0%, #1c211d 0%, #0d0f0e 70%);
  transition: background 0.6s ease;
}
body.lamp-on .stApp {
  background:
    radial-gradient(ellipse 60% 70% at 28% 52%, rgba(var(--lamp), .24) 0%, rgba(var(--lamp), .07) 40%, transparent 70%),
    radial-gradient(ellipse at 50% 0%, #1c241d 0%, #0b0d0c 75%);
}
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"] { display: none; }
[data-testid="stMainBlockContainer"] { padding-top: 6vh; }

/* лампа: iframe без рамки и фона */
iframe[title="st.iframe"], [data-testid="stIFrame"] { background: transparent; border: 0; }

/* заголовок и карточка входа */
.lamp-head h1 { margin: 0 0 .15rem; font-weight: 600; letter-spacing: .01em; color: #f2f5f1; }
.lamp-head p { margin: 0 0 1rem; color: rgba(255, 255, 255, .62); }
.lamp-head, [data-testid="stForm"] {
  transition: opacity .7s ease .15s, transform .7s ease .15s, box-shadow .7s ease, border-color .7s ease;
}
[data-testid="stForm"] {
  background: linear-gradient(160deg, rgba(30, 36, 31, .92), rgba(14, 17, 15, .92));
  border: 1px solid rgba(var(--lamp), .35);
  border-radius: 20px;
  padding: 1.6rem 1.5rem 1.3rem;
  box-shadow: 0 0 0 1px rgba(0, 0, 0, .4), 0 20px 50px rgba(0, 0, 0, .55), 0 0 60px rgba(var(--lamp), .18);
}
[data-testid="stForm"] label p { color: rgba(255, 255, 255, .75); font-size: .85rem; }
/* сайт светлый, а страница входа тёмная: поля и сообщение об ошибке перекрашиваются здесь */
[data-testid="stForm"] input { background: transparent; color: #f2f5f1; caret-color: #f2f5f1; }
[data-testid="stForm"] [data-testid="stTextInputRootElement"] * { background-color: transparent; }
[data-testid="stForm"] [data-testid="stTextInputRootElement"] button { color: rgba(255, 255, 255, .75); }
[data-testid="stForm"] [data-testid="InputInstructions"] { color: rgba(255, 255, 255, .6); }
[data-testid="stAlertContainer"], [data-testid="stAlertContainer"] p { color: #ffd9d4; }
[data-testid="stHeader"] button { color: #f2f5f1; }
.lamp-head .logo { display: flex; align-items: center; gap: 10px; margin-bottom: 18px; color: #f2f5f1; }
.lamp-head .logo img { width: 34px; height: 34px; }
.lamp-head .logo b { font-size: 1.35rem; font-weight: 500; }
[data-testid="stForm"] [data-testid="stTextInputRootElement"] {
  background: rgba(255, 255, 255, .05);
  border: 1px solid rgba(255, 255, 255, .14);
  border-radius: 10px;
}
[data-testid="stForm"] [data-testid="stTextInputRootElement"]:focus-within {
  border-color: rgb(var(--lamp));
  box-shadow: 0 0 0 3px rgba(var(--lamp), .18);
}
[data-testid="stForm"] [data-testid="stBaseButton-primaryFormSubmit"],
[data-testid="stForm"] [data-testid="stBaseButton-secondaryFormSubmit"] {
  background: rgb(var(--lamp));
  border: 0;
  border-radius: 10px;
  color: #101210;
  font-weight: 600;
  box-shadow: 0 6px 24px rgba(var(--lamp), .35);
  transition: transform .15s, box-shadow .2s, background .2s;
}
[data-testid="stForm"] [data-testid="stBaseButton-primaryFormSubmit"]:hover {
  background: rgb(var(--lamp)); filter: brightness(1.12);
  color: #101210;
  transform: translateY(-1px);
  box-shadow: 0 8px 30px rgba(var(--lamp), .5);
}
[data-testid="stForm"] [data-testid="stBaseButton-primaryFormSubmit"] p { color: #101210; }

/* пока лампа выключена, карточки не видно */
body.lamp-off .lamp-head,
body.lamp-off [data-testid="stForm"],
body.lamp-off [data-testid="stAlertContainer"] {
  opacity: 0;
  transform: translateY(14px) scale(.97);
  pointer-events: none;
}
body.lamp-off [data-testid="stForm"] { box-shadow: none; border-color: transparent; }
</style>
"""

_LAMP = """
<!doctype html>
<html><head><meta charset="utf-8">
<style>
  :root { --c: 125, 220, 90; }
  html, body { margin: 0; height: 100%; background: transparent; overflow: hidden;
               font-family: "Source Sans Pro", system-ui, sans-serif; user-select: none; }
  svg { width: 100%; height: 100%; display: block; }
  .glow, .cone, .bulb-on { opacity: 0; transition: opacity .45s ease; }
  body.on .glow, body.on .cone, body.on .bulb-on { opacity: 1; }
  body.on .glow { animation: flicker .5s ease 1; }
  @keyframes flicker { 0% {opacity:0} 20% {opacity:1} 30% {opacity:.3} 45% {opacity:1} 55% {opacity:.6} 100% {opacity:1} }
  #knob { cursor: grab; touch-action: none; }
  body.drag, body.drag #knob { cursor: grabbing; }
  .bulb-on, .glow stop, .cone stop { transition: fill .5s ease, stop-color .5s ease; }
  .hint { position: absolute; left: 0; top: 0; padding: 6px 10px; border-radius: 8px;
          background: rgba(20, 24, 21, .92); border: 1px solid rgba(255,255,255,.14);
          color: #e8ece7; font-size: 13px; white-space: nowrap; pointer-events: none;
          transition: opacity .4s; }
  .hint::before { content: ""; position: absolute; left: -5px; top: 50%; width: 8px; height: 8px;
                  background: inherit; border-left: inherit; border-bottom: inherit;
                  transform: translateY(-50%) rotate(45deg); }
  body.on .hint { opacity: 0; }
</style></head>
<body>
<div class="hint" id="hint">Потяните за шнурок</div>
<svg viewBox="0 0 400 420" aria-label="Настольная лампа">
  <defs>
    <radialGradient id="g" cx="50%" cy="50%" r="50%">
      <stop offset="0%" style="stop-color: rgb(var(--c))" stop-opacity=".55"/>
      <stop offset="60%" style="stop-color: rgb(var(--c))" stop-opacity=".10"/>
      <stop offset="100%" style="stop-color: rgb(var(--c))" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="c" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" style="stop-color: rgb(var(--c))" stop-opacity=".45"/>
      <stop offset="100%" style="stop-color: rgb(var(--c))" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="shade" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#3b443d"/><stop offset="100%" stop-color="#151916"/>
    </linearGradient>
    <linearGradient id="brass" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="#8a6a2e"/><stop offset="50%" stop-color="#e2b866"/><stop offset="100%" stop-color="#8a6a2e"/>
    </linearGradient>
  </defs>
  <ellipse class="glow" cx="175" cy="210" rx="190" ry="170" fill="url(#g)"/>
  <!-- конус света вниз -->
  <path class="cone" d="M128 168 L222 168 L300 380 L40 380 Z" fill="url(#c)"/>
  <!-- основание -->
  <ellipse cx="175" cy="380" rx="70" ry="12" fill="#0a0c0b"/>
  <rect x="110" y="364" width="130" height="16" rx="8" fill="#1b201c"/>
  <rect x="110" y="364" width="130" height="4" rx="2" fill="url(#brass)" opacity=".8"/>
  <!-- штанга -->
  <path d="M175 366 L140 260 L126 106" stroke="url(#brass)" stroke-width="7" fill="none" stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M126 106 L145 98" stroke="url(#brass)" stroke-width="5" stroke-linecap="round"/>
  <circle cx="140" cy="260" r="8" fill="#e2b866"/>
  <circle cx="126" cy="106" r="7" fill="#e2b866"/>
  <!-- плафон -->
  <g transform="rotate(8 175 120)">
    <path d="M150 74 Q175 58 200 74 L232 168 L118 168 Z" fill="url(#shade)" stroke="#4a554c" stroke-width="1.5"/>
    <ellipse cx="175" cy="168" rx="57" ry="9" fill="#0d100e"/>
    <ellipse class="bulb-on" cx="175" cy="168" rx="50" ry="7" style="fill: rgb(var(--c))"/>
    <ellipse cx="175" cy="74" rx="12" ry="5" fill="url(#brass)"/>
  </g>
  <!-- шнурок: крепится к краю плафона, тянется в любую сторону и пружинит обратно -->
  <circle cx="208" cy="173" r="3.5" fill="url(#brass)"/>
  <path id="rope" d="M208 173 L208 268" stroke="#c9a45a" stroke-width="2" fill="none" stroke-linecap="round"/>
  <g id="knob">
    <circle id="hit" cx="208" cy="275" r="22" fill="transparent"/>
    <path id="bead" d="M208 268 m-5 0 a5 5 0 0 1 10 0 l-1.5 12 a3.5 3.5 0 0 1 -7 0 z" fill="url(#brass)"/>
  </g>
</svg>
<script>
(function () {
  var body = document.body;
  var hint = document.getElementById("hint"), svg = document.querySelector("svg");
  var parentBody = null;
  try { parentBody = window.parent.document.body; } catch (e) {}
  var store = null;
  try { store = window.parent.sessionStorage; } catch (e) {}

  function apply(on) {
    body.classList.toggle("on", on);
    if (parentBody) {
      parentBody.classList.toggle("lamp-on", on);
      parentBody.classList.toggle("lamp-off", !on);
    }
    try { store && store.setItem("lampOn", on ? "1" : "0"); } catch (e) {}
  }

  var ctx = null;
  function hum(on) {
    try {
      ctx = ctx || new (window.AudioContext || window.webkitAudioContext)();
      var now = ctx.currentTime, osc = ctx.createOscillator(), gain = ctx.createGain();
      osc.type = "sine";
      osc.frequency.setValueAtTime(on ? 120 : 90, now);
      gain.gain.setValueAtTime(0.001, now);
      gain.gain.linearRampToValueAtTime(0.06, now + 0.05);
      gain.gain.exponentialRampToValueAtTime(0.001, now + 0.35);
      osc.connect(gain); gain.connect(ctx.destination);
      osc.start(now); osc.stop(now + 0.4);
    } catch (e) {}
  }

  function place() {
    var r = svg.getBoundingClientRect(), k = Math.min(r.width / 400, r.height / 420);
    var ox = r.left + (r.width - 400 * k) / 2, oy = r.top + (r.height - 420 * k) / 2;
    hint.style.left = (ox + 228 * k) + "px";
    hint.style.top = (oy + 276 * k - hint.offsetHeight / 2) + "px";
  }
  window.addEventListener("resize", place);
  place();

  function toggle() { var on = !body.classList.contains("on"); nextColor(); apply(on); hum(on); }

  // ---- шнурок: простая физика пружины, тянется во все стороны ----
  var AX = 208, AY = 173, L = 100;                 // точка крепления и длина в покое
  var x = AX, y = AY + L, vx = 0, vy = 0, dragging = false, moved = 0, sx = 0, sy = 0, pullMax = 0;
  var rope = document.getElementById("rope"), knob = document.getElementById("knob");
  function toSvg(e) {
    var pt = svg.createSVGPoint(); pt.x = e.clientX; pt.y = e.clientY;
    return pt.matrixTransform(svg.getScreenCTM().inverse());
  }
  function clampPos(px, py) {
    var dx = px - AX, dy = py - AY, d = Math.hypot(dx, dy), max = L + 90;
    if (d > max) { px = AX + dx / d * max; py = AY + dy / d * max; }
    return [Math.max(10, Math.min(390, px)), Math.max(AY + 10, Math.min(410, py))];
  }
  function draw() {
    var dx = x - AX, dy = y - AY, d = Math.hypot(dx, dy) || 1;
    var slack = Math.max(0, L - d) * 0.6;           // шнурок провисает, когда короче длины
    var mx = (AX + x) / 2 - vx * 1.2 + (dy / d) * slack * (dx >= 0 ? 1 : -1) * 0.3;
    var my = (AY + y) / 2 + slack - vy * 0.4;
    rope.setAttribute("d", "M" + AX + " " + AY + " Q" + mx.toFixed(1) + " " + my.toFixed(1) + " " + x.toFixed(1) + " " + y.toFixed(1));
    var ang = Math.atan2(dx, dy) * -180 / Math.PI;
    knob.setAttribute("transform", "translate(" + (x - AX).toFixed(1) + " " + (y - AY - L).toFixed(1) + ") rotate(" + ang.toFixed(1) + " " + AX + " " + (AY + L) + ")");
  }
  function step() {
    if (!dragging) {
      // пружина к точке покоя + затухание
      var k = 0.09, damp = 0.86;
      vx = (vx + (AX - x) * k) * damp;
      vy = (vy + (AY + L - y) * k) * damp;
      x += vx; y += vy;
    }
    draw();
    requestAnimationFrame(step);
  }
  knob.addEventListener("pointerdown", function (e) {
    dragging = true; moved = 0; pullMax = 0; body.classList.add("drag");
    var p = toSvg(e); sx = p.x; sy = p.y;
    knob.setPointerCapture(e.pointerId);
  });
  knob.addEventListener("pointermove", function (e) {
    if (!dragging) return;
    var p = toSvg(e), c = clampPos(p.x, p.y);
    vx = c[0] - x; vy = c[1] - y; x = c[0]; y = c[1];
    moved = Math.max(moved, Math.hypot(p.x - sx, p.y - sy));
    pullMax = Math.max(pullMax, Math.hypot(x - AX, y - AY) - L);
  });
  function release() {
    if (!dragging) return;
    dragging = false; body.classList.remove("drag");
    if (moved < 4) { vy = 9; toggle(); }            // простой клик: дёрнуть вниз
    else if (pullMax > 18) toggle();                // потянули достаточно сильно в любую сторону
  }
  knob.addEventListener("pointerup", release);
  knob.addEventListener("pointercancel", release);
  requestAnimationFrame(step);

  // ---- цвет: при каждом включении и выключении берётся новый ----
  var colors = COLORS, ci = 0;
  try { ci = (parseInt(store && store.getItem("lampColor"), 10) || 0) % colors.length; } catch (e) {}
  function setColor(i) {
    ci = i;
    document.documentElement.style.setProperty("--c", colors[i]);
    if (parentBody) parentBody.style.setProperty("--lamp", colors[i]);
    try { store && store.setItem("lampColor", String(i)); } catch (e) {}
  }
  function nextColor() {
    var j = ci;
    while (j === ci) j = Math.floor(Math.random() * colors.length);
    setColor(j);
  }
  setColor(ci);

  var saved = null;
  try { saved = store && store.getItem("lampOn"); } catch (e) {}
  apply(saved === "1");
})();
</script>
</body></html>
""".replace("COLORS", json.dumps(COLORS))


def lamp_login_header() -> None:
    """Стили страницы входа и лампа. Вызывается до формы, в левой колонке разметки."""
    st.html(_CSS)
    components.html(_LAMP, height=420)


def login_title() -> None:
    st.html(f'<div class="lamp-head"><div class="logo">{MARK}<b>{NAME}</b></div><h1>Вход</h1>'
            f'<p>{TAGLINE} · смета ремонта за минуту</p></div>')
