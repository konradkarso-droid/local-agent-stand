"""Время CPU на тех же досках. Сравниваем сборку индекса заново и повторное использование."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from statistics import median
from time import process_time_ns

from feedback_runtime import run, schedule
from feedback_tote import rows


def inputs():
    cases = []
    for wire, _ in rows():
        values, rules = wire.split("|")
        base = tuple(map(int, values.split(",")))
        arcs = tuple(tuple(map(int, rule.split(","))) for rule in rules.split(";"))
        cases.append((base, arcs))
    return cases


def replay(cases, reuse):
    modes = [("full", dict(selective=False)), ("scan", dict(indexed=False)), ("index", {})]
    times = {key: [] for key, _ in modes}
    for r in range(10):
        for key, options in modes[r % 3:] + modes[:r % 3]:
            schedule.cache_clear()
            start = process_time_ns()
            for base, arcs in cases:
                run(base, arcs, reuse=reuse, **options)
            if r:
                times[key].append((process_time_ns() - start) / 1e6)
    for key, elapsed in times.items():
        print("reused" if reuse else "rebuilt", key, len(cases), round(median(elapsed), 1), "ms CPU")


if __name__ == "__main__":
    cases = inputs()
    for reuse in (False, True):
        replay(cases, reuse)
