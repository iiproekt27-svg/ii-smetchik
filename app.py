"""ИИ-сметчик — веб-интерфейс (Streamlit).

Запуск:  streamlit run app.py
"""
from __future__ import annotations

import importlib
import sys
import tempfile
import time
from pathlib import Path

import pandas as pd
import streamlit as st


def _fresh_core() -> None:
    """После обновления кода на сервере в памяти может остаться старая версия модулей core (например, старый
    core/rates.py без новых функций) — тогда новый core/rates_page.py падает с ImportError. Выгружаем все
    модули core, чтобы следующий import прочитал файлы с диска заново."""
    for name in [m for m in sys.modules if m == "core" or m.startswith("core.")]:
        del sys.modules[name]
    importlib.invalidate_caches()


def _core_is_stale() -> bool:
    """Файлы core на диске новее, чем загруженные в память модули (код обновили, а сервер не перезапускали)."""
    loaded = sys.modules.get("core")
    if loaded is None:
        return False
    newest = max((p.stat().st_mtime for p in (Path(__file__).parent / "core").rglob("*.py")), default=0.0)
    # время файла «из будущего» (часы сервера сбиты) не считаем: иначе модули перезагружались бы каждый раз
    return getattr(loaded, "LOADED_AT", 0.0) < newest <= time.time()


if _core_is_stale():
    _fresh_core()

for _attempt in range(2):
    try:
        from core import calculate, load_rates
        from core import ai, feedback, history, persist, rates_page, review_text, validation
        from core.actions import (ALL_ROOMS, current_spec, go_to, on_model3d, open_version, reset_layout,
                                  set_spec, start_empty)
        from core.ai import AIUnavailable, ai_available, extract_spec, refine_spec, review
        from core.auth import require_login
        from core.brand import ICON, NAME, TAGLINE
        from core.dxf_reader import read_dxf
        from core.estimate import EstimateParams
        from core.export import to_excel, to_pdf
        from core.home import TAB_3D, TAB_ESTIMATE, TAB_OBJECT, TABS, show_navigation
        from core.model3d import model_view, scene_data
        from core.passport import parse_explication
        from core.quantities import room_geometry
        from core.rates import apply_overrides
        from core.ru_ui import russify
        from core.style import apply_style
        from core.models import (CEILING_LABELS, FLOOR_LABELS, WALL_LABELS, ExtraWork, ObjectSpec, Opening,
                                 Partition, Review, Room)
        break
    except ImportError as _e:
        if _attempt:
            print(f"[запуск] модули не загрузились: {_e!r}", file=sys.stderr)
            st.error("Сайт сейчас обновляется и не смог загрузиться. Подождите минуту и обновите страницу "
                     "(F5). Если ошибка повторяется — сообщите команде Ctrl+C Ctrl+V.", icon=":material/sync_problem:")
            st.stop()
        _fresh_core()

# Если модули перезагрузились, объекты в состоянии сеанса — ещё старых классов: переводим их в новые.
for _key, _cls in (("spec", ObjectSpec), ("spec_current", ObjectSpec), ("review", Review)):
    _obj = st.session_state.get(_key)
    if _obj is not None and type(_obj) is not _cls and hasattr(_obj, "model_dump"):
        st.session_state[_key] = _cls.model_validate(_obj.model_dump())

st.set_page_config(page_title=f"{NAME} · {TAGLINE}", page_icon=ICON, layout="wide", initial_sidebar_state="expanded",
                   menu_items={"About": f"{NAME} ({TAGLINE}) — ведомость объёмов работ и предварительная смета "
                                        "по описанию объекта или чертежу. Команда Ctrl+C Ctrl+V, РПЗС 25-7."})
russify()
apply_style()
persist.restore()   # до входа и любых виджетов: после обновления страницы всё возвращается на место
require_login()

EXAMPLE = ("Двухкомнатная квартира в новостройке, черновая отделка, высота потолков 2,8 м. "
           "Гостиная 5×4 м, спальня 4×3,5 м, кухня 3,5×3 м, коридор 3×1,6 м, совмещённый санузел 2,5×2 м. "
           "Нужен ремонт под ключ: стяжка во всех помещениях, штукатурка стен. В комнатах ламинат и покраска стен, "
           "на кухне керамогранит и обои, в санузле плитка на пол и стены. Потолки натяжные. "
           "4 межкомнатные двери 0,9×2,1 м, входная дверь уже стоит. Три окна 1,5×1,5 м — окна не меняем, "
           "только откосы. Электрика: по 4 розетки в комнатах и на кухне, 2 в санузле.")

ENUM_COLS = {"floor_finish": FLOOR_LABELS, "wall_finish": WALL_LABELS, "ceiling_finish": CEILING_LABELS}
OPEN_LABELS = {"door": "дверь межкомнатная", "entrance_door": "дверь входная", "window": "окно"}
PART_LABELS = {"gkl": "ГКЛ", "gasblock": "газоблок", "brick": "кирпич"}


NUM_RE = r"^\s*(\d+([.,]\d+)?)?\s*$"


def txt(x) -> str:
    """Число для текстовой ячейки: пусто вместо None."""
    return "" if x is None or pd.isna(x) else f"{x:g}"


def opt_num(label: str, help_: str = "необязательно") -> st.column_config.TextColumn:
    return st.column_config.TextColumn(label, help=help_, validate=NUM_RE)


def money(v: float) -> str:
    return f"{v:,.0f} ₸".replace(",", " ")


# ---------------------------------------------------------------- состояние
ss = st.session_state
ss.setdefault("spec", None)
ss.setdefault("ver", 0)
ss.setdefault("review", None)


# ---------------------------------------------------------------- боковая панель
for _k, _v in {"p_ceiling": 2.7, "p_overhead": 10.0, "p_profit": 8.0, "p_cont": 3.0, "p_vat_on": True,
               "p_vat": 16.0}.items():
    ss.setdefault(_k, _v)

with st.sidebar:
    st.header("Параметры")
    rates_file = st.file_uploader("Свои расценки (CSV/XLSX)", type=["csv", "xlsx"],
                                  help="Колонки: Код, Раздел, Наименование, Ед., Цена работ, Цена материалов "
                                       "(можно и латиницей: code, section, name, unit, price_work, price_material)")
    try:
        base_rates = load_rates(rates_file) if rates_file else load_rates()
    except Exception as e:  # noqa: BLE001
        st.error(f"Не удалось прочитать расценки: {e}")
        base_rates = load_rates()
    rates = apply_overrides(base_rates, ss.get("rate_overrides"))
    if rates_file:
        st.caption(f"В справочнике {len(rates)} расценок (ваша база)")
    else:
        n_est = int((rates["note"] == "оценка").sum())
        n_part = int((rates["note"] == "частично оценка").sum())
        st.caption(f"В справочнике {len(rates)} расценок: рыночные цены Казахстана на ноябрь 2026 "
                   f"(прайсы подрядчиков Алматы и Kaspi), источник у каждой цены. "
                   f"По оценке, без открытого источника: {n_est}; частично по оценке: {n_part}.")
    if ss.get("rate_overrides"):
        st.caption(f"Своих цен: {len(ss.rate_overrides)} — они заменяют цены справочника.")
    ceiling = st.number_input("Высота потолков по умолчанию, м", 2.0, 6.0, step=0.05, key="p_ceiling")
    params = EstimateParams(
        overhead_pct=st.number_input("Накладные, % от работ", 0.0, 50.0, step=1.0, key="p_overhead"),
        profit_pct=st.number_input("Сметная прибыль, % от работ", 0.0, 50.0, step=1.0, key="p_profit"),
        contingency_pct=st.number_input("Непредвиденные, % от прямых", 0.0, 20.0, step=0.5, key="p_cont"),
        vat_enabled=st.checkbox("Начислять НДС", key="p_vat_on"),
        vat_pct=st.number_input("НДС, %", 0.0, 30.0, step=1.0, key="p_vat"),
    )
    params_dict = {**{k: getattr(params, k) for k in ("overhead_pct", "profit_pct", "contingency_pct",
                                                      "vat_enabled", "vat_pct")}, "ceiling": ceiling}
    st.divider()
    if ai_available():
        order = ai.providers()
        names = {"gemini": "Gemini", "groq": "Groq", "opencode": "OpenCode"}
        text = f"ИИ подключён: основной — {names[order[0]]}"
        if len(order) > 1:
            text += ", запасные — " + ", ".join(names[p] for p in order[1:])
        st.success(text)
        st.caption("Модели: " + "; ".join({"gemini": f"Gemini — {ai.MODEL} и запасные",
                                           "groq": f"Groq — {ai.GROQ_MODEL}",
                                           "opencode": f"OpenCode — {ai.OPENCODE_MODEL}"}[p] for p in order))
    else:
        st.warning("ИИ не подключён: впишите GEMINI_API_KEY, GROQ_API_KEY или OPENCODE_API_KEY в файл .env. "
                   "Без ключа работают DXF и ручной ввод.")
    st.button("Справочник расценок", icon=":material/menu_book:", on_click=go_to, args=("rates",),
              width="stretch")

# ---------------------------------------------------------------- верхние кнопки и главный экран
show_navigation(len(rates))
if msg := ss.pop("_flash", None):
    st.toast(msg)
rates_box = st.container(key="rates_page")   # раздел «Расценки», заполняется после расчёта сметы

workspace = st.container(key="workspace")
workspace.title("Смета объекта")
workspace.caption("Описание объекта или чертёж → ведомость объёмов работ → предварительная смета. "
                  "Каждая строка показывает, откуда взялось число.")

tab_in, tab_obj, tab_est, tab_3d, tab_ai, tab_hist = workspace.tabs(TABS, key="tab", on_change="rerun")

# ---------------------------------------------------------------- 1. ввод
with tab_in:
    feedback.step("input")
    c1, c2 = st.columns([3, 2])
    with c1:
        if st.button("Подставить пример описания"):
            ss.desc = EXAMPLE
            st.toast("Пример описания подставлен — нажмите «Распознать с ИИ»", icon=":material/edit_note:")
        desc = st.text_area("Описание объекта и требуемых работ", key="desc", height=220,
                            placeholder="Например: квартира 2 комнаты, гостиная 5×4 м, … ламинат, покраска стен …")
    with c2:
        files = st.file_uploader("Чертёж: DXF (точная геометрия), PDF или скан/фото (PNG, JPG)",
                                 type=["dxf", "pdf", "png", "jpg", "jpeg", "webp"], accept_multiple_files=True)
        sample = Path(__file__).parent / "samples" / "квартира_2к.dxf"
        use_sample = sample.exists() and st.checkbox("Использовать пример чертежа квартира_2к.dxf")
        st.caption("Скан или фото техпаспорта тоже можно загрузить сюда: ИИ возьмёт помещения из экспликации, "
                   "а их расположение — с поэтажного плана.")

    with st.expander("Техпаспорт: помещения из экспликации", icon=":material/apartment:"):
        st.caption("Скопируйте экспликацию из техпаспорта (PDF, Excel) или наберите: по строке на помещение — "
                   "номер, назначение, площадь, высота. Можно размерами: «Санузел 2,5×1,8». Затем на вкладке "
                   "«4. 3D-модель» нажмите «Планировка» и расставьте комнаты как на поэтажном плане.")
        st.text_area("Экспликация помещений", key="passport_text", height=150,
                     placeholder="1  Коридор  6,8  2,70\n2  Жилая комната  17,3  17,3  2,70\n3  Кухня  9,1\n"
                                 "4  Санузел  2,5×1,8")
        mode = st.radio("Помещения", ["Заменить текущие", "Добавить к текущим"], horizontal=True,
                        key="passport_mode", label_visibility="collapsed")
        if st.button("Заполнить помещения из экспликации", icon=":material/playlist_add:"):
            found, notes = parse_explication(ss.get("passport_text", ""))
            if not found:
                feedback.notice("passport", "error", "В экспликации не найдено ни одного помещения.",
                                hint="по строке на помещение: номер, назначение, площадь — например "
                                     "«2 Жилая комната 17,3» или «Санузел 2,5×1,8».")
            else:
                base = current_spec() or ObjectSpec(object_name="Объект по техпаспорту", ceiling_height=ceiling)
                new = base.model_copy(deep=True)
                if mode == "Заменить текущие":
                    names = {r.name.strip().lower() for r in found}
                    new.openings = [o for o in new.openings if o.room and o.room.strip().lower() in names]
                    new.rooms = found
                else:
                    new.rooms += found
                new.assumptions += notes
                set_spec(new, f"Помещения из экспликации техпаспорта: {len(found)}")
                feedback.notice("passport", "warning" if notes else "success",
                                f"Помещений из экспликации: {len(found)}."
                                + ("  \n" + "  \n".join(notes) if notes else ""),
                                hint="задайте отделку и проёмы на вкладке «2. Объект».",
                                goto=("Открыть «2. Объект»", TAB_OBJECT))
        feedback.show("passport")

    def dxf_specs():
        out = []
        paths = [sample] if use_sample else []
        for f in files or []:
            if f.name.lower().endswith(".dxf"):
                tmp = Path(tempfile.mkdtemp()) / f.name
                tmp.write_bytes(f.getvalue())
                paths.append(tmp)
        for p in paths:
            out.append(read_dxf(p, ceiling_height=ceiling))
        if not out:
            return None
        merged = out[0]
        for s in out[1:]:
            merged.rooms += s.rooms
            merged.openings += s.openings
            merged.partitions += s.partitions
            merged.assumptions += s.assumptions
        return merged

    if st.button("Распознать с ИИ", type="primary", icon=":material/auto_awesome:", use_container_width=True):
        others = [(f.name, f.getvalue()) for f in files or [] if not f.name.lower().endswith(".dxf")]
        has_dxf = use_sample or any(f.name.lower().endswith(".dxf") for f in files or [])
        if not (desc.strip() or others or has_dxf):
            feedback.notice("input", "warning", "Нечего распознавать: описание пустое и файлы не выбраны.",
                            hint="вставьте описание объекта (или нажмите «Подставить пример описания») либо "
                                 "загрузите чертёж справа.")
        elif not ai_available() and not has_dxf:
            feedback.notice("input", "error", "ИИ не подключён, а без него описание и картинки не прочитать.",
                            hint="загрузите чертёж DXF или нажмите «Начать с пустого объекта» и заполните "
                                 "помещения вручную.")
        else:
            t0 = time.time()
            status = st.status("Распознаю объект…", expanded=True)
            try:
                with status:
                    dxf = None
                    if has_dxf:
                        st.write(":material/architecture: Читаю геометрию из DXF…")
                        dxf = dxf_specs()
                    if ai_available():
                        st.write(":material/auto_awesome: ИИ читает описание" + (" и файлы" if others else "")
                                 + " — обычно 10–40 секунд, при перегрузке сервиса дольше…")
                        spec = extract_spec(rates, desc, others, dxf, ceiling)
                        who = f"модель {ai.last_model}" if ai.last_model else "ИИ"
                    else:
                        spec, who = dxf, "только DXF, без ИИ"
                    st.write(":material/link: Привязываю проёмы к помещениям и считаю смету…")
                    spec = review_text.normalize_spec_codes(spec, rates)
                set_spec(spec, f"ИИ распознал объект: помещений {len(spec.rooms)}, проёмов {len(spec.openings)}")
                status.update(label=f"Готово за {time.time() - t0:.0f} с", state="complete", expanded=False)
                feedback.notice("input", "success",
                                f"Распознано помещений: {len(spec.rooms)}, проёмов: {len(spec.openings)} ({who}).",
                                hint="проверьте размеры и отделку на вкладке «2. Объект» — там же видны допущения.",
                                goto=("Открыть «2. Объект»", TAB_OBJECT))
            except AIUnavailable as e:
                status.update(label="ИИ не ответил", state="error", expanded=False)
                feedback.notice("input", "error", *feedback.ai_error(e))
            except Exception as e:  # noqa: BLE001
                status.update(label="Ошибка", state="error", expanded=False)
                feedback.notice("input", "error", *feedback.failure(e, "прочитать исходные данные"))
    st.button("Начать с пустого объекта (ручной ввод)", icon=":material/add_box:", on_click=start_empty,
              args=(ceiling,), help="Создаёт пустой объект и открывает вкладку «2. Объект» для ручного ввода")
    feedback.show("input")

spec: ObjectSpec | None = ss.spec

# ---------------------------------------------------------------- 2. объект
with tab_obj:
    feedback.step("object")
    feedback.show("object")
    if spec is None:
        st.info("Объекта пока нет. На вкладке «1. Исходные данные» нажмите «Распознать с ИИ» или «Начать с "
                "пустого объекта».", icon=":material/arrow_back:")
    else:
        v = ss.ver
        a, b = st.columns([3, 1])
        name = a.text_input("Название объекта", spec.object_name, key=f"name{v}")
        h = b.number_input("Высота потолков, м", 2.0, 6.0, float(spec.ceiling_height), 0.05, key=f"h{v}")

        st.subheader("Помещения")
        if not spec.rooms:
            st.info("Таблица пуста: нажмите «+» под таблицей, впишите название помещения, длину и ширину.",
                    icon=":material/add:")
        rdf = pd.DataFrame([r.model_dump() for r in spec.rooms],
                           columns=list(Room.model_fields))
        for col, labels in ENUM_COLS.items():
            rdf[col] = rdf[col].map(labels)
        # Необязательные числа — текстом: пустая ячейка остаётся пустой (а не «None»), можно вводить «2,5».
        for col in ["length", "width", "area", "perimeter", "height", "x", "y"]:
            rdf[col] = rdf[col].map(txt)
        rdf["source"] = rdf["source"].fillna("")
        rooms_ed = st.data_editor(
            rdf, num_rows="dynamic", key=f"rooms{v}", hide_index=True, use_container_width=True,
            column_order=["name", "length", "width", "area", "perimeter", "height", "x", "y", "floor_finish",
                          "wall_finish", "ceiling_finish", "wet", "screed", "plaster_walls", "source"],
            column_config={
                "name": "Помещение", "length": opt_num("Длина, м"), "width": opt_num("Ширина, м"),
                "area": opt_num("Площадь, м²"), "perimeter": opt_num("Периметр, м"),
                "height": opt_num("Высота, м", "пусто — общая высота потолков"),
                "floor_finish": st.column_config.SelectboxColumn("Пол", options=list(FLOOR_LABELS.values())),
                "wall_finish": st.column_config.SelectboxColumn("Стены", options=list(WALL_LABELS.values())),
                "ceiling_finish": st.column_config.SelectboxColumn("Потолок", options=list(CEILING_LABELS.values())),
                "wet": "Мокрая зона", "screed": "Стяжка", "plaster_walls": "Штукатурка",
                "source": "Источник",
                "x": opt_num("X на плане, м", "от левого края плана до левой стены; пусто — расположение условное"),
                "y": opt_num("Y на плане, м", "от верхнего края плана до верхней стены"),
            })

        st.subheader("Проёмы")
        odf = pd.DataFrame([o.model_dump() for o in spec.openings], columns=list(Opening.model_fields))
        odf["kind"] = odf["kind"].map(OPEN_LABELS)
        odf["room"] = odf["room"].fillna("")
        room_opts = [r for r in rooms_ed["name"].dropna().tolist()]
        open_ed = st.data_editor(
            odf, num_rows="dynamic", key=f"open{v}", hide_index=True, use_container_width=True,
            column_config={"kind": st.column_config.SelectboxColumn("Тип", options=list(OPEN_LABELS.values())),
                           "width": st.column_config.NumberColumn("Ширина, м", min_value=0.1, max_value=10.0,
                                                                  step=0.05),
                           "height": st.column_config.NumberColumn("Высота, м", min_value=0.1, max_value=6.0,
                                                                   step=0.05),
                           "count": st.column_config.NumberColumn("Кол-во", min_value=1, max_value=100, step=1),
                           "room": st.column_config.SelectboxColumn("Помещение", options=room_opts)})

        c1, c2 = st.columns(2)
        with c1:
            st.subheader("Новые перегородки")
            pdf_ = pd.DataFrame([p.model_dump() for p in spec.partitions], columns=list(Partition.model_fields))
            pdf_["material"] = pdf_["material"].map(PART_LABELS)
            pdf_["height"] = pdf_["height"].map(txt)
            pdf_["room"] = pdf_["room"].fillna("")
            part_ed = st.data_editor(
                pdf_, num_rows="dynamic", key=f"part{v}", hide_index=True, use_container_width=True,
                column_config={"length": st.column_config.NumberColumn("Длина, м", min_value=0.1, step=0.1),
                               "height": opt_num("Высота, м", "пусто — общая высота"),
                               "material": st.column_config.SelectboxColumn("Материал", options=list(PART_LABELS.values())),
                               "room": "Помещение"})
        with c2:
            st.subheader("Дополнительные работы")
            edf = pd.DataFrame([e.model_dump() for e in spec.extra_works], columns=list(ExtraWork.model_fields))
            extra_ed = st.data_editor(
                edf, num_rows="dynamic", key=f"extra{v}", hide_index=True, use_container_width=True,
                column_config={"rate_code": st.column_config.SelectboxColumn("Код", options=rates.index.tolist()),
                               "quantity": st.column_config.NumberColumn("Кол-во", min_value=0.01),
                               "reason": "Обоснование"})

        if spec.assumptions:
            with st.expander(f"Допущения ({len(spec.assumptions)})", expanded=True):
                for s in spec.assumptions:
                    st.markdown(f"- {s}")

        # --- обратная сборка ObjectSpec из таблиц
        inv = lambda d: {v_: k for k, v_ in d.items()}

        def num(x):
            if x is None or (not isinstance(x, str) and pd.isna(x)):
                return None
            s = str(x).strip().replace(",", ".").replace(" ", "")
            try:
                return float(s) if s else None
            except ValueError:
                return None

        def opt(x):
            return None if x is None or (not isinstance(x, str) and pd.isna(x)) or not str(x).strip() else str(x)

        rooms = []
        for r in rooms_ed.to_dict("records"):
            if not r.get("name") or pd.isna(r.get("name")):
                continue
            rooms.append(Room(
                name=str(r["name"]), length=num(r["length"]), width=num(r["width"]), area=num(r["area"]),
                perimeter=num(r["perimeter"]), height=num(r["height"]),
                floor_finish=inv(FLOOR_LABELS).get(r["floor_finish"], "none"),
                wall_finish=inv(WALL_LABELS).get(r["wall_finish"], "none"),
                ceiling_finish=inv(CEILING_LABELS).get(r["ceiling_finish"], "none"),
                wet=bool(r["wet"]) if not pd.isna(r["wet"]) else False,
                screed=bool(r["screed"]) if not pd.isna(r["screed"]) else False,
                plaster_walls=bool(r["plaster_walls"]) if not pd.isna(r["plaster_walls"]) else False,
                source="" if pd.isna(r["source"]) else str(r["source"]), x=num(r.get("x")), y=num(r.get("y"))))
        openings = [Opening(kind=inv(OPEN_LABELS).get(o["kind"], "door"), width=float(o["width"]),
                            height=float(o["height"]), count=int(o["count"] if not pd.isna(o["count"]) else 1),
                            room=opt(o["room"]))
                    for o in open_ed.to_dict("records") if not pd.isna(o["width"]) and not pd.isna(o["height"])]
        partitions = [Partition(length=float(p["length"]), height=num(p["height"]),
                                material=inv(PART_LABELS).get(p["material"], "gkl"),
                                room=opt(p["room"]))
                      for p in part_ed.to_dict("records") if not pd.isna(p["length"])]
        extras = [ExtraWork(rate_code=str(e["rate_code"]), quantity=float(e["quantity"]),
                            reason="" if pd.isna(e["reason"]) else str(e["reason"]))
                  for e in extra_ed.to_dict("records") if not pd.isna(e["rate_code"]) and not pd.isna(e["quantity"])]
        # площадь и периметр по длине и ширине — сразу в таблицу (таблица перестраивается один раз)
        rooms, filled = validation.autofill(rooms, ss.spec.rooms)
        spec = ObjectSpec(object_name=name, object_type=spec.object_type, ceiling_height=h, rooms=rooms,
                          openings=openings, partitions=partitions, extra_works=extras, assumptions=spec.assumptions)
        ss.spec_current = spec
        if filled and ss.get("_autofill_sig") != spec.model_dump_json():
            ss._autofill_sig = spec.model_dump_json()
            ss.spec, ss.ver = spec, ss.ver + 1
            ss._flash = "Площадь и периметр посчитаны по длине и ширине: " + ", ".join(filled)
            st.rerun()

        nameless = sum(1 for r in rooms_ed.to_dict("records")
                       if (not r.get("name") or pd.isna(r.get("name")))
                       and any(num(r.get(c)) for c in ("length", "width", "area")))
        errs, warns_in = validation.check(spec, set(rates.index))
        if nameless:
            errs.insert(0, f"Строк без названия помещения: {nameless} — они не учтены. Впишите название.")
        if errs or warns_in:
            with st.container(border=True, key="data_check"):
                st.markdown(f"**Проверка данных:** ошибок {len(errs)}, предупреждений {len(warns_in)}")
                for e_ in errs:
                    st.error(e_, icon=":material/error:")
                for w_ in warns_in:
                    st.warning(w_, icon=":material/warning:")
        else:
            st.caption(":material/check_circle: Проверка данных: ошибок не найдено.")
        spec = validation.sanitize(spec)

# ---------------------------------------------------------------- 3. смета
qty_df = est = None
floor_area = 0.0
if spec is not None:
    qty_df, est, warns = calculate(spec, rates, params)
    floor_area = float(sum(qty_df[qty_df.rate_code.isin(["FLR-04", "FLR-05", "FLR-06", "FLR-07"])].quantity))
    rooms_area = float(sum(room_geometry(r)[0] for r in spec.rooms))
    history.track(spec, est.total, rooms_area, params_dict)

with tab_est:
    feedback.step("estimate")
    if spec is None:
        st.info("Нет данных для расчёта: сначала создайте объект на вкладке «1. Исходные данные».",
                icon=":material/arrow_back:")
    elif qty_df.empty:
        st.warning("Ведомость пуста: задайте помещения и отделку на вкладке «2. Объект».")
    else:
        m1, m2, m3, m4 = st.columns(4)
        floor = floor_area
        m1.metric("ВСЕГО по смете", money(est.total))
        m2.metric("Позиций в смете", len(est.lines))
        m3.metric("Помещений", len(spec.rooms))
        m4.metric("Стоимость за м² пола", money(est.total / floor) if floor else "—")

        # Полная смета — сразу под итогом, чтобы кнопки было видно без прокрутки
        expl = ss.review.explanation if ss.review else ""
        xlsx = to_excel(spec.object_name, qty_df, est, rates, spec.assumptions)
        pdf = to_pdf(spec.object_name, est, expl, spec.assumptions)
        st.markdown("**Скачать полную смету** — смета, разбивка по помещениям, ведомость объёмов, источники цен "
                    "и допущения:")
        x1, x2, _ = st.columns([1, 1, 2])
        x1.download_button("Скачать Excel", xlsx, file_name="Смета.xlsx", type="primary", key="dl_xlsx_top",
                           icon=":material/table_view:", width="stretch",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           on_click="ignore")
        x2.download_button("Скачать PDF", pdf, file_name="Смета.pdf", type="primary", key="dl_pdf_top",
                           icon=":material/picture_as_pdf:", width="stretch", mime="application/pdf",
                           on_click="ignore")

        est_rows = est.lines[est.lines["Цена"].isin(["оценка", "частично оценка"])]
        if not est_rows.empty or spec.assumptions:
            with st.container(border=True, key="est_notes"):
                st.markdown("**Что в смете приблизительно**")
                if not est_rows.empty:
                    share = est_rows["Итого, ₸"].sum() / max(est.lines["Итого, ₸"].sum(), 1) * 100
                    st.markdown(f":orange[:material/info:] **Цена по оценке** — {len(est_rows)} поз. "
                                f"({share:.0f}% прямых затрат): у них нет открытого источника цены, уточните у "
                                "подрядчика. В таблице сметы, Excel и PDF они отмечены.")
                    st.caption("; ".join(f"{r['Код']} — {r['Наименование работ']} ({r['Цена']})"
                                         for _, r in est_rows.iterrows()))
                if spec.assumptions:
                    st.markdown(f":orange[:material/rule:] **Допущения** ({len(spec.assumptions)}) — что "
                                "принято без явных данных:")
                    for a_ in spec.assumptions:
                        st.markdown(f"- {a_}")
        for w in warns:
            st.warning(w)

        if not est.rooms.empty:
            st.subheader("Стоимость по помещениям")
            st.caption("Накладные, прибыль, непредвиденные и НДС распределены по помещениям так же, как в общей "
                       "смете, поэтому сумма строк равна итогу. Работы без привязки к помещению (вывоз мусора, "
                       "электрика на весь объект) — отдельной строкой.")
            r1, r2 = st.columns([3, 2])
            with r1:
                st.dataframe(est.rooms, hide_index=True, width="stretch", column_config={
                    **{c: st.column_config.NumberColumn(format="localized") for c in
                       ["Работы, ₸", "Материалы, ₸", "Итого с накладными и НДС, ₸"]},
                    "Доля, %": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.1f%%"),
                    "Основные статьи": st.column_config.TextColumn(width="large")})
            with r2:
                import altair as alt
                st.altair_chart(alt.Chart(est.rooms).mark_bar().encode(
                    x=alt.X("Итого с накладными и НДС, ₸:Q", title="₸, с накладными и НДС"),
                    y=alt.Y("Помещение:N", sort="-x", title=None, axis=alt.Axis(labelLimit=180)),
                    tooltip=["Помещение", alt.Tooltip("Итого с накладными и НДС, ₸:Q", format=",.0f"),
                             alt.Tooltip("Доля, %:Q")]), width="stretch")

        st.subheader("Ведомость объёмов работ")
        room_opts = [ALL_ROOMS] + list(dict.fromkeys(r for r in qty_df["room"].fillna("") if r))
        if ss.get("est_room") not in room_opts:
            ss.est_room = ALL_ROOMS
        sel_room = st.selectbox("Помещение", room_opts, key="est_room")
        qty_view = qty_df if sel_room == ALL_ROOMS else qty_df[qty_df["room"] == sel_room]
        if sel_room != ALL_ROOMS:
            st.caption(f"Строки ведомости помещения «{sel_room}»: {len(qty_view)} из {len(qty_df)}. "
                       "Смета ниже — по всему объекту.")
        st.dataframe(qty_view.rename(columns={"room": "Помещение", "rate_code": "Код", "name": "Наименование",
                                            "unit": "Ед.", "quantity": "Кол-во", "formula": "Как посчитано",
                                            "source": "Источник"}),
                     hide_index=True, use_container_width=True)
        st.subheader("Предварительная смета")
        marks = {"оценка": "⚠️ оценка", "частично оценка": "⚠️ частично оценка", "своя цена": "✏️ своя цена",
                 "нет цены": "❌ нет цены"}
        lines_view = est.lines.assign(Цена=est.lines["Цена"].map(lambda b: marks.get(b, "✓ источник")))
        cols_ = list(lines_view.columns)
        cols_.insert(cols_.index("Наименование работ") + 1, cols_.pop(cols_.index("Цена")))
        st.dataframe(lines_view[cols_],
                     hide_index=True, use_container_width=True,
                     column_config={**{c: st.column_config.NumberColumn(format="%d") for c in
                                       ["Работы, ₸", "Материалы, ₸", "Итого, ₸"]},
                                    "Цена": st.column_config.TextColumn(
                                        "Цена", help="источник — цена из прайса подрядчика или Kaspi (ссылка в "
                                                     "разделе «Расценки»); оценка — без открытого источника; "
                                                     "своя цена — вы задали её в «Расценках»")})
        st.caption("Строки с ценой по оценке отмечены ⚠️ в колонке «Цена». Значок ⤓ над таблицей сохраняет только эту таблицу в CSV; "
                   "полная смета — кнопками «Скачать Excel» и «Скачать PDF».")
        by_sec = est.lines.groupby("Раздел")["Итого, ₸"].sum().sort_values(ascending=False)
        c1, c2 = st.columns([1, 1])
        with c1:
            st.table(pd.DataFrame([(k, money(v)) for k, v in est.summary], columns=["Статья", "Сумма"]))
        with c2:
            st.bar_chart(by_sec, horizontal=True)
        d1, d2 = st.columns(2)
        d1.download_button("Скачать Excel (смета, ведомость, источники цен)", xlsx, key="dl_xlsx",
                           file_name="Смета.xlsx", use_container_width=True, icon=":material/download:",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           on_click="ignore")
        d2.download_button("Скачать PDF", pdf, file_name="Смета.pdf", key="dl_pdf",
                           mime="application/pdf", use_container_width=True, icon=":material/download:",
                           on_click="ignore")

# ---------------------------------------------------------------- 4. 3D-модель
with tab_3d:
    feedback.step("model")
    if spec is None or not spec.rooms:
        st.info("Модели пока нет: она строится по помещениям объекта. Задайте их на вкладке «2. Объект» "
                "(или распознайте объект на вкладке «1»).", icon=":material/view_in_ar:")
    else:
        scene = scene_data(spec, qty_df, rates, est.rooms if est is not None else None)
        if not scene["rooms"]:
            st.warning("У помещений нет размеров или площади — строить нечего. Впишите длину и ширину на вкладке "
                       "«2. Объект».")
        else:
            n_win = sum(o.count for o in spec.openings if o.kind == "window" and o.room)
            n_door = sum(o.count for o in spec.openings if o.kind != "window" and o.room)
            st.success(f"Модель построена: помещений {len(scene['rooms'])}, площадь пола "
                       f"{rooms_area:.1f} м², окон {n_win}, дверей {n_door}. Она обновляется вместе со сметой.",
                       icon=":material/check_circle:")
            st.caption("Наведите курсор — размеры и стоимость поверхности; щелчок — сменить отделку; кнопка "
                       "«Планировка» — расставить комнаты по плану. Подробнее — ниже.")
            first_look = ss.get("tab") == TAB_3D and not ss.get("_3d_help_seen")
            if ss.get("tab") == TAB_3D:
                ss._3d_help_seen = True
            with st.expander("Что показывает модель и как ей пользоваться", icon=":material/help:",
                             expanded=first_look):
                st.markdown(
                    "- **Что это.** Объёмная модель по таблицам вкладки «2. Объект»: пол, стены, потолок, окна и "
                    "двери каждого помещения. Цвет поверхности — выбранная отделка (ламинат, плитка, покраска…). "
                    "Так легко увидеть, что ИИ распознал комнаты и проёмы верно.\n"
                    "- **Управление.** Левая кнопка мыши — вращать, колесо — приблизить, правая кнопка — сдвинуть.\n"
                    "- **Наведите** курсор на поверхность — появятся размеры, площадь, отделка, работы и их "
                    "стоимость.\n"
                    "- **Щелчок** по поверхности открывает окно: можно сменить отделку (смета пересчитается сразу) "
                    "или перейти к смете помещения, расценке, материалу на Kaspi.\n"
                    "- **«Планировка»** (кнопка на модели) — вид сверху: перетащите комнаты как на поэтажном плане.\n"
                    "- Если модель не появилась за 10–15 секунд, обновите страницу (F5): она загружает "
                    "библиотеку three.js из интернета.")
            where = ("Помещения стоят как на плане (X и Y из чертежа, техпаспорта или «Планировки»)."
                     if scene["manual"] else
                     "Расположение помещений условное: задайте его кнопкой «Планировка» на модели — перетащите "
                     "комнаты как на поэтажном плане техпаспорта — или колонками X и Y на вкладке «2. Объект».")
            st.caption(where)
            model_view(scene, 620, key="model3d", on_change=on_model3d)
            if scene["manual"]:
                st.button("Сбросить планировку на условную", icon=":material/grid_view:", on_click=reset_layout)
            if scene["skipped"]:
                st.caption("Не показаны (нет размеров): " + ", ".join(scene["skipped"]))
            free = [o for o in spec.openings if not o.room]
            if free:
                st.caption(f"Проёмов без привязки к помещению: {sum(o.count for o in free)} — на модели не показаны. "
                           "Выберите для них помещение в таблице «Проёмы» на вкладке «2. Объект».")

# ---------------------------------------------------------------- 5. ИИ-проверка
def run_ai(label: str, fn, area: str = "ai"):
    """Запрос к ИИ с ходом выполнения; ошибка — понятным сообщением в месте area. Возвращает ответ или None."""
    t0 = time.time()
    status = st.status(label, expanded=True)
    try:
        with status:
            st.write(":material/send: Отправляю данные ИИ — обычно 10–40 секунд. Если основной сервис "
                     "перегружен, сайт сам попробует запасной, это может занять до минуты…")
            out = fn()
            st.write(":material/check: Ответ получен, разбираю…")
        status.update(label=f"Готово за {time.time() - t0:.0f} с", state="complete", expanded=False)
        return out
    except AIUnavailable as e:
        status.update(label="ИИ не ответил", state="error", expanded=False)
        feedback.notice(area, "error", *feedback.ai_error(e))
    except Exception as e:  # noqa: BLE001
        status.update(label="Ошибка", state="error", expanded=False)
        feedback.notice(area, "error", *feedback.failure(e, "обработать ответ ИИ"))
    return None


with tab_ai:
    feedback.step("ai")
    if spec is None or qty_df is None or qty_df.empty:
        st.info("Проверять пока нечего: сначала получите ведомость (вкладки «1» и «2»).",
                icon=":material/arrow_back:")
    else:
        if not ai_available():
            st.warning("ИИ не подключён на сервере, поэтому проверка недоступна. Смета считается и без неё.")
        if st.button("Проверить смету с ИИ", type="primary", icon=":material/fact_check:",
                     disabled=not ai_available()):
            res = run_ai("ИИ проверяет ведомость…",
                         lambda: review(rates, spec, qty_df.to_dict("records"), est.summary))
            if res is not None:
                ss.review = review_text.normalize_review(res, rates)
                rv_ = ss.review
                feedback.notice("ai", "success",
                                f"Проверка готова: замечаний {len(rv_.issues)}, предлагаемых позиций "
                                f"{len(rv_.suggested_items)}, уточняющих вопросов {len(rv_.questions)}.",
                                hint="просмотрите замечания ниже; нужные позиции отметьте и добавьте в смету.")
        feedback.show("ai")
        rv = review_text.normalize_review(ss.review, rates) if ss.review else None
        if rv:
            st.subheader("Объяснение итога")
            st.write(rv.explanation)
            st.subheader("Замечания")
            icon = {"error": "🔴", "warning": "🟠", "info": "🔵"}
            if not rv.issues:
                st.caption("Замечаний нет.")
            for i in rv.issues:
                st.markdown(f"{icon[i.severity]} **{i.message}**" + (f"  \n↳ {i.suggestion}" if i.suggestion else ""))
            if rv.suggested_items:
                st.subheader("Предлагаемые позиции")
                picked = []
                for k, s_ in enumerate(rv.suggested_items):
                    label, ok = review_text.suggestion_label(s_, rates)
                    if st.checkbox(label, key=f"sug{k}", disabled=not ok):
                        picked.append(s_)
                if st.button("Добавить выбранные в смету", disabled=not picked):
                    new = spec.model_copy(deep=True)
                    new.extra_works += [ExtraWork(rate_code=s_.rate_code, quantity=s_.quantity,
                                                  reason=f"по рекомендации ИИ: {s_.reason}") for s_ in picked]
                    set_spec(new, f"Добавлены рекомендации ИИ: {len(picked)}")
                    ss.review = rv.model_copy(update={"suggested_items": [x for x in rv.suggested_items
                                                                          if x not in picked]})
                    for key_ in [k_ for k_ in ss if str(k_).startswith("sug")]:
                        del ss[key_]
                    feedback.notice("ai", "success", "Добавлено в смету: "
                                    + ", ".join(f"{x.rate_code} ({review_text.fmt_qty(x.quantity)})" for x in picked)
                                    + ". Смета пересчитана.",
                                    hint="позиции видны в таблице «Дополнительные работы» на вкладке «2. Объект».",
                                    goto=("Открыть смету", TAB_ESTIMATE))
                    st.rerun()
            if rv.questions:
                st.subheader("Уточняющие вопросы")
                for q in rv.questions:
                    st.markdown(f"- {q}")
                ans = st.text_area("Ваши ответы (в свободной форме)", key="answers")
                if st.button("Пересчитать с учётом ответов", disabled=not ans.strip()):
                    new = run_ai("ИИ обновляет данные объекта по ответам…",
                                 lambda: refine_spec(rates, spec, rv.questions, ans))
                    if new is not None:
                        set_spec(review_text.normalize_spec_codes(new, rates), "ИИ уточнил данные по ответам")
                        feedback.notice("ai", "success", "Данные объекта обновлены по вашим ответам, смета "
                                        "пересчитана.", hint="проверьте изменения на вкладках «2» и «3».",
                                        goto=("Открыть смету", TAB_ESTIMATE))
                        st.rerun()

# ---------------------------------------------------------------- 6. история
with tab_hist:
    feedback.step("history")
    history.show(spec, est.total if est is not None else None,
                 rooms_area if spec is not None else 0.0, params_dict, open_version, rates)

# ---------------------------------------------------------------- раздел «Расценки»
with rates_box:
    rates_page.show(rates, base_rates, qty_df, custom=bool(rates_file))

persist.save()
