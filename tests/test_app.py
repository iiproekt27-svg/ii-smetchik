"""Прогон Streamlit-приложения без браузера: таблицы объекта -> ObjectSpec -> смета."""
from pathlib import Path

from streamlit.testing.v1 import AppTest

from core import calculate, load_rates
from core.home import TAB_3D, TAB_ESTIMATE, TAB_INPUT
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
    assert rebuilt.rooms == spec.rooms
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
    at.button(key="go_export").click().run()
    assert not at.exception
    assert at.session_state["tab"] == TAB_ESTIMATE and at.session_state["desc"] == "Кухня 3×4 м"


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
