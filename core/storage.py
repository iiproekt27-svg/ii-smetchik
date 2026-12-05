"""Хранилище на сервере (SQLite): состояние страницы по ключу сеанса и история смет по пользователю.

Состояние сохраняется после каждого действия и восстанавливается при обновлении страницы: ключ сеанса
лежит в адресной строке (?sid=…). История — отдельная таблица: версии сметы с итогом и данными объекта,
чтобы любую можно было открыть снова.

Файл базы: переменная окружения APP_STATE_DB, по умолчанию .state/ii_smetchik.sqlite рядом с приложением.
"""
from __future__ import annotations

import json
import os
import secrets
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from typing import List, Optional

ROOT = Path(__file__).resolve().parent.parent
SESSION_TTL = 14 * 24 * 3600   # сеанс без действий живёт две недели
HISTORY_LIMIT = 200            # записей истории на пользователя

_SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (sid TEXT PRIMARY KEY, data TEXT NOT NULL, updated REAL NOT NULL);
CREATE TABLE IF NOT EXISTS history (
  id INTEGER PRIMARY KEY AUTOINCREMENT, user TEXT NOT NULL, ts REAL NOT NULL, action TEXT NOT NULL,
  object_name TEXT, total REAL, rooms INTEGER, area REAL, spec TEXT, params TEXT, kind TEXT DEFAULT 'auto'
);
CREATE INDEX IF NOT EXISTS history_user ON history(user, ts);
"""


def db_path() -> Path:
    return Path(os.getenv("APP_STATE_DB") or ROOT / ".state" / "ii_smetchik.sqlite")


def _conn() -> sqlite3.Connection:
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, timeout=10)
    con.row_factory = sqlite3.Row
    con.executescript(_SCHEMA)
    return con


def new_sid() -> str:
    return secrets.token_urlsafe(18)


# ---------------------------------------------------------------- состояние сеанса
def load_session(sid: str) -> Optional[dict]:
    if not sid:
        return None
    with closing(_conn()) as con:
        row = con.execute("SELECT data, updated FROM sessions WHERE sid = ?", (sid,)).fetchone()
    if not row or time.time() - row["updated"] > SESSION_TTL:
        return None
    try:
        return json.loads(row["data"])
    except ValueError:
        return None


def save_session(sid: str, data: dict) -> None:
    payload = json.dumps(data, ensure_ascii=False)
    with closing(_conn()) as con, con:
        con.execute("INSERT INTO sessions(sid, data, updated) VALUES (?, ?, ?) "
                    "ON CONFLICT(sid) DO UPDATE SET data = excluded.data, updated = excluded.updated",
                    (sid, payload, time.time()))
        con.execute("DELETE FROM sessions WHERE updated < ?", (time.time() - SESSION_TTL,))


def drop_session(sid: str) -> None:
    with closing(_conn()) as con, con:
        con.execute("DELETE FROM sessions WHERE sid = ?", (sid,))


# ---------------------------------------------------------------- история
def add_history(user: str, action: str, object_name: str, total: float, rooms: int, area: float,
                spec_json: str, params: dict, kind: str = "auto") -> int:
    with closing(_conn()) as con, con:
        cur = con.execute(
            "INSERT INTO history(user, ts, action, object_name, total, rooms, area, spec, params, kind) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (user, time.time(), action, object_name, total, rooms, area, spec_json,
             json.dumps(params, ensure_ascii=False), kind))
        con.execute("DELETE FROM history WHERE user = ? AND id NOT IN "
                    "(SELECT id FROM history WHERE user = ? ORDER BY ts DESC LIMIT ?)",
                    (user, user, HISTORY_LIMIT))
        return int(cur.lastrowid)


def update_history(entry_id: int, action: str, object_name: str, total: float, rooms: int, area: float,
                   spec_json: str, params: dict) -> None:
    with closing(_conn()) as con, con:
        con.execute("UPDATE history SET ts = ?, action = ?, object_name = ?, total = ?, rooms = ?, area = ?, "
                    "spec = ?, params = ? WHERE id = ?",
                    (time.time(), action, object_name, total, rooms, area, spec_json,
                     json.dumps(params, ensure_ascii=False), entry_id))


def list_history(user: str, limit: int = HISTORY_LIMIT) -> List[dict]:
    with closing(_conn()) as con:
        rows = con.execute("SELECT * FROM history WHERE user = ? ORDER BY ts DESC, id DESC LIMIT ?",
                           (user, limit)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["params"] = json.loads(d["params"] or "{}")
        out.append(d)
    return out


def get_history(user: str, entry_id: int) -> Optional[dict]:
    with closing(_conn()) as con:
        row = con.execute("SELECT * FROM history WHERE user = ? AND id = ?", (user, entry_id)).fetchone()
    if not row:
        return None
    d = dict(row)
    d["params"] = json.loads(d["params"] or "{}")
    return d


def delete_history(user: str, ids: Optional[List[int]] = None) -> None:
    """Удаляет записи по номерам или, без номеров, всю историю пользователя."""
    with closing(_conn()) as con, con:
        if ids is None:
            con.execute("DELETE FROM history WHERE user = ?", (user,))
        else:
            con.executemany("DELETE FROM history WHERE user = ? AND id = ?", [(user, i) for i in ids])
