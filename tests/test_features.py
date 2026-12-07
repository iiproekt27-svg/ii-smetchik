"""Сохранение при обновлении страницы, история, справочник расценок, техпаспорт и окно выбора на 3D-модели."""
import time
from pathlib import Path

from streamlit.testing.v1 import AppTest

from core import calculate, load_rates, storage
from core.dxf_reader import read_dxf
from core.home import TAB_3D, TAB_ESTIMATE, TAB_HISTORY
from core.model3d import COMPONENT_DIR, render_html, scene_data
from core.models import ObjectSpec, Opening, Room
from core.passport import parse_explication
from core.rates import apply_overrides, checked_on, first_url, source_note
from core.rates_page import table
from tests.test_core import sample_spec
from core.validation import autofill


def filled(rooms):
    """Помещения, как их показывает вкладка «Объект»: площадь и периметр дописаны по длине и ширине."""
    return autofill(rooms, rooms)[0]

ROOT = Path(__file__).resolve().parent.parent
APP = str(ROOT / "app.py")
RATES = load_rates()


def app(sid=None):
    at = AppTest.from_file(APP, default_timeout=60)
    if sid:
        at.query_params["sid"] = sid
    return at


# ---------------------------------------------------------------- хранилище
def test_storage_sessions_and_history(monkeypatch):
    storage.save_session("abc", {"page": "app"})
    assert storage.load_session("abc") == {"page": "app"}
    assert storage.load_session("nope") is None
    monkeypatch.setattr(storage, "SESSION_TTL", -1)
    assert storage.load_session("abc") is None          # просроченный сеанс не восстанавливается
    monkeypatch.setattr(storage, "HISTORY_LIMIT", 3)
    ids = [storage.add_history("u", f"шаг {i}", "Объект", 100.0 * i, 1, 10.0, "{}", {"vat_pct": 16})
           for i in range(5)]
    rows = storage.list_history("u")
    assert [r["action"] for r in rows] == ["шаг 4", "шаг 3", "шаг 2"]   # старые записи вытесняются
    assert rows[0]["params"] == {"vat_pct": 16}
    storage.update_history(ids[-1], "правка", "Объект", 1.0, 2, 3.0, "{}", {})
    assert storage.get_history("u", ids[-1])["action"] == "правка"
    assert storage.get_history("другой", ids[-1]) is None               # чужую историю не видно
    storage.delete_history("u", [ids[-1]])
    assert len(storage.list_history("u")) == 2
    storage.delete_history("u")
    assert storage.list_history("u") == []


# ---------------------------------------------------------------- обновление страницы
def test_refresh_keeps_login_page_tab_and_object():
    at = app()
    at.session_state["auth_user"] = "teacher"
    at.run()
    sid = at.query_params["sid"]
    sid = sid[0] if isinstance(sid, list) else sid
    assert sid
    at.button(key="start").click().run()
    at.text_area(key="desc").input("Кухня 3×4 м").run()
    spec = sample_spec()
    at.session_state["spec"] = spec
    at.session_state["ver"] = 5
    at.session_state["tab"] = TAB_3D
    at.sidebar.number_input(key="p_overhead").set_value(12.0).run()
    assert not at.exception

    again = app(sid)            # новый сеанс браузера с тем же адресом = обновление страницы
    again.run()
    assert not again.exception
    ss = again.session_state
    assert ss["auth_user"] == "teacher" and ss["page"] == "app" and ss["tab"] == TAB_3D
    assert ss["desc"] == "Кухня 3×4 м" and ss["p_overhead"] == 12.0
    assert ss["spec"].rooms == filled(spec.rooms)
    assert not [t for t in again.text_input if t.label == "Пароль"]  # формы входа нет — вход сохранился


def test_logout_forgets_session():
    at = app()
    at.session_state["auth_user"] = "teacher"
    at.run()
    sid = at.query_params["sid"]
    sid = sid[0] if isinstance(sid, list) else sid
    at.button(key="logout_top").click().run()
    assert storage.load_session(sid) is None
    again = app(sid)
    again.run()
    assert [t for t in again.text_input if t.label == "Пароль"]   # снова форма входа


# ---------------------------------------------------------------- история
def test_history_records_versions_and_reopens_them():
    at = app()
    at.session_state["auth_user"] = "teacher"
    at.session_state["spec"] = sample_spec()
    at.session_state["ver"] = 1
    at.run()
    first = storage.list_history("teacher")
    assert len(first) == 1 and first[0]["action"] == "Открыт объект"

    at.sidebar.number_input(key="p_vat").set_value(12.0).run()   # правка параметров — новая версия
    at.sidebar.number_input(key="p_overhead").set_value(15.0).run()  # быстрая правка подряд — склеивается
    rows = storage.list_history("teacher")
    assert len(rows) == 2 and rows[0]["params"]["overhead_pct"] == 15.0
    assert rows[0]["total"] != rows[1]["total"]

    at.session_state["page"] = "app"
    at.session_state["tab"] = TAB_HISTORY
    at.run()
    assert not at.exception
    assert any(b.label == "Сохранить версию" for b in at.button)
    old = ObjectSpec.model_validate_json(rows[-1]["spec"])
    assert old.rooms == filled(sample_spec().rooms) and rows[-1]["params"]["vat_pct"] == 16.0


# ---------------------------------------------------------------- справочник расценок
def test_rates_helpers_and_table():
    row = RATES.loc["FLR-01"]
    assert first_url(row["source_work"]) == "https://proff-remont.kz/ceny/"
    assert "http" not in source_note(row["source_material"])
    # даты в справочнике меняются при еженедельной проверке цен, поэтому дату проверяем на своей строке
    assert checked_on({"source_work": "прайс (21.11.2026)", "source_material": "Kaspi (07.12.2026); (30.11.2026)"}) == "07.12.2026"
    assert checked_on({"source_work": "—", "source_material": "оценка"}) == ""
    assert checked_on(row)
    own = apply_overrides(RATES, {"FLR-04": {"price_work": 2000}, "XXX": {"price_work": 1}})
    assert own.loc["FLR-04", "price_work"] == 2000 and own.loc["FLR-04", "user_price"]
    assert own.loc["FLR-05", "price_work"] == RATES.loc["FLR-05", "price_work"]
    qty, _, _ = calculate(sample_spec(), own)
    df = table(own, qty)
    lam = df[df["Код"] == "FLR-04"].iloc[0]
    assert lam["Цена"] == "изменена вами" and lam["В смете"]
    assert lam["Источник работ"].startswith("https://")
    assert (df["Цена"] == "оценка").sum() == (RATES["note"] == "оценка").sum()


def test_rates_page_search_and_own_prices():
    at = app()
    at.session_state["auth_user"] = "teacher"
    at.session_state["spec"] = sample_spec()
    at.session_state["ver"] = 1
    at.session_state["page"] = "rates"
    at.run()
    assert not at.exception
    at.text_input(key="rates_q").input("ламинат").run()
    assert not at.exception
    _, base, _ = calculate(sample_spec(), RATES)
    at.session_state["rate_overrides"] = {"FLR-04": {"price_material": 10000.0}}
    at.run()
    total = next(m for m in at.metric if m.label == "ВСЕГО по смете").value
    assert total != f"{base.total:,.0f} ₸".replace(",", " ")   # смета пересчитана по своей цене


# ---------------------------------------------------------------- техпаспорт и планировка
def test_explication_parsing():
    rooms, notes = parse_explication("Экспликация\n1  Коридор  6,8  2,70\n2\tЖилая комната\t17,3\t17,3\t2,70\n"
                                     "3 Санузел 2,5×1,8\nБалкон\n")
    names = [r.name for r in rooms]
    assert names == ["1. Коридор", "2. Жилая комната", "3. Санузел", "Балкон"]
    assert rooms[0].area == 6.8 and rooms[0].height == 2.7
    assert rooms[1].area == 17.3 and rooms[1].height == 2.7
    assert (rooms[2].length, rooms[2].width, rooms[2].wet) == (2.5, 1.8, True)
    assert notes and "Балкон" in notes[0]


def test_dxf_rooms_keep_plan_position():
    spec = read_dxf(ROOT / "samples" / "квартира_2к.dxf")
    by = {r.name: r for r in spec.rooms}
    assert (by["Кухня"].x, by["Кухня"].y) == (0.0, 0.0)
    assert by["Гостиная"].length == 5.0 and by["Гостиная"].width == 4.0
    assert by["Гостиная"].area == 20.0                      # площадь из DXF не меняется
    data = scene_data(spec, None, RATES)
    assert data["manual"]
    sc = {r["name"]: r for r in data["rooms"]}
    assert (sc["Спальня"]["x"], sc["Спальня"]["z"]) == (by["Спальня"].x, by["Спальня"].y)


def test_manual_layout_windows_go_outside():
    spec = ObjectSpec(rooms=[Room(name="Коридор", length=4, width=1.5, x=0, y=3),
                             Room(name="Спальня", length=4, width=3, x=0, y=0),
                             Room(name="Кухня", length=3, width=3)],          # без положения — справа
                      openings=[Opening(kind="window", width=1.2, height=1.4, room="Спальня"),
                                Opening(kind="door", width=0.8, height=2.1, room="Спальня")])
    data = scene_data(spec, None, RATES)
    sc = {r["name"]: r for r in data["rooms"]}
    bed = sc["Спальня"]
    door = next(o for o in bed["openings"] if o["kind"] == "door")
    win = next(o for o in bed["openings"] if o["kind"] == "window")
    assert door["side"] == 2                 # к коридору (он ниже на плане)
    assert win["side"] != 2 and win["side"] in bed["outer"]
    assert sc["Кухня"]["x"] >= 4.0           # не наезжает на расставленные помещения


# ---------------------------------------------------------------- окно выбора на 3D-модели
def test_pick_choices_match_estimate():
    spec = sample_spec()
    qty, est, _ = calculate(spec, RATES)
    data = scene_data(spec, qty, RATES, est.rooms)
    room = data["rooms"][0]
    floor = room["pick"]["floor"]
    cur = next(c for c in floor["choices"] if c["current"])
    price = (RATES["price_work"] + RATES["price_material"]).to_dict()
    lines = qty[(qty.room == room["name"]) & qty.rate_code.str.startswith("FLR")]
    assert cur["cost"] == round(sum(q * price[c] for q, c in zip(lines.quantity, lines.rate_code)))
    assert cur["rate"] and cur["kaspi"].startswith("https://kaspi.kz/shop/search/?text=")
    assert {f["key"] for f in floor["flags"]} == {"screed", "wet"}
    assert room["openings"][0]["pick"]["rate"].startswith("OPN-")
    page = render_html(data)
    assert "/*__DATA__*/null" not in page and "openDialog" in page
    assert (COMPONENT_DIR / "index.html").exists()


def _callback_run(spec, event):
    """Вызывает обработчик 3D-модели так, как его вызывает Streamlit: внутри запуска страницы."""
    def script(spec_json, event):
        import streamlit as st
        from core import actions
        from core.models import ObjectSpec
        if "spec" not in st.session_state:
            st.session_state.spec = ObjectSpec.model_validate_json(spec_json)
            st.session_state.ver = 1
            st.session_state.model3d = event
            actions.on_model3d()

    at = AppTest.from_function(script, args=(spec.model_dump_json(), {"nonce": time.time(), **event}),
                               default_timeout=30)
    at.run()
    assert not at.exception
    return at.session_state


def test_model_click_changes_finish_and_navigates():
    spec = sample_spec()
    name = spec.rooms[0].name
    # то, что присылает компонент после «Подтвердить» в окне выбора
    ss = _callback_run(spec, dict(type="apply", room=name, surf="floor", field="floor_finish", value="parquet",
                                  changed=True, flags={"screed": not spec.rooms[0].screed}, goto="estimate",
                                  rate="FLR-07"))
    room = ss["spec"].rooms[0]
    assert room.floor_finish == "parquet" and room.screed != spec.rooms[0].screed
    assert ss["page"] == "app" and ss["tab"] == TAB_ESTIMATE and ss["est_room"] == name
    assert ss["_hist_action"].startswith(f"3D-модель: {name}")
    # неизвестное значение отделки не принимается
    ss = _callback_run(spec, dict(type="apply", room=name, field="floor_finish", value="<script>", changed=True,
                                  goto="rates", rate="FLR-04"))
    assert ss["spec"].rooms[0].floor_finish == spec.rooms[0].floor_finish
    assert ss["page"] == "rates" and ss["rates_q"] == "FLR-04"


def test_model_layout_saves_positions():
    spec = ObjectSpec(rooms=[Room(name="А", length=3, width=4), Room(name="Б", area=9)])
    ss = _callback_run(spec, dict(type="layout", rooms=[{"name": "А", "x": 2, "y": 1, "l": 4, "w": 3},
                                                        {"name": "Б", "x": 6, "y": 1, "l": 3, "w": 3}]))
    rooms = {r.name: r for r in ss["spec"].rooms}
    assert (rooms["А"].x, rooms["А"].y, rooms["А"].length, rooms["А"].width) == (0, 0, 4, 3)  # повёрнута
    assert (rooms["Б"].x, rooms["Б"].y) == (4, 0)


def test_own_price_edit_callback():
    def script():
        import streamlit as st
        from core import load_rates, rates_page
        base = load_rates()
        codes = base["code"].tolist()
        i = codes.index("FLR-04")
        st.session_state["ed"] = {"edited_rows": {i: {"Работа, ₸/ед.": 2000.0}, 0: {"Работа, ₸/ед.": 625.0}}}
        rates_page._on_edit("ed", codes, base)

    at = AppTest.from_function(script, default_timeout=30)
    at.run()
    assert not at.exception
    assert at.session_state["rate_overrides"] == {"FLR-04": {"price_work": 2000.0}}  # без изменений — не в списке
