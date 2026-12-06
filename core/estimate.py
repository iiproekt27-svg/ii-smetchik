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


COMMON_ROOM = "Общие работы по объекту"


@dataclass
class Estimate:
    lines: pd.DataFrame
    summary: List[tuple] = field(default_factory=list)
    total: float = 0.0
    rooms: pd.DataFrame = field(default_factory=pd.DataFrame)


def price_basis(rate) -> str:
    """Откуда цена строки сметы: «источник», «оценка», «частично оценка» или «своя цена»."""
    if bool(rate.get("user_price", False)):
        return "своя цена"
    note = str(rate.get("note", "") or "").strip()
    return note if note in ("оценка", "частично оценка") else "источник"


ESTIMATED = ("оценка", "частично оценка")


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
            basis = price_basis(rate)
        else:
            name, unit, pw, pm, sec = f"{r.rate_code} (нет в справочнике)", "", 0.0, 0.0, "Прочее"
            basis = "нет цены"
        q = round(r.quantity, 2)
        rows.append({"№": i, "Раздел": sec, "Код": r.rate_code, "Наименование работ": name, "Ед.": unit,
                     "Кол-во": q, "Цена работ, ₸": pw, "Цена материалов, ₸": pm,
                     "Работы, ₸": round(q * pw), "Материалы, ₸": round(q * pm),
                     "Итого, ₸": round(q * (pw + pm)), "Цена": basis})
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
    return Estimate(lines=df, summary=[(k, round(v)) for k, v in summary], total=round(total),
                    rooms=room_breakdown(qty_df, rates, p, round(total)))


def room_breakdown(qty_df: pd.DataFrame, rates: pd.DataFrame, p: EstimateParams, total: float) -> pd.DataFrame:
    """Стоимость по помещениям. Накладные и прибыль распределяются пропорционально работам, непредвиденные —
    прямым затратам, НДС — сверху, как в общей смете, поэтому сумма по помещениям равна итогу сметы."""
    d = qty_df.copy()
    d["room"] = d["room"].fillna("").astype(str).str.strip().replace("", COMMON_ROOM)
    known = d["rate_code"].isin(rates.index)
    d["work"] = d["quantity"] * d["rate_code"].map(rates["price_work"]).where(known, 0.0)
    d["mat"] = d["quantity"] * d["rate_code"].map(rates["price_material"]).where(known, 0.0)
    d["cost"] = d["work"] + d["mat"]
    vat = 1 + (p.vat_pct / 100 if p.vat_enabled else 0)
    rows = []
    order = list(dict.fromkeys(r for r in d["room"] if r != COMMON_ROOM))
    if (d["room"] == COMMON_ROOM).any():
        order.append(COMMON_ROOM)
    for room in order:
        g = d[d["room"] == room]
        work, mat = float(g["work"].sum()), float(g["mat"].sum())
        full = (work * (1 + (p.overhead_pct + p.profit_pct) / 100) + (work + mat) * p.contingency_pct / 100
                + mat) * vat
        top = g.groupby("name", sort=False)["cost"].sum().sort_values(ascending=False).head(3)
        rows.append({"Помещение": room, "Работы, ₸": round(work), "Материалы, ₸": round(mat),
                     "Итого с накладными и НДС, ₸": full, "Основные статьи": ", ".join(top.index)})
    out = pd.DataFrame(rows)
    if out.empty:
        return out
    out["Итого с накладными и НДС, ₸"] = out["Итого с накладными и НДС, ₸"].round().astype(int)
    # копейки от округления — в самую дорогую строку, чтобы сумма совпала с «ВСЕГО по смете»
    diff = int(total) - int(out["Итого с накладными и НДС, ₸"].sum())
    out.loc[out["Итого с накладными и НДС, ₸"].idxmax(), "Итого с накладными и НДС, ₸"] += diff
    s = out["Итого с накладными и НДС, ₸"].sum()
    out.insert(4, "Доля, %", (out["Итого с накладными и НДС, ₸"] / s * 100).round(1) if s else 0.0)
    return out
