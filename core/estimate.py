"""ВОР + расценки -> предварительная смета."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List

import pandas as pd

from .models import QtyLine


@dataclass
class EstimateParams:
    overhead_pct: float = 10.0      # накладные расходы, % от стоимости работ
    profit_pct: float = 8.0         # сметная прибыль, % от стоимости работ
    contingency_pct: float = 3.0    # непредвиденные, % от прямых затрат
    vat_pct: float = 16.0           # НДС РК (с 2026 г. — 16 %), можно поменять
    vat_enabled: bool = True


@dataclass
class Estimate:
    lines: pd.DataFrame
    summary: List[tuple] = field(default_factory=list)
    total: float = 0.0


def qty_dataframe(qty: List[QtyLine]) -> pd.DataFrame:
    cols = ["room", "rate_code", "name", "unit", "quantity", "formula", "source"]
    return pd.DataFrame([q.model_dump() for q in qty], columns=cols)


def build_estimate(qty_df: pd.DataFrame, rates: pd.DataFrame, p: EstimateParams | None = None) -> Estimate:
    p = p or EstimateParams()
    if qty_df.empty:
        return Estimate(lines=pd.DataFrame(), summary=[], total=0.0)
    g = (qty_df.groupby("rate_code", sort=False)
         .agg(quantity=("quantity", "sum")).reset_index())
    rows = []
    for i, r in enumerate(g.itertuples(), 1):
        if r.rate_code in rates.index:
            rate = rates.loc[r.rate_code]
            name, unit, pw, pm, sec = rate["name"], rate["unit"], rate["price_work"], rate["price_material"], rate["section"]
        else:
            name, unit, pw, pm, sec = f"{r.rate_code} (нет в справочнике)", "", 0.0, 0.0, "Прочее"
        q = round(r.quantity, 2)
        rows.append({"№": i, "Раздел": sec, "Код": r.rate_code, "Наименование работ": name, "Ед.": unit,
                     "Кол-во": q, "Цена работ, ₸": pw, "Цена материалов, ₸": pm,
                     "Работы, ₸": round(q * pw), "Материалы, ₸": round(q * pm),
                     "Итого, ₸": round(q * (pw + pm))})
    df = pd.DataFrame(rows)
    work = float(df["Работы, ₸"].sum())
    mat = float(df["Материалы, ₸"].sum())
    direct = work + mat
    overhead = work * p.overhead_pct / 100
    profit = work * p.profit_pct / 100
    cont = direct * p.contingency_pct / 100
    subtotal = direct + overhead + profit + cont
    vat = subtotal * p.vat_pct / 100 if p.vat_enabled else 0.0
    total = subtotal + vat
    summary = [
        ("Стоимость работ", work),
        ("Стоимость материалов", mat),
        ("Прямые затраты", direct),
        (f"Накладные расходы ({p.overhead_pct:g}% от работ)", overhead),
        (f"Сметная прибыль ({p.profit_pct:g}% от работ)", profit),
        (f"Непредвиденные ({p.contingency_pct:g}% от прямых)", cont),
        ("Итого без НДС", subtotal),
        (f"НДС ({p.vat_pct:g}%)" if p.vat_enabled else "НДС (не начисляется)", vat),
        ("ВСЕГО по смете", total),
    ]
    return Estimate(lines=df, summary=[(k, round(v)) for k, v in summary], total=round(total))
