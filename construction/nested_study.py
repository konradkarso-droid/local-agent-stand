"""Парные испытания. Целевая формула и пороги известны только проверяющему."""
import argparse
from collections import Counter
import csv
from itertools import product
import json
from math import isqrt
from pathlib import Path
from random import Random
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import nested_examples as tasks
from construction import branches, engine, nested, parts, study, branch_study


def control_rows(n, plan, used):
    """Соседние стороны обоих предполагаемых порогов на новых входах."""
    if plan.piece is None:
        return [r[:n] for r in study.HELD]
    op, a, b = plan.piece
    k = plan.outer
    rows = []
    for side in (-1, 0, 1):
        for seed in range(32):
            x = [73 - 3 * i - seed for i in range(n)]
            v = k + min(0, side)
            if a == b:
                x[a] = (isqrt(v) if op == "*" else v // 2)
                if seed % 2 and op == "*":
                    x[a] *= -1
            elif op == "*":
                x[a], x[b] = (-1, -v) if seed % 2 else (1, v)
                if seed % 4 >= 2:
                    x[a], x[b] = x[b], x[a]
            else:
                x[a], x[b] = v - seed, seed if op == "+" else -seed
            if plan.axis is not None:
                x[plan.axis] = (plan.inner - 1 - seed if side == 0 else
                                min(100, plan.inner + seed) if side > 0 else -50 + seed)
            if tuple(x) not in used and tuple(x) not in rows:
                rows.append(tuple(x))
                break
    return rows


def attempt(workshops, task, *, first=(11, 13, 17, 19), **opts):
    n, target = task
    workshop = workshops[n]
    opening = first[:n]
    log, held = [], []

    def ask(x):
        if held or x in log or x == opening:
            raise ValueError("Повтор или использование контроля в поиске")
        log.append(x)
        return target(*x)

    def control(plan, used):
        if used != (opening, *log) or held:
            raise ValueError("Изменение истории")
        held.extend(control_rows(n, plan, used))
        return [(x, target(*x)) for x in held]

    row = opening, target(*opening)
    if opts.get("policy") == "previous":
        def check(g, used):
            held.extend(branch_study.checks(n, g, used))
            return [(x, target(*x)) for x in held]
        result = workshop.build(row, ask, check)
    else:
        result = nested.solve(workshop, row, ask, control, **opts)
    if result["questions"] != log or len(log) > opts.get("budget", 12):
        raise ValueError("Расхождение журнала")
    return result, held


def workshop_set(forge):
    return {n: branches.Workshop(forge, n) for n in (3, 4)}


def references(workshops):
    result = {}
    for n, w in workshops.items():
        grid = tuple(product((-1, 0, 1), repeat=n))
        lookup = {tuple(w.forge.value(t, x) for x in grid): engine.signature(t) for t in w.trees}
        if len(lookup) != len(w.trees):
            raise ValueError("Повтор формулы")
        for i, (size, target) in enumerate(tasks.examples.TASKS, 1):
            if n == size:
                result[i] = lookup[tuple(target(*x) for x in grid)]
    return result


def compare(r, index, spec, key):
    """Точное сравнение с заданием после завершения поиска. Старая
    библиотека не выражает две разные ненулевые поправки."""
    if r["status"] != "candidate":
        return r["status"]
    if "plan" not in r:
        return "wrong"
    p = r["plan"]
    if engine.signature(p.root) != key:
        return "wrong"
    if spec is None:
        return "right" if p.piece is None else "wrong"
    k, m, low, high = spec
    piece, axis = tasks.SHAPES[index - 1]
    if p.piece != piece or p.low != low:
        return "wrong"
    if piece[1] == piece[2]:
        if (isqrt(k - 1) + 1)**2 != p.outer:
            return "wrong"
    elif k != p.outer:
        return "wrong"
    if low == high:
        return "right" if p.axis is None else "wrong"
    return "right" if (p.axis, p.inner, p.high) == (axis, m, high) else "wrong"


def series(label):
    rng = Random(991 if label == "fresh" else 8623)
    for i, standard in enumerate(tasks.TASKS, 1):
        if label == "plain":
            yield i, tasks.examples.TASKS[i - 1], None
        elif label == "one":
            yield i, tasks.task(i, 42, 30, -2, -2), (42, 30, -2, -2)
        elif label == "demo":
            yield i, standard, (42, 30, -2, -4)
        elif label == "edges":
            for k, m in product((1, 100), repeat=2):
                yield i, tasks.task(i, k, m, 1, -3), (k, m, 1, -3)
        elif label in ("varied", "fresh"):
            for _ in range(16 if label == "fresh" else 32):
                spec = (rng.randint(1, 100), rng.randint(1, 100), *rng.sample(nested.CHANGES, 2))
                yield i, tasks.task(i, *spec), spec


def report(ws, reference, label, mode, log):
    totals, costs = Counter(), Counter()
    nested.proposal.cache_clear()
    rng = Random(233)
    opts = dict(policy="joint" if mode in ("direct", "sketch") else mode, budget=20, expand=mode != "direct")
    for i, task, spec in series(label):
        if mode == "sketch":
            opts["known_piece"] = tasks.SHAPES[i - 1][0]
        first = tuple(rng.randint(-100, 100) for _ in range(4)) if label == "fresh" else (11, 13, 17, 19)
        result, held = attempt(ws, task, first=first, **opts)
        outcome = compare(result, i, spec, reference[i])
        q = len(result["questions"])
        short = outcome if q <= 12 else "limit"
        totals.update(cases=1, questions=q, controls=len(held), short_questions=min(q, 12))
        totals["max"] = max(totals["max"], q)
        totals[outcome] += 1
        totals["short_" + short] += 1
        costs.update(result.get("costs", {}))
        if log:
            log.writerow([label, mode, i, *(spec or ("",) * 4), short, outcome, q,
                          json.dumps(result["questions"]), json.dumps(held),
                          result.get("costs", {}).get("families", ""), json.dumps(first[:task[0]])])
    print(json.dumps(dict(series=label, mode=mode, totals=totals, costs=costs)), flush=True)


def experiment(forge, stream=None):
    ws = workshop_set(forge)
    reference = references(ws)
    log = csv.writer(stream, delimiter="\t") if stream else None
    if log:
        log.writerow(["Серия", "Порядок", "Задание", "Первый порог", "Второй порог", "До", "После",
                      "Итог при 12", "Итог при 20", "Вопросов", "Входы вопросов", "Контроль",
                      "Прогнозов групп", "Начальный вход"])
    for n, w in ws.items():
        book = parts.index(n, forge.LIMIT)
        counts = [len(book.get(engine.signature(t), {})) for t in w.trees]
        print(json.dumps(dict(size=n, total=len(counts), missing=counts.count(0),
                              direct=sum(len(set(parts.direct(t))) for t in w.trees), expanded=sum(counts),
                              preparation=w.pair.forecasts, comparisons=w.pair.comparisons)), flush=True)
    for label in ("demo", "edges", "varied", "one", "plain", "fresh"):
        modes = (("previous", "direct", "stages", "worst", "joint", "reach", "sketch")
                 if label in ("demo", "varied") else
                 ("stages", "joint", "reach", "sketch") if label == "fresh" else ("joint",))
        for mode in modes:
            report(ws, reference, label, mode, log)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--forge", type=Path, required=True)
    parser.add_argument("--log", type=Path)
    args = parser.parse_args()
    forge = study.load_forge(args.forge)
    if args.log:
        with args.log.open("x", encoding="utf-8-sig", newline="") as stream:
            experiment(forge, stream)
    else:
        experiment(forge)
