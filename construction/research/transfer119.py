"""Панель R107 с заменой только исходной библиотеки."""
import argparse

from construction.research.bridge107 import panel
from construction.research.panel82 import source

NEW = (119, 120, 121)
CHECK = tuple(range(122, 128))


def generate(seed):
    if seed not in NEW + CHECK:
        raise ValueError("Панель не заявлена")
    old, marker, end = source(117).partition("    val lo = Int.MIN_VALUE")
    start, _, tail = source(seed).partition(marker)
    old = old.replace("PanelPart82", "BridgePart117")
    start = start.replace("PanelPart82", "BridgePart117")
    template = panel(117)
    if not marker or end != tail or not template.startswith(old + marker):
        raise ValueError("Изменилась схема сборки R107")
    return (start + template[len(old):]).replace("BridgePart117", f"BridgePart{seed}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("seed", type=int, choices=NEW + CHECK)
    print(generate(parser.parse_args().seed), end="")
