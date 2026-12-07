"""Живой фон раздела «Смета» (страница после главной): фото светлой гостиной с медленно «оглядывающейся» камерой.

Одна фотография не даёт полных 360°, поэтому камера поворачивается внутри кадра. Поворот считается
как настоящий поворот камеры вокруг своей оси (перспективное преобразование кадра, без растяжения
мебели), плюс лёгкий параллакс: пол и потолок у камеры смещаются сильнее дальней стены. Амплитуда
подбирается под экран так, чтобы край фото никогда не попадал в кадр: на телефоне поворот шире.

Фото: static/room.jpg — Unsplash, бесплатная лицензия
(https://unsplash.com/photos/elegant-white-living-room-overlooking-a-beautiful-lake-and-mountains-tRQGuk9YvEA).
Фон живёт в iframe, который CSS растягивает на весь экран позади содержимого (core/home.py).
"""
import json

PHOTO = "room.jpg"
VERSION = 1
PHOTO_HFOV = 80        # горизонтальный угол обзора снимка, градусы (широкоугольный интерьерный кадр)
PERIOD = 64            # секунд на полный цикл «вправо — влево»
MAX_YAW = 14           # верхний предел поворота, градусы
PARALLAX = 0.007       # сдвиг ближнего пола/потолка, доля ширины кадра
HORIZON = 0.47         # где на фото линия горизонта (доля высоты сверху)

_HTML = """<!doctype html><html><head><meta charset="utf-8">
<style>
html, body { margin: 0; height: 100%; overflow: hidden; background: #2a2523; }
#bg, canvas { position: fixed; inset: 0; width: 100%; height: 100%; display: block; }
#bg { background: #2a2523 center / cover no-repeat; }
canvas { opacity: 0; transition: opacity 1.4s ease; }
canvas.ready { opacity: 1; }
/* лёгкое тёмное затемнение (как у стеклянного оформления): светлый текст поверх читается на любом месте фото */
#veil {
  position: fixed; inset: 0; pointer-events: none;
  background: linear-gradient(180deg, rgba(18, 15, 14, .52), rgba(18, 15, 14, .36) 45%, rgba(18, 15, 14, .44));
}
</style></head><body>
<div id="bg"></div><canvas aria-hidden="true"></canvas><div id="veil"></div>
<script>
(function () {
  var CFG = __CFG__, url = new URL("app/static/" + CFG.photo + "?v=" + CFG.version, document.baseURI).href;
  var bg = document.getElementById("bg"), canvas = document.querySelector("canvas");
  bg.style.backgroundImage = "url(" + url + ")";               // пока грузится и если нет WebGL
  var gl = canvas.getContext("webgl", { antialias: false, alpha: false, powerPreference: "low-power" });
  if (!gl) return;
  var still = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
  var PH = Math.tan(CFG.hfov * Math.PI / 360), PV = PH * 1440 / 1920;   // полу-тангенсы снимка
  var TAU = Math.PI * 2;

  var fs = [
    "precision highp float; varying vec2 v; uniform sampler2D tex;",
    "uniform float yaw, shift, th, tv, PH, PV, horizon;",
    "void main(){",
    "  vec3 d = vec3(v.x * th, v.y * tv, 1.);",
    "  float c = cos(yaw), s = sin(yaw);",
    "  vec3 r = vec3(d.x * c + d.z * s, d.y, -d.x * s + d.z * c);",   // поворот камеры вокруг вертикали
    "  vec2 uv = vec2(r.x / r.z / PH, -r.y / r.z / PV) * .5 + .5;",
    "  float near = uv.y < horizon ? (horizon - uv.y) / horizon * .7 : (uv.y - horizon) / (1. - horizon);",
    "  uv.x += shift * near;",                                          // параллакс: ближнее смещается сильнее
    "  gl_FragColor = vec4(texture2D(tex, uv).rgb, 1.); }"].join("\\n");
  var vs = "attribute vec2 p; varying vec2 v; void main(){ v = p; gl_Position = vec4(p, 0., 1.); }";

  function shader(type, src) {
    var sh = gl.createShader(type); gl.shaderSource(sh, src); gl.compileShader(sh);
    if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(sh));
    return sh;
  }
  var vsh = shader(gl.VERTEX_SHADER, vs), fsh = shader(gl.FRAGMENT_SHADER, fs), prog = gl.createProgram();
  gl.attachShader(prog, vsh); gl.attachShader(prog, fsh); gl.linkProgram(prog); gl.useProgram(prog);
  var buf = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, buf);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
  var loc = gl.getAttribLocation(prog, "p");
  gl.enableVertexAttribArray(loc); gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
  var U = {}; ["yaw", "shift", "th", "tv", "PH", "PV", "horizon"].forEach(function (n) { U[n] = gl.getUniformLocation(prog, n); });
  gl.uniform1f(U.PH, PH); gl.uniform1f(U.PV, PV); gl.uniform1f(U.horizon, CFG.horizon);

  var tex = null, raf = null, t0 = null, amp = 0, shown = false;
  var img = new Image();
  img.onload = function () {
    tex = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, img);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    resize(); addEventListener("resize", onResize); raf = requestAnimationFrame(frame);
  };
  img.src = url;

  // Попадает ли кадр целиком в фото при данном повороте (проверяем углы и середины сторон).
  function fits(th, tv, yaw, margin) {
    var c = Math.cos(yaw), s = Math.sin(yaw), lim = 1 - margin;
    for (var i = -1; i <= 1; i++) for (var j = -1; j <= 1; j++) {
      if (!i && !j) continue;
      var x = i * th, y = j * tv, rx = x * c + s, rz = -x * s + c;
      if (Math.abs(rx / rz / PH) > lim || Math.abs(y / rz / PV) > lim) return false;
    }
    return true;
  }
  function resize() {
    var k = Math.min(window.devicePixelRatio || 1, 1.5);
    canvas.width = Math.max(1, Math.round(innerWidth * k)); canvas.height = Math.max(1, Math.round(innerHeight * k));
    gl.viewport(0, 0, canvas.width, canvas.height);
    var a = canvas.width / canvas.height;
    // кадр экрана внутри снимка: на широком экране упираемся в ширину, на узком — в высоту
    var tv = Math.min(PV * 0.9, PH * 0.86 / a), th = tv * a;
    var margin = CFG.parallax * 2.2, lo = 0, hi = CFG.maxYaw * Math.PI / 180;
    if (!fits(th, tv, 0, margin)) { tv *= 0.9; th = tv * a; }
    for (var n = 0; n < 24; n++) { var mid = (lo + hi) / 2; if (fits(th, tv, mid, margin)) lo = mid; else hi = mid; }
    amp = lo * 0.9;
    gl.uniform1f(U.th, th); gl.uniform1f(U.tv, tv);
  }
  function onResize() { resize(); if (still) draw(0); }
  function draw(t) {
    var ph = TAU * t / CFG.period;
    gl.uniform1f(U.yaw, amp * Math.sin(ph));
    gl.uniform1f(U.shift, CFG.parallax * Math.sin(ph));     // сдвиг вместе с поворотом — как шаг в сторону
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    if (!shown) { shown = true; canvas.classList.add("ready"); }
  }
  function frame(now) {
    if (t0 === null) t0 = now;
    draw(still ? 0 : (now - t0) / 1000);
    raf = still ? null : requestAnimationFrame(frame);
  }
  // уходим со страницы — останавливаем кадры и освобождаем видеопамять
  addEventListener("pagehide", function () {
    if (raf) cancelAnimationFrame(raf);
    removeEventListener("resize", onResize);
    if (tex) gl.deleteTexture(tex);
    gl.deleteBuffer(buf); gl.deleteProgram(prog); gl.deleteShader(vsh); gl.deleteShader(fsh);
    var lose = gl.getExtension("WEBGL_lose_context"); if (lose) lose.loseContext();
  });
})();
</script></body></html>"""


def room_html() -> str:
    cfg = {"photo": PHOTO, "version": VERSION, "hfov": PHOTO_HFOV, "period": PERIOD, "maxYaw": MAX_YAW,
           "parallax": PARALLAX, "horizon": HORIZON}
    return _HTML.replace("__CFG__", json.dumps(cfg))
