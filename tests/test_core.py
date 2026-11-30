import json
from pathlib import Path

import pytest

from core import calculate, load_rates
from core.dxf_reader import read_dxf
from core.export import to_excel, to_pdf
from core.models import ExtraWork, ObjectSpec, Opening, Room

ROOT = Path(__file__).resolve().parent.parent
RATES = load_rates()


def sample_spec():
    return ObjectSpec(
        object_name="Тест", ceiling_height=2.7,
        rooms=[Room(name="Комната", length=5, width=4, floor_finish="laminate", wall_finish="paint",
                    ceiling_finish="stretch", screed=True),
               Room(name="Санузел", length=2, width=1.5, floor_finish="porcelain_tile", wall_finish="tile",
                    ceiling_finish="rack", wet=True)],
        openings=[Opening(kind="door", width=0.9, height=2.1, room="Комната"),
                  Opening(kind="window", width=1.5, height=1.5, room="Комната")],
        extra_works=[ExtraWork(rate_code="ELE-03", quantity=6, reason="6 розеток")],
    )


def q(df, code, room=None):
    d = df[df.rate_code == code]
    if room:
        d = d[d.room == room]
    return round(d.quantity.sum(), 2)


def test_quantities_formulas():
    df, est, warns = calculate(sample_spec(), RATES)
    assert q(df, "FLR-04", "Комната") == 20.0                       # 5×4
    # стены: P=18, h=2.7 -> 48.6; минус дверь 1.89 и окно 2.25 = 44.46
    assert q(df, "WAL-04", "Комната") == 44.46
    assert q(df, "FLR-08", "Комната") == 17.1                       # 18 − 0.9
    assert q(df, "FLR-03", "Санузел") == 4.4                        # 3 + 0.2×7
    assert q(df, "WAL-06", "Санузел") == 18.9                       # 7×2.7
    assert q(df, "OPN-05") == 4.5                                   # 2×1.5+1.5
    assert q(df, "ELE-03") == 6
    assert not warns
    assert est.total > 0
    assert est.summary[-1][0] == "ВСЕГО по смете"


def test_estimate_math():
    _, est, _ = calculate(sample_spec(), RATES)
    s = dict(est.summary)
    assert s["Прямые затраты"] == s["Стоимость работ"] + s["Стоимость материалов"]
    assert abs(s["ВСЕГО по смете"] - s["Итого без НДС"] * 1.16) <= 2


def test_area_only_room_warns():
    spec = ObjectSpec(rooms=[Room(name="Зал", area=16, floor_finish="laminate")])
    df, _, warns = calculate(spec, RATES)
    assert q(df, "FLR-08") == 16.0  # периметр 4×√16
    assert any("периметр" in w for w in warns)


def test_unknown_room_opening_warns():
    spec = sample_spec()
    spec.openings.append(Opening(kind="door", width=0.8, height=2.0, room="Кладовка"))
    _, _, warns = calculate(spec, RATES)
    assert any("Кладовка" in w for w in warns)


def test_dxf_sample():
    path = ROOT / "samples" / "квартира_2к.dxf"
    if not path.exists():
        pytest.skip("сначала запустите samples/make_sample_dxf.py")
    spec = read_dxf(path)
    names = {r.name: r for r in spec.rooms}
    assert set(names) == {"Гостиная", "Спальня", "Кухня", "Коридор", "Санузел"}
    assert names["Гостиная"].area == 20.0 and names["Гостиная"].perimeter == 18.0
    kinds = [o.kind for o in spec.openings]
    assert kinds.count("door") == 4 and kinds.count("window") == 3 and kinds.count("entrance_door") == 1
    assert all(o.room for o in spec.openings)
    assert [round(p.length, 2) for p in spec.partitions] == [2.5]
    win = next(o for o in spec.openings if o.kind == "window")
    assert win.width == 1.5


def test_extra_work_duplicate_of_formula_is_dropped():
    from core.models import ExtraWork
    spec = sample_spec()
    base_qty, base_est, _ = calculate(spec, RATES)
    auto = base_qty["Код"].iloc[0] if "Код" in base_qty else None
    code = auto or "FLR-04"
    spec.extra_works.append(ExtraWork(rate_code=code, quantity=100, reason="дубль от ИИ"))
    _, est, warns = calculate(spec, RATES)
    assert est.total == base_est.total
    assert any(code in w and "уже посчитана" in w for w in warns)


def test_rates_with_russian_headers(tmp_path):
    f = tmp_path / "расценки.csv"
    f.write_text("Код,Раздел,Наименование,Ед.,Цена работ,Цена материалов\nX-1,Полы,Ламинат,м2,1500,2500\n",
                 encoding="utf-8")
    r = load_rates(str(f))
    assert r.loc["X-1", "price_work"] == 1500 and r.loc["X-1", "unit"] == "м2"


def test_every_price_has_source():
    for r in RATES.itertuples():
        if r.price_work > 0:
            assert r.source_work.strip() not in ("", "—"), r.code
        if r.price_material > 0:
            assert r.source_material.strip() not in ("", "—"), r.code
        assert ("оценка" in r.source_work + r.source_material) == ("оценка" in r.note), r.code


def test_excel_has_price_sources():
    import openpyxl, io
    df, est, _ = calculate(sample_spec(), RATES)
    wb = openpyxl.load_workbook(io.BytesIO(to_excel("Тест", df, est, RATES)))
    assert "Источники цен" in wb.sheetnames
    assert wb["Источники цен"].max_row - 1 == df["rate_code"].nunique()


def test_exports():
    df, est, _ = calculate(sample_spec(), RATES)
    assert to_excel("Тест", df, est)[:2] == b"PK"
    assert to_pdf("Тест", est, "Пояснение")[:4] == b"%PDF"


def test_room_breakdown_sums_to_total():
    """Сумма по помещениям равна итогу сметы; работы без помещения — отдельной строкой."""
    from core.estimate import COMMON_ROOM, EstimateParams

    for p in (EstimateParams(), EstimateParams(vat_enabled=False, overhead_pct=15, contingency_pct=0)):
        df, est, _ = calculate(sample_spec(), RATES, p)
        rooms = est.rooms
        assert list(rooms["Помещение"]) == ["Комната", "Санузел", COMMON_ROOM]  # ELE-03 без помещения
        assert rooms["Итого с накладными и НДС, ₸"].sum() == est.total
        assert abs(rooms["Доля, %"].sum() - 100) < 0.5
        direct = dict(est.summary)["Прямые затраты"]
        assert abs((rooms["Работы, ₸"] + rooms["Материалы, ₸"]).sum() - direct) <= len(est.lines)
    wet = rooms.set_index("Помещение").loc["Санузел", "Основные статьи"]
    assert wet  # три самые дорогие статьи помещения


def test_room_breakdown_in_excel():
    import openpyxl, io
    df, est, _ = calculate(sample_spec(), RATES)
    wb = openpyxl.load_workbook(io.BytesIO(to_excel("Тест", df, est, RATES)))
    ws = wb["По помещениям"]
    assert wb.sheetnames.index("По помещениям") == 1
    assert ws["A4"].value == "Комната"
    assert ws.cell(row=4 + len(est.rooms), column=4).value == est.total


def test_ai_request_shape(monkeypatch):
    """Проверяем, что запрос к Gemini собирается корректно (без реального вызова API)."""
    from types import SimpleNamespace

    from google.genai import types

    from core import ai

    captured = {}
    spec_json = sample_spec().model_dump_json()

    def generate_content(**kw):
        captured.update(kw)
        return types.GenerateContentResponse(candidates=[types.Candidate(
            content=types.Content(role="model", parts=[types.Part(text=spec_json)]),
            finish_reason=types.FinishReason.STOP)])

    fake = SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))
    monkeypatch.setenv("GEMINI_API_KEY", "x")
    monkeypatch.setenv("AI_PROVIDERS", "gemini")
    monkeypatch.setattr(ai, "_client", lambda: fake)
    out = ai.extract_spec(RATES, "квартира", [("plan.pdf", b"%PDF-1.4 test")])
    assert isinstance(out, ObjectSpec) and out.rooms[0].name == "Комната"
    assert captured["model"] == ai.MODEL
    cfg = captured["config"]
    assert cfg.response_mime_type == "application/json"
    assert cfg.response_json_schema == ObjectSpec.model_json_schema()
    assert "FLR-04" in cfg.system_instruction
    first = captured["contents"][0]
    assert first.inline_data.mime_type == "application/pdf"
    assert "квартира" in captured["contents"][-1]
    # реальная сериализация запроса SDK не падает на нашей схеме
    types.GenerateContentConfig.model_validate(cfg.model_dump())


def test_ai_fallback_on_overload(monkeypatch):
    """Если основная модель перегружена (503), запрос уходит на запасную."""
    from types import SimpleNamespace

    from google.genai import errors, types

    from core import ai

    tried = []
    spec_json = sample_spec().model_dump_json()

    def generate_content(model, **kw):
        tried.append(model)
        if len(tried) == 1:
            raise errors.ServerError(503, {"error": {"code": 503, "message": "high demand", "status": "UNAVAILABLE"}})
        return types.GenerateContentResponse(candidates=[types.Candidate(
            content=types.Content(role="model", parts=[types.Part(text=spec_json)]),
            finish_reason=types.FinishReason.STOP)])

    monkeypatch.setenv("GEMINI_API_KEY", "x")
    monkeypatch.setenv("AI_PROVIDERS", "gemini")
    monkeypatch.setattr(ai, "_client", lambda: SimpleNamespace(models=SimpleNamespace(generate_content=generate_content)))
    ai.extract_spec(RATES, "квартира")
    assert tried == [ai.MODEL, ai.FALLBACK_MODELS[0]]
    assert ai.last_model == ai.FALLBACK_MODELS[0]


def _fake_groq(spec_json, calls):
    from types import SimpleNamespace

    def create(**kw):
        calls.append(kw)
        text = "Спальня 4.0 x 3.5 м" if kw["model"] == "vision" else spec_json
        return SimpleNamespace(choices=[SimpleNamespace(finish_reason="stop",
                                                        message=SimpleNamespace(content=text))])
    return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))


def test_groq_takes_over_when_gemini_busy(monkeypatch):
    """Gemini перегружен -> запрос уходит в Groq; картинка сначала переписывается vision-моделью."""
    from core import ai

    monkeypatch.setenv("GEMINI_API_KEY", "x")
    monkeypatch.setenv("GROQ_API_KEY", "y")
    monkeypatch.setenv("AI_PROVIDERS", "gemini,groq")
    monkeypatch.setattr(ai, "GROQ_VISION_MODEL", "vision")

    def busy(*a, **kw):
        raise ai.ProviderBusy("Gemini перегружен")

    calls = []
    monkeypatch.setattr(ai, "_gemini_parse", busy)
    monkeypatch.setattr(ai, "_groq_client", lambda: _fake_groq(sample_spec().model_dump_json(), calls))
    out = ai.extract_spec(RATES, "квартира", [("plan.png", b"\x89PNG fake")])
    assert isinstance(out, ObjectSpec) and out.rooms[0].name == "Комната"
    assert [c["model"] for c in calls] == ["vision", ai.GROQ_MODEL]
    assert calls[0]["messages"][0]["content"][1]["image_url"]["url"].startswith("data:image/png;base64,")
    final = calls[1]
    assert final["response_format"]["json_schema"]["schema"] == ObjectSpec.model_json_schema()
    assert "FLR-04" in final["messages"][0]["content"]
    assert "Спальня 4.0 x 3.5 м" in final["messages"][1]["content"]
    assert ai.last_model == ai.GROQ_MODEL


def test_opencode_is_first_by_default(monkeypatch):
    """По умолчанию первым идёт OpenCode (/chat/completions); JSON в ```-обёртке разбирается."""
    import httpx
    from types import SimpleNamespace
    from core import ai

    monkeypatch.setenv("GEMINI_API_KEY", "x")
    monkeypatch.setenv("GROQ_API_KEY", "y")
    monkeypatch.setenv("OPENCODE_API_KEY", "z")
    monkeypatch.delenv("AI_PROVIDERS", raising=False)
    assert ai.providers() == ["opencode", "groq", "gemini"]

    def busy(*a, **kw):
        raise AssertionError("до Groq и Gemini дело дойти не должно")

    calls = []

    def post(url, json, headers, timeout):
        calls.append((url, json, headers))
        content = "```json\n" + sample_spec().model_dump_json() + "\n```"
        return SimpleNamespace(status_code=200, text="", json=lambda: {
            "choices": [{"finish_reason": "stop", "message": {"content": content}}]})

    monkeypatch.setattr(ai, "_gemini_parse", busy)
    monkeypatch.setattr(ai, "_groq_parse", busy)
    monkeypatch.setattr(httpx, "post", post)
    out = ai.extract_spec(RATES, "квартира 2 комнаты")
    assert out.rooms[0].name == "Комната"
    url, payload, headers = calls[0]
    assert url == ai.OPENCODE_BASE_URL + "/chat/completions"
    assert headers["Authorization"] == "Bearer z"
    assert payload["model"] == ai.OPENCODE_MODEL and payload["response_format"] == {"type": "json_object"}
    assert "FLR-04" in payload["messages"][0]["content"] and "JSON-схема" in payload["messages"][0]["content"]
    assert ai.last_model == ai.OPENCODE_MODEL


def test_opencode_bad_key_and_files(monkeypatch):
    import httpx
    from types import SimpleNamespace
    from core import ai

    monkeypatch.setenv("OPENCODE_API_KEY", "z")
    monkeypatch.setenv("AI_PROVIDERS", "opencode")
    with pytest.raises(ai.AIUnavailable, match="PDF"):
        ai.extract_spec(RATES, "квартира", [("plan.pdf", b"%PDF-1.4")])
    monkeypatch.setattr(httpx, "post", lambda *a, **kw: SimpleNamespace(status_code=401, text="unauthorized"))
    with pytest.raises(ai.AIUnavailable, match="OPENCODE_API_KEY"):
        ai.extract_spec(RATES, "квартира")


def test_opencode_busy_falls_back_to_groq_then_gemini(monkeypatch):
    """OpenCode в лимите -> Groq в лимите -> отвечает Gemini."""
    from core import ai

    monkeypatch.setenv("GEMINI_API_KEY", "x")
    monkeypatch.setenv("GROQ_API_KEY", "y")
    monkeypatch.setenv("OPENCODE_API_KEY", "z")
    monkeypatch.delenv("AI_PROVIDERS", raising=False)
    order = []

    def busy(name):
        def f(*a, **kw):
            order.append(name)
            raise ai.ProviderBusy(f"{name}: исчерпан лимит запросов (код 429)")
        return f

    def gemini(*a, **kw):
        order.append("gemini")
        return sample_spec()

    monkeypatch.setattr(ai, "_opencode_parse", busy("opencode"))
    monkeypatch.setattr(ai, "_groq_parse", busy("groq"))
    monkeypatch.setattr(ai, "_gemini_parse", gemini)
    assert ai.extract_spec(RATES, "квартира").rooms[0].name == "Комната"
    assert order == ["opencode", "groq", "gemini"]


def test_groq_skips_pdf(monkeypatch):
    from core import ai

    monkeypatch.setenv("GROQ_API_KEY", "y")
    monkeypatch.setenv("AI_PROVIDERS", "groq")
    monkeypatch.setattr(ai, "_groq_client", lambda: _fake_groq("{}", []))
    with pytest.raises(ai.AIUnavailable, match="PDF"):
        ai.extract_spec(RATES, "квартира", [("plan.pdf", b"%PDF-1.4")])


def test_dxf_old_encoding_and_room_numbers(tmp_path):
    """R2000 пишет кириллицу как \\U+XXXX; номер комнаты в подписи не путается с площадью."""
    import ezdxf
    doc = ezdxf.new("R2000")
    msp = doc.modelspace()
    for i, (x, label) in enumerate([(0, "Спальня 1"), (5, "Спальня 2"), (10, "Гостиная 21,5 м2")]):
        msp.add_lwpolyline([(x, 0), (x + 4, 0), (x + 4, 4), (x, 4)], close=True, dxfattribs={"layer": "ROOMS"})
        msp.add_text(label, dxfattribs={"height": 0.2}).set_placement((x + 1, 2))
    path = tmp_path / "old.dxf"
    doc.saveas(path)
    assert "\\U+" in path.read_text(errors="ignore")  # кириллица действительно закодирована
    assert [r.name for r in read_dxf(path).rooms] == ["Спальня 1", "Спальня 2", "Гостиная"]
