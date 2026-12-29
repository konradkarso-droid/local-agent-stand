"""R23. Новые пары цен, шесть масштабов, в том числе невозможные сроки."""
from collections import Counter
from itertools import product
from pathlib import Path
from random import Random
import sys
from time import process_time_ns

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from construction.research import cheap_forks, one_front as of, r03, r19, r21, requirements as req

SIZES = ((13, 16, 160), (25, 32, 768), (49, 64, 768), (97, 128, 256),
         (193, 256, 96), (353, 400, 16))


def samples():
    # Две непустые ступени однозначно задают пару ценовых примеров.
    pool = {lo: [] for lo, _, _ in SIZES}
    for a, b, c, d in product(range(1, 21), repeat=4):
        if a <= c or b >= d:
            continue
        n = a*(21-b)-c*(21-d)
        for lo, hi, _ in SIZES:
            if lo <= n <= hi:
                pool[lo].append((a, b, c, d))
                break
    pilot, rng = Random(2303), Random(2317)
    for lo, hi, number in SIZES:
        excluded = set(pilot.sample(pool[lo], 4))
        yield lo, rng.sample([p for p in pool[lo] if p not in excluded], number)


def reserve():
    # Новые размеры после первого прогона. До паузы на один вопрос
    # остаётся больше свободных путей, чем в основных шести диапазонах.
    rng = Random(2319)
    for lo, hi, number in ((65, 72, 160), (129, 144, 96), (257, 269, 48)):
        pool = [(a, b, c, d) for a, b, c, d in product(range(1, 21), repeat=4)
                if a > c and b < d and lo <= a*(21-b)-c*(21-d) <= hi]
        yield lo, rng.sample(pool, number)


def prepare(pair, strict):
    a, b, c, d = pair
    facts = ((req.Question(a, b), 0), (req.Question(c, d), 300))
    rules = tuple(r03.support(facts))
    cap = (len(rules)-1).bit_length()
    tree = req.plan("joint", 12, facts)
    old = {}
    forecasts = 0

    def walk(node, depth):
        nonlocal forecasts
        if node.status == "ask":
            forecasts += node.forecasts
            for child in node.branches:
                walk(child, depth+1)
        else:
            r21.check(node.status == "candidate", "Прежний план неполон")
            old[node.rule] = depth

    walk(tree, 0)
    r21.check(set(old) == set(rules), "Изменилась область заказов")
    due = {r: min(d if strict else max(d, cap-1), cap) for r, d in old.items()}
    return (rules, due, old, cap), forecasts


def solve(data, wide):
    rules, due, old, cap = data
    front = of.Frontier(rules, r21.WIDE if wide else r19.JOINT, due, old, mark=cap-1, cap=cap)
    try:
        answer = front.select()
    except of.Unreachable:
        answer = None
    return answer, front.cost


def stops(result, data):
    return result is not None and max(result[1]) == (1 << data[3]) - len(data[0])


def automatic(data):
    first, cost = solve(data, False)
    if stops(first, data):
        return first, cost
    second, extra = solve(data, True)
    cost.update(extra)
    return second, cost


def trial(pair, strict, repeats):
    start = process_time_ns()
    data, forecasts = prepare(pair, strict)
    prep = process_time_ns()-start
    rules, due, old, cap = data
    methods = dict(narrow=lambda: solve(data, False), wide=lambda: solve(data, True))
    if repeats:
        methods["auto"] = lambda: automatic(data)
    plans = {}

    def checked(key, value):
        r21.check(plans.setdefault(key, value) == value, "План не повторился")

    time = r21.measure(methods, repeats, checked)
    narrow, wide = plans["narrow"][0], plans["wide"][0]
    stop = stops(narrow, data)
    auto = narrow if stop else wide
    costs = {k: v[1] for k, v in plans.items()}
    full_cost = costs["narrow"].copy()
    if not stop:
        full_cost.update(costs["wide"])
    if repeats:
        r21.check(plans["auto"] == (auto, full_cost), "Не совпала стоимость автовыбора")
    costs["auto"] = full_cost
    checks = 0
    for q, actual in ((r19.JOINT, narrow), (r21.WIDE, wide)):
        try:
            expected = cheap_forks.plan(rules, q, due, old, mark=cap-1, cap=cap)[:3]
        except ValueError:
            expected = None
        r21.check(expected == actual, "Различие с холодным расчётом R20")
        if actual:
            checks += r21.verify(actual, rules, due, old, cap-1)[1]
    if narrow:
        r21.check(wide and max(wide[1]) >= max(narrow[1]), "Потерян прежний охват")
    return dict(pair=pair, strict=strict, size=len(rules), prep_ns=prep, forecasts=forecasts,
                stop=stop, narrow=max(narrow[1]) if narrow else None,
                wide=max(wide[1]) if wide else None, checks=checks,
                bad_scores=bool(stop and auto[1] != wide[1]),
                bad_tree=bool(stop and auto[0] != wide[0]), costs=costs,
                time=time if repeats else None)


def summarize(rows):
    counts = Counter()
    work = {k: Counter() for k in ("narrow", "wide", "auto")}
    for row in rows:
        n, w = row["narrow"], row["wide"]
        if w is None:
            counts["infeasible"] += 1
        elif n is None:
            counts["rescued"] += 1
        elif n < w:
            counts["improved"] += 1
        else:
            counts["same"] += 1
        counts.update({k: row[k] for k in
                       ("stop", "bad_scores", "bad_tree", "checks", "forecasts", "prep_ns")})
        for key in work:
            work[key].update(row["costs"][key])
    measured = [row["time"] for row in rows if row["time"]]
    return dict(cases=len(rows), counts=counts, work=work,
                timed=len(measured), time=r21.summarize(measured))


def run(repeats):
    results = {}
    for lo, pairs in (*samples(), *reserve()):
        rows = [trial(pair, i % 5 == 0, repeats if i < 12 else 0)
                for i, pair in enumerate(pairs)]
        results[lo] = dict(summary=summarize(rows), rows=rows)
        print(lo, len(rows), results[lo]["summary"]["counts"], file=sys.stderr, flush=True)
    return results


if __name__ == "__main__":
    r21.cli(run, 3)
