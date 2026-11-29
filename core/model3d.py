"""3D-модель объекта по данным пользователя: помещения, отделка, проёмы, объёмы и стоимость по поверхностям.

Взаимное расположение помещений в исходных данных не задано (описание или таблица), поэтому раскладка
схематичная: помещения ставятся рядами без наложений, а размеры, площади и проёмы — точные, из тех же
формул, что и ведомость. Сцена рисуется в браузере библиотекой three.js.
"""
from __future__ import annotations

import html
import json
import math
from typing import Dict, List, Optional

import pandas as pd

from .models import CEILING_LABELS, FLOOR_LABELS, WALL_LABELS, ObjectSpec
from .quantities import room_geometry

GAP = 0.14  # промежуток между помещениями (условная толщина стены), м
SIDES = ["юг", "восток", "север", "запад"]
OPEN_NAMES = {"door": "Дверь межкомнатная", "entrance_door": "Дверь входная", "window": "Окно"}
OPEN_CODES = {"OPN-01": "door", "OPN-02": "door", "OPN-03": "entrance_door", "OPN-04": "window", "OPN-05": "window"}
THREE = "https://cdn.jsdelivr.net/npm/three@0.160.0"


def _surface(code: str) -> str:
    """К какой поверхности относится расценка: пол, стены, потолок, проёмы или прочее."""
    return {"FLR": "floor", "WAL": "walls", "CEI": "ceiling", "OPN": "openings"}.get(code.split("-")[0], "other")


def _layout(sizes: List[tuple]) -> List[tuple]:
    """Раскладка прямоугольников (длина, ширина) рядами. Возвращает (x, z) левого ближнего угла каждого."""
    if not sizes:
        return []
    total = sum(a * b for a, b in sizes)
    row_w = max(math.sqrt(total) * 1.35, max(a for a, _ in sizes))
    order = sorted(range(len(sizes)), key=lambda i: -sizes[i][0] * sizes[i][1])
    pos: Dict[int, tuple] = {}
    x = z = depth = 0.0
    for i in order:
        a, b = sizes[i]
        if x > 0 and x + a > row_w + 1e-9:
            x, z, depth = 0.0, z + depth + GAP, 0.0
        pos[i] = (x, z)
        x += a + GAP
        depth = max(depth, b)
    return [pos[i] for i in range(len(sizes))]


def _place_openings(ops: List[dict], length: float, width: float) -> None:
    """Раскладывает проёмы по стенам: окна — на южную, двери — на северную; не влезли — на соседние."""
    lens = [length, width, length, width]
    used = [0.15, 0.15, 0.15, 0.15]
    for o in ops:
        prefer = [0, 1, 3, 2] if o["kind"] == "window" else [2, 3, 1, 0]
        side = next((s for s in prefer if used[s] + o["w"] + 0.15 <= lens[s]), None)
        if side is None:
            o["side"] = None
            continue
        o["side"], o["offset"] = side, used[side]
        used[side] += o["w"] + 0.25
    # центрируем проёмы на каждой стене
    for s in range(4):
        on = [o for o in ops if o.get("side") == s]
        if on:
            span = on[-1]["offset"] + on[-1]["w"] - on[0]["offset"]
            shift = (lens[s] - span) / 2 - on[0]["offset"]
            for o in on:
                o["offset"] += shift


def scene_data(spec: ObjectSpec, qty_df: pd.DataFrame, rates: pd.DataFrame,
               rooms_cost: Optional[pd.DataFrame] = None) -> dict:
    """Всё, что нужно сцене: геометрия помещений, стены с проёмами и подсказки по каждой поверхности."""
    qty_df = qty_df if qty_df is not None else pd.DataFrame(columns=["room", "rate_code", "name", "unit", "quantity"])
    full = {}
    if rooms_cost is not None and not rooms_cost.empty:
        full = dict(zip(rooms_cost["Помещение"], rooms_cost["Итого с накладными и НДС, ₸"]))
    price = (rates["price_work"] + rates["price_material"]).to_dict()

    drawn, skipped = [], []
    for r in spec.rooms:
        area, per, formula, _ = room_geometry(r)
        if area <= 0:
            skipped.append(r.name)
            continue
        if r.length and r.width:
            a, b = max(r.length, r.width), min(r.length, r.width)
        else:  # только площадь: квадрат той же площади
            a = b = math.sqrt(area)
        drawn.append((r, area, per, formula, a, b))

    positions = _layout([(a, b) for *_, a, b in drawn])
    rooms_out = []
    for (r, area, per, formula, a, b), (x, z) in zip(drawn, positions):
        h = r.height or spec.ceiling_height
        key = r.name.strip().lower()
        lines = qty_df[qty_df["room"].fillna("").str.strip().str.lower() == key]
        works: Dict[str, list] = {"floor": [], "walls": [], "ceiling": [], "openings": [], "other": []}
        cost: Dict[str, float] = {k: 0.0 for k in works}
        op_works: Dict[str, list] = {k: [] for k in OPEN_NAMES}
        op_cost: Dict[str, float] = {k: 0.0 for k in OPEN_NAMES}
        for ln in lines.itertuples():
            s = _surface(ln.rate_code)
            text = f"{ln.name}: {ln.quantity:g} {ln.unit}".strip()
            c = ln.quantity * price.get(ln.rate_code, 0.0)
            if s == "openings":
                kind = OPEN_CODES.get(ln.rate_code, "door")
                op_works[kind].append(text)
                op_cost[kind] += c
            works[s].append(text)
            cost[s] += c

        ops = []
        for o in spec.openings:
            if o.room and o.room.strip().lower() == key:
                for _ in range(max(o.count, 1)):
                    ops.append({"kind": o.kind, "w": o.width, "h": min(o.height, h - 0.05),
                                "real_h": o.height, "sill": 0.9 if o.kind == "window" else 0.0})
        _place_openings(ops, a, b)

        walls = []
        wall_lens = [a, b, a, b]
        net_total = 0.0
        for s in range(4):
            on = [o for o in ops if o.get("side") == s]
            gross = wall_lens[s] * h
            minus = sum(o["w"] * o["real_h"] for o in on)
            net = max(gross - minus, 0.0)
            net_total += net
            walls.append({"side": s, "len": round(wall_lens[s], 3), "gross": gross, "minus": minus, "net": net,
                          "ops": [OPEN_NAMES[o["kind"]].lower() + f" {o['w']:g}×{o['real_h']:g}" for o in on]})
        # проёмы, которые не поместились на стены, всё равно вычитаются в ведомости
        lost = sum(o["w"] * o["real_h"] for o in ops if o.get("side") is None)
        net_total = max(net_total - lost, 0.0)

        name = html.escape(r.name)
        dims = f"{r.length:g} × {r.width:g} м" if r.length and r.width else f"≈ {a:.2f} × {b:.2f} м (по площади)"
        room_full = full.get(r.name)
        tail = (f"<div class='sum'>Помещение целиком, с накладными и НДС: <b>{_money(room_full)}</b></div>"
                if room_full is not None else "")
        note = ("<div class='note'>Периметр задан отдельно — в модели помещение упрощено до прямоугольника.</div>"
                if r.perimeter and not (r.length and r.width) else "")

        def tip(title, rows, wlist, c):
            body = "".join(f"<div>{x_}</div>" for x_ in rows)
            wl = "".join(f"<li>{html.escape(w)}</li>" for w in wlist) or "<li>работ нет</li>"
            return (f"<h4>{name} · {title}</h4>{body}<div class='lbl'>Работы:</div><ul>{wl}</ul>"
                    f"<div class='sum'>Прямые затраты: <b>{_money(c)}</b></div>{tail}")

        floor_rows = [f"Размеры: {dims}", f"Площадь пола: <b>{area:.2f} м²</b>, периметр {per:.2f} м",
                      f"Покрытие: <b>{FLOOR_LABELS[r.floor_finish]}</b>",
                      "Стяжка: да" if r.screed else "Стяжка: нет",
                      "Мокрая зона — гидроизоляция" if r.wet else ""]
        floor_works = works["floor"] + works["other"]
        floor_tip = tip("пол", [x_ for x_ in floor_rows if x_], floor_works, cost["floor"] + cost["other"]) + note
        ceil_tip = tip("потолок", [f"Площадь: <b>{area:.2f} м²</b>", f"Высота: {h:g} м",
                                   f"Отделка: <b>{CEILING_LABELS[r.ceiling_finish]}</b>"],
                       works["ceiling"], cost["ceiling"])
        for w in walls:
            share = w["net"] / net_total if net_total else 0.0
            rows = [f"Длина {_num(w['len'])} м × высота {h:g} м = {w['gross']:.2f} м²"]
            if w["ops"]:
                rows.append(f"Минус проёмы ({', '.join(w['ops'])}): −{w['minus']:.2f} м²")
            rows += [f"Площадь отделки этой стены: <b>{w['net']:.2f} м²</b> из {net_total:.2f} м² в помещении",
                     f"Отделка: <b>{WALL_LABELS[r.wall_finish]}</b>"
                     + (", штукатурка по маякам" if r.plaster_walls else "")]
            w["tip"] = tip(f"стена ({SIDES[w['side']]})", rows,
                           [f"{x_} — на все стены помещения" for x_ in works["walls"]], cost["walls"] * share)
            w["tip"] = w["tip"].replace("Прямые затраты:", "Прямые затраты на эту стену:")
            for k in ("gross", "minus", "net", "ops"):
                w.pop(k)
        open_out = []
        for o in ops:
            if o.get("side") is None:
                continue
            same = max(sum(1 for x_ in ops if x_["kind"] == o["kind"]), 1)
            t = tip(OPEN_NAMES[o["kind"]].lower(), [f"Размер: {o['w']:g} × {o['real_h']:g} м",
                                                    f"Площадь проёма: {o['w'] * o['real_h']:.2f} м² "
                                                    f"(вычтена из стены)"],
                    [f"{x_} — на все такие проёмы помещения ({same} шт)" for x_ in op_works[o["kind"]]],
                    op_cost[o["kind"]] / same)
            open_out.append({"kind": o["kind"], "side": o["side"], "offset": round(o["offset"], 3), "w": o["w"],
                             "h": o["h"], "sill": o["sill"], "tip": t.replace("Прямые затраты:",
                                                                              "Прямые затраты (доля проёма):")})
        rooms_out.append({"name": r.name, "x": round(x, 3), "z": round(z, 3), "l": round(a, 3), "w": round(b, 3),
                          "h": h, "floor": r.floor_finish, "wall": r.wall_finish, "ceiling": r.ceiling_finish,
                          "wet": r.wet, "label": f"{r.name} · {area:.1f} м²", "floor_tip": floor_tip,
                          "ceiling_tip": ceil_tip, "walls": walls, "openings": open_out})
    return {"rooms": rooms_out, "skipped": skipped}


def _num(v: float) -> str:
    """2.236 -> «2.24», 5.0 -> «5»."""
    return f"{v:.2f}".rstrip("0").rstrip(".")


def _money(v) -> str:
    return f"{v:,.0f} ₸".replace(",", " ")


def render_html(data: dict, height: int = 620) -> str:
    """HTML-страница сцены для st.components.v1.html."""
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    return (_PAGE.replace("__DATA__", payload).replace("__THREE__", THREE)
            .replace("__H__", str(height)))


_PAGE = r"""<!doctype html>
<html><head><meta charset="utf-8">
<style>
  html,body{margin:0;height:100%;background:transparent;font-family:"Source Sans Pro",system-ui,sans-serif;}
  #wrap{position:relative;height:__H__px;border-radius:18px;overflow:hidden;
        background:radial-gradient(120% 90% at 50% 0%,#1d2a33 0%,#0e141a 70%);
        border:1px solid rgba(150,150,150,.35);}
  canvas{display:block;}
  #tip{position:absolute;pointer-events:none;max-width:340px;padding:10px 12px;border-radius:12px;font-size:13px;
       line-height:1.35;color:#eef3f6;background:rgba(18,26,32,.86);border:1px solid rgba(63,214,181,.55);
       box-shadow:0 10px 30px rgba(0,0,0,.35);backdrop-filter:blur(8px);display:none;z-index:5;}
  #tip h4{margin:0 0 6px;font-size:14px;color:#3fd6b5;}
  #tip ul{margin:2px 0 4px 16px;padding:0;} #tip .lbl{margin-top:6px;opacity:.75;}
  #tip .sum{margin-top:4px;} #tip .note{margin-top:6px;opacity:.7;font-size:12px;}
  #bar{position:absolute;top:10px;left:10px;display:flex;gap:6px;flex-wrap:wrap;z-index:4;}
  #bar button{font:inherit;font-size:13px;color:#eef3f6;background:rgba(150,150,150,.18);cursor:pointer;
       border:1px solid rgba(150,150,150,.4);border-radius:999px;padding:5px 12px;}
  #bar button.on{border-color:#3fd6b5;box-shadow:0 0 10px rgba(63,214,181,.45);}
  #hint{position:absolute;bottom:10px;left:12px;font-size:12px;color:rgba(238,243,246,.65);z-index:4;}
  .lab{font-size:12px;color:#fff;background:rgba(14,20,26,.72);padding:2px 8px;border-radius:999px;
       border:1px solid rgba(255,255,255,.18);white-space:nowrap;pointer-events:none;}
  #err{position:absolute;inset:0;display:none;align-items:center;justify-content:center;color:#eee;padding:20px;
       text-align:center;}
</style>
<script type="importmap">{"imports":{"three":"__THREE__/build/three.module.js",
  "three/addons/":"__THREE__/examples/jsm/"}}</script>
</head><body>
<div id="wrap">
  <div id="bar">
    <button id="bCeil">Потолки</button>
    <button id="bLow">Низкие стены</button>
    <button id="bTop">Вид сверху</button>
    <button id="bReset">Сброс</button>
  </div>
  <div id="tip"></div>
  <div id="hint">Наведите на пол, стену, потолок или проём · вращение — мышью, масштаб — колесом</div>
  <div id="err">Не удалось загрузить 3D-библиотеку. Проверьте подключение к интернету.</div>
</div>
<script>
  setTimeout(function(){ if(!window.__ok){ document.getElementById('err').style.display='flex'; } }, 8000);
</script>
<script type="module">
import * as THREE from 'three';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';
import {CSS2DRenderer, CSS2DObject} from 'three/addons/renderers/CSS2DRenderer.js';
window.__ok = true;
const DATA = __DATA__;
const wrap = document.getElementById('wrap'), tip = document.getElementById('tip');
const W = () => wrap.clientWidth, H = () => wrap.clientHeight;

const FLOOR = {none:0x8d8a86, laminate:0xc9a06a, porcelain_tile:0xb8c4cc, linoleum:0x93b495, parquet:0xa5764b};
const WALL = {none:0xb7b1a8, paint:0xece6da, wallpaper:0xd6c3e6, tile:0xbfe1ec, decor_plaster:0xe7d2ad};
const CEIL = {none:0xa9a9a9, stretch:0xf6f8fc, gkl_paint:0xe9edf1, paint:0xe3e3e3, rack:0xd5dbe0};

const renderer = new THREE.WebGLRenderer({antialias:true, alpha:true});
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.setSize(W(), H());
renderer.shadowMap.enabled = true;
wrap.appendChild(renderer.domElement);
const labels = new CSS2DRenderer();
labels.setSize(W(), H());
// свой слой: CSS2DRenderer раздаёт подписям большие z-index, иначе они перекрывают подсказку
Object.assign(labels.domElement.style, {position:'absolute', top:'0', left:'0', pointerEvents:'none', zIndex:'1'});
wrap.appendChild(labels.domElement);

const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(45, W()/H(), 0.1, 500);
scene.add(new THREE.HemisphereLight(0xffffff, 0x334455, 1.1));
const sun = new THREE.DirectionalLight(0xffffff, 1.4);
sun.position.set(12, 20, 8); sun.castShadow = true;
sun.shadow.mapSize.set(2048, 2048);
scene.add(sun);

let maxX = 0, maxZ = 0, maxH = 0;
DATA.rooms.forEach(r => { maxX = Math.max(maxX, r.x + r.l); maxZ = Math.max(maxZ, r.z + r.w); maxH = Math.max(maxH, r.h); });
const cx = maxX/2, cz = maxZ/2, span = Math.max(maxX, maxZ, 4);
const s = span*0.62;
Object.assign(sun.shadow.camera, {left:-s*1.5, right:s*1.5, top:s*1.5, bottom:-s*1.5});

const ground = new THREE.Mesh(new THREE.CircleGeometry(span*1.4, 64),
  new THREE.MeshStandardMaterial({color:0x1a242c, roughness:1}));
ground.rotation.x = -Math.PI/2; ground.position.set(cx, -0.02, cz); ground.receiveShadow = true;
scene.add(ground);
const grid = new THREE.GridHelper(Math.ceil(span*2.4), Math.ceil(span*2.4), 0x2f4250, 0x24333e);
grid.position.set(cx, -0.01, cz); scene.add(grid);

const hoverables = [], walls = [], ceilings = [];
const T = 0.08;  // толщина стены
function mat(color, opacity=1){
  return new THREE.MeshStandardMaterial({color, roughness:.85, metalness:0, transparent:true, opacity,
                                         emissive:0x3fd6b5, emissiveIntensity:0});
}

DATA.rooms.forEach(r => {
  const g = new THREE.Group(); g.position.set(r.x, 0, r.z); scene.add(g);
  // пол
  const fl = new THREE.Mesh(new THREE.BoxGeometry(r.l, 0.05, r.w), mat(FLOOR[r.floor] ?? 0x888888));
  fl.position.set(r.l/2, 0.025, r.w/2); fl.receiveShadow = true;
  fl.userData = {tip:r.floor_tip}; g.add(fl); hoverables.push(fl);
  // потолок
  const ce = new THREE.Mesh(new THREE.BoxGeometry(r.l, 0.04, r.w), mat(CEIL[r.ceiling] ?? 0xdddddd, .55));
  ce.position.set(r.l/2, r.h, r.w/2); ce.visible = false;
  ce.userData = {tip:r.ceiling_tip}; g.add(ce); ceilings.push(ce);
  // стены: 0 юг (z=0), 1 восток (x=l), 2 север (z=w), 3 запад (x=0)
  r.walls.forEach(w => {
    const along = w.len;
    const geo = new THREE.BoxGeometry(along, r.h, T);
    geo.translate(along/2, r.h/2, 0);
    const m = new THREE.Mesh(geo, mat(WALL[r.wall] ?? 0xcccccc, .92));
    m.castShadow = true; m.receiveShadow = true;
    const wg = new THREE.Group(); wg.add(m);
    if (w.side === 0) { wg.position.set(0, 0, T/2); }
    if (w.side === 1) { wg.position.set(r.l - T/2, 0, 0); wg.rotation.y = -Math.PI/2; }
    if (w.side === 2) { wg.position.set(r.l, 0, r.w - T/2); wg.rotation.y = Math.PI; }
    if (w.side === 3) { wg.position.set(T/2, 0, r.w); wg.rotation.y = Math.PI/2; }
    m.userData = {tip:w.tip, wall:true, base:.92};
    g.add(wg); hoverables.push(m);
    const normal = [[0,0,-1],[1,0,0],[0,0,1],[-1,0,0]][w.side];
    walls.push({mesh:m, group:wg, room:r, normal:new THREE.Vector3(...normal),
                center:new THREE.Vector3(r.x + r.l/2, 0, r.z + r.w/2), ops:[]});
    // проёмы этой стены
    r.openings.filter(o => o.side === w.side).forEach(o => {
      const isWin = o.kind === 'window';
      const om = new THREE.Mesh(new THREE.BoxGeometry(o.w, o.h, T*1.6),
        mat(isWin ? 0x7cc7ff : (o.kind === 'entrance_door' ? 0x5a3b28 : 0x8a5a3c), isWin ? .7 : 1));
      om.position.set(o.offset + o.w/2, o.sill + o.h/2, 0);
      om.userData = {tip:o.tip, base: isWin ? .7 : 1};
      wg.add(om); hoverables.push(om); walls[walls.length-1].ops.push(om);
    });
  });
  // подпись
  const d = document.createElement('div'); d.className = 'lab'; d.textContent = r.label;
  const lab = new CSS2DObject(d); lab.position.set(r.l/2, 0.15, r.w/2); g.add(lab);
});

// камера и управление
const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true; controls.maxPolarAngle = Math.PI*0.49;
function home(){
  camera.position.set(cx + span*0.75, span*0.95 + maxH, cz + span*1.15);
  controls.target.set(cx, 0.6, cz); controls.update();
}
home();

// кнопки
let low = false, ceilOn = false;
const bCeil = document.getElementById('bCeil'), bLow = document.getElementById('bLow');
bCeil.onclick = () => { ceilOn = !ceilOn; bCeil.classList.toggle('on', ceilOn);
  ceilings.forEach(c => { c.visible = ceilOn; const i = hoverables.indexOf(c);
    if (ceilOn && i < 0) hoverables.push(c); if (!ceilOn && i >= 0) hoverables.splice(i, 1); }); };
bLow.onclick = () => { low = !low; bLow.classList.toggle('on', low);
  walls.forEach(w => { w.mesh.scale.y = low ? 0.35 : 1; w.ops.forEach(o => o.visible = !low); }); };
document.getElementById('bTop').onclick = () => {
  camera.position.set(cx, span*1.9 + maxH, cz + 0.01); controls.target.set(cx, 0, cz); controls.update(); };
document.getElementById('bReset').onclick = home;

// наведение
const ray = new THREE.Raycaster(), mouse = new THREE.Vector2();
let hot = null;
function setHot(obj){
  if (hot === obj) return;
  if (hot) hot.material.emissiveIntensity = 0;
  hot = obj;
  if (hot) hot.material.emissiveIntensity = .35;
}
renderer.domElement.addEventListener('pointermove', e => {
  const b = renderer.domElement.getBoundingClientRect();
  mouse.set(((e.clientX-b.left)/b.width)*2-1, -((e.clientY-b.top)/b.height)*2+1);
  ray.setFromCamera(mouse, camera);
  const hit = ray.intersectObjects(hoverables, false)
    .find(h => h.object.visible && h.object.material.opacity > 0.2 && h.object.parent.visible !== false);
  if (!hit) { setHot(null); tip.style.display = 'none'; return; }
  setHot(hit.object);
  tip.innerHTML = hit.object.userData.tip; tip.style.display = 'block';
  const x = e.clientX - b.left, y = e.clientY - b.top;
  const tw = tip.offsetWidth, th = tip.offsetHeight;
  tip.style.left = Math.min(x + 16, W() - tw - 8) + 'px';
  tip.style.top = Math.max(8, Math.min(y + 16, H() - th - 8)) + 'px';
});
renderer.domElement.addEventListener('pointerleave', () => { setHot(null); tip.style.display = 'none'; });

// стены, закрывающие помещение от камеры, становятся прозрачными
const dir = new THREE.Vector3();
function fadeWalls(){
  walls.forEach(w => {
    dir.subVectors(camera.position, w.center).setY(0).normalize();
    const front = w.normal.dot(dir) > 0.25 && camera.position.y < span*1.6 + maxH;
    const op = front ? 0.12 : w.mesh.userData.base;
    w.mesh.material.opacity = op; w.mesh.material.depthWrite = !front;
    w.ops.forEach(o => { o.material.opacity = front ? 0.12 : o.userData.base; });
  });
}

new ResizeObserver(() => { camera.aspect = W()/H(); camera.updateProjectionMatrix();
  renderer.setSize(W(), H()); labels.setSize(W(), H()); }).observe(wrap);
(function loop(){ requestAnimationFrame(loop); controls.update(); fadeWalls();
  renderer.render(scene, camera); labels.render(scene, camera); })();
</script>
</body></html>
"""
