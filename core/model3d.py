"""3D-модель объекта по данным пользователя: помещения, отделка, проёмы, объёмы и стоимость по поверхностям.

Взаимное расположение помещений в исходных данных не задано (описание или таблица), поэтому планировка
схематичная: помещения собираются в один дом вплотную друг к другу — жилые и мокрые комнаты двумя рядами,
прихожая или коридор между ними. Размеры, площади и проёмы — точные, из тех же формул, что и ведомость.
По названию помещения (кухня, спальня, санузел…) в нём расставляется условная мебель, чтобы комнату
было легко узнать. Сцена рисуется в браузере библиотекой three.js.
"""
from __future__ import annotations

import html
import json
import math
from typing import Dict, List, Optional

import pandas as pd

from .models import CEILING_LABELS, FLOOR_LABELS, WALL_LABELS, ObjectSpec
from .quantities import room_geometry

GAP = 0.0  # помещения стоят вплотную: соседние стены образуют общую перегородку
SIDES = ["юг", "восток", "север", "запад"]
OPEN_NAMES = {"door": "Дверь межкомнатная", "entrance_door": "Дверь входная", "window": "Окно"}
OPEN_CODES = {"OPN-01": "door", "OPN-02": "door", "OPN-03": "entrance_door", "OPN-04": "window", "OPN-05": "window"}
THREE = "https://cdn.jsdelivr.net/npm/three@0.160.0"


def _surface(code: str) -> str:
    """К какой поверхности относится расценка: пол, стены, потолок, проёмы или прочее."""
    return {"FLR": "floor", "WAL": "walls", "CEI": "ceiling", "OPN": "openings"}.get(code.split("-")[0], "other")


# Тип помещения по названию: от него зависит мебель в модели и место в планировке
KINDS = [
    ("hall", ("прихож", "коридор", "холл", "тамбур")),
    ("bath", ("ванн", "санузел", "с/у", "душ")),
    ("toilet", ("туалет", "уборн", "wc")),
    ("kitchen", ("кухн", "столов")),
    ("kids", ("детск",)),
    ("bedroom", ("спальн",)),
    ("office", ("кабинет",)),
    ("balcony", ("балкон", "лоджи")),
    ("storage", ("кладов", "гардероб", "постироч", "техническ", "котельн")),
    ("living", ("гостин", "зал", "общая комнат")),
]
KIND_NAMES = {"hall": "прихожая", "bath": "ванная", "toilet": "туалет", "kitchen": "кухня", "kids": "детская",
              "bedroom": "спальня", "office": "кабинет", "balcony": "балкон", "storage": "кладовая",
              "living": "гостиная", "room": "жилая комната"}
# порядок в рядах: жилые комнаты с одного края, кухня и мокрые зоны рядом друг с другом — с другого
ROW_ORDER = {"living": 0, "room": 1, "bedroom": 2, "kids": 3, "office": 4, "balcony": 5, "storage": 6,
             "kitchen": 7, "bath": 8, "toilet": 9, "hall": 10}


def room_kind(name: str, wet: bool = False) -> str:
    """«Санузел 1» -> bath, «Кухня-столовая» -> kitchen; неизвестное — жилая комната (мокрая — ванная)."""
    n = (name or "").lower()
    for kind, keys in KINDS:
        if any(k in n for k in keys):
            return kind
    return "bath" if wet else "room"


def _house_layout(items: List[tuple]) -> List[dict]:
    """Собирает помещения (тип, длина, ширина) в один дом без зазоров.

    Самая большая прихожая/коридор — ось дома; остальные помещения двумя рядами по обе стороны от неё,
    длинной стороной вдоль ряда. Возвращает для каждого помещения x, z левого ближнего угла, сторону,
    обращённую внутрь дома (к коридору), наружные стороны и стороны, общие с рядом (у коридора).
    Стороны: 0 — юг (z = 0), 1 — восток, 2 — север, 3 — запад.
    """
    n = len(items)
    if not n:
        return []
    halls = [i for i, it in enumerate(items) if it[0] == "hall"]
    spine = max(halls, key=lambda i: items[i][1] * items[i][2]) if halls else None
    rest = sorted((i for i in range(n) if i != spine),
                  key=lambda i: (ROW_ORDER.get(items[i][0], 5), -items[i][1] * items[i][2]))
    rows: List[List[int]] = [[], []]
    tot = [0.0, 0.0]
    for i in rest:
        j = 0 if tot[0] <= tot[1] + 1e-9 else 1
        rows[j].append(i)
        tot[j] += items[i][1]
    cl, cw = (items[spine][1], items[spine][2]) if spine is not None else (0.0, 0.0)
    total_x = max(tot[0], tot[1], cl)
    depth_s = max((items[i][2] for i in rows[0]), default=0.0)
    out: List[dict] = [{} for _ in range(n)]

    def place_row(idx: List[int], z_of, inner: int, outer: int) -> None:
        x = (total_x - sum(items[i][1] for i in idx)) / 2
        for k, i in enumerate(idx):
            a, b = items[i][1], items[i][2]
            faces_room = spine is not None or bool(rows[1 if inner == 2 else 0])  # за внутренней стеной не улица
            outs = {outer} | ({3} if k == 0 else set()) | ({1} if k == len(idx) - 1 else set())
            if not faces_room:
                outs.add(inner)
            out[i] = {"x": x, "z": z_of(b), "inner": inner if faces_room else None, "outer": outs, "shared": set()}
            x += a

    place_row(rows[0], lambda b: depth_s - b, 2, 0)
    place_row(rows[1], lambda b: depth_s + cw, 0, 2)
    if spine is not None:
        shared = {s for s, j in ((0, 0), (2, 1)) if rows[j] and tot[j] >= cl - 1e-6}
        out[spine] = {"x": (total_x - cl) / 2, "z": depth_s, "inner": None,
                      "outer": {1, 3} | ({0, 2} - {s for s, j in ((0, 0), (2, 1)) if rows[j]}), "shared": shared}
    return out


def _place_openings(ops: List[dict], length: float, width: float, pos: Optional[dict] = None,
                    kind: str = "room") -> None:
    """Раскладывает проёмы по стенам: окна — на наружные стены, межкомнатные двери — к коридору,
    входная дверь — в торец прихожей; не влезли — на соседние стены."""
    lens = [length, width, length, width]
    used = [0.15, 0.15, 0.15, 0.15]
    pos = pos or {}
    inner, outer, shared = pos.get("inner"), sorted(pos.get("outer", {0}), key=lambda s: s % 2), pos.get("shared", set())
    rest = [s for s in (0, 1, 3, 2) if s not in outer and s != inner]
    for o in ops:
        if o["kind"] == "window":
            prefer = outer + rest + ([inner] if inner is not None else [])
        elif kind == "hall":
            prefer = [3, 1] + [s for s in (0, 2) if s not in shared] + [s for s in (0, 2) if s in shared]
        elif o["kind"] == "entrance_door":
            prefer = outer[::-1] + rest + ([inner] if inner is not None else [])
        else:
            prefer = ([inner] if inner is not None else []) + rest + [2, 3, 1, 0]
        prefer = list(dict.fromkeys(prefer))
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

    kinds = [room_kind(r.name, r.wet) for r, *_ in drawn]
    positions = _house_layout([(k, a, b) for k, (*_, a, b) in zip(kinds, drawn)])
    rooms_out = []
    for (r, area, per, formula, a, b), rkind, pos in zip(drawn, kinds, positions):
        x, z = pos["x"], pos["z"]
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
        _place_openings(ops, a, b, pos, rkind)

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
            w["shared"] = w["side"] in pos["shared"]  # стену коридора рисует соседнее помещение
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
                          "wet": r.wet, "kind": rkind,
                          "outer": sorted(pos["outer"]), "label": f"{r.name} · {area:.1f} м²", "floor_tip": floor_tip,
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
    <button id="bRoof">Крыша</button>
    <button id="bFurn" class="on">Мебель</button>
    <button id="bCeil">Потолки</button>
    <button id="bLow">Низкие стены</button>
    <button id="bTop">Вид сверху</button>
    <button id="bReset">Сброс</button>
  </div>
  <div id="tip"></div>
  <div id="hint">Наведите на пол, стену, потолок или проём · вращение — мышью, масштаб — колесом ·
    планировка условная, мебель — для наглядности</div>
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

const BASE = 0.35;  // цоколь под домом
const ground = new THREE.Mesh(new THREE.CircleGeometry(span*1.4, 64),
  new THREE.MeshStandardMaterial({color:0x22313a, roughness:1}));
ground.rotation.x = -Math.PI/2; ground.position.set(cx, -BASE - 0.02, cz); ground.receiveShadow = true;
scene.add(ground);
const grid = new THREE.GridHelper(Math.ceil(span*2.4), Math.ceil(span*2.4), 0x2f4250, 0x283844);
grid.position.set(cx, -BASE - 0.01, cz); scene.add(grid);
// фундамент и отмостка под всем домом
const slab = new THREE.Mesh(new THREE.BoxGeometry(maxX + 0.5, BASE, maxZ + 0.5),
  new THREE.MeshStandardMaterial({color:0x7b7f83, roughness:.95}));
slab.position.set(cx, -BASE/2, cz); slab.receiveShadow = true; slab.castShadow = true; scene.add(slab);
const walk = new THREE.Mesh(new THREE.BoxGeometry(maxX + 1.6, 0.04, maxZ + 1.6),
  new THREE.MeshStandardMaterial({color:0x5f6468, roughness:1}));
walk.position.set(cx, -BASE + 0.02, cz); walk.receiveShadow = true; scene.add(walk);
// крыша: двускатная вдоль длинной стороны дома
const roof = new THREE.Group(); roof.visible = false; scene.add(roof);
(function(){
  const along = maxX >= maxZ, L = (along ? maxX : maxZ) + 0.6, B = (along ? maxZ : maxX) + 0.6;
  const rise = Math.min(B*0.32, 2.2), slope = Math.hypot(B/2, rise), ang = Math.atan2(rise, B/2);
  const rm = new THREE.MeshStandardMaterial({color:0x8e3b2e, roughness:.7, side:THREE.DoubleSide});
  [-1, 1].forEach(k => { const m = new THREE.Mesh(new THREE.BoxGeometry(L, 0.06, slope), rm);
    m.position.set(0, rise/2, k*B/4); m.rotation.x = k*ang; m.castShadow = true; roof.add(m); });
  const tri = new THREE.Shape([new THREE.Vector2(-B/2 + .3, 0), new THREE.Vector2(B/2 - .3, 0), new THREE.Vector2(0, rise - .2)]);
  const gm = new THREE.MeshStandardMaterial({color:0xd9cdb8, roughness:.9, side:THREE.DoubleSide});
  [-1, 1].forEach(k => { const m = new THREE.Mesh(new THREE.ShapeGeometry(tri), gm);
    m.rotation.y = Math.PI/2; m.position.set(k*(L/2 - .3), 0, 0); roof.add(m); });
  roof.position.set(cx, maxH, cz); if (!along) roof.rotation.y = Math.PI/2;
})();

const hoverables = [], walls = [], ceilings = [], labs = [];
const T = 0.08;  // толщина стены
function mat(color, opacity=1){
  return new THREE.MeshStandardMaterial({color, roughness:.85, metalness:0, transparent:true, opacity,
                                         emissive:0x3fd6b5, emissiveIntensity:0});
}
// ---------- мебель: по типу помещения, чтобы комнату было легко узнать ----------
const C = {wood:0xb07a4f, oak:0xd8b98c, fabric:0x5b7c99, white:0xf4f4f2, dark:0x2d3035, steel:0x9aa3a8,
           green:0x3f8f4f, pot:0xb5643c, linen:0xefe9df, accent:0xc0574b, glass:0xbfe3f0, water:0x8fcfe6};
function bx(p, w, h, d, color, x, y, z){
  const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), new THREE.MeshStandardMaterial({color, roughness:.8}));
  m.position.set(x, y, z); m.castShadow = true; m.receiveShadow = true; p.add(m); return m;
}
function cy(p, rt, rb, h, color, x, y, z){
  const m = new THREE.Mesh(new THREE.CylinderGeometry(rt, rb, h, 20), new THREE.MeshStandardMaterial({color, roughness:.7}));
  m.position.set(x, y, z); m.castShadow = true; p.add(m); return m;
}
// каждая вещь стоит спиной к стене: x от −w/2 до w/2, z от 0 (стена) вглубь комнаты
const F = {
  bed(p, w){
    const bw = w >= 2.6 ? Math.min(1.6, w - 1.0) : w;
    bx(p, bw, .32, 2.0, C.wood, 0, .16, 1.0); bx(p, bw - .06, .2, 1.92, C.linen, 0, .42, 1.02);
    bx(p, bw, .95, .07, C.wood, 0, .475, .035);
    [-1, 1].forEach(k => bx(p, bw/2 - .12, .1, .36, C.white, k*bw/4, .57, .3));
    bx(p, bw - .02, .06, 1.25, C.accent, 0, .55, 1.35);
    if (w >= 2.6) [-1, 1].forEach(k => { const x = k*(bw/2 + .27);
      bx(p, .45, .5, .4, C.oak, x, .25, .2); cy(p, .07, .1, .28, C.linen, x, .64, .2); });
  },
  single(p, w){ F.bed(p, Math.min(w, .95)); },
  wardrobe(p, w){
    bx(p, w, 2.1, .6, C.oak, 0, 1.05, .3);
    const n = Math.max(2, Math.round(w/.5));
    for (let i = 1; i < n; i++) bx(p, .012, 1.95, .01, C.dark, -w/2 + i*w/n, 1.05, .605);
  },
  sofa(p, w){
    bx(p, w, .42, .9, C.fabric, 0, .21, .45); bx(p, w, .48, .22, C.fabric, 0, .64, .11);
    [-1, 1].forEach(k => bx(p, .18, .62, .9, C.fabric, k*(w/2 - .09), .31, .45));
    const n = Math.max(2, Math.round((w - .36)/.7));
    for (let i = 0; i < n; i++) bx(p, (w - .4)/n - .03, .12, .62, 0x6f90ad, -w/2 + .2 + (i + .5)*(w - .4)/n, .48, .52);
  },
  tv(p, w){
    bx(p, w, .45, .42, C.dark, 0, .225, .21);
    bx(p, Math.min(w*.8, 1.45), .78, .05, 0x111316, 0, 1.0, .12);
  },
  shelf(p, w, d){
    d = d || .35;
    [-1, 1].forEach(k => bx(p, .03, 1.8, d, C.wood, k*(w/2 - .015), .9, d/2));
    for (let i = 0; i < 5; i++) bx(p, w, .025, d, C.wood, 0, .02 + i*.44, d/2);
    for (let i = 0; i < 4; i++) bx(p, w*.5, .26, d*.7, [C.accent, C.fabric, C.green, C.oak][i], (i%2 ? .1 : -.1)*w, .17 + i*.44, d/2);
  },
  plant(p){ cy(p, .17, .13, .32, C.pot, 0, .16, .22);
    const m = new THREE.Mesh(new THREE.SphereGeometry(.3, 16, 12), new THREE.MeshStandardMaterial({color:C.green, roughness:.9}));
    m.position.set(0, .66, .22); m.scale.y = 1.3; m.castShadow = true; p.add(m); },
  kitchen(p, w){
    bx(p, w, .85, .6, C.white, 0, .425, .3); bx(p, w, .04, .63, 0x5b6166, 0, .87, .315);
    bx(p, w, .7, .35, C.white, 0, 1.8, .175);
    for (let i = 1; i < Math.round(w/.6); i++) { bx(p, .01, .78, .01, C.steel, -w/2 + i*w/Math.round(w/.6), .42, .605);
      bx(p, .01, .66, .01, C.steel, -w/2 + i*w/Math.round(w/.6), 1.8, .355); }
    const hx = w > 1.6 ? w*.22 : 0;
    bx(p, .58, .012, .52, 0x111316, hx, .897, .32);                       // варочная панель
    [[-.13, -.12], [.13, -.12], [-.13, .12], [.13, .12]].forEach(([a, b]) => cy(p, .08, .08, .006, 0x444a50, hx + a, .905, .32 + b));
    if (w > 1.6) { bx(p, .5, .02, .4, C.steel, -w*.25, .895, .3); cy(p, .015, .015, .3, C.steel, -w*.25, 1.04, .08); }
    bx(p, .6, .35, .3, C.steel, hx, 1.32, .18);                            // вытяжка
  },
  fridge(p, w){ bx(p, w, 1.95, .66, 0xdfe3e6, 0, .975, .33); bx(p, w - .02, .01, .01, C.steel, 0, 1.3, .665);
    bx(p, .03, .5, .03, C.steel, w/2 - .08, 1.55, .68); bx(p, .03, .4, .03, C.steel, w/2 - .08, .9, .68); },
  bath(p, w){ bx(p, w, .56, .75, C.white, 0, .28, .375); bx(p, w - .14, .02, .6, C.water, 0, .5, .375);
    cy(p, .02, .02, .25, C.steel, -w/2 + .2, .68, .06); },
  vanity(p, w){ bx(p, w, .82, .46, C.white, 0, .41, .23); bx(p, w*.6, .04, .3, C.glass, 0, .84, .24);
    bx(p, w*.8, .7, .02, C.glass, 0, 1.45, .012); cy(p, .015, .015, .18, C.steel, 0, .95, .06); },
  toilet(p){ bx(p, .38, .38, .17, C.white, 0, .55, .085); cy(p, .19, .15, .4, C.white, 0, .2, .42);
    cy(p, .2, .2, .03, C.white, 0, .415, .42); },
  washer(p, w){ bx(p, w, .85, .56, C.white, 0, .425, .28);
    const d = cy(p, .19, .19, .03, 0x7d8b96, 0, .45, .565); d.rotation.x = Math.PI/2; },
  bench(p, w){ bx(p, w, .06, .38, C.oak, 0, .45, .19); bx(p, w, .3, .34, C.wood, 0, .17, .19);
    [-.25, .05, .3].forEach(x => bx(p, .22, .08, .28, [C.dark, C.accent, C.fabric][Math.abs(Math.round(x*10))%3], x*w, .04, .2)); },
  coat(p){ cy(p, .025, .025, 1.75, C.dark, 0, .875, .2); cy(p, .2, .22, .03, C.dark, 0, .015, .2);
    [0, 1, 2, 3].forEach(i => { const a = i*Math.PI/2, m = bx(p, .25, .02, .02, C.dark, Math.cos(a)*.1, 1.7, .2 + Math.sin(a)*.1);
      m.rotation.y = -a; }); bx(p, .32, .6, .12, C.accent, .12, 1.3, .25); },
  desk(p, w){ bx(p, w, .04, .65, C.oak, 0, .74, .325);
    [[-1, 1], [1, 1], [-1, 0], [1, 0]].forEach(([a, b]) => bx(p, .04, .72, .04, C.dark, a*(w/2 - .04), .36, b ? .6 : .05));
    bx(p, .55, .34, .03, 0x111316, 0, 1.0, .15); bx(p, .45, .04, .5, C.dark, 0, .45, .95);
    bx(p, .45, .5, .05, C.dark, 0, .72, 1.19); },
  bistro(p, w){ cy(p, .35, .35, .03, C.oak, 0, .72, .38); cy(p, .03, .03, .7, C.dark, 0, .36, .38);
    [-1, 1].forEach(k => { bx(p, .4, .04, .4, C.fabric, k*(w/2 - .2), .45, .4); bx(p, .4, .4, .04, C.fabric, k*(w/2 - .2), .65, k > 0 ? .6 : .2); }); },
};
// мебель посередине комнаты
const MID = {
  coffee(p, r){ bx(p, 1.0, .05, .55, C.oak, 0, .42, 0); [[-1, -1], [1, -1], [-1, 1], [1, 1]].forEach(([a, b]) =>
      bx(p, .04, .4, .04, C.dark, a*.45, .2, b*.22));
    rug(p, Math.min(2.2, r.l*.5), Math.min(1.6, r.w*.45)); return [1.0, .55]; },
  dining(p){ bx(p, 1.2, .04, .8, C.oak, 0, .74, 0);
    [[-1, -1], [1, -1], [-1, 1], [1, 1]].forEach(([a, b]) => bx(p, .05, .72, .05, C.wood, a*.55, .36, b*.35));
    [[-.3, -.62, 0], [.3, -.62, 0], [-.3, .62, Math.PI], [.3, .62, Math.PI]].forEach(([x, z, ry]) => {
      const c = new THREE.Group(); c.position.set(x, 0, z); c.rotation.y = ry; p.add(c);
      bx(c, .42, .04, .42, C.wood, 0, .45, 0); bx(c, .42, .45, .04, C.wood, 0, .68, -.19);
      [[-1, -1], [1, -1], [-1, 1], [1, 1]].forEach(([a, b]) => bx(c, .03, .44, .03, C.wood, a*.18, .22, b*.18)); });
    return [1.2, 2.0]; },
  rug(p, r){ rug(p, Math.min(2.4, r.l*.55), Math.min(1.7, r.w*.45)); return [0, 0]; },
};
function rug(p, a, b){ const m = new THREE.Mesh(new THREE.BoxGeometry(a, .012, b),
    new THREE.MeshStandardMaterial({color:0x9a6f6a, roughness:1})); m.position.set(0, .006, 0); m.receiveShadow = true; p.add(m); }

const LIV = [{f:'sofa', w:2.3, min:1.5, d:.9}, {f:'tv', w:1.8, min:1.0, d:.45, tall:1, opp:1},
             {f:'shelf', w:1.0, min:.6, d:.35, tall:1}, {f:'plant', w:.5, min:.5, d:.45, tall:1}];
const PLANS = {
  living: LIV, room: LIV,
  bedroom: [{f:'bed', w:2.7, min:1.4, d:2.05}, {f:'wardrobe', w:1.8, min:.9, d:.6, tall:1}, {f:'plant', w:.5, min:.5, d:.45, tall:1}],
  kids: [{f:'single', w:.95, min:.95, d:2.05}, {f:'desk', w:1.2, min:.9, d:1.25}, {f:'shelf', w:.9, min:.6, d:.35, tall:1}],
  kitchen: [{f:'kitchen', w:3.2, min:1.2, d:.63, tall:1}, {f:'fridge', w:.7, min:.7, d:.7, tall:1}],
  bath: [{f:'bath', w:1.7, min:1.5, d:.75}, {f:'vanity', w:.7, min:.5, d:.48, tall:1}, {f:'toilet', w:.5, min:.5, d:.65},
         {f:'washer', w:.6, min:.6, d:.6}],
  toilet: [{f:'toilet', w:.5, min:.5, d:.65}, {f:'vanity', w:.5, min:.45, d:.48, tall:1}],
  hall: [{f:'wardrobe', w:1.6, min:.8, d:.6, tall:1}, {f:'bench', w:1.0, min:.6, d:.4}, {f:'coat', w:.5, min:.5, d:.45, tall:1}],
  office: [{f:'desk', w:1.4, min:1.0, d:1.25}, {f:'shelf', w:1.2, min:.6, d:.35, tall:1}, {f:'plant', w:.5, min:.5, d:.45, tall:1}],
  balcony: [{f:'bistro', w:1.0, min:.9, d:.75}, {f:'plant', w:.5, min:.5, d:.45, tall:1}, {f:'plant', w:.5, min:.5, d:.45, tall:1}],
  storage: [{f:'shelf', w:1.2, min:.6, d:.45, tall:1}, {f:'shelf', w:1.2, min:.6, d:.45, tall:1}],
};
const CENTER = {living:'coffee', room:'coffee', kitchen:'dining', bedroom:'rug', kids:'rug'};

// стороны: 0 юг (z=0), 1 восток (x=l), 2 север (z=w), 3 запад (x=0); t — расстояние вдоль стены, как у проёмов
function sideLen(r, s){ return s % 2 ? r.w : r.l; }
function toWorld(r, s, t){ return s === 0 ? r.x + t : s === 2 ? r.x + r.l - t : s === 1 ? r.z + t : r.z + r.w - t; }
function lineOf(r, s){ return s === 0 ? ['x', r.z] : s === 2 ? ['x', r.z + r.w] : s === 1 ? ['z', r.x + r.l] : ['z', r.x]; }
function rectOn(r, s, t0, t1, d){   // прямоугольник у стены в координатах помещения: [x0, x1, z0, z1]
  if (s === 0) return [t0, t1, T, T + d];
  if (s === 2) return [r.l - t1, r.l - t0, r.w - T - d, r.w - T];
  if (s === 1) return [r.l - T - d, r.l - T, t0, t1];
  return [T, T + d, r.w - t1, r.w - t0];
}
const DOORS = [];
DATA.rooms.forEach(r => r.openings.filter(o => o.kind !== 'window').forEach(o => {
  const [ax, c] = lineOf(r, o.side), a = toWorld(r, o.side, o.offset), b = toWorld(r, o.side, o.offset + o.w);
  DOORS.push({ax, c, lo:Math.min(a, b), hi:Math.max(a, b)}); }));
function blockers(r){   // где мебель ставить нельзя: перед дверями (свои и соседей) и под окнами для высоких вещей
  const all = [], tall = [];
  for (let s = 0; s < 4; s++) {
    const [ax, c] = lineOf(r, s), L = sideLen(r, s);
    DOORS.forEach(d => { if (d.ax !== ax || Math.abs(d.c - c) > .3) return;
      const toT = v => s === 0 ? v - r.x : s === 2 ? r.x + r.l - v : s === 1 ? v - r.z : r.z + r.w - v;
      const a = toT(d.lo), b = toT(d.hi), lo = Math.min(a, b) - .15, hi = Math.max(a, b) + .15;
      if (hi > 0 && lo < L) all.push(rectOn(r, s, lo, hi, .6)); });
    r.openings.filter(o => o.kind === 'window' && o.side === s)
      .forEach(o => tall.push(rectOn(r, s, o.offset - .05, o.offset + o.w + .05, .5)));
  }
  return {all, tall};
}
const hitR = (a, b) => a[0] < b[1] - 1e-6 && b[0] < a[1] - 1e-6 && a[2] < b[3] - 1e-6 && b[2] < a[3] - 1e-6;
function furnish(r, g){
  const plan = PLANS[r.kind]; if (!plan) return;
  const blk = blockers(r), used = [];
  const free = (rc, tall) => rc[0] >= T - 1e-6 && rc[1] <= r.l - T + 1e-6 && rc[2] >= T - 1e-6 && rc[3] <= r.w - T + 1e-6
    && !blk.all.some(b => hitR(rc, b)) && !(tall && blk.tall.some(b => hitR(rc, b))) && !used.some(b => hitR(rc, b));
  const fg = new THREE.Group(); fg.userData.furniture = true; g.add(fg);
  let prev = null;
  plan.forEach(it => {
    let sides = [0, 1, 2, 3].sort((a, b) => sideLen(r, b) - sideLen(r, a));
    if (it.opp && prev !== null) sides = [(prev + 2) % 4, ...sides.filter(s => s !== (prev + 2) % 4)];
    for (const s of sides) {
      const L = sideLen(r, s), across = sideLen(r, s + 1);
      if (it.d > across - 2*T - .45) continue;   // вещь не должна перегораживать комнату
      for (let w = Math.min(it.w, L - 2*T); w >= it.min - 1e-6; w -= .2) {
        const c0 = L/2, steps = Math.ceil(L/.1);
        for (let k = 0; k <= steps; k++) {
          const t0 = c0 + (k % 2 ? 1 : -1)*Math.ceil(k/2)*.1 - w/2, rc = rectOn(r, s, t0, t0 + w, it.d);
          if (!free(rc, it.tall)) continue;
          used.push(rc);
          const p = new THREE.Group(), tc = t0 + w/2;
          if (s === 0) { p.position.set(tc, .05, T); }
          if (s === 2) { p.position.set(r.l - tc, .05, r.w - T); p.rotation.y = Math.PI; }
          if (s === 1) { p.position.set(r.l - T, .05, tc); p.rotation.y = -Math.PI/2; }
          if (s === 3) { p.position.set(T, .05, r.w - tc); p.rotation.y = Math.PI/2; }
          F[it.f](p, w, it.d); fg.add(p); prev = s;
          return;
        }
      }
    }
  });
  const mid = CENTER[r.kind];
  if (mid && Math.min(r.l, r.w) >= 2.4) {
    const p = new THREE.Group(); p.position.set(r.l/2, .05, r.w/2);
    const [a, b] = MID[mid](p, r), rc = [r.l/2 - a/2 - .3, r.l/2 + a/2 + .3, r.w/2 - b/2 - .3, r.w/2 + b/2 + .3];
    if (!a || free(rc, false)) fg.add(p);
  }
  return fg;
}
const furniture = [];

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
    if (w.shared) return;  // общую стену коридора уже рисует соседнее помещение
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
      // проём чуть толще стены и сдвинут наружу: виден и сквозь общую стену с соседом
      const om = new THREE.Mesh(new THREE.BoxGeometry(o.w, o.h, T*2.6),
        mat(isWin ? 0x7cc7ff : (o.kind === 'entrance_door' ? 0x5a3b28 : 0x8a5a3c), isWin ? .7 : 1));
      om.position.set(o.offset + o.w/2, o.sill + o.h/2, -T*0.6);
      om.userData = {tip:o.tip, base: isWin ? .7 : 1};
      wg.add(om); hoverables.push(om); walls[walls.length-1].ops.push(om);
    });
  });
  const fg = furnish(r, g); if (fg) furniture.push(fg);
  // подпись
  const d = document.createElement('div'); d.className = 'lab'; d.textContent = r.label;
  const lab = new CSS2DObject(d); lab.position.set(r.l/2, Math.min(r.h, 2.2) + 0.25, r.w/2); g.add(lab);
  labs.push(lab);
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
let low = false, ceilOn = false, roofOn = false, furnOn = true;
const bRoof = document.getElementById('bRoof'), bFurn = document.getElementById('bFurn');
bRoof.onclick = () => { roofOn = !roofOn; bRoof.classList.toggle('on', roofOn); roof.visible = roofOn;
  labs.forEach(l => l.visible = !roofOn); };
bFurn.onclick = () => { furnOn = !furnOn; bFurn.classList.toggle('on', furnOn); furniture.forEach(f => f.visible = furnOn); };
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
    const front = !roofOn && w.normal.dot(dir) > 0.25 && camera.position.y < span*1.6 + maxH;
    const op = front ? 0.12 : (roofOn ? 1 : w.mesh.userData.base);  // под крышей дом снаружи непрозрачный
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
