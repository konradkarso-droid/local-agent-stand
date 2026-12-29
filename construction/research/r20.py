"""R20. Структурное сравнение с R19 и отдельные замеры времени планирования."""
import argparse
from collections import Counter
from functools import partial
from itertools import product
import json
from pathlib import Path
from statistics import median
import sys
from time import process_time_ns

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from construction.research import cheap_forks, requirements as req, r03, r19


MODES = {
    "r19": r19.plan,
    "flat": partial(cheap_forks.plan, inherit=False),
    "direct": partial(cheap_forks.plan, scales=False),
    "fast": cheap_forks.plan,
}


def counts(cost):
    common = sum(cost[k] for k in ("predictions", "deposits", "unions", "intersections",
                                   "splits", "pairs"))
    return dict(cost, common=common)


def compare(facts, base, old, extra, cap, *, flex=False, delay=None, target=None,
            mark=8, timings=None, label=None):
    deadlines = {}
    for rule, d in base.items():
        last = cap if d > mark else mark if flex else d
        if delay is not None:
            last = min(last, old[rule]+delay)
        deadlines[rule] = min(cap, last)
    args = sorted(base), r19.JOINT + extra, deadlines, old
    options = dict(mark=mark, cap=cap, target=target)
    if label:
        timings[label] = args, options
    reference = r19.plan(*args, **options)
    trial = cheap_forks.plan(*args, **options)
    if reference[:3] != trial[:3]:
        raise RuntimeError("Разошлись дерево, фронт или расширенные вопросы")
    tree, frontier, used, _ = trial
    # Деревья равны вплоть до порядка ветвей. Достаточно одного внешнего контроля.
    actual = r19.audit(tree, facts)
    n = sum(t <= mark for t in actual.values())
    slow = sorted((r, old[r], t) for r, t in actual.items() if old[r] < t)
    fast = sorted((r, old[r], t) for r, t in actual.items() if old[r] > t)
    if (actual.keys() != base.keys() or any(actual[r] > deadlines[r] for r in actual)
            or n != (target if target is not None else max(frontier))
            or (sum(actual.values()), len(slow), len(used), max(actual.values())) != frontier[n]):
        raise RuntimeError("Нарушена независимая проверка")
    row = dict(by_mark=n, depths=Counter(actual.values()), total=sum(actual.values()),
               slower=slow, faster=fast, extended=used, frontier=len(frontier),
               r19=counts(reference[3]), fast=counts(trial[3]))
    return row, tree, actual, frontier


def main_cases(timings):
    base = r19.audit(req.plan("joint", 9), req.EXAMPLES)
    old = r19.reference(base)
    rows = {}

    def add(name, extra, cap, **kw):
        timed = name if name in ("ring_flex_10", "limited_delay") else None
        rows[name] = compare(req.EXAMPLES, base, old, extra, cap, timings=timings,
                             label=timed, **kw)[0]

    add("original", (), 12, target=247)
    add("unchanged", r19.EXTRA, 12, target=247, delay=0)
    rows["same_fast"] = compare(req.EXAMPLES, old, old, r19.EXTRA, 12, target=247)[0]
    for name, additions in (("joint", ()), ("ring", r19.RING), ("full", r19.EXTRA)):
        for flex, cap in product((False, True), (9, 10)):
            add(f"{name}_{'flex' if flex else 'strict'}_{cap}", additions, cap, flex=flex)
    add("full_strict_11", r19.EXTRA, 11, target=247)
    add("limited_delay", r19.EXTRA, 11, target=247, delay=1)
    add("limited_delay_10", r19.EXTRA, 10, flex=True, delay=1)
    for source, cap in (("ring_flex_9", 9), ("ring_flex_10", 10), ("limited_delay", 11)):
        step, = rows[source]["extended"]
        q = req.Question(**step["question"])
        add(source+"_one", (q,), cap, flex=cap < 11, delay=1 if cap == 11 else None,
            target=rows[source]["by_mark"])
    return rows


def forks(timings):
    base = r19.audit(req.plan("joint", 9), req.EXAMPLES)
    old = r19.reference(base)
    facts = req.EXAMPLES + tuple((req.Question(n, km), value) for n, km, value in (
        (None, 11, True), (13, 13, 0), (10, 14, 0), (8, 15, 0)))
    rows = []
    for q in (req.Question(None, 18), req.Question(7, 17)):
        for value in q.answers:
            path = facts + ((q, value),)
            rules = r03.support(path)
            previous = {r: old[r]-5 for r in rules}
            limits = {r: 3 if base[r] <= 8 else 4 for r in rules}
            result = compare(path, limits, previous, (), 4, mark=3,
                             timings=timings, label=None if rows else "small")
            rows.append(dict(size=len(rules), **result[0]))
    return rows


def extra_controls():
    """Все остальные пары ценовых примеров 0 и 300 с той же площадью."""
    for a, b, c, d in product(range(1, 21), repeat=4):
        if a*(21-b) - min(a, c)*(21-max(b, d)) == 271:
            pair = a, b, c, d
            if pair != (17, 3, 5, 14) and pair not in r19.CONTROLS:
                yield pair


def control(pair, known):
    a, b, c, d = pair
    facts = ((req.Question(a, b), 0), (req.Question(c, d), 300))
    base = r19.audit(req.plan("joint", 9, facts), facts)
    if len(base) != 271:
        raise RuntimeError("Неверная площадь")
    narrow = compare(facts, base, base, (), 9, flex=True)
    wide = compare(facts, base, base, r19.RING, 9, flex=True)
    # Правило остановки R19 гарантирует верхнюю границу охвата, но вторичные
    # цели и само дерево при расширении сверяем отдельно.
    stop = narrow[0]["by_mark"] == (1 << 9) - len(base)
    auto = narrow if stop else wide
    costs = {}
    for key in ("r19", "fast"):
        costs[key] = Counter(narrow[0][key])
        if not stop:
            costs[key].update(wide[0][key])
    if auto[0]["by_mark"] != wide[0]["by_mark"]:
        raise RuntimeError("Нарушена граница числа ранних решений")
    changed = {n: (auto[3].get(n), wide[3].get(n)) for n in auto[3].keys() | wide[3].keys()
               if auto[3].get(n) != wide[3].get(n)}
    earlier = [r for r in base if wide[2][r] < auto[2][r]]
    later = [r for r in base if wide[2][r] > auto[2][r]]
    row = dict(pair=pair, narrow=narrow[0], wide=wide[0], stop=stop, auto=costs,
               by8=auto[0]["by_mark"], same_tree=wide[1] == auto[1],
               same_frontier=not changed, changed=changed, earlier=earlier, later=later)
    if known:
        row["one"] = compare(facts, base, base, (req.Question(7, 17),), 9, flex=True)[0]
    return row


def time_plans(args, options, repeats):
    times = {m: [] for m in MODES}
    costs = {}
    reference = None
    for attempt in range(repeats+1):  # Первый проход — прогрев.
        order = list(MODES)
        if attempt % 2:
            order.reverse()
        for name in order:
            method = MODES[name]
            start = process_time_ns()
            result = method(*args, **options)
            elapsed = process_time_ns()-start
            if reference is None:
                reference = result[:3]
            if result[:3] != reference:
                raise RuntimeError("В измеряемом режиме изменился результат")
            costs[name] = counts(result[3])
            if attempt:
                times[name].append(elapsed)
            del result
    return {m: dict(cost=costs[m], cpu_ns=v, median_ns=median(v)) for m, v in times.items()}


def aggregate(rows):
    costs = {"r19": Counter(), "fast": Counter()}
    for row in rows:
        for mode, counts in costs.items():
            counts.update(row[mode])
    return costs


def run(repeats):
    timings = {}
    primary = main_cases(timings)
    small = forks(timings)
    controls = [control(p, True) for p in r19.CONTROLS]
    extra = [control(p, False) for p in extra_controls()]
    measured = {name: time_plans(*case, repeats) for name, case in timings.items()} if repeats else {}
    summary = dict(main=aggregate(primary.values()), forks=aggregate(small))
    for label, rows in (("controls", controls), ("extra", extra)):
        summary[label] = {width: aggregate(r[width] for r in rows) for width in ("narrow", "wide", "auto")}
    return dict(main=primary, forks=small, controls=controls, extra=extra,
                summary=summary, timing=measured)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=5, choices=range(0, 16))
    args = parser.parse_args()
    print(json.dumps(run(args.repeats), sort_keys=True))
