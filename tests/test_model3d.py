"""3D-модель: дом без наложений и разрывов, площади стен совпадают с ведомостью, страница собирается."""
import re

from core import calculate, load_rates
from core.model3d import GAP, render_html, room_kind, scene_data
from core.models import ObjectSpec, Opening, Room
from tests.test_core import sample_spec

RATES = load_rates()


def build(spec):
    qty_df, est, _ = calculate(spec, RATES)
    return scene_data(spec, qty_df, RATES, est.rooms), qty_df


def test_rooms_do_not_overlap():
    spec = ObjectSpec(rooms=[Room(name=f"П{i}", length=2 + i % 3, width=1.5 + i % 2) for i in range(7)]
                      + [Room(name="Только площадь", area=9)])
    data, _ = build(spec)
    rs = data["rooms"]
    assert len(rs) == 8
    for i, a in enumerate(rs):
        for b in rs[i + 1:]:
            e = 1e-6
            apart = (a["x"] + a["l"] + GAP <= b["x"] + e or b["x"] + b["l"] + GAP <= a["x"] + e
                     or a["z"] + a["w"] + GAP <= b["z"] + e or b["z"] + b["w"] + GAP <= a["z"] + e)
            assert apart, (a["name"], b["name"])
    sq = next(r for r in rs if r["name"] == "Только площадь")
    assert sq["l"] == sq["w"] == 3.0


def test_wall_areas_match_quantities():
    data, qty_df = build(sample_spec())
    room = data["rooms"][0]
    name = room["name"]
    net = sum(float(re.search(r"этой стены: <b>([\d.]+) м²", w["tip"]).group(1)) for w in room["walls"])
    wal = qty_df[(qty_df.rate_code == "WAL-04") & (qty_df.room == name)].quantity.sum()
    assert round(net, 2) == round(wal, 2)  # 48.6 − дверь 1.89 − окно 2.25
    assert {o["kind"] for o in room["openings"]} == {"door", "window"}
    win = next(o for o in room["openings"] if o["kind"] == "window")
    assert "откос" in win["tip"] and "межкомнатн" not in win["tip"].lower()  # только работы по окнам
    assert "20.00 м²" in room["floor_tip"] and "ламинат" in room["floor_tip"]
    assert "с накладными и НДС" in room["floor_tip"]


def test_rooms_without_size_are_skipped_and_html_is_safe():
    spec = ObjectSpec(rooms=[Room(name="<b>Зал</b>", length=4, width=3), Room(name="Кладовка")],
                      openings=[Opening(kind="window", width=1.2, height=1.4, room="<b>Зал</b>")])
    data, _ = build(spec)
    assert data["skipped"] == ["Кладовка"]
    page = render_html(data)
    assert "three@0.160.0" in page and "__DATA__" not in page
    assert "<b>Зал</b> ·" not in data["rooms"][0]["floor_tip"]  # имя экранировано


def _touch(a, b):
    """Помещения касаются стенами (общий отрезок длиннее 0,5 м)."""
    e = 1e-6
    over_x = min(a["x"] + a["l"], b["x"] + b["l"]) - max(a["x"], b["x"])
    over_z = min(a["z"] + a["w"], b["z"] + b["w"]) - max(a["z"], b["z"])
    side_x = abs(a["x"] + a["l"] - b["x"]) < e or abs(b["x"] + b["l"] - a["x"]) < e
    side_z = abs(a["z"] + a["w"] - b["z"]) < e or abs(b["z"] + b["w"] - a["z"]) < e
    return (side_x and over_z > 0.5) or (side_z and over_x > 0.5)


def test_rooms_form_one_house_around_hall():
    spec = ObjectSpec(rooms=[Room(name="Прихожая", length=5, width=1.5), Room(name="Кухня", length=3.5, width=3),
                             Room(name="Спальня", length=4, width=3.2), Room(name="Гостиная", length=5, width=4),
                             Room(name="Санузел", length=2.2, width=1.8, wet=True)],
                      openings=[Opening(kind="entrance_door", width=0.9, height=2.1, room="Прихожая"),
                                Opening(kind="window", width=1.4, height=1.5, room="Кухня"),
                                Opening(kind="door", width=0.8, height=2.1, room="Кухня")])
    data, _ = build(spec)
    rs = {r["name"]: r for r in data["rooms"]}
    hall = rs["Прихожая"]
    for r in rs.values():  # каждое помещение примыкает к коридору
        if r is not hall:
            assert _touch(r, hall), r["name"]
    assert {w["side"] for w in hall["walls"] if w["shared"]} == {0, 2}  # длинные стены коридора — общие
    assert next(o for o in hall["openings"])["side"] in (1, 3)  # входная дверь в торце
    kitchen = rs["Кухня"]
    win = next(o for o in kitchen["openings"] if o["kind"] == "window")
    door = next(o for o in kitchen["openings"] if o["kind"] == "door")
    assert win["side"] in kitchen["outer"] and door["side"] not in kitchen["outer"]
    assert {r["kind"] for r in rs.values()} == {"hall", "kitchen", "bedroom", "living", "bath"}


def test_room_kind_by_name():
    assert room_kind("Кухня-столовая") == "kitchen"
    assert room_kind("Совмещённый санузел") == "bath"
    assert room_kind("Детская спальня") == "kids"
    assert room_kind("Зал") == "living"
    assert room_kind("Помещение 3", wet=True) == "bath"
    assert room_kind("Комната 2") == "room"
