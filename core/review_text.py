"""Чистый текст ответа ИИ: коды расценок, единицы и повторы.

ИИ иногда пишет код расценки русскими буквами («ОТН-02» вместо «OTH-02»), без дефиса или с одной цифрой.
Такой код не находится в справочнике, и в интерфейсе получалось «ОТН-02 — ОТН-02». Здесь коды приводятся
к виду справочника, единицы — к м² и м³, а повторы «X — X» убираются.
"""
from __future__ import annotations

import re
from typing import Iterable, Optional

from .models import ExtraWork, Issue, ObjectSpec, Review, SuggestedItem

# русские буквы, похожие на латинские
_LOOKALIKE = str.maketrans("АВЕКМНОРСТХУаеорсхукмнтв", "ABEKMHOPCTXYAEOPCXYKMHTB")
_CODE = re.compile(r"^([A-Z]{3})\s*[-–—_. ]?\s*(\d{1,2})$")
# код в тексте: три буквы (латиница или похожая кириллица), дефис, одна-две цифры
_CODE_IN_TEXT = re.compile(r"(?<![\wА-Яа-яЁё])([A-ZАВЕКМНОРСТХУ]{3})\s?[-–]\s?(\d{1,2})(?!\d)")


def norm_code(code: object) -> str:
    """«отн 2», «ОТН-02», «oth02» → «OTH-02». Нераспознанное возвращается как есть (без пробелов по краям)."""
    s = str(code or "").strip()
    m = _CODE.match(s.translate(_LOOKALIKE).upper())
    return f"{m.group(1)}-{int(m.group(2)):02d}" if m else s


def pretty_unit(unit: object) -> str:
    u = str(unit or "").strip()
    return re.sub(r"(?<![\wА-Яа-яЁё])м([23])(?![\d\w])", lambda m: "м²" if m.group(1) == "2" else "м³", u)


def fmt_qty(q: float) -> str:
    s = f"{q:,.2f}".rstrip("0").rstrip(".").replace(",", " ").replace(".", ",")
    return s or "0"


def clean_text(text: object, known: Optional[Iterable[str]] = None) -> str:
    """Коды — как в справочнике, единицы — м²/м³, без повторов «X — X» и двойных пробелов."""
    known = set(known) if known is not None else None
    t = str(text or "").strip()

    def fix(m: re.Match) -> str:
        code = norm_code(f"{m.group(1)}-{m.group(2)}")
        return code if known is None or code in known else m.group(0)

    t = _CODE_IN_TEXT.sub(fix, t)
    # «OTH-02 — OTH-02», «Вывоз мусора — вывоз мусора»
    t = re.sub(r"(?i)(\b[^\s—–:;.,][^—–:;.]{0,80}?)(?:\s*[—–]\s*|\s+-\s+)\1(?=$|[\s.,;:)])", r"\1", t)
    t = re.sub(r"(?<![\wА-Яа-яЁё])м([23])(?![\d\wА-Яа-яЁё])", lambda m: "м²" if m.group(1) == "2" else "м³", t)
    t = re.sub(r"[ \t]{2,}", " ", t)
    t = re.sub(r"\s+([.,;:])", r"\1", t)
    return t


def _same(a: str, b: str) -> bool:
    norm = lambda s: re.sub(r"[\W_]+", " ", s.lower()).strip()
    return norm(a) == norm(b) or norm(b) in ("", norm(a))


def normalize_review(rv: Review, rates) -> Review:
    """Review с исправленными кодами и текстом; повторяющиеся замечания и предложения убраны."""
    known = set(rates.index)
    issues, seen = [], set()
    for i in rv.issues:
        msg = clean_text(i.message, known)
        sug = clean_text(i.suggestion, known)
        if _same(msg, sug):
            sug = ""
        key = msg.lower()
        if key in seen:
            continue
        seen.add(key)
        issues.append(Issue(severity=i.severity, message=msg, suggestion=sug))
    items, codes = [], set()
    for s in rv.suggested_items:
        code = norm_code(s.rate_code)
        if code in codes:
            continue
        codes.add(code)
        items.append(SuggestedItem(rate_code=code, quantity=s.quantity, reason=clean_text(s.reason, known)))
    questions = list(dict.fromkeys(clean_text(q, known) for q in rv.questions if str(q).strip()))
    return Review(issues=issues, questions=questions, suggested_items=items,
                  explanation=clean_text(rv.explanation, known))


def suggestion_label(s: SuggestedItem, rates) -> tuple[str, bool]:
    """Подпись предложенной позиции и есть ли код в справочнике (без кода позицию в смету не добавить)."""
    code = norm_code(s.rate_code)
    reason = clean_text(s.reason, set(rates.index))
    if code not in rates.index:
        text = f"**{code}** — такого кода нет в справочнике, позицию нельзя добавить автоматически"
        return (text + (f". {reason[0].upper()}{reason[1:]}" if reason else "")), False
    name, unit = str(rates.loc[code, "name"]), pretty_unit(rates.loc[code, "unit"])
    text = f"**{code}** · {name}: {fmt_qty(s.quantity)} {unit}"
    if reason and not _same(name, reason):
        # «Вывоз мусора: 2 т. Вывоз мусора после демонтажа» → без повтора наименования в начале причины
        if reason.lower().startswith(name.lower()):
            reason = reason[len(name):].lstrip(" —–-:.,")
        if reason:
            text += f". {reason[0].upper()}{reason[1:]}"
    return text, True


def normalize_spec_codes(spec: ObjectSpec, rates) -> ObjectSpec:
    """Коды дополнительных работ в объекте, который вернул ИИ, — к виду справочника."""
    if not spec.extra_works:
        return spec
    new = spec.model_copy(deep=True)
    new.extra_works = [ExtraWork(rate_code=norm_code(e.rate_code), quantity=e.quantity,
                                 reason=clean_text(e.reason, set(rates.index))) for e in new.extra_works]
    return new
