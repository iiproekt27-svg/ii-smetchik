"""Вращающийся панорамный фон главной страницы (в духе главного меню Minecraft, но со своей сценой).

Панорама — шесть граней куба в static/pano/face0..5.jpg (сцена и рендер — tools/panorama/).
В браузере их рисует маленький WebGL-шейдер: камера стоит в центре куба и медленно поворачивается,
поэтому нет ни стыков, ни скачков при повторе. Фон живёт в iframe, который CSS растягивает на весь
экран позади содержимого (core/home.py), и показывается только на главной — не на странице входа.
"""
from pathlib import Path

PANO_DIR = Path(__file__).resolve().parent.parent / "static" / "pano"
FACES = [f"face{k}.jpg" for k in range(6)]
VERSION = 1           # меняется вместе с картинками, чтобы браузер не взял старые из кэша
TURN_SECONDS = 150    # полный оборот

# Базис граней (взгляд, верх) — тот же, что при рендере в tools/panorama/scene.html; правая ось = взгляд × верх.
_BASIS = [((1, 0, 0), (0, 1, 0)), ((-1, 0, 0), (0, 1, 0)), ((0, 0, 1), (0, 1, 0)),
          ((0, 0, -1), (0, 1, 0)), ((0, 1, 0), (0, 0, -1)), ((0, -1, 0), (0, 0, 1))]


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _vec(v) -> str:
    return "vec3({:g},{:g},{:g})".format(*v)


def _sample_glsl() -> str:
    """Выбор грани по направлению взгляда и координаты внутри неё."""
    lines = []
    for k, (f, u) in enumerate(_BASIS):
        r = _cross(f, u)
        axis, sign = next((i, c) for i, c in enumerate(f) if c)
        cond = f"{'d' + 'xyz'[axis]} {'>' if sign > 0 else '<'} 0.0"
        lines.append(f"  if (m == a{'xyz'[axis]} && {cond}) {{ float w = dot(d, {_vec(f)}); "
                     f"return texture2D(t{k}, vec2(dot(d, {_vec(r)}) / w, -dot(d, {_vec(u)}) / w) * .5 + .5); }}")
    return "\n".join(lines).replace("dx", "d.x").replace("dy", "d.y").replace("dz", "d.z")


_HTML = """<!doctype html><html><head><meta charset="utf-8">
<style>
html, body { margin: 0; height: 100%; overflow: hidden; background: #151620; }
#bg, canvas { position: fixed; inset: 0; width: 100%; height: 100%; display: block; }
#bg { background: #151620 center / cover no-repeat; transition: opacity 1.2s ease; }
canvas { opacity: 0; transition: opacity 1.6s ease; }
canvas.ready { opacity: 1; }
/* лёгкое затемнение, чтобы читался текст поверх */
#shade { position: fixed; inset: 0; pointer-events: none;
  background: radial-gradient(ellipse at 50% 45%, rgba(12,13,22,.18), rgba(12,13,22,.55) 100%),
              linear-gradient(180deg, rgba(12,13,22,.42), rgba(12,13,22,.28) 40%, rgba(12,13,22,.6)); }
</style></head><body>
<div id="bg"></div><canvas aria-hidden="true"></canvas><div id="shade"></div>
<script>
(function () {
  var base = new URL("app/static/pano/", document.baseURI).href, V = "?v=__VERSION__";
  var FACES = __FACES__, TURN = __TURN__;
  var bg = document.getElementById("bg"), canvas = document.querySelector("canvas");
  bg.style.backgroundImage = "url(" + base + FACES[2] + V + ")";      // пока грузится и если нет WebGL
  var gl = canvas.getContext("webgl", { antialias: false, alpha: false, powerPreference: "low-power" });
  if (!gl) return;
  var still = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;

  var vs = "attribute vec2 p; varying vec2 v; void main(){ v = p; gl_Position = vec4(p, 0., 1.); }";
  var fs = [
    "precision mediump float; varying vec2 v;",
    "uniform sampler2D t0, t1, t2, t3, t4, t5; uniform float yaw, pitch, tanH, aspect;",
    "vec4 pick(vec3 d){ vec3 a = abs(d); float ax = a.x, ay = a.y, az = a.z, m = max(ax, max(ay, az));",
    __SAMPLE__,
    "  return vec4(0.); }",
    "void main(){",
    "  vec3 d = normalize(vec3(-v.x * tanH * aspect, v.y * tanH, 1.));",
    "  float cp = cos(pitch), sp = sin(pitch), cy = cos(yaw), sy = sin(yaw);",
    "  d = vec3(d.x, d.y * cp + d.z * sp, -d.y * sp + d.z * cp);",
    "  d = vec3(d.x * cy + d.z * sy, d.y, -d.x * sy + d.z * cy);",
    "  gl_FragColor = vec4(pick(d).rgb, 1.); }"].join("\\n");

  function shader(type, src) {
    var s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
    return s;
  }
  var prog = gl.createProgram();
  gl.attachShader(prog, shader(gl.VERTEX_SHADER, vs));
  gl.attachShader(prog, shader(gl.FRAGMENT_SHADER, fs));
  gl.linkProgram(prog); gl.useProgram(prog);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
  var loc = gl.getAttribLocation(prog, "p");
  gl.enableVertexAttribArray(loc); gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
  var U = {}; ["yaw", "pitch", "tanH", "aspect"].forEach(function (n) { U[n] = gl.getUniformLocation(prog, n); });

  var loaded = 0;
  FACES.forEach(function (name, k) {
    var img = new Image();
    img.crossOrigin = "anonymous";
    img.onload = function () {
      gl.activeTexture(gl.TEXTURE0 + k);
      gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, img);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      gl.uniform1i(gl.getUniformLocation(prog, "t" + k), k);
      if (++loaded === FACES.length) start();
    };
    img.src = base + name + V;
  });

  function resize() {
    // картинка мягкая, поэтому выше 1 пикселя на точку рисовать незачем — бережём видеокарту
    var k = Math.min(window.devicePixelRatio || 1, 1);
    canvas.width = Math.max(1, Math.round(innerWidth * k));
    canvas.height = Math.max(1, Math.round(innerHeight * k));
    gl.viewport(0, 0, canvas.width, canvas.height);
    var aspect = canvas.width / canvas.height;
    // на узком экране шире угол по вертикали, чтобы не было «туннеля»
    var vfov = (aspect >= 1 ? 72 : 84) * Math.PI / 180;
    gl.uniform1f(U.tanH, Math.tan(vfov / 2));
    gl.uniform1f(U.aspect, aspect);
  }

  var t0 = null, shown = false;
  function frame(now) {
    if (t0 === null) t0 = now;
    var t = still ? 0 : (now - t0) / 1000;
    gl.uniform1f(U.yaw, 2.3 + t / TURN * Math.PI * 2);
    gl.uniform1f(U.pitch, 0.1 + 0.035 * Math.sin(t * 0.09));
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    if (!shown) { shown = true; canvas.classList.add("ready"); }
    if (!still) requestAnimationFrame(frame);
  }
  function start() {
    resize();
    addEventListener("resize", function () { resize(); if (still) frame(performance.now()); });
    requestAnimationFrame(frame);   // браузер сам останавливает кадры в скрытой вкладке
  }
})();
</script></body></html>"""


def panorama_html() -> str:
    import json
    return (_HTML.replace("__VERSION__", str(VERSION)).replace("__FACES__", json.dumps(FACES))
            .replace("__TURN__", str(TURN_SECONDS)).replace("__SAMPLE__", json.dumps(_sample_glsl())))
