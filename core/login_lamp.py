"""Оформление страницы входа: тёмная комната и настольная лампа со шнурком.

Потянуть шнурок (или нажать на него) включает лампу: комната подсвечивается, лампа гудит и появляется
карточка входа. Пока лампа горит, цвет света сам плавно меняется (зелёный, голубой, фиолетовый,
розовый, янтарный); кружок под лампой сразу переводит к своему цвету. Здесь только оформление: проверка логина остаётся в core/auth.py.
Если JavaScript не сработал, класс lamp-off не ставится и форма видна сразу, так что войти можно всегда.
"""
import json

import streamlit as st
import streamlit.components.v1 as components

# Цвета лампы (как в образце): выбираются кружками под лампой, вся страница входа перекрашивается.
COLORS = ["125, 220, 90", "64, 200, 255", "168, 110, 255", "255, 92, 170", "255, 176, 64"]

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
  #cord { cursor: grab; }
  #cord:active { cursor: grabbing; }
  #cordGroup { transition: transform .45s cubic-bezier(.3, 1.8, .5, 1); }
  #cordGroup.drag { transition: none; }
  .hint { position: absolute; left: 0; top: 0; padding: 6px 10px; border-radius: 8px;
          background: rgba(20, 24, 21, .92); border: 1px solid rgba(255,255,255,.14);
          color: #e8ece7; font-size: 13px; white-space: nowrap; pointer-events: none;
          transition: opacity .4s; }
  .hint::before { content: ""; position: absolute; left: -5px; top: 50%; width: 8px; height: 8px;
                  background: inherit; border-left: inherit; border-bottom: inherit;
                  transform: translateY(-50%) rotate(45deg); }
  body.on .hint { opacity: 0; }
  .sw { position: absolute; left: 0; right: 0; bottom: 6px; display: flex; justify-content: center; gap: 12px;
        opacity: 0; transition: opacity .5s; pointer-events: none; }
  body.on .sw { opacity: 1; pointer-events: auto; }
  .sw button { width: 22px; height: 22px; border-radius: 50%; border: 2px solid rgba(255,255,255,.25);
               cursor: pointer; padding: 0; transition: transform .15s, border-color .15s, box-shadow .2s; }
  .sw button:hover { transform: scale(1.15); }
  .sw button.act { border-color: #fff; box-shadow: 0 0 12px var(--g); }
</style></head>
<body>
<div class="hint" id="hint">Потяните за шнурок</div>
<div class="sw" id="sw" aria-label="Цвет лампы"></div>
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
  <path d="M175 366 L140 260 L196 150" stroke="url(#brass)" stroke-width="7" fill="none" stroke-linecap="round" stroke-linejoin="round"/>
  <circle cx="140" cy="260" r="8" fill="#e2b866"/>
  <circle cx="196" cy="150" r="7" fill="#e2b866"/>
  <!-- плафон -->
  <g transform="rotate(8 175 120)">
    <path d="M150 74 Q175 58 200 74 L232 168 L118 168 Z" fill="url(#shade)" stroke="#4a554c" stroke-width="1.5"/>
    <ellipse cx="175" cy="168" rx="57" ry="9" fill="#0d100e"/>
    <ellipse class="bulb-on" cx="175" cy="168" rx="50" ry="7" style="fill: rgb(var(--c))"/>
    <ellipse cx="175" cy="74" rx="12" ry="5" fill="url(#brass)"/>
  </g>
  <!-- шнурок -->
  <g id="cordGroup">
    <line x1="218" y1="166" x2="218" y2="262" stroke="#c9a45a" stroke-width="2"/>
    <g id="cord">
      <rect x="198" y="240" width="40" height="60" fill="transparent"/>
      <circle cx="218" cy="268" r="7" fill="url(#brass)"/>
    </g>
  </g>
</svg>
<script>
(function () {
  var body = document.body, group = document.getElementById("cordGroup"), cord = document.getElementById("cord");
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

  function toggle() { var on = !body.classList.contains("on"); apply(on); hum(on); }

  var startY = null, moved = 0;
  cord.addEventListener("pointerdown", function (e) {
    startY = e.clientY; moved = 0; group.classList.add("drag");
    cord.setPointerCapture(e.pointerId);
  });
  cord.addEventListener("pointermove", function (e) {
    if (startY === null) return;
    moved = Math.max(0, Math.min(60, e.clientY - startY));
    group.style.transform = "translateY(" + moved + "px)";
  });
  function release() {
    if (startY === null) return;
    startY = null; group.classList.remove("drag");
    if (moved < 4) { group.style.transform = "translateY(22px)"; setTimeout(function () { group.style.transform = ""; }, 120); }
    else group.style.transform = "";
    toggle();
  }
  cord.addEventListener("pointerup", release);
  cord.addEventListener("pointercancel", release);

  // Цвет плавно перетекает по кругу, пока лампа горит; кружок сразу переводит к своему цвету.
  var colors = COLORS.map(function (c) { return c.split(",").map(Number); });
  var sw = document.getElementById("sw"), btns = [], STEP = 2600;  // мс на один цвет
  var phase = 0, last = null;
  function paint(ph) {
    var n = colors.length, k = Math.floor(ph) % n, f = ph - Math.floor(ph);
    f = f * f * (3 - 2 * f);
    var a = colors[k], b = colors[(k + 1) % n];
    var c = [0, 1, 2].map(function (i) { return Math.round(a[i] + (b[i] - a[i]) * f); }).join(", ");
    document.documentElement.style.setProperty("--c", c);
    if (parentBody) parentBody.style.setProperty("--lamp", c);
    var near = Math.round(ph) % n;
    btns.forEach(function (bt, j) { bt.classList.toggle("act", j === near); });
  }
  function tick(t) {
    if (last !== null && body.classList.contains("on")) phase = (phase + (t - last) / STEP) % colors.length;
    last = t;
    paint(phase);
    requestAnimationFrame(tick);
  }
  colors.forEach(function (c, i) {
    var bt = document.createElement("button");
    bt.style.background = "rgb(" + c + ")"; bt.style.setProperty("--g", "rgba(" + c + ", .8)");
    bt.title = "Цвет лампы";
    bt.addEventListener("click", function () { phase = i; hum(true); });
    sw.appendChild(bt); btns.push(bt);
  });
  paint(0);
  requestAnimationFrame(tick);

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
    st.html('<div class="lamp-head"><h1>Вход</h1><p>ИИ-сметчик · смета ремонта за минуту</p></div>')
