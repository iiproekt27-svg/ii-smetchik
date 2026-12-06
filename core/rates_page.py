"""Раздел «Расценки»: поиск и фильтры, источник и дата проверки каждой цены, что из справочника попало
в текущую смету, свои цены поверх справочника и выгрузка."""
from __future__ import annotations

import io

import pandas as pd
import streamlit as st

from .rates import checked_on, first_url, reliability, source_note

SRC_FILTERS = ["Все", "С источником", "По оценке", "Мои цены"]


def _money(v: float) -> str:
    return f"{v:,.0f} ₸".replace(",", " ")
LINK = r"https?://(?:www\.)?([^/]+)"   # в таблице ссылка подписана доменом сайта
EDIT_KEY = "rates_editor"


def table(rates: pd.DataFrame, qty_df: pd.DataFrame | None) -> pd.DataFrame:
    used = pd.Series(dtype=float)
    if qty_df is not None and not qty_df.empty:
        used = qty_df.groupby("rate_code")["quantity"].sum()
    df = pd.DataFrame({
        "Код": rates["code"], "Раздел": rates["section"], "Наименование": rates["name"], "Ед.": rates["unit"],
        "Работа, ₸/ед.": rates["price_work"], "Материалы, ₸/ед.": rates["price_material"],
        "Всего, ₸/ед.": rates["price_work"] + rates["price_material"],
    })
    q = rates["code"].map(used)
    df["В смете"] = [f"{v:g} {u}" if pd.notna(v) else "" for v, u in zip(q, rates["unit"])]
    df["В смете, ₸"] = [_money(v) if pd.notna(v) else "" for v in q * df["Всего, ₸/ед."]]
    df["Цена"] = [("изменена вами" if u else reliability(n))
                  for u, n in zip(rates.get("user_price", pd.Series(False, index=rates.index)), rates["note"])]
    df["Проверено"] = [checked_on(r) for _, r in rates.iterrows()]
    df["Источник работ"] = rates["source_work"].map(first_url)
    df["Источник материалов"] = rates["source_material"].map(first_url)
    df["Как получена цена"] = [" | ".join(x for x in (source_note(w), source_note(m)) if x and x != "—")
                               for w, m in zip(rates["source_work"], rates["source_material"])]
    return df.reset_index(drop=True)


def _filter(df: pd.DataFrame) -> pd.DataFrame:
    ss = st.session_state
    q = str(ss.get("rates_q", "") or "").strip().lower()
    if q:
        hay = (df["Код"] + " " + df["Раздел"] + " " + df["Наименование"] + " " + df["Как получена цена"]
               + " " + df["Источник работ"].fillna("") + " " + df["Источник материалов"].fillna("")).str.lower()
        df = df[hay.str.contains(q, regex=False)]
    if ss.get("rates_sec"):
        df = df[df["Раздел"].isin(ss.rates_sec)]
    src = ss.get("rates_src") or "Все"
    if src == "С источником":
        df = df[df["Цена"] == "источник"]
    elif src == "По оценке":
        df = df[df["Цена"].str.contains("оценка")]
    elif src == "Мои цены":
        df = df[df["Цена"] == "изменена вами"]
    if ss.get("rates_used"):
        df = df[df["В смете"] != ""]
    return df


def _on_edit(key: str, codes: list, base: pd.DataFrame) -> None:
    """Правки в таблице цен -> свои цены (только то, что отличается от справочника)."""
    ss = st.session_state
    ovr = dict(ss.get("_ovr_frozen") or {})
    for i, change in (ss[key].get("edited_rows") or {}).items():
        code = codes[int(i)]
        cur = dict(ovr.get(code, {}))
        for col, key in (("Работа, ₸/ед.", "price_work"), ("Материалы, ₸/ед.", "price_material")):
            if col in change and change[col] is not None:
                cur[key] = float(change[col])
        cur = {k: v for k, v in cur.items() if abs(v - float(base.loc[code, k])) > 1e-9}
        if cur:
            ovr[code] = cur
        else:
            ovr.pop(code, None)
    ss.rate_overrides = ovr
    from .history import note
    note("Изменены цены в справочнике")


def _reset() -> None:
    ss = st.session_state
    ss.rate_overrides = {}
    ss._ovr_frozen = {}
    ss._rates_ed_v = ss.get("_rates_ed_v", 0) + 1
    from .history import note
    note("Сброшены свои цены")


def show(rates: pd.DataFrame, base: pd.DataFrame, qty_df: pd.DataFrame | None, custom: bool) -> None:
    """rates — справочник с учётом своих цен, base — без них (исходный или загруженный пользователем)."""
    ss = st.session_state
    st.title("Справочник расценок")
    st.caption("Цены работ — прайсы подрядчиков Алматы на 2026 год, цены материалов — медианы предложений "
               "Kaspi Магазин, пересчитанные на единицу работы по нормам расхода. У каждой цены — ссылка на "
               "источник, дата проверки и расчёт. Свои цены можно задать прямо здесь — смета пересчитается.")
    df = table(rates, qty_df)
    n_src = int((df["Цена"] == "источник").sum())
    dates = [d for d in df["Проверено"] if d]
    last = max(dates, key=lambda d: d.split(".")[::-1]) if dates else "—"
    m = st.columns(4)
    m[0].metric("Расценок", len(df))
    m[1].metric("С открытым источником", f"{n_src} из {len(df)}")
    m[2].metric("В текущей смете", int((df["В смете"] != "").sum()))
    m[3].metric("Последняя проверка цен", last)
    if custom:
        st.info("Используется ваша база расценок из боковой панели «Параметры».")

    sections = sorted(df["Раздел"].unique())
    ss.rates_sec = [x for x in ss.get("rates_sec") or [] if x in sections]
    if ss.get("rates_src") not in SRC_FILTERS:
        ss.rates_src = "Все"
    f1, f2, f3 = st.columns([2, 1.5, 2.6], vertical_alignment="bottom")
    f1.text_input("Поиск", key="rates_q", placeholder="код, работа, материал или сайт: «ламинат», «FLR», «kaspi»",
                  icon=":material/search:")
    f2.multiselect("Разделы", sections, key="rates_sec", placeholder="все разделы")
    f3.segmented_control("Цены", SRC_FILTERS, key="rates_src")
    st.toggle("Только позиции текущей сметы", key="rates_used")

    view = _filter(df)
    st.caption(f"Показано {len(view)} из {len(df)}")
    st.dataframe(view, hide_index=True, width="stretch", height=min(38 + 35 * max(len(view), 1), 640),
                 column_config={
                     "Наименование": st.column_config.TextColumn(width="large"),
                     **{c: st.column_config.NumberColumn(format="localized") for c in
                        ["Работа, ₸/ед.", "Материалы, ₸/ед.", "Всего, ₸/ед."]},
                     "Источник работ": st.column_config.LinkColumn(display_text=LINK),
                     "Источник материалов": st.column_config.LinkColumn(display_text=LINK),
                     "Как получена цена": st.column_config.TextColumn(width="large"),
                 })

    with st.expander("Свои цены", icon=":material/edit:", expanded=bool(ss.get("rate_overrides"))):
        st.caption("Поменяйте цену работ или материалов — смета, 3D-модель и выгрузки сразу считаются по ней. "
                   "Справочник при этом не меняется, свои цены отмечены «изменена вами».")
        if "_ovr_frozen" not in ss:
            ss._ovr_frozen = dict(ss.get("rate_overrides") or {})
        ed_in = base[["code", "section", "name", "unit", "price_work", "price_material"]].copy()
        for code, vals in ss._ovr_frozen.items():
            if code in ed_in.index:
                for k, v in vals.items():
                    ed_in.loc[code, k] = v
        ed_in.columns = ["Код", "Раздел", "Наименование", "Ед.", "Работа, ₸/ед.", "Материалы, ₸/ед."]
        codes = ed_in["Код"].tolist()
        key = EDIT_KEY + str(ss.get("_rates_ed_v", 0))
        st.data_editor(ed_in.reset_index(drop=True), key=key,
                       hide_index=True, width="stretch", height=320,
                       disabled=["Код", "Раздел", "Наименование", "Ед."],
                       column_config={c: st.column_config.NumberColumn(min_value=0, step=10, format="localized")
                                      for c in ["Работа, ₸/ед.", "Материалы, ₸/ед."]},
                       on_change=_on_edit, args=(key, codes, base))
        n = len(ss.get("rate_overrides") or {})
        st.button(f"Вернуть цены справочника ({n})", disabled=not n, on_click=_reset, icon=":material/restart_alt:")

    d1, d2 = st.columns(2)
    out = df.drop(columns=["В смете", "В смете, ₸"])
    d1.download_button("Скачать справочник (CSV)", out.to_csv(index=False).encode("utf-8-sig"),
                       file_name="Расценки.csv", mime="text/csv", icon=":material/download:", width="stretch")
    buf = io.BytesIO()
    out.to_excel(buf, index=False, sheet_name="Расценки")
    d2.download_button("Скачать справочник (Excel)", buf.getvalue(), file_name="Расценки.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                       icon=":material/download:", width="stretch")
    with st.expander("Откуда цены", icon=":material/info:"):
        st.markdown(
            "- **Работы:** [Профф-Ремонт](https://proff-remont.kz/ceny/) и "
            "[Ремонт-Профи](https://remont-profi.kz/otdelochnye-raboty) — прайсы Алматы на 2026 год; для "
            "вывоза мусора и потолков из ГКЛ — объявления [Satu.kz](https://satu.kz).\n"
            "- **Материалы:** медиана первых 8–10 предложений поиска [Kaspi Магазин](https://kaspi.kz/shop/), "
            "пересчитанная на единицу работы по нормам расхода производителя (расчёт — в колонке «Как получена "
            "цена»).\n"
            "- **«оценка»** — открытого прайса не нашли, цена ориентировочная. Такие строки стоит проверить "
            "или задать своей ценой.\n"
            "- Цены периодически сверяются с Kaspi и прайсами подрядчиков, справочник собирает скрипт `tools/build_rates.py`.")

