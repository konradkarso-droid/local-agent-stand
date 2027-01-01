"""Новые библиотеки и условия для независимой сверки R88."""
import argparse
from collections import Counter
from pathlib import Path

from construction.research.compare79 import details, verify
from construction.research.panel82 import source


def fresh():
    template = source(seed=88)
    start = template.index("    val samples = ")
    end = template.index("    val held = ", start)
    return template[:start] + """    val samples = listOf(listOf(0, -31), listOf(hi - 7, 9), listOf(-91, 47),
        listOf(lo + 7, hi - 11, -1), listOf(-63, 101, 2),
        listOf(711, -711, -103), listOf(0, 1 shl 29, 83, lo))
""" + template[end:]


def compare(previous, current, expected):
    old, new = (details(rows, expected) for rows in (previous, current))
    print(verify(old, new))
    for cases, evidence in (old, new):
        print(len(cases), Counter(outcome for outcome, _ in cases.values()),
              sum(cost for _, cost in cases.values()), Counter(k for k, _ in evidence.values()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int)
    parser.add_argument("logs", nargs="*", type=Path)
    args = parser.parse_args()
    if not args.logs and not args.count:
        print(fresh(), end="")
    elif len(args.logs) == 2 and args.count:
        with args.logs[0].open(encoding="utf-8") as old, args.logs[1].open(encoding="utf-8") as new:
            compare(old, new, args.count)
    else:
        parser.error("Нужны два журнала и число заданий или запуск без параметров")
