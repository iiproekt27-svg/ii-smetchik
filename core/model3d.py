"""3D-модель объекта по данным пользователя: помещения, отделка, проёмы, объёмы и стоимость по поверхностям.

Если у помещений задано положение на плане (X, Y — из DXF, техпаспорта или режима «Планировка» на самой
модели), они стоят как на плане. Иначе планировка схематичная: помещения собираются в один дом вплотную друг
к другу — жилые и мокрые комнаты двумя рядами, прихожая или коридор между ними. Размеры, площади и проёмы —
точные, из тех же формул, что и ведомость. По названию помещения (кухня, спальня, санузел…) в нём
расставляется условная мебель, чтобы комнату было легко узнать. Сцена рисуется в браузере библиотекой three.js.

Щелчок по поверхности открывает окно выбора: отделка с ценой для этого помещения, работы (стяжка,
гидроизоляция, штукатурка) и куда перейти после подтверждения. Выбор возвращается в приложение через
двусторонний компонент Streamlit (core/components/model3d).
"""
from __future__ import annotations

import html
import json
import math
from typing import Dict, List, Optional

from pathlib import Path
from urllib.parse import quote

import pandas as pd

from .models import CEILING_LABELS, FLOOR_LABELS, WALL_LABELS, ObjectSpec
from .quantities import CEILING_CODES, FLOOR_CODE, WALL_CODES, build_quantities, room_geometry
from .rates import first_url, material_query

GAP = 0.0  # помещения стоят вплотную: соседние стены образуют общую перегородку
SIDES = ["юг", "восток", "север", "запад"]
OPEN_NAMES = {"door": "Дверь межкомнатная", "entrance_door": "Дверь входная", "window": "Окно"}
OPEN_CODES = {"OPN-01": "door", "OPN-02": "door", "OPN-03": "entrance_door", "OPN-04": "window", "OPN-05": "window"}
THREE = "https://cdn.jsdelivr.net/npm/three@0.160.0"
COMPONENT_DIR = Path(__file__).resolve().parent / "components" / "model3d"
NEAR = 0.35      # помещения ближе этого (толщина стены на плане) считаются соседями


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


def _manual_layout(items: List[tuple], given: List[Optional[tuple]]) -> List[dict]:
    """Помещения с заданным положением — как на плане; остальные — условным домом справа от них.
    Наружные стены — те, к которым не примыкает соседнее помещение; внутренняя (к ней идут двери) —
    общая с прихожей/коридором, а если такой нет — самая длинная общая."""
    out: List[dict] = [{} for _ in items]
    rest = [i for i, g in enumerate(given) if g is None]
    for i, g in enumerate(given):
        if g is not None:
            out[i] = {"x": g[0], "z": g[1]}
    if rest:
        right = max((out[i]["x"] + items[i][1] for i in range(len(items)) if given[i] is not None), default=0.0)
        top = min((out[i]["z"] for i in range(len(items)) if given[i] is not None), default=0.0)
        for i, p in zip(rest, _house_layout([items[i] for i in rest])):
            out[i] = {"x": p["x"] + right + 1.0, "z": p["z"] + top}
    rects = [(o["x"], o["z"], it[1], it[2]) for o, it in zip(out, items)]
    for i, (x, z, a, b) in enumerate(rects):
        touch = {s: [] for s in range(4)}
        for j, (x2, z2, a2, b2) in enumerate(rects):
            if j == i:
                continue
            ox = min(x + a, x2 + a2) - max(x, x2)
            oz = min(z + b, z2 + b2) - max(z, z2)
            if ox > NEAR and abs(z - (z2 + b2)) <= NEAR:
                touch[0].append((ox, j))
            if ox > NEAR and abs(z + b - z2) <= NEAR:
                touch[2].append((ox, j))
            if oz > NEAR and abs(x + a - x2) <= NEAR:
                touch[1].append((oz, j))
            if oz > NEAR and abs(x - (x2 + a2)) <= NEAR:
                touch[3].append((oz, j))
        best = lambda pool: max(pool, key=lambda s: sum(o for o, _ in touch[s]), default=None)
        hall_sides = [s for s in range(4) if any(items[j][0] == "hall" for _, j in touch[s])]
        inner = best(hall_sides) if hall_sides else best([s for s in range(4) if touch[s]])
        out[i].update(inner=inner, outer={s for s in range(4) if not touch[s]}, shared=set())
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

    manual = any(r.x is not None and r.y is not None for r in spec.rooms)
    drawn, skipped = [], []
    for r in spec.rooms:
        area, per, formula, _ = room_geometry(r)
        if area <= 0:
            skipped.append(r.name)
            continue
        if r.length and r.width:  # на плане длина идёт по горизонтали, ширина — по вертикали
            a, b = (r.length, r.width) if manual else (max(r.length, r.width), min(r.length, r.width))
        else:  # только площадь: квадрат той же площади
            a = b = math.sqrt(area)
        drawn.append((r, area, per, formula, a, b))

    kinds = [room_kind(r.name, r.wet) for r, *_ in drawn]
    items = [(k, a, b) for k, (*_, a, b) in zip(kinds, drawn)]
    if manual:
        positions = _manual_layout(items, [(r.x, r.y) if r.x is not None and r.y is not None else None
                                           for r, *_ in drawn])
    else:
        positions = _house_layout(items)
    picks = _Picks(spec, rates)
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
                                                                              "Прямые затраты (доля проёма):"),
                             "pick": picks.opening(o["kind"], o["w"], o["real_h"])})
        rooms_out.append({"name": r.name, "x": round(x, 3), "z": round(z, 3), "l": round(a, 3), "w": round(b, 3),
                          "h": h, "floor": r.floor_finish, "wall": r.wall_finish, "ceiling": r.ceiling_finish,
                          "wet": r.wet, "kind": rkind,
                          "outer": sorted(pos["outer"]), "label": f"{r.name} · {area:.1f} м²", "floor_tip": floor_tip,
                          "ceiling_tip": ceil_tip, "walls": walls, "openings": open_out,
                          "pick": picks.room(r, area)})
    return {"rooms": rooms_out, "skipped": skipped, "manual": manual}


def _num(v: float) -> str:
    """2.236 -> «2.24», 5.0 -> «5»."""
    return f"{v:.2f}".rstrip("0").rstrip(".")


def _money(v) -> str:
    return f"{v:,.0f} ₸".replace(",", " ")


def kaspi_url(query: str) -> str:
    return "https://kaspi.kz/shop/search/?text=" + quote(query)


class _Picks:
    """Варианты для окна выбора: отделка с ценой для конкретного помещения, работы-флажки и ссылки."""

    FIELDS = {"floor": ("floor_finish", FLOOR_LABELS, FLOOR_CODE, "FLR", "Покрытие пола"),
              "walls": ("wall_finish", WALL_LABELS, {k: v[-1] for k, v in WALL_CODES.items()}, "WAL",
                        "Отделка стен"),
              "ceiling": ("ceiling_finish", CEILING_LABELS, {k: v[-1] for k, v in CEILING_CODES.items()}, "CEI",
                          "Отделка потолка")}
    FLAGS = {"floor": [("screed", "Стяжка пола"), ("wet", "Гидроизоляция (мокрая зона)")],
             "walls": [("plaster_walls", "Штукатурка стен по маякам")], "ceiling": []}
    TITLES = {"floor": "пол", "walls": "стены", "ceiling": "потолок"}

    def __init__(self, spec: ObjectSpec, rates: pd.DataFrame):
        self.spec, self.rates = spec, rates
        self.price = (rates["price_work"] + rates["price_material"]).to_dict()

    def _links(self, code: Optional[str]) -> dict:
        if not code or code not in self.rates.index:
            return {"rate": None, "kaspi": None, "source": None}
        row = self.rates.loc[code]
        has_mat = float(row["price_material"]) > 0 and "оценка" not in str(row["source_material"])
        return {"rate": code, "kaspi": kaspi_url(material_query(row)) if has_mat else None,
                "source": first_url(row["source_work"]) or first_url(row["source_material"])}

    def _cost(self, room, prefix: str, **change) -> float:
        """Прямые затраты на поверхность помещения при изменённых полях (проёмы помещения учитываются)."""
        r = room.model_copy(update=change)
        key = room.name.strip().lower()
        one = self.spec.model_copy(update={"rooms": [r], "partitions": [], "extra_works": [],
                                           "openings": [o for o in self.spec.openings
                                                        if o.room and o.room.strip().lower() == key]})
        lines, _ = build_quantities(one, None)
        return sum(ln.quantity * self.price.get(ln.rate_code, 0.0) for ln in lines
                   if ln.rate_code.startswith(prefix) and ln.room == room.name)

    def room(self, room, area: float) -> dict:
        out = {}
        for surf, (field, labels, codes, prefix, title) in self.FIELDS.items():
            cur = getattr(room, field)
            choices = []
            for value, label in labels.items():
                c = {"value": value, "label": label, "current": value == cur,
                     "cost": round(self._cost(room, prefix, **{field: value}))}
                c.update(self._links(codes.get(value)))
                choices.append(c)
            flags = []
            for key, label in self.FLAGS[surf]:
                on = bool(getattr(room, key))
                delta = self._cost(room, prefix, **{key: True}) - self._cost(room, prefix, **{key: False})
                flags.append({"key": key, "label": label, "on": on, "cost": round(delta)})
            info = f"Площадь пола {area:.2f} м² · сейчас: {labels[cur]}"
            out[surf] = {"surf": surf, "field": field, "title": self.TITLES[surf], "choice_title": title,
                         "info": info, "choices": choices, "flags": flags, **self._links(codes.get(cur))}
        return out

    def opening(self, kind: str, w: float, h: float) -> dict:
        code = {"door": "OPN-02", "entrance_door": "OPN-03", "window": "OPN-04"}[kind]
        return {"surf": "opening", "title": OPEN_NAMES[kind].lower(), "info": f"Размер {w:g} × {h:g} м",
                "choices": [], "flags": [], **self._links(code)}


def render_html(data: dict, height: int = 620) -> str:
    """Самостоятельная HTML-страница сцены (без связи с приложением): для проверки и выгрузки."""
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    page = (COMPONENT_DIR / "index.html").read_text(encoding="utf-8")
    return page.replace("/*__DATA__*/null", payload).replace("var(--h,620px)", f"var(--h,{height}px)")


_component = None


def model_view(data: dict, height: int = 620, key: str = "model3d", on_change=None):
    """Сцена как двусторонний компонент: возвращает последнее действие пользователя (выбор или планировку)."""
    global _component
    if _component is None:
        import streamlit.components.v1 as components
        _component = components.declare_component("model3d", path=str(COMPONENT_DIR))
    return _component(data=data, height=height, key=key, default=None, on_change=on_change)
