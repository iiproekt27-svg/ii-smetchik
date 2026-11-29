from core import auth


def test_password_check(monkeypatch):
    monkeypatch.setenv("APP_USERS", "ivan:" + auth.hash_password("secret-1", "abc"))
    assert auth.check("ivan", "secret-1")
    assert auth.check(" ivan ", "secret-1")
    assert not auth.check("ivan", "secret-2")
    assert not auth.check("petr", "secret-1")
    assert not auth.check("", "")


def test_default_teacher_account_exists(monkeypatch):
    monkeypatch.delenv("APP_USERS", raising=False)
    assert "teacher" in auth.users()
    assert not auth.check("teacher", "")
