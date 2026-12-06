import pytest


@pytest.fixture(autouse=True)
def state_db(tmp_path, monkeypatch):
    """Каждый тест — со своей пустой базой состояния и истории."""
    monkeypatch.setenv("APP_STATE_DB", str(tmp_path / "state.sqlite"))
    monkeypatch.setenv("APP_AUTH", "on")
