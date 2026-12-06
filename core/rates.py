"""Справочник расценок (CSV/Excel)."""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

# Рыночные цены РК (ноябрь 2026) с источником у каждой цены; собирается tools/build_rates.py
DEFAULT_RATES = Path(__file__).resolve().parent.parent / "data" / "rates_kz_2026.csv"
REQUIRED = ["code", "section", "name", "unit", "price_work", "price_material"]
# Русские заголовки для показа и для загрузки своей базы
RU_HEADERS = {"code": "Код", "section": "Раздел", "name": "Наименование", "unit": "Ед.",
              "price_work": "Цена работ, ₸", "price_material": "Цена материалов, ₸", "note": "Примечание",
              "source_work": "Источник цены работ", "source_material": "Источник цены материалов"}
_ALIASES = {"код": "code", "раздел": "section", "наименование": "name", "ед.": "unit", "ед": "unit",
            "единица": "unit", "цена работ": "price_work", "цена работ, ₸": "price_work",
            "цена материалов": "price_material", "цена материалов, ₸": "price_material",
            "примечание": "note", "источник цены работ": "source_work",
            "источник цены материалов": "source_material"}


def load_rates(source=None) -> pd.DataFrame:
    """Загружает расценки из пути или файлоподобного объекта (.csv / .xlsx); заголовки — по-русски или латиницей."""
    source = source or DEFAULT_RATES
    name = str(getattr(source, "name", source)).lower()
    df = pd.read_excel(source) if name.endswith((".xlsx", ".xls")) else pd.read_csv(source)
    df = df.rename(columns=lambda c: _ALIASES.get(str(c).strip().lower(), str(c).strip()))
    missing = [RU_HEADERS[c] for c in REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(f"В файле расценок нет колонок: {', '.join(missing)}")
    df["code"] = df["code"].astype(str).str.strip()
    df[["price_work", "price_material"]] = df[["price_work", "price_material"]].fillna(0).astype(float)
    for col in ["note", "source_work", "source_material"]:
        if col not in df.columns:
            df[col] = ""
        df[col] = df[col].fillna("")
    return df.set_index("code", drop=False)


def catalog_text(rates: pd.DataFrame) -> str:
    """Компактный справочник для промпта ИИ."""
    lines = [f"{r.code} | {r.section} | {r.name} | {r.unit}" for r in rates.itertuples()]
    return "\n".join(lines)


URL_RE = re.compile(r"https?://[^\s;,)«»]+")
DATE_RE = re.compile(r"\b(\d{2})\.(\d{2})\.(20\d{2})\b")


def first_url(text: str) -> str | None:
    m = URL_RE.search(str(text or ""))
    return m.group(0) if m else None


def source_note(text: str) -> str:
    """Источник без ссылок: «Kaspi, медиана поиска «ламинат» (21.11.2026); ×1,05 на подрезку»."""
    t = URL_RE.sub("", str(text or ""))
    t = re.sub(r":\s*(;|$)", r"\1", t)
    return re.sub(r"\s{2,}", " ", t).strip(" ;:")


def checked_on(row) -> str:
    """Самая поздняя дата проверки цены из текста источников (ДД.ММ.ГГГГ), иначе пусто."""
    dates = [(int(y), int(m), int(d)) for s in (row["source_work"], row["source_material"])
             for d, m, y in DATE_RE.findall(str(s))]
    if not dates:
        return ""
    y, m, d = max(dates)
    return f"{d:02d}.{m:02d}.{y}"


def reliability(note: str) -> str:
    note = str(note or "").strip()
    return {"": "источник", "оценка": "оценка"}.get(note, note)


def apply_overrides(rates: pd.DataFrame, overrides: dict | None) -> pd.DataFrame:
    """Свои цены пользователя поверх справочника: {код: {"price_work": …, "price_material": …}}."""
    out = rates.copy()
    out["user_price"] = False
    for code, vals in (overrides or {}).items():
        if code not in out.index:
            continue
        for col in ("price_work", "price_material"):
            if col in vals and vals[col] is not None:
                out.loc[code, col] = float(vals[col])
        out.loc[code, "user_price"] = True
    return out


def material_query(row) -> str:
    """Что искать в магазине для этой расценки: запрос Kaspi из источника или само наименование."""
    m = re.search(r"«([^»]+)»", str(row.get("source_material", "")))
    return m.group(1) if m else str(row.get("name", ""))
