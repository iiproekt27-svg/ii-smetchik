"""Вход на сайт по логину и паролю.

Пароли не хранятся в открытом виде: только соль и хэш PBKDF2-SHA256. Свои учётные записи задаются переменной
окружения / секретом APP_USERS в формате «логин:соль$хэш,логин2:соль$хэш» (хэш даёт hash_password).
APP_AUTH=off отключает вход (например, для локальной отладки).
"""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets

import streamlit as st

ITERATIONS = 200_000
# Тестовая учётная запись для преподавателя (логин teacher, пароль указан в отчёте КТ3 и README).
DEFAULT_USERS = {"teacher": "0a91cf982e8e04d0$d96c5c2013e5dd0e487ae596fea681049705b3f420324092fd6c65cc14c0f133"}


def hash_password(password: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(8)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), ITERATIONS).hex()
    return f"{salt}${digest}"


def users() -> dict[str, str]:
    raw = os.getenv("APP_USERS", "").strip()
    if not raw:
        return dict(DEFAULT_USERS)
    pairs = (item.split(":", 1) for item in raw.split(",") if ":" in item)
    return {login.strip(): stored.strip() for login, stored in pairs}


def check(login: str, password: str) -> bool:
    stored = users().get(login.strip())
    if not stored or "$" not in stored:
        return False
    salt, _ = stored.split("$", 1)
    return hmac.compare_digest(hash_password(password, salt), stored)


def require_login() -> None:
    """Показывает форму входа и останавливает страницу, пока пользователь не вошёл."""
    if os.getenv("APP_AUTH", "on").lower() in {"off", "0", "false", "no"}:
        return
    ss = st.session_state
    if ss.get("auth_user"):
        with st.sidebar:
            st.caption(f"Вы вошли как **{ss.auth_user}**")
            if st.button("Выйти", key="logout"):
                from core.persist import logout
                logout()
                st.rerun()
        return

    from core.login_lamp import lamp_login_header, login_title

    lamp_col, form_col = st.columns([1.1, 1], vertical_alignment="center", gap="large")
    with lamp_col:
        lamp_login_header()
    with form_col, st.container(key="login_box"):   # скрыт, пока лампа не загрузилась (core/style.py)
        login_title()
        with st.form("login"):
            login = st.text_input("Логин")
            password = st.text_input("Пароль", type="password")
            ok = st.form_submit_button("Войти", type="primary", width="stretch")
        if ok:
            if not login.strip() or not password:
                st.warning("Введите логин и пароль.", icon=":material/edit:")
            else:
                with st.spinner("Проверяю логин и пароль…"):
                    good = check(login, password)
                if good:
                    ss.auth_user = login.strip()
                    ss._flash = f"Вход выполнен: {ss.auth_user}"
                    st.success("Вход выполнен. Открываю сайт…", icon=":material/check_circle:")
                    st.rerun()
                st.error("Неверный логин или пароль. Проверьте раскладку клавиатуры и Caps Lock.",
                         icon=":material/lock:")
    st.stop()
