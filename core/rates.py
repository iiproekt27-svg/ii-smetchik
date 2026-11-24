"""Справочник расценок (CSV/Excel)."""
from __future__ import annotations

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
