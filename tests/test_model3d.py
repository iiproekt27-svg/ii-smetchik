"""3D-модель: раскладка без наложений, площади стен совпадают с ведомостью, страница собирается."""
import re

from core import calculate, load_rates
from core.model3d import GAP, render_html, scene_data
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
            apart = (a["x"] + a["l"] + GAP / 2 <= b["x"] or b["x"] + b["l"] + GAP / 2 <= a["x"]
                     or a["z"] + a["w"] + GAP / 2 <= b["z"] or b["z"] + b["w"] + GAP / 2 <= a["z"])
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
