"""Привязка проёмов без помещения: типовая раскладка, допущения, вычет из стен."""
from core import calculate, load_rates
from core.models import ObjectSpec, Opening, Room
from core.openings import link_openings

ROOMS = [Room(name="Гостиная", length=5, width=4), Room(name="Спальня", length=4, width=3.5),
         Room(name="Кухня", length=3.5, width=3), Room(name="Коридор", length=3, width=1.6),
         Room(name="Санузел", length=2.5, width=2, wet=True)]


def where(spec, kind):
    return {o.room: o.count for o in spec.openings if o.kind == kind}


def test_unlinked_openings_are_distributed():
    spec = ObjectSpec(rooms=ROOMS, openings=[
        Opening(kind="door", width=0.9, height=2.1, count=4),
        Opening(kind="window", width=1.5, height=1.5, count=3),
        Opening(kind="entrance_door", width=1.0, height=2.1, room="прихожая")])
    out = link_openings(spec)
    assert where(out, "door") == {"Гостиная": 1, "Спальня": 1, "Кухня": 1, "Санузел": 1}
    assert where(out, "window") == {"Гостиная": 1, "Спальня": 1, "Кухня": 1}
    assert where(out, "entrance_door") == {"Коридор": 1}
    assert sum(o.count for o in out.openings) == 8
    assert len(out.assumptions) == 3 and "условно" in out.assumptions[0]
    _, _, warns = calculate(out, load_rates())
    assert not any("неизвестному помещению" in w for w in warns)


def test_existing_links_kept_and_counted():
    spec = ObjectSpec(rooms=ROOMS, openings=[
        Opening(kind="window", width=1.5, height=1.5, count=2, room="гостиная"),
        Opening(kind="window", width=1.5, height=1.5, count=2)])
    out = link_openings(spec)
    # в гостиной уже 2 окна, поэтому новые идут в спальню и кухню
    assert where(out, "window") == {"Гостиная": 2, "Спальня": 1, "Кухня": 1}
    assert out.assumptions and "гостиная" not in out.assumptions[0].lower()


def test_nothing_to_do():
    spec = ObjectSpec(rooms=ROOMS, openings=[Opening(kind="door", width=0.8, height=2.0, room="Кухня")])
    assert link_openings(spec) is spec
