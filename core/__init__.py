"""Расчётное ядро ИИ-сметчика: DXF/PDF/описание -> ведомость объёмов работ -> смета."""
import time as _time

from .estimate import EstimateParams, build_estimate, qty_dataframe
from .models import ObjectSpec
from .quantities import build_quantities
from .rates import load_rates


def calculate(spec: ObjectSpec, rates=None, params: EstimateParams | None = None):
    """Полный детерминированный расчёт: spec -> (ведомость DataFrame, смета, предупреждения)."""
    rates = rates if rates is not None else load_rates()
    qty, warnings = build_quantities(spec, rates)
    qty_df = qty_dataframe(qty)
    return qty_df, build_estimate(qty_df, rates, params), warnings


# Когда модули загружены в память: app.py сравнивает со временем файлов и перезагружает устаревшие.
LOADED_AT = _time.time()
