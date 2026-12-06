"""Исправления по отзывам тестеров (КТ4): запуск без ImportError, обратная связь, валидация, экспорт,
чистый текст ИИ-проверки."""
import importlib
import io
import pkgutil
import subprocess
import sys
from pathlib import Path

import pytest
from openpyxl import load_workbook
from streamlit.testing.v1 import AppTest

import core
from core import auth, calculate, feedback, load_rates
from core.export import to_excel, to_pdf
from core.home import TAB_INPUT, TAB_OBJECT
from core.models import ExtraWork, Issue, ObjectSpec, Opening, Review, Room, SuggestedItem
from core.review_text import clean_text, norm_code, normalize_review, suggestion_label
from core.validation import autofill, check, sanitize
from tests.test_core import sample_spec

ROOT = Path(__file__).resolve().parent.parent
APP = str(ROOT / "app.py")
RATES = load_rates()


def app() -> AppTest:
    return AppTest.from_file(APP, default_timeout=60)


# ---------------------------------------------------------------- запуск
@pytest.mark.parametrize("name", sorted(m.name for m in pkgutil.iter_modules(core.__path__)))
def test_every_core_module_imports(name):
    """Smoke-тест: каждый модуль core импортируется (ловит ImportError до деплоя)."""
    importlib.import_module(f"core.{name}")


def test_first_load_without_login_shows_form():
    at = app()
    at.run()
    assert not at.exception
    assert any(b.label == "Войти" for b in at.button)


STALE = f"""
import os, sys
sys.path.insert(0, {str(ROOT)!r})
os.environ["APP_STATE_DB"] = {{db!r}}
import core.rates
del core.rates.checked_on          # в памяти — старый core/rates.py, как на сервере после обновления кода
sys.modules.pop("core.rates_page", None)
from streamlit.testing.v1 import AppTest
at = AppTest.from_file({APP!r}, default_timeout=60)
at.session_state["auth_user"] = "teacher"
at.run()
print("EXC" if at.exception else "OK")
"""


def test_stale_modules_in_memory_do_not_break_start(tmp_path):
    """Тот самый ImportError (app.py → core/rates_page): старый модуль в памяти перезагружается сам."""
    out = subprocess.run([sys.executable, "-c", STALE.format(db=str(tmp_path / "s.sqlite"))],
                         capture_output=True, text=True, timeout=180, cwd=tmp_path)
    assert out.stdout.strip().endswith("OK"), out.stderr[-2000:]


# ---------------------------------------------------------------- вход и пустой объект
def test_login_feedback(monkeypatch):
    monkeypatch.setenv("APP_USERS", "ivan:" + auth.hash_password("secret-1", "abc"))
    at = app()
    at.run()
    at.button[0].click().run()                         # пустые поля
    assert any("Введите логин и пароль" in w.value for w in at.warning)
    at.text_input[0].input("ivan")
    at.text_input[1].input("wrong")
    at.button[0].click().run()
    assert any("Неверный логин или пароль" in e.value for e in at.error)
    at.text_input[1].input("secret-1")
    at.button[0].click().run()
    assert not at.exception and at.session_state["auth_user"] == "ivan"


def test_start_empty_object_gives_feedback_and_opens_object_tab():
    at = app()
    at.session_state["auth_user"] = "teacher"
    at.session_state["page"] = "app"
    at.session_state["tab"] = TAB_INPUT
    at.run()
    next(b for b in at.button if b.label.startswith("Начать с пустого объекта")).click().run()
    assert not at.exception
    assert at.session_state["tab"] == TAB_OBJECT and at.session_state["spec"].rooms == []
    assert any("Создан пустой объект" in s.value for s in at.success)


def test_recognize_without_input_explains_what_to_do():
    at = app()
    at.session_state["auth_user"] = "teacher"
    at.run()
    next(b for b in at.button if b.label == "Распознать с ИИ").click().run()
    assert not at.exception
    assert any("Нечего распознавать" in w.value and "Что делать" in w.value for w in at.warning)


# ---------------------------------------------------------------- ошибки ИИ
@pytest.mark.parametrize("raw, words", [
    ("Gemini: лимит запросов исчерпан (429), попробуйте через минуту", "лимит"),
    ("Не задан ключ ИИ: впишите GEMINI_API_KEY", "не подключён"),
    ("Нет ответа от Gemini — проверьте подключение к интернету", "не ответил"),
    ("Ответ модели оборван — упростите входные данные", "оборвался"),
    ("что-то совсем непонятное", "не смог"),
])
def test_ai_errors_in_plain_words(raw, words):
    text, hint, details = feedback.ai_error(RuntimeError(raw))
    assert words in text and hint and details == raw


# ---------------------------------------------------------------- валидация и автозаполнение
def test_autofill_area_and_perimeter():
    rooms, changed = autofill([Room(name="Кухня", length=3, width=4)], [])
    assert rooms[0].area == 12 and rooms[0].perimeter == 14 and changed == ["Кухня"]
    # длину поменяли — автоматически заполненные значения пересчитываются
    moved = rooms[0].model_copy(update={"length": 5})
    again, _ = autofill([moved], rooms)
    assert again[0].area == 20 and again[0].perimeter == 18
    # площадь, введённая вручную, не трогается
    own = Room(name="Зал", length=5, width=4, area=18.5)
    kept, _ = autofill([own.model_copy(update={"width": 4.2})], [own])
    assert kept[0].area == 18.5 and kept[0].perimeter == 18.4
    # без длины и ширины ничего не придумывается
    assert autofill([Room(name="Санузел", area=4)], [])[0][0].perimeter is None


def test_autofilled_values_keep_formula():
    spec = ObjectSpec(rooms=autofill([Room(name="К", length=3, width=4, floor_finish="laminate")], [])[0])
    qty, _, _ = calculate(spec, RATES)
    assert "задано" not in " ".join(qty["formula"]) and "3.0×4.0" in " ".join(qty["formula"])


def test_validation_finds_bad_input():
    spec = ObjectSpec(rooms=[Room(name="Кухня", length=-3, width=4), Room(name="Кухня", area=10),
                             Room(name="Пустая")],
                      openings=[Opening(kind="door", width=0.9, height=2.1, room="Балкон"),
                                Opening(kind="window", width=-1, height=1.5)])
    errors, warns = check(spec, set(RATES.index))
    text = " ".join(errors + warns)
    assert "длина -3" in text and "встречается 2 раза" in text and "«Пустая»: нет ни длины" in text
    assert "«Балкон»" in text and "размеры должны быть больше нуля" in text
    clean = sanitize(spec)
    assert clean.rooms[0].length is None and len(clean.openings) == 1
    _, est, _ = calculate(clean, RATES)
    assert est.total >= 0


def test_valid_object_has_no_errors():
    errors, _ = check(sample_spec(), set(RATES.index))
    assert errors == []


# ---------------------------------------------------------------- смета: оценка, допущения, экспорт
def estimated_spec() -> ObjectSpec:
    spec = sample_spec()
    spec.extra_works = spec.extra_works + [ExtraWork(rate_code="OTH-02", quantity=2, reason="подъём")]
    spec.assumptions = ["Высота потолков принята 2,7 м"]
    return spec


def test_estimate_marks_estimated_prices():
    _, est, _ = calculate(estimated_spec(), RATES)
    assert "Цена" in est.lines.columns
    row = est.lines[est.lines["Код"] == "OTH-02"].iloc[0]
    assert row["Цена"] == RATES.loc["OTH-02", "note"] == "оценка"
    assert set(est.lines["Цена"]) <= {"источник", "оценка", "частично оценка", "своя цена", "нет цены"}


def test_excel_and_pdf_show_estimates_and_assumptions():
    spec = estimated_spec()
    qty, est, _ = calculate(spec, RATES)
    wb = load_workbook(io.BytesIO(to_excel(spec.object_name, qty, est, RATES, spec.assumptions)))
    cells = [str(c.value) for row in wb["Смета"].iter_rows() for c in row if c.value is not None]
    assert any("Допущения" in c for c in cells) and any("Высота потолков принята" in c for c in cells)
    assert any("выделены жёлтым" in c for c in cells)
    pdf = to_pdf(spec.object_name, est, "Пояснение <тест> & итог", spec.assumptions)
    assert pdf.startswith(b"%PDF") and len(pdf) > 3000


def test_estimate_tab_has_excel_and_pdf_near_total():
    at = app()
    at.session_state["auth_user"] = "teacher"
    at.session_state["spec"] = estimated_spec()
    at.session_state["ver"] = 1
    at.run()
    assert not at.exception
    labels = [b.proto.label for b in at.get("download_button")]
    assert "Скачать Excel" in labels and "Скачать PDF" in labels


# ---------------------------------------------------------------- ИИ-проверка: чистый текст
def test_codes_and_duplicates_are_cleaned():
    assert norm_code("ОТН-02") == norm_code("oth 2") == norm_code("OTH02") == "OTH-02"
    assert clean_text("ОТН-02 — ОТН-02", RATES.index) == "OTH-02"
    assert clean_text("Площадь 12 м2", RATES.index) == "Площадь 12 м²"
    rv = Review(issues=[Issue(severity="warning", message="Нет вывоза мусора", suggestion="Нет вывоза мусора"),
                        Issue(severity="warning", message="Нет вывоза мусора", suggestion="повтор")],
                questions=["Есть лифт?", "Есть лифт?"],
                suggested_items=[SuggestedItem(rate_code="ОТН-02", quantity=1.5, reason="подъём без лифта"),
                                 SuggestedItem(rate_code="OTH-02", quantity=1.5, reason="повтор")],
                explanation="Итог")
    clean = normalize_review(rv, RATES)
    assert len(clean.issues) == 1 and clean.issues[0].suggestion == ""
    assert clean.questions == ["Есть лифт?"]
    assert [s.rate_code for s in clean.suggested_items] == ["OTH-02"]
    label, ok = suggestion_label(clean.suggested_items[0], RATES)
    assert ok and label.count("OTH-02") == 1 and RATES.loc["OTH-02", "name"] in label and "1,5 т" in label
    label, ok = suggestion_label(SuggestedItem(rate_code="ZZZ-99", quantity=1, reason="x"), RATES)
    assert not ok and "нет в справочнике" in label
