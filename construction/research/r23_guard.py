"""R23. Отдельная проверка выбора ширины по занятости путей до поиска."""
from collections import Counter
from itertools import product
from pathlib import Path
from random import Random
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from construction.research import one_front as of, r21, r23


def guarded(data):
    rules, due, old, cap = data
    of.validate(rules, r21.WIDE, due, old, cap-1, cap)
    load = sum(1 << (cap-min(cap, d)) for d in due.values())
    cost = Counter(load_terms=len(rules))
    if load > 1 << cap:
        cost["over"] += 1
        return None, cost
    if load == 1 << cap:
        # Каждый срок обязателен с точностью до шага. При успехе узкого
        # поиска другие вопросы могут только увеличить число расширений.
        cost["full"] += 1
        answer, narrow = r23.solve(data, False)
        cost.update(narrow)
        if answer:
            return answer, cost
        cost["fallback"] += 1
    else:
        cost["slack"] += 1
    answer, wide = r23.solve(data, True)
    cost.update(wide)
    return answer, cost


def holdout():
    rng = Random(2329)
    for lo, hi, count in ((17, 24, 128), (33, 48, 128), (73, 96, 128),
                          (145, 192, 96), (272, 320, 32)):
        pool = [(a, b, c, d) for a, b, c, d in product(range(1, 21), repeat=4)
                if a > c and b < d and lo <= a*(21-b)-c*(21-d) <= hi]
        yield lo, rng.sample(pool, count)


def trial(pair, strict, repeats):
    data, forecasts = r23.prepare(pair, strict)
    methods = dict(auto=lambda: r23.automatic(data), wide=lambda: r23.solve(data, True),
                   guard=lambda: guarded(data))
    plans = {}

    def checked(key, value):
        r21.check(plans.setdefault(key, value) == value, "План не повторился")

    time = r21.measure(methods, repeats, checked)
    expected = plans["wide"][0]
    r21.check(expected == plans["guard"][0], "Потерян широкий оптимум")
    checks = 0
    if expected:
        rules, due, old, cap = data
        checks = r21.verify(expected, rules, due, old, cap-1)[1]
    return dict(pair=pair, forecasts=forecasts, checks=checks, strict=strict,
                feasible=bool(expected), auto_miss=plans["auto"][0] != expected,
                time=time if repeats else None, costs={k: v[1] for k, v in plans.items()})


def run(repeats):
    results = {}
    for lo, pairs in holdout():
        rows = [trial(p, i % 5 == 0, repeats if i < 16 else 0)
                for i, p in enumerate(pairs)]
        results[lo] = dict(rows=rows, feasible=sum(r["feasible"] for r in rows),
                           auto_miss=sum(r["auto_miss"] for r in rows),
                           work={k: sum((r["costs"][k] for r in rows), Counter())
                                 for k in ("auto", "wide", "guard")},
                           time=r21.summarize([r["time"] for r in rows if r["time"]]))
        print(lo, len(rows), file=sys.stderr, flush=True)
    return results


if __name__ == "__main__":
    r21.cli(run, 3)
