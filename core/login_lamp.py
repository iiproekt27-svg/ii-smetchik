"""Оформление страницы входа: тёмная комната и настольная лампа со шнурком.

Шнурок тянется в любую сторону и пружинит обратно. Потянуть (или нажать) включает или выключает лампу:
комната подсвечивается, лампа гудит и появляется карточка входа. При включении свет берёт случайный
цвет и дальше плавно перетекает по кругу через все цвета.
Здесь только оформление: проверка логина остаётся в core/auth.py.
Пока лампа не загрузилась, форма скрыта; если JavaScript не сработал, форма появляется через 3 секунды.
"""
import json

import streamlit as st
import streamlit.components.v1 as components

from core.brand import MARK, NAME, TAGLINE

# Цвета лампы: свет плавно перетекает через них по кругу, вся страница входа перекрашивается.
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
/* плавное появление и исчезание — только после того, как лампа загрузилась (класс lamp-ready);
   при открытии страницы карточка сразу скрыта, без затухания */
body.lamp-ready .lamp-head, body.lamp-ready [data-testid="stForm"] {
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
[data-testid="stAlertContainer"] { background: rgba(207, 45, 86, .16); border: 1px solid rgba(255, 120, 140, .35); }
[data-testid="stAlertContainer"], [data-testid="stAlertContainer"] p { color: #ffd9d4; }
/* предупреждение и успех — своими цветами, не красным */
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentWarning"]) {
  background: rgba(255, 176, 64, .14); border-color: rgba(255, 190, 90, .4);
}
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentWarning"]) p { color: #ffe2b8; }
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentSuccess"]) {
  background: rgba(90, 200, 120, .14); border-color: rgba(120, 220, 140, .4);
}
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentSuccess"]) p { color: #d2f5d9; }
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
/* до загрузки лампы карточку прячет core/style.py — он подключается раньше всех */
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
  #cord { cursor: grab; touch-action: none; }
  body.drag, body.drag #cord { cursor: grabbing; }
  body.drag .hint { opacity: 0; }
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
  <ellipse class="glow" cx="195" cy="215" rx="190" ry="170" fill="url(#g)"/>
  <!-- конус света вниз -->
  <path class="cone" d="M126 175 L238 160 L340 380 L80 380 Z" fill="url(#c)"/>
  <!-- основание -->
  <ellipse cx="175" cy="380" rx="70" ry="12" fill="#0a0c0b"/>
  <rect x="110" y="364" width="130" height="16" rx="8" fill="#1b201c"/>
  <rect x="110" y="364" width="130" height="4" rx="2" fill="url(#brass)" opacity=".8"/>
  <!-- штанга: нижнее плечо уходит влево, верхнее — вправо и прячется за плафон, крепление не видно -->
  <path d="M175 366 L128 252 L146 125" stroke="url(#brass)" stroke-width="7" fill="none" stroke-linecap="round" stroke-linejoin="round"/>
  <circle cx="128" cy="252" r="8" fill="#e2b866"/>
  <!-- плафон -->
  <g transform="rotate(-8 175 120)">
    <path d="M150 74 Q175 58 200 74 L232 168 L118 168 Z" fill="url(#shade)" stroke="#4a554c" stroke-width="1.5"/>
    <ellipse cx="175" cy="168" rx="57" ry="9" fill="#0d100e"/>
    <ellipse class="bulb-on" cx="175" cy="168" rx="50" ry="7" style="fill: rgb(var(--c))"/>
    <ellipse cx="175" cy="74" rx="12" ry="5" fill="url(#brass)"/>
  </g>
  <!-- шнурок -->
  <!-- верх шнурка закреплён под плафоном, бусину можно тянуть в любую сторону -->
  <path id="cordLine" d="M218 161 L218 262" stroke="#c9a45a" stroke-width="2" fill="none" stroke-linecap="round"/>
  <g id="cord">
    <circle id="grip" cx="218" cy="268" r="24" fill="transparent"/>
    <circle id="bead" cx="218" cy="268" r="7" fill="url(#brass)"/>
  </g>
</svg>
<script>
(function () {
  var body = document.body, cord = document.getElementById("cord");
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
    hint.style.left = (ox + 236 * k) + "px";
    hint.style.top = (oy + 268 * k - hint.offsetHeight / 2) + "px";
  }
  window.addEventListener("resize", place);
  place();

  function toggle() { var on = !body.classList.contains("on"); nextColor(); apply(on); hum(on); }

  // Шнурок-резинка: верх закреплён, бусину тянут в любую сторону; чем дальше, тем туже.
  // Отпустили — бусина пружиной возвращается и покачивается. Потянули заметно или нажали — свет переключается.
  var line = document.getElementById("cordLine"), bead = document.getElementById("bead"),
      grip = document.getElementById("grip");
  var AX = 218, AY = 161, RX = 218, RY = 268;     // точка крепления и место покоя бусины
  var MAX = 120, TOGGLE = 26;                       // предел растяжения и порог переключения (в единицах рисунка)
  var x = RX, y = RY, vx = 0, vy = 0, drag = null, pulled = 0, raf = null, last = 0;

  function draw() {
    // при движении шнурок слегка выгибается против скорости — видно, что он упругий
    var mx = (AX + x) / 2 - vx * 0.012, my = (AY + y) / 2 - vy * 0.012;
    line.setAttribute("d", "M" + AX + " " + AY + " Q" + mx.toFixed(1) + " " + my.toFixed(1) + " " +
                      x.toFixed(1) + " " + (y - 6).toFixed(1));
    bead.setAttribute("cx", x.toFixed(1)); bead.setAttribute("cy", y.toFixed(1));
    grip.setAttribute("cx", x.toFixed(1)); grip.setAttribute("cy", y.toFixed(1));
  }
  function toSvg(e) {
    var p = svg.createSVGPoint(); p.x = e.clientX; p.y = e.clientY;
    return p.matrixTransform(svg.getScreenCTM().inverse());
  }
  function follow(e) {
    var p = toSvg(e), dx = p.x - drag.ox - RX, dy = p.y - drag.oy - RY, d = Math.hypot(dx, dy);
    var k = d ? MAX * Math.tanh(d / MAX) / d : 0;   // мягкий предел, как у резинки
    var nx = RX + dx * k, ny = RY + dy * k;
    var now = performance.now(), dt = Math.max(8, now - last) / 1000;
    vx = (nx - x) / dt; vy = (ny - y) / dt; last = now;
    x = Math.min(392, Math.max(8, nx)); y = Math.min(412, Math.max(AY + 12, ny));
    pulled = Math.max(pulled, Math.hypot(x - RX, y - RY));
    draw();
  }
  function spring(t) {
    var dt = Math.min(0.032, (t - (spring.t || t)) / 1000 || 0.016); spring.t = t;
    var ax = -170 * (x - RX) - 7 * vx, ay = -170 * (y - RY) - 7 * vy;
    vx += ax * dt; vy += ay * dt; x += vx * dt; y += vy * dt;
    draw();
    if (Math.hypot(x - RX, y - RY) < 0.05 && Math.hypot(vx, vy) < 0.5) {
      x = RX; y = RY; vx = vy = 0; draw(); raf = null; spring.t = 0; return;
    }
    raf = requestAnimationFrame(spring);
  }
  function letGo() {
    if (!raf) { spring.t = 0; raf = requestAnimationFrame(spring); }
  }

  cord.addEventListener("pointerdown", function (e) {
    if (raf) { cancelAnimationFrame(raf); raf = null; }
    var p = toSvg(e);
    drag = { ox: p.x - x, oy: p.y - y }; pulled = 0; last = performance.now();
    body.classList.add("drag");
    cord.setPointerCapture(e.pointerId);
    e.preventDefault();
  });
  cord.addEventListener("pointermove", function (e) { if (drag) follow(e); });
  function release() {
    if (!drag) return;
    drag = null; body.classList.remove("drag");
    if (pulled < 4) vy += 260;            // простое нажатие — короткий рывок вниз
    if (pulled < 4 || pulled > TOGGLE) toggle();
    letGo();
  }
  cord.addEventListener("pointerup", release);
  cord.addEventListener("pointercancel", release);
  draw();

  // Цвет: при включении стартует со случайного (не того же, что в прошлый раз), а пока лампа горит —
  // плавно перетекает по кругу через все цвета.
  var colors = COLORS.map(function (c) { return c.split(",").map(Number); });
  var STEP = 2600;                                   // мс на один цвет
  var phase = 0, last = null;
  try { phase = (parseInt(store && store.getItem("lampColor"), 10) || 0) % colors.length; } catch (e) {}
  function paint(ph) {
    var n = colors.length, k = Math.floor(ph) % n, f = ph - Math.floor(ph);
    f = f * f * (3 - 2 * f);
    var a = colors[k], b = colors[(k + 1) % n];
    var c = [0, 1, 2].map(function (i) { return Math.round(a[i] + (b[i] - a[i]) * f); }).join(", ");
    document.documentElement.style.setProperty("--c", c);
    if (parentBody) parentBody.style.setProperty("--lamp", c);
  }
  function nextColor() {
    var cur = Math.floor(phase) % colors.length, j = cur;
    while (j === cur) j = Math.floor(Math.random() * colors.length);
    phase = j; paint(phase);
    try { store && store.setItem("lampColor", String(j)); } catch (e) {}
  }
  function tick(t) {
    if (last !== null && body.classList.contains("on")) phase = (phase + (t - last) / STEP) % colors.length;
    last = t;
    paint(phase);
    requestAnimationFrame(tick);
  }
  paint(phase);
  requestAnimationFrame(tick);

  var saved = null;
  try { saved = store && store.getItem("lampOn"); } catch (e) {}
  apply(saved === "1");
  // переходы включаем через два кадра, когда начальное состояние уже нарисовано
  requestAnimationFrame(function () { requestAnimationFrame(function () {
    if (parentBody) parentBody.classList.add("lamp-ready");
  }); });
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
