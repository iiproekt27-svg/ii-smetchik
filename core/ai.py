"""ИИ-часть сметчика: OpenCode Zen (основной), затем Groq и Google Gemini, если предыдущий не ответил.

1. extract_spec  — читает описание / PDF / скан чертежа (+ геометрию из DXF) и
                   возвращает структурированное ObjectSpec (размеры, отделка, проёмы).
2. refine_spec   — обновляет ObjectSpec по ответам пользователя на уточняющие вопросы.
3. review        — проверяет ведомость: пропуски и противоречия, вопросы,
                   предлагаемые позиции и объяснение итога простым языком.

Арифметику ИИ не делает: объёмы и стоимость считает quantities.py / estimate.py.
"""
from __future__ import annotations

import base64
import json
import os
import sys
import time
from typing import List, Optional, Sequence, Tuple

from dotenv import load_dotenv
from google import genai
from google.genai import errors, types
from pydantic import ValidationError

from .models import ObjectSpec, Review
from .openings import link_openings
from .rates import catalog_text

load_dotenv()

# Самая новая Flash-модель из списка доступных (есть бесплатный уровень); меняется в .env.
MODEL = os.getenv("GEMINI_MODEL") or "gemini-3.8-flash"
# Запасные модели: если основная перегружена (503), упёрлась в лимит (429) или недоступна (404).
FALLBACK_MODELS = [m.strip() for m in os.getenv("GEMINI_FALLBACK_MODELS",
                                                "gemini-3.7-flash,gemini-3.6-flash,gemini-3.5-flash,"
                                                "gemini-3.5-flash-lite").split(",")
                   if m.strip() and m.strip() != MODEL]
RETRYABLE = {404, 429, 500, 503, 504}
TIMEOUT_MS = int(os.getenv("GEMINI_TIMEOUT_S", "240")) * 1000
PAUSE_S = 15
MIME_TYPES = {"pdf": "application/pdf", "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg",
              "webp": "image/webp"}

SYSTEM_EXTRACT = """Ты — опытный инженер-сметчик в Казахстане. Твоя задача — прочитать исходные данные
об объекте (текстовое описание, PDF или скан чертежа, геометрию из DXF) и заполнить
структуру ObjectSpec для расчёта ведомости объёмов работ. Отвечай только JSON по заданной схеме.

Правила:
- Все размеры переводи в метры (2700 мм -> 2.7). Площади — в м².
- Для каждого помещения укажи длину и ширину, если они есть; иначе площадь и, если известен, периметр.
- В поле source помещения коротко укажи, откуда взяты данные (цитата из описания, «план, лист 1», «DXF»).
- Если дана геометрия из DXF — она точная: не меняй площади и периметры, только дополняй отделку,
  высоты и виды работ из текста.
- Отделку выбирай по описанию: floor_finish, wall_finish, ceiling_finish. Если в описании «под ключ»
  без деталей — ставь типовую: жилые комнаты ламинат + покраска/обои + натяжной потолок,
  санузлы плитка на пол и стены + гидроизоляция (wet=true), кухня — керамогранит или ламинат.
  Каждое такое предположение запиши в assumptions.
- screed=true, если упомянута стяжка или «черновой ремонт», «новостройка без отделки».
  plaster_walls=true, если упомянуты штукатурка/выравнивание стен или голые стены новостройки.
- Технический паспорт (поэтажный план + экспликация): названия и площади помещений бери из экспликации,
  номер помещения на плане пиши в начале названия («2. Жилая комната»), высоту — из экспликации или плана.
  Если на плане видны размеры комнат, заполни length (по горизонтали плана) и width (по вертикали) так,
  чтобы length×width совпадало с площадью из экспликации, а также x и y — расстояние в метрах от левого
  и от верхнего края плана до левой и верхней стены помещения, чтобы комнаты стояли как на плане.
  Если масштаб плана не понятен — x и y оставь пустыми.
- Проёмы: двери межкомнатные (door), входная (entrance_door), окна (window), с размерами в метрах.
  У КАЖДОГО проёма обязательно заполни room — точное имя помещения из rooms: без него проём не вычтется
  из площади стен. Если однотипные проёмы стоят в разных помещениях, сделай отдельную запись на каждое
  помещение (count — сколько их там), а не одну общую запись. Если в описании не сказано, где проём,
  ставь по-типовому: окна — в жилые комнаты и кухню, межкомнатные двери — по одной в каждую комнату,
  кухню и санузел, входная дверь — в коридор или прихожую; такую привязку запиши в assumptions.
- Работы, которые не выражаются через поля помещений (электрика, сантехника, демонтаж, вывоз мусора,
  радиаторы, кладка, кровля и т.п.), добавляй в extra_works ТОЛЬКО с кодами из справочника ниже,
  с количеством и пояснением, как оно получено (например «3 розетки на комнату × 4 комнаты»).
- НЕ добавляй в extra_works то, что программа считает сама по полям помещений и проёмов: стяжку (screed),
  гидроизоляцию (wet), штукатурку (plaster_walls), покрытия пола, стен и потолка, плинтус, двери, окна,
  откосы, перегородки и уборку после ремонта. Иначе эти работы посчитаются дважды.
- Ничего не выдумывай молча: любое допущение — в assumptions. Если данных нет совсем — оставь поле пустым.
- Все тексты (object_name, названия помещений, source, reason, assumptions) пиши только по-русски.

Справочник расценок (код | раздел | наименование | ед.):
{catalog}
"""

SYSTEM_REVIEW = """Ты — главный сметчик, который проверяет ведомость объёмов работ и предварительную смету,
подготовленные младшим специалистом. Отвечай только по-русски (все тексты внутри JSON — на русском языке),
конкретно, с цифрами, только JSON по заданной схеме.

Найди:
1. issues — пропущенные или противоречивые позиции, подозрительные размеры (например, санузел 40 м²,
   высота 5 м в квартире, плитка без гидроизоляции в мокрой зоне, окна без откосов, электрика не учтена).
   severity: error — явная ошибка, warning — вероятный пропуск, info — замечание.
2. questions — 2–6 уточняющих вопросов заказчику, ответы на которые сильнее всего меняют стоимость.
3. suggested_items — позиции, которые стоит добавить, ТОЛЬКО с кодами из справочника, с количеством
   и обоснованием расчёта количества. Не дублируй позиции, которые уже есть в ведомости (такие коды
   программа отбросит); если объём существующей позиции неверен — напиши об этом в issues.
4. explanation — объяснение итога простым языком для заказчика (5–8 предложений): из чего складывается
   сумма, какие 3 раздела самые дорогие, что не вошло и насколько смета предварительная.

Справочник расценок (код | раздел | наименование | ед.):
{catalog}
"""


class AIUnavailable(RuntimeError):
    pass


class ProviderBusy(AIUnavailable):
    """Провайдер временно недоступен (перегрузка, лимит, таймаут) — можно попробовать другой."""


def _api_key() -> Optional[str]:
    return os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")


def _groq_key() -> Optional[str]:
    return os.getenv("GROQ_API_KEY")


def _opencode_key() -> Optional[str]:
    return os.getenv("OPENCODE_API_KEY")


def providers() -> List[str]:
    """Провайдеры с ключами, в порядке AI_PROVIDERS (по умолчанию OpenCode, затем Groq, затем Gemini)."""
    have = {"gemini": bool(_api_key()), "groq": bool(_groq_key()), "opencode": bool(_opencode_key())}
    order = [p.strip().lower() for p in os.getenv("AI_PROVIDERS", "opencode,groq,gemini").split(",")]
    return [p for p in order if have.get(p)]


def ai_available() -> bool:
    return bool(providers())


def _client() -> genai.Client:
    if not _api_key():
        raise AIUnavailable("Не задан GEMINI_API_KEY — впишите ключ в файл .env")
    return genai.Client(api_key=_api_key())


last_model: Optional[str] = None  # какая модель ответила последней (показывается в интерфейсе)

_CODES_RU = {400: "некорректный запрос", 401: "неверный ключ", 403: "доступ запрещён", 404: "модель не найдена",
             413: "запрос слишком большой", 429: "исчерпан лимит запросов", 500: "ошибка сервера",
             503: "сервер перегружен", 504: "сервер не успел ответить"}


def _code_ru(code) -> str:
    return f"{_CODES_RU.get(code, 'ошибка')} (код {code})"


def _generate(client, contents, config):
    global last_model
    chain = [MODEL] + FALLBACK_MODELS
    # Без запасного провайдера — второй проход после паузы: перегрузки у Gemini обычно короткие.
    models = chain + chain if len(providers()) < 2 else chain
    for i, model in enumerate(models):
        if i == len(chain):
            print(f"[ИИ] все модели заняты, жду {PAUSE_S} с и пробую снова", file=sys.stderr)
            time.sleep(PAUSE_S)
        try:
            resp = client.models.generate_content(model=model, contents=contents, config=config)
            last_model = model
            return resp
        except errors.APIError as e:
            print(f"[ИИ] {model}: {_code_ru(e.code)} — пробую следующую модель", file=sys.stderr)
            if e.code not in RETRYABLE or i == len(models) - 1:
                raise
        except Exception as e:  # таймаут или обрыв соединения
            if "timeout" not in type(e).__name__.lower() or i == len(models) - 1:
                raise
            print(f"[ИИ] {model}: нет ответа (таймаут), пробую следующую модель", file=sys.stderr)


def _parse(system: str, contents: list, model_cls):
    """Структурированный ответ по Pydantic-схеме: провайдеры по очереди, при перегрузке — следующий."""
    order = providers()
    if not order:
        raise AIUnavailable("Не задан ключ ИИ: впишите GEMINI_API_KEY, GROQ_API_KEY или OPENCODE_API_KEY "
                            "в файл .env")
    errors_seen = []
    for prov in order:
        try:
            if prov == "gemini":
                return _gemini_parse(system, contents, model_cls)
            if prov == "opencode":
                return _opencode_parse(system, contents, model_cls)
            return _groq_parse(system, contents, model_cls)
        except ProviderBusy as e:
            print(f"[ИИ] {prov} недоступен: {e}", file=sys.stderr)
            errors_seen.append(str(e))
    raise AIUnavailable(" / ".join(errors_seen))


# ---------------------------------------------------------------- Groq (второй по очереди)
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
GROQ_VISION_MODEL = os.getenv("GROQ_VISION_MODEL", "qwen/qwen3.8-27b")
GROQ_MAX_OUT = int(os.getenv("GROQ_MAX_OUT", "4000"))
TRANSCRIBE_PROMPT = ("Это чертёж или фото объекта для сметы. Перепиши всё, что важно для ведомости объёмов: "
                     "названия помещений, все размеры и площади с единицами, высоты, отделку, двери и окна "
                     "с размерами и к какому помещению относятся, примечания и спецификации. Только факты с "
                     "изображения, без догадок.")


def _groq_client():
    import groq
    # При 429 SDK сам ждёт время из заголовка retry-after (лимит токенов в минуту на бесплатном тарифе).
    return groq.Groq(api_key=_groq_key(), timeout=120, max_retries=3)


def _groq_call(client, **kw):
    import groq
    global last_model
    try:
        resp = client.chat.completions.create(**kw)
    except groq.AuthenticationError as e:
        raise AIUnavailable("Неверный ключ GROQ_API_KEY") from e
    except (groq.RateLimitError, groq.InternalServerError, groq.APITimeoutError, groq.APIConnectionError) as e:
        why = {"RateLimitError": "исчерпан лимит запросов", "InternalServerError": "ошибка сервера",
               "APITimeoutError": "нет ответа (таймаут)", "APIConnectionError": "нет соединения"}
        raise ProviderBusy(f"Groq временно недоступен: {why.get(type(e).__name__, 'ошибка')}") from e
    except groq.APIStatusError as e:
        if e.status_code == 413:
            raise ProviderBusy("Groq: запрос больше лимита бесплатного тарифа (413)") from e
        raise ProviderBusy(f"Groq: {_code_ru(e.status_code)}") from e
    last_model = kw["model"]
    return resp.choices[0]


def _groq_parse(system: str, contents: list, model_cls):
    """Groq: текст -> gpt-oss (JSON по схеме). Картинки сначала «переписывает» в текст vision-модель."""
    client = _groq_client()
    texts = []
    for c in contents:
        if isinstance(c, str):
            texts.append(c)
            continue
        mime, data = c.inline_data.mime_type, c.inline_data.data
        if not mime.startswith("image/"):
            raise ProviderBusy("Groq не читает PDF — для PDF нужен Gemini (загрузите PNG/JPG или повторите позже)")
        url = f"data:{mime};base64," + base64.b64encode(data).decode()
        ch = _groq_call(client, model=GROQ_VISION_MODEL, temperature=0.1, messages=[{"role": "user", "content": [
            {"type": "text", "text": TRANSCRIBE_PROMPT}, {"type": "image_url", "image_url": {"url": url}}]}])
        texts.insert(0, "Содержимое изображения (распознано vision-моделью):\n" + (ch.message.content or ""))
    ch = _groq_call(
        # Groq считает max_completion_tokens в лимит токенов в минуту, поэтому держим его небольшим.
        client, model=GROQ_MODEL, temperature=0.2, max_completion_tokens=GROQ_MAX_OUT, reasoning_effort="low",
        messages=[{"role": "system", "content": system}, {"role": "user", "content": "\n\n".join(texts)}],
        response_format={"type": "json_schema",
                         "json_schema": {"name": model_cls.__name__, "schema": model_cls.model_json_schema()}})
    if ch.finish_reason == "length":
        raise AIUnavailable("Ответ модели оборван — упростите входные данные")
    try:
        return model_cls.model_validate_json(ch.message.content or "")
    except ValidationError as e:
        print(f"[ИИ] groq: ответ не по схеме: {e.errors()[:3]} | {(ch.message.content or '')[:300]}", file=sys.stderr)
        raise ProviderBusy("Groq вернул данные не по схеме") from e


# ---------------------------------------------------------------- OpenCode Zen (первый по очереди)
OPENCODE_BASE_URL = os.getenv("OPENCODE_BASE_URL", "https://opencode.ai/zen/v1").rstrip("/")
OPENCODE_MODEL = os.getenv("OPENCODE_MODEL", "deepseek-v4.1-flash")
OPENCODE_MAX_OUT = int(os.getenv("OPENCODE_MAX_OUT", "16000"))


def _opencode_post(payload: dict) -> dict:
    import httpx
    try:
        r = httpx.post(f"{OPENCODE_BASE_URL}/chat/completions", json=payload, timeout=180,
                       headers={"Authorization": f"Bearer {_opencode_key()}"})
    except httpx.HTTPError as e:
        raise ProviderBusy("Нет ответа от OpenCode — проверьте подключение к интернету") from e
    if r.status_code in (401, 403):
        raise ProviderBusy("Неверный ключ OPENCODE_API_KEY")
    if r.status_code == 402:
        raise ProviderBusy("На счёте OpenCode нет средств — пополните баланс в консоли OpenCode")
    if r.status_code >= 400:
        print(f"[ИИ] opencode: {r.status_code} {r.text[:300]}", file=sys.stderr)
        raise ProviderBusy(f"OpenCode: {_code_ru(r.status_code)}")
    return r.json()


def _json_text(text: str) -> str:
    """Модели иногда оборачивают JSON в ```json ... ``` или добавляют пояснения вокруг."""
    start, end = text.find("{"), text.rfind("}")
    return text[start:end + 1] if start != -1 and end > start else text


def _opencode_parse(system: str, contents: list, model_cls):
    """OpenCode Zen (OpenAI-совместимый /chat/completions): только текст, JSON по схеме из промпта."""
    global last_model
    if any(not isinstance(c, str) for c in contents):
        raise ProviderBusy("OpenCode не читает PDF и картинки — файл передан Groq / Gemini")
    schema = json.dumps(model_cls.model_json_schema(), ensure_ascii=False)
    payload = {"model": OPENCODE_MODEL, "temperature": 0.2, "max_tokens": OPENCODE_MAX_OUT,
               "response_format": {"type": "json_object"},
               "messages": [{"role": "system", "content": system + "\n\nJSON-схема ответа:\n" + schema},
                            {"role": "user", "content": "\n\n".join(contents)}]}
    data = _opencode_post(payload)
    choice = data["choices"][0]
    if choice.get("finish_reason") == "length":
        raise AIUnavailable("Ответ модели оборван — упростите входные данные")
    text = choice["message"].get("content") or ""
    try:
        out = model_cls.model_validate_json(_json_text(text))
    except ValidationError as e:
        print(f"[ИИ] opencode: ответ не по схеме: {e.errors()[:3]} | {text[:300]}", file=sys.stderr)
        raise ProviderBusy("OpenCode вернул данные не по схеме") from e
    last_model = OPENCODE_MODEL
    return out


# ---------------------------------------------------------------- Gemini (третий по очереди, читает PDF)
def _gemini_parse(system: str, contents: list, model_cls):
    """Вызов Gemini со структурированным JSON-ответом по Pydantic-схеме."""
    client = _client()
    config = types.GenerateContentConfig(
        system_instruction=system,
        response_mime_type="application/json",
        response_json_schema=model_cls.model_json_schema(),
        temperature=0.2,
        max_output_tokens=32000,
        # данные простые: низкий уровень «размышлений» заметно ускоряет ответ
        thinking_config=types.ThinkingConfig(thinking_level=types.ThinkingLevel.LOW),
        # без повторов внутри SDK и с таймаутом: при перегрузке сразу переключаемся на запасную модель
        # с запасным провайдером долго ждать Gemini незачем: 90 с, иначе GEMINI_TIMEOUT_S (240 с)
        http_options=types.HttpOptions(timeout=min(TIMEOUT_MS, 90_000) if len(providers()) > 1 else TIMEOUT_MS,
                                       retry_options=types.HttpRetryOptions(attempts=1)),
    )
    try:
        resp = _generate(client, contents, config)
    except errors.ClientError as e:
        if e.code in (401, 403) or "API_KEY" in str(e):
            raise ProviderBusy("Неверный ключ GEMINI_API_KEY") from e
        if e.code in RETRYABLE:
            raise ProviderBusy(f"Gemini: лимит запросов исчерпан ({e.code}), попробуйте через минуту") from e
        raise AIUnavailable(f"Gemini отклонил запрос: {_code_ru(e.code)}") from e
    except errors.APIError as e:
        raise ProviderBusy(f"Gemini сейчас перегружен ({e.code}): ни одна модель не ответила, это временно "
                           "на стороне Google. Расчёт и ручной ввод работают без ИИ.") from e
    except Exception as e:  # таймаут / нет сети
        raise ProviderBusy("Нет ответа от Gemini — проверьте подключение к интернету") from e

    cand = resp.candidates[0] if resp.candidates else None
    reason = cand.finish_reason if cand else None
    if reason == types.FinishReason.MAX_TOKENS:
        raise AIUnavailable("Ответ модели оборван — упростите входные данные")
    if not resp.text:
        why = {"SAFETY": "сработал фильтр безопасности", "RECITATION": "ответ похож на защищённый текст",
               "BLOCKLIST": "запрещённые слова", "PROHIBITED_CONTENT": "запрещённое содержимое",
               "OTHER": "неизвестная причина"}
        name = getattr(reason, "name", None)
        raise ProviderBusy(f"Gemini не вернул ответ ({why.get(name, 'запрос заблокирован')})")
    try:
        return model_cls.model_validate_json(resp.text)
    except ValidationError as e:
        raise ProviderBusy("Gemini вернул данные не по схеме") from e


def file_part(name: str, data: bytes) -> Optional[types.Part]:
    mime = MIME_TYPES.get(name.rsplit(".", 1)[-1].lower())
    return types.Part.from_bytes(data=data, mime_type=mime) if mime else None


def extract_spec(rates, description: str = "", files: Sequence[Tuple[str, bytes]] = (),
                 dxf_spec: Optional[ObjectSpec] = None, ceiling_height: Optional[float] = None) -> ObjectSpec:
    contents: list = []
    for name, data in files:
        part = file_part(name, data)
        if part:
            contents.append(part)
    parts = []
    if dxf_spec is not None:
        parts.append("Точная геометрия из DXF (не меняй площади и периметры):\n"
                     + dxf_spec.model_dump_json(indent=1))
    if ceiling_height:
        parts.append(f"Высота потолков по умолчанию: {ceiling_height} м.")
    parts.append("Описание объекта от пользователя:\n" + (description.strip() or "(нет текста — используй файлы)"))
    parts.append("Заполни ObjectSpec.")
    contents.append("\n\n".join(parts))
    return link_openings(_parse(SYSTEM_EXTRACT.format(catalog=catalog_text(rates)), contents, ObjectSpec))


def refine_spec(rates, spec: ObjectSpec, questions: List[str], answers: str) -> ObjectSpec:
    text = ("Текущее описание объекта (ObjectSpec):\n" + spec.model_dump_json(exclude_defaults=True)
            + "\n\nУточняющие вопросы:\n" + "\n".join(f"- {q}" for q in questions)
            + "\n\nОтветы заказчика:\n" + answers.strip()
            + "\n\nОбнови ObjectSpec с учётом ответов. Сохрани всё, что ответы не затрагивают. "
              "Убери из assumptions допущения, которые ответы сняли.")
    return link_openings(_parse(SYSTEM_EXTRACT.format(catalog=catalog_text(rates)), [text], ObjectSpec))


def review(rates, spec: ObjectSpec, qty_records: list, summary: list) -> Review:
    # Компактно: наименования есть в справочнике, так запрос укладывается в лимиты бесплатных тарифов.
    lines = [f"{r.get('room') or '—'} | {r['rate_code']} | {r['quantity']} {r['unit']} | {r['formula']}"
             for r in qty_records]
    text = ("ObjectSpec:\n" + spec.model_dump_json(exclude_defaults=True)
            + "\n\nВедомость объёмов работ (помещение | код | объём | как посчитано):\n" + "\n".join(lines)
            + "\n\nИтоги сметы, ₸:\n" + "\n".join(f"{k}: {v:,.0f}".replace(",", " ") for k, v in summary))
    return _parse(SYSTEM_REVIEW.format(catalog=catalog_text(rates)), [text], Review)
