"""Генерирует тестовый план двухкомнатной квартиры samples/квартира_2к.dxf (единицы — мм).

Запуск:  python samples/make_sample_dxf.py
"""
from pathlib import Path

import ezdxf

OUT = Path(__file__).with_name("квартира_2к.dxf")


def rect(msp, x, y, w, h, layer="ROOMS"):
    msp.add_lwpolyline([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], close=True, dxfattribs={"layer": layer})


def main():
    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = 4  # мм
    for name in ("ROOMS", "TEXT", "OPENINGS", "PARTITION"):
        doc.layers.add(name)

    door = doc.blocks.new("DOOR_900")
    door.add_line((0, 0), (900, 0))
    door.add_arc((0, 0), 900, 0, 90)
    win = doc.blocks.new("WINDOW_1500")
    win.add_lwpolyline([(0, 0), (1500, 0), (1500, 150), (0, 150)], close=True)
    entr = doc.blocks.new("ENTRANCE_DOOR")
    entr.add_line((0, 0), (1000, 0))

    msp = doc.modelspace()
    rooms = [  # x, y, w, h, название
        (0, 0, 5000, 4000, "Гостиная"),
        (5000, 0, 4000, 3500, "Спальня"),
        (0, 4000, 3500, 3000, "Кухня"),
        (3500, 4000, 3000, 1600, "Коридор"),
        (6500, 3500, 2500, 2000, "Санузел"),
    ]
    for x, y, w, h, name in rooms:
        rect(msp, x, y, w, h)
        msp.add_text(name, dxfattribs={"layer": "TEXT", "height": 250}).set_placement((x + 300, y + h / 2))

    def ins(block, x, y, rot=0):
        msp.add_blockref(block, (x, y), dxfattribs={"layer": "OPENINGS", "rotation": rot})

    ins("DOOR_900", 3700, 4100)       # гостиная -> коридор
    ins("DOOR_900", 5300, 3400)       # спальня
    ins("DOOR_900", 2500, 4100)       # кухня
    ins("DOOR_900", 6600, 4200)       # санузел
    ins("ENTRANCE_DOOR", 5500, 5550)  # входная в коридоре
    ins("WINDOW_1500", 1500, 50)      # гостиная
    ins("WINDOW_1500", 6200, 50)      # спальня
    ins("WINDOW_1500", 1000, 6900)    # кухня
    msp.add_line((0, 2000), (2500, 2000), dxfattribs={"layer": "PARTITION"})  # новая перегородка в гостиной
    doc.saveas(OUT)
    print("saved", OUT)


if __name__ == "__main__":
    main()
