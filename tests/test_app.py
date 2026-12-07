"""Прогон Streamlit-приложения без браузера: таблицы объекта -> ObjectSpec -> смета."""
import re
from pathlib import Path

from streamlit.testing.v1 import AppTest

from core import calculate, home, load_rates, style, validation
from core.home import TAB_3D, TAB_INPUT
from tests.test_core import sample_spec

APP = str(Path(__file__).resolve().parent.parent / "app.py")


def test_app_roundtrip():
    at = AppTest.from_file(APP, default_timeout=60)
    spec = sample_spec()
    at.session_state["spec"] = spec
    at.session_state["ver"] = 1
    at.session_state["auth_user"] = "teacher"
    at.run()
    assert not at.exception
    rebuilt = at.session_state["spec_current"]
    # площадь и периметр дописываются по длине и ширине, остальное — как было
    assert rebuilt.rooms == validation.autofill(spec.rooms, spec.rooms)[0]
    assert all(r.area and r.perimeter for r in rebuilt.rooms if r.length and r.width)
    assert rebuilt.openings == spec.openings
    assert rebuilt.extra_works == spec.extra_works
    _, est, _ = calculate(spec, load_rates())
    assert any(f"{est.total:,.0f}".replace(",", " ") in m.value for m in at.metric)


def test_navigation_keeps_data():
    at = AppTest.from_file(APP, default_timeout=60)
    at.session_state["auth_user"] = "teacher"
    at.run()
    assert not at.exception and at.session_state["page"] == "home"
    at.button(key="start").click().run()
    assert at.session_state["page"] == "app" and at.session_state["tab"] == TAB_INPUT
    at.text_area(key="desc").input("Кухня 3×4 м").run()
    at.button(key="nav_model").click().run()
    assert at.session_state["tab"] == TAB_3D
    at.button(key="nav_params").click().run()
    assert at.session_state["page"] == "params" and at.sidebar.number_input
    at.button(key="nav_home").click().run()
    assert at.session_state["page"] == "home"
    at.button(key="start").click().run()
    assert not at.exception
    assert at.session_state["tab"] == TAB_INPUT and at.session_state["desc"] == "Кухня 3×4 м"


def test_styles_survive_html_sanitizer():
    """Если в тексте <style> есть «<» перед буквой, st.html молча выбрасывает весь блок стилей."""
    assert not re.search(r"<[/\w]", style.CSS + home.HOME_CSS + home.ROOM_CSS)


def test_room_background():
    from core import room_view
    assert (Path(APP).parent / "static" / room_view.PHOTO).stat().st_size > 100_000
    html = room_view.room_html()
    assert "__CFG__" not in html and '"photo": "room.jpg"' in html and "loseContext" in html


def test_panorama_files_and_html():
    from core import panorama
    for name in panorama.FACES:
        assert (panorama.PANO_DIR / name).stat().st_size > 10_000
    html = panorama.panorama_html()
    assert "__" not in html.replace("__proto__", "")       # все подстановки сделаны
    assert html.count("texture2D(t") == 6


def test_home_sample_matches_engine():
    rows, total = home.sample_estimate()
    assert len(rows) == 4 and all(r["formula"] for r in rows)
    assert total > 0


def test_login_gate(monkeypatch):
    from core import auth
    monkeypatch.setenv("APP_USERS", "ivan:" + auth.hash_password("secret-1", "abc"))
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    assert not at.sidebar.number_input  # дальше формы входа страница не идёт
    at.text_input[0].input("ivan")
    at.text_input[1].input("wrong")
    at.button[0].click().run()
    assert at.error and "auth_user" not in at.session_state
    at.text_input[1].input("secret-1")
    at.button[0].click().run()
    assert at.session_state["auth_user"] == "ivan"
    assert at.sidebar.number_input and any(b.label == "Выйти" for b in at.button)
