"""Прогон Streamlit-приложения без браузера: таблицы объекта -> ObjectSpec -> смета."""
from pathlib import Path

from streamlit.testing.v1 import AppTest

from core import calculate, load_rates
from tests.test_core import sample_spec

APP = str(Path(__file__).resolve().parent.parent / "app.py")


def test_app_roundtrip():
    at = AppTest.from_file(APP, default_timeout=60)
    spec = sample_spec()
    at.session_state["spec"] = spec
    at.session_state["ver"] = 1
    at.run()
    assert not at.exception
    rebuilt = at.session_state["spec_current"]
    assert rebuilt.rooms == spec.rooms
    assert rebuilt.openings == spec.openings
    assert rebuilt.extra_works == spec.extra_works
    _, est, _ = calculate(spec, load_rates())
    assert any(f"{est.total:,.0f}".replace(",", " ") in m.value for m in at.metric)
