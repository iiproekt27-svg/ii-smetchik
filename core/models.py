"""Модели данных ИИ-сметчика.

ObjectSpec — структурированное описание объекта (что извлекает ИИ или DXF-парсер).
Все числа в метрах. Дальше расчёт идёт детерминированно в quantities.py,
поэтому у каждой строки ведомости есть формула и источник.
"""
from __future__ import annotations

from typing import List, Literal, Optional

from pydantic import BaseModel, Field

FloorFinish = Literal["none", "laminate", "porcelain_tile", "linoleum", "parquet"]
WallFinish = Literal["none", "paint", "wallpaper", "tile", "decor_plaster"]
CeilingFinish = Literal["none", "stretch", "gkl_paint", "paint", "rack"]
PartitionMaterial = Literal["gkl", "gasblock", "brick"]
OpeningKind = Literal["door", "window", "entrance_door"]

FLOOR_LABELS = {"none": "без отделки", "laminate": "ламинат", "porcelain_tile": "керамогранит",
                "linoleum": "линолеум", "parquet": "паркетная доска"}
WALL_LABELS = {"none": "без отделки", "paint": "покраска", "wallpaper": "обои", "tile": "плитка",
               "decor_plaster": "декоративная штукатурка"}
CEILING_LABELS = {"none": "без отделки", "stretch": "натяжной", "gkl_paint": "ГКЛ + покраска",
                  "paint": "шпаклёвка + покраска", "rack": "реечный"}


class Room(BaseModel):
    name: str = Field(description="Название помещения, напр. 'Кухня', 'Санузел'")
    length: Optional[float] = Field(None, description="Длина, м")
    width: Optional[float] = Field(None, description="Ширина, м")
    area: Optional[float] = Field(None, description="Площадь пола, м2 (если длина/ширина неизвестны)")
    perimeter: Optional[float] = Field(None, description="Периметр, м (если помещение не прямоугольное)")
    height: Optional[float] = Field(None, description="Высота потолка, м; если нет — берётся общая")
    floor_finish: FloorFinish = "none"
    wall_finish: WallFinish = "none"
    ceiling_finish: CeilingFinish = "none"
    wet: bool = Field(False, description="Мокрая зона (санузел, ванная) — нужна гидроизоляция")
    screed: bool = Field(False, description="Нужна стяжка пола")
    plaster_walls: bool = Field(False, description="Нужна штукатурка стен по маякам")
    source: str = Field("", description="Откуда взяты данные: цитата из описания, лист чертежа и т.п.")
    x: Optional[float] = Field(None, description="Положение на плане (техпаспорт, чертёж): расстояние от левого "
                                                 "края плана до левой стены помещения, м. Пусто — неизвестно")
    y: Optional[float] = Field(None, description="Положение на плане: расстояние от верхнего края плана до "
                                                 "верхней стены помещения, м. Пусто — неизвестно")


class Opening(BaseModel):
    kind: OpeningKind
    width: float = Field(description="Ширина проёма, м")
    height: float = Field(description="Высота проёма, м")
    count: int = 1
    room: Optional[str] = Field(None, description="Помещение, в стене которого проём")


class Partition(BaseModel):
    length: float = Field(description="Длина новой перегородки, м")
    height: Optional[float] = None
    material: PartitionMaterial = "gkl"
    room: Optional[str] = None


class ExtraWork(BaseModel):
    rate_code: str = Field(description="Код расценки из справочника")
    quantity: float
    reason: str = Field(description="Почему добавлена позиция и как посчитано количество")


class ObjectSpec(BaseModel):
    object_name: str = "Объект"
    object_type: str = Field("квартира", description="квартира, дом, офис, коммерческое помещение…")
    ceiling_height: float = Field(2.7, description="Общая высота потолков, м")
    rooms: List[Room] = []
    openings: List[Opening] = []
    partitions: List[Partition] = []
    extra_works: List[ExtraWork] = []
    assumptions: List[str] = Field(default_factory=list,
                                   description="Допущения, сделанные при чтении исходных данных")


class QtyLine(BaseModel):
    """Строка ведомости объёмов работ (ВОР)."""
    rate_code: str
    name: str
    unit: str
    quantity: float
    formula: str          # как посчитано
    source: str           # откуда данные (помещение, чертёж, ИИ)
    room: str = ""


class Issue(BaseModel):
    severity: Literal["error", "warning", "info"]
    message: str
    suggestion: str


class SuggestedItem(BaseModel):
    rate_code: str
    quantity: float
    reason: str


class Review(BaseModel):
    issues: List[Issue]
    questions: List[str]
    suggested_items: List[SuggestedItem]
    explanation: str
