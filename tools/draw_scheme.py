"""Рисует схему работы системы docs/scheme.png (для КТ2 и документации)."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

OUT = Path(__file__).resolve().parent.parent / "docs" / "scheme.png"

BOX = {  # id: (x, y, w, h, текст, цвет)
    "user": (0.3, 4.6, 2.4, 1.0, "Пользователь\n(сметчик, ПТО, заказчик)", "#E8EEF6"),
    "ui": (3.4, 4.6, 2.6, 1.0, "Веб-интерфейс\nStreamlit", "#E8EEF6"),
    "dxf": (6.8, 5.5, 2.9, 0.9, "DXF-парсер (ezdxf)\nточная геометрия", "#EAF4EA"),
    "llm": (6.8, 4.1, 2.9, 1.1, "Gemini (+ запасной Groq)\nописание / PDF / скан\n→ ObjectSpec", "#FCEBD9"),
    "spec": (10.4, 4.6, 2.4, 1.0, "ObjectSpec\nпомещения, отделка,\nпроёмы, работы", "#F3F3F3"),
    "calc": (10.4, 2.6, 2.4, 1.1, "Расчётное ядро Python\nформулы ВОР + смета\n(накладные, НДС)", "#EAF4EA"),
    "rates": (13.4, 2.6, 2.3, 1.1, "База расценок\nCSV / Excel\n(+ своя база)", "#F3F3F3"),
    "review": (6.8, 2.4, 2.9, 1.3, "Gemini: проверка\nпропуски, противоречия,\nвопросы, объяснение", "#FCEBD9"),
    "out": (3.4, 2.5, 2.6, 1.1, "Результат\nВОР + смета\nExcel / PDF", "#E8EEF6"),
}


def c(k, side):
    x, y, w, h, *_ = BOX[k]
    return {"l": (x, y + h / 2), "r": (x + w, y + h / 2), "t": (x + w / 2, y + h), "b": (x + w / 2, y)}[side]


def main():
    fig, ax = plt.subplots(figsize=(16, 7), dpi=130)
    ax.set_xlim(0, 16)
    ax.set_ylim(1.1, 7)
    ax.axis("off")
    for x, y, w, h, t, col in BOX.values():
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.05", fc=col, ec="#555", lw=1.2))
        ax.text(x + w / 2, y + h / 2, t, ha="center", va="center", fontsize=10)

    def arrow(a, b, label="", rad=0.0, dy=0.12):
        ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>", mutation_scale=14, lw=1.3, color="#333",
                                     connectionstyle=f"arc3,rad={rad}"))
        if label:
            ax.text((a[0] + b[0]) / 2, (a[1] + b[1]) / 2 + dy, label, ha="center", fontsize=8.5, color="#333")

    def label(x, y, t):
        ax.text(x, y, t, ha="center", va="center", fontsize=8.5, color="#333",
                bbox=dict(fc="white", ec="none", pad=1))

    arrow(c("user", "r"), c("ui", "l"))
    label(3.05, 5.75, "описание,\nчертёж")
    arrow(c("ui", "r"), c("dxf", "l"))
    label(6.2, 5.75, ".dxf")
    arrow(c("ui", "r"), c("llm", "l"))
    label(6.0, 4.25, "текст,\nPDF, фото")
    arrow(c("dxf", "b"), c("llm", "t"))
    label(9.05, 5.35, "геометрия")
    arrow(c("llm", "r"), c("spec", "l"))
    label(10.05, 5.4, "JSON\nпо схеме")
    arrow(c("spec", "b"), c("calc", "t"))
    label(11.6, 4.15, "правка в таблицах")
    arrow(c("rates", "l"), c("calc", "r"))
    arrow(c("calc", "l"), c("review", "r"))
    label(10.05, 3.6, "ВОР +\nитоги")
    arrow(c("review", "l"), c("out", "r"))
    label(6.4, 3.4, "замечания")
    arrow(c("out", "t"), c("ui", "b"))
    # обратная связь: вопросы/позиции -> обновление ObjectSpec (обход справа от ядра)
    ax.plot([8.25, 8.25, 13.1, 13.1], [2.4, 1.7, 1.7, 5.1], color="#333", lw=1.3)
    ax.add_patch(FancyArrowPatch((13.1, 5.1), (12.85, 5.1), arrowstyle="-|>", mutation_scale=14, lw=1.3,
                                 color="#333"))
    label(10.7, 1.45, "ответы на уточняющие вопросы / принятые позиции → обновление ObjectSpec")
    ax.text(0.3, 6.6, "ИИ-сметчик — схема работы системы", fontsize=14, weight="bold")
    OUT.parent.mkdir(exist_ok=True)
    fig.savefig(OUT, bbox_inches="tight")
    print("saved", OUT)


if __name__ == "__main__":
    main()
