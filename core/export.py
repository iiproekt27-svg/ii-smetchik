"""Экспорт ведомости и сметы в Excel и PDF."""
from __future__ import annotations

import io
from html import escape
from datetime import date
from pathlib import Path

import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .estimate import ESTIMATED, Estimate

EST_NOTE = ("Цены с пометкой «оценка» в колонке «Цена» не имеют открытого источника (прайс подрядчика или Kaspi): "
            "это экспертная оценка, уточните её у подрядчика.")


def estimated_lines(est: Estimate) -> pd.DataFrame:
    if est.lines.empty or "Цена" not in est.lines.columns:
        return est.lines.iloc[0:0]
    return est.lines[est.lines["Цена"].isin(ESTIMATED)]

QTY_HEADERS = {"room": "Помещение", "rate_code": "Код", "name": "Наименование работ", "unit": "Ед.",
               "quantity": "Кол-во", "formula": "Как посчитано", "source": "Источник данных"}


def _autosize(ws, max_width=60):
    for col in ws.columns:
        width = max(len(str(c.value or "")) for c in col)
        ws.column_dimensions[get_column_letter(col[0].column)].width = min(max(10, width + 2), max_width)


def to_excel(object_name: str, qty_df: pd.DataFrame, est: Estimate, rates: pd.DataFrame | None = None,
             assumptions: list[str] | None = None) -> bytes:
    buf = io.BytesIO()
    head = PatternFill("solid", fgColor="DDE6F0")
    mark = PatternFill("solid", fgColor="FFF2CC")   # строки с ценой по оценке
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        est.lines.to_excel(xw, sheet_name="Смета", index=False, startrow=2)
        ws = xw.sheets["Смета"]
        ws["A1"] = f"Предварительная смета: {object_name}  ({date.today():%d.%m.%Y})"
        ws["A1"].font = Font(bold=True, size=13)
        r = len(est.lines) + 5
        for k, v in est.summary:
            ws.cell(row=r, column=4, value=k).font = Font(bold=k.startswith(("ВСЕГО", "Итого", "Прямые")))
            c = ws.cell(row=r, column=11, value=v)
            c.number_format = "# ##0 ₸"
            r += 1
        ws.cell(row=r + 1, column=1,
                value="Цены — рыночные, Казахстан, ноябрь 2026 (прайсы подрядчиков и медианы Kaspi), источники — "
                      "на листе «Источники цен». Смета предварительная и не заменяет проектно-сметную "
                      "документацию.").font = Font(italic=True, size=9)
        r += 2
        if not estimated_lines(est).empty:
            ws.cell(row=r, column=1, value=EST_NOTE + " Такие строки выделены жёлтым.").font = Font(italic=True,
                                                                                                    size=9)
            r += 1
        if assumptions:
            ws.cell(row=r + 1, column=1, value="Допущения, принятые при расчёте:").font = Font(bold=True)
            for i, a in enumerate(assumptions, 1):
                ws.cell(row=r + 1 + i, column=1, value=f"{i}. {a}").font = Font(size=9)
        for c in ws[3]:
            c.font, c.fill = Font(bold=True), head
        basis_col = list(est.lines.columns).index("Цена") if "Цена" in est.lines.columns else None
        for row in ws.iter_rows(min_row=4, max_row=3 + len(est.lines)):
            for c in row[6:11]:
                c.number_format = "# ##0"
            if basis_col is not None and row[basis_col].value in ESTIMATED:
                for c in row:
                    c.fill = mark
        _autosize(ws)

        if not est.rooms.empty:
            est.rooms.to_excel(xw, sheet_name="По помещениям", index=False, startrow=2)
            wr = xw.sheets["По помещениям"]
            wr["A1"] = f"Стоимость по помещениям: {object_name}"
            wr["A1"].font = Font(bold=True, size=13)
            for c in wr[3]:
                c.font, c.fill = Font(bold=True), head
            last = 3 + len(est.rooms)
            for row in wr.iter_rows(min_row=4, max_row=last):
                for c in row[1:4]:
                    c.number_format = "# ##0"
                row[5].alignment = Alignment(wrap_text=True, vertical="top")
            wr.cell(row=last + 1, column=1, value="Итого").font = Font(bold=True)
            c = wr.cell(row=last + 1, column=4, value=int(est.rooms["Итого с накладными и НДС, ₸"].sum()))
            c.number_format, c.font = "# ##0 ₸", Font(bold=True)
            wr.cell(row=last + 3, column=1,
                    value="Накладные, прибыль, непредвиденные и НДС распределены пропорционально работам и прямым "
                          "затратам помещения, как в общей смете.").font = Font(italic=True, size=9)
            _autosize(wr, 70)

        q = qty_df.rename(columns=QTY_HEADERS)
        q.to_excel(xw, sheet_name="Ведомость объёмов", index=False)
        ws2 = xw.sheets["Ведомость объёмов"]
        for c in ws2[1]:
            c.font, c.fill = Font(bold=True), head
        for row in ws2.iter_rows(min_row=2):
            for c in row:
                c.alignment = Alignment(wrap_text=True, vertical="top")
        _autosize(ws2, 50)

        if rates is not None and "source_work" in rates.columns:
            used = rates[rates["code"].isin(qty_df["rate_code"])]
            src = used[["code", "name", "unit", "price_work", "source_work", "price_material", "source_material"]]
            src = src.rename(columns={"code": "Код", "name": "Наименование", "unit": "Ед.",
                                      "price_work": "Цена работ, ₸", "source_work": "Источник цены работ",
                                      "price_material": "Цена материалов, ₸",
                                      "source_material": "Источник цены материалов"})
            src.to_excel(xw, sheet_name="Источники цен", index=False)
            ws3 = xw.sheets["Источники цен"]
            for c in ws3[1]:
                c.font, c.fill = Font(bold=True), head
            for row in ws3.iter_rows(min_row=2):
                for c in row:
                    c.alignment = Alignment(wrap_text=True, vertical="top")
            _autosize(ws3, 60)
    return buf.getvalue()


def _font_path() -> str:
    import matplotlib
    return str(Path(matplotlib.get_data_path()) / "fonts" / "ttf" / "DejaVuSans.ttf")


def to_pdf(object_name: str, est: Estimate, explanation: str = "", assumptions: list[str] | None = None) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    if "DejaVu" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("DejaVu", _font_path()))
    st = ParagraphStyle("n", fontName="DejaVu", fontSize=8, leading=10)
    h = ParagraphStyle("h", fontName="DejaVu", fontSize=14, leading=18)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=12 * mm, rightMargin=12 * mm,
                            topMargin=12 * mm, bottomMargin=12 * mm)
    fmt = lambda v: f"{v:,.0f}".replace(",", " ")
    cols = ["№", "Код", "Наименование работ", "Ед.", "Кол-во", "Работы, ₸", "Материалы, ₸", "Итого, ₸"]
    est_rows = []
    data = [cols]
    for i, (_, r) in enumerate(est.lines.iterrows(), 1):
        name = str(r["Наименование работ"])
        if r.get("Цена") in ESTIMATED:
            est_rows.append(i)
            name += f" <font color='#9a6700'>[{r['Цена']}]</font>"
        data.append([r["№"], r["Код"], Paragraph(name, st), r["Ед."], r["Кол-во"],
                     fmt(r["Работы, ₸"]), fmt(r["Материалы, ₸"]), fmt(r["Итого, ₸"])])
    t = Table(data, colWidths=[10 * mm, 18 * mm, 120 * mm, 14 * mm, 18 * mm, 30 * mm, 30 * mm, 30 * mm], repeatRows=1)
    t.setStyle(TableStyle([("FONT", (0, 0), (-1, -1), "DejaVu", 8),
                           ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#DDE6F0")),
                           ("GRID", (0, 0), (-1, -1), 0.3, colors.grey),
                           ("ALIGN", (4, 1), (-1, -1), "RIGHT"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]
                          + [("BACKGROUND", (0, i), (-1, i), colors.HexColor("#FFF2CC")) for i in est_rows]))
    s = Table([[k, fmt(v) + " ₸"] for k, v in est.summary], colWidths=[90 * mm, 40 * mm])
    s.setStyle(TableStyle([("FONT", (0, 0), (-1, -1), "DejaVu", 9), ("ALIGN", (1, 0), (1, -1), "RIGHT"),
                           ("LINEABOVE", (0, -1), (-1, -1), 0.8, colors.black)]))
    story = [Paragraph(f"Предварительная смета: {object_name}", h),
             Paragraph(f"Дата: {date.today():%d.%m.%Y}. Сформировано ИИ-сметчиком (команда Ctrl+C Ctrl+V).", st),
             Spacer(1, 6), t]
    if est_rows:
        story += [Spacer(1, 3), Paragraph(EST_NOTE + " Такие строки выделены жёлтым.", st)]
    story += [Spacer(1, 8), s]
    if not est.rooms.empty:
        rc = ["Помещение", "Работы, ₸", "Материалы, ₸", "Итого с накладными и НДС, ₸", "Доля, %", "Основные статьи"]
        rd = [[Paragraph(c, st) for c in rc]] + [[Paragraph(str(r["Помещение"]), st), fmt(r["Работы, ₸"]), fmt(r["Материалы, ₸"]),
                      fmt(r["Итого с накладными и НДС, ₸"]), f"{r['Доля, %']:.1f}", Paragraph(str(r["Основные статьи"]), st)]
                     for _, r in est.rooms.iterrows()]
        rd.append(["Итого", "", "", fmt(est.rooms["Итого с накладными и НДС, ₸"].sum()), "100", ""])
        rt = Table(rd, colWidths=[40 * mm, 26 * mm, 26 * mm, 34 * mm, 16 * mm, 128 * mm], repeatRows=1)
        rt.setStyle(TableStyle([("FONT", (0, 0), (-1, -1), "DejaVu", 8),
                                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#DDE6F0")),
                                ("GRID", (0, 0), (-1, -1), 0.3, colors.grey),
                                ("ALIGN", (1, 1), (4, -1), "RIGHT"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                                ("LINEABOVE", (0, -1), (-1, -1), 0.8, colors.black)]))
        story += [Spacer(1, 8), KeepTogether([
            Paragraph("Стоимость по помещениям", h),
            Paragraph("Накладные, прибыль, непредвиденные и НДС распределены по помещениям так же, как в общей смете.",
                      st), Spacer(1, 4), rt])]
    if assumptions:
        story += [Spacer(1, 8), Paragraph("Допущения, принятые при расчёте", h)]
        story += [Paragraph(f"{i}. {escape(a)}", st) for i, a in enumerate(assumptions, 1)]
    if explanation:
        story += [Spacer(1, 8), Paragraph("Пояснение", h),
                  Paragraph(escape(explanation).replace("\n", "<br/>"), st)]
    story += [Spacer(1, 8), Paragraph("Цены рыночные, Казахстан, ноябрь 2026 (прайсы подрядчиков и Kaspi). Смета предварительная и не "
                                      "заменяет проектно-сметную документацию.", st)]
    doc.build(story)
    return buf.getvalue()
