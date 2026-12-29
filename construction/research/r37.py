"""R37. Цена памяти о прошлых расхождениях при выборе числовой пробы."""
from collections import Counter
from itertools import product
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from construction.research import number_context as nc, number_questions as nq, r21

MODES = ("order", "memory", "best")
CALIBRATION = (-4, -1, 0, 1, 4)
PRIMARY = (-29, -23, -19, -13, -9, -6, 6, 9, 13, 19, 23, 29)


def boards(thresholds, *, amount=7):
    for domain in ("wide", "small", "positive", "three"):
        widths = (32,) if domain == "three" else (32, 64)
        for width, remainder, threshold in product(widths, (False, True), thresholds):
            yield nq.Task(width, remainder, threshold, amount, domain)


def solve(tree, model, observed):
    path = []
    while tree.point is not None:
        point = tree.point
        path.append(point)
        tree = nq.respond(tree, observed(model, point))
        if tree is None:
            return "invalid", tuple(path)
    if len(tree.models) != 1:
        return "uncertain", tuple(path)
    return "correct" if tree.models[0] == model else "wrong", tuple(path)


def compare(tasks, ranking, budget, observed, repeats=0):
    def generate(mode):
        return [nq.build(t, mode, budget, ranking) for t in tasks]

    # Все политики уже зафиксированы, когда становится доступен первый ответ.
    plans = {mode: generate(mode) for mode in MODES}
    costs = {m: Counter() for m in MODES}
    cases = {}
    diagnostics = Counter()
    for i, task in enumerate(tasks):
        for mode, counts in costs.items():
            counts.update(plans[mode][i][1])
        for model in task.models():
            results = {}
            for mode, counts in costs.items():
                status, path = solve(plans[mode][i][0], model, observed)
                r21.check(status in ("correct", "uncertain"), "Ложное решение")
                counts[status] += 1
                counts["questions"] += len(path)
                results[mode] = status == "correct"
            for mode in ("memory", "best"):
                costs[mode]["gain"] += int(results[mode] and not results["order"])
                costs[mode]["loss"] += int(results["order"] and not results[mode])
                if results["order"] and not results[mode]:
                    cases.setdefault(mode, (vars(task), vars(model)))
            diagnostics["profiles"] += 1
            if not any(results.values()):
                diagnostics["none"] += 1
    timing = {}
    if repeats:
        def check(mode, actual):
            r21.check(actual == plans[mode], "Различие между замерами")
        times = r21.measure({m: (lambda key=m: generate(key)) for m in MODES}, repeats, check)
        timing = r21.summarize([times])
    return dict(counts=costs, total=diagnostics, example_loss=cases, timing=timing)


def run(repeats):
    ranking, misses, training = nq.learn(tuple(boards(CALIBRATION)))
    data = tuple(boards(PRIMARY))
    observe = lambda m, x: nc.evaluate(m, x).answer
    results = {str(b): compare(data, ranking, b, observe, repeats if b == 2 else 0)
               for b in (1, 2, 3)}
    domains = {name: compare(tuple(t for t in data if t.domain == name), ranking, 2, observe)
               for name in ("wide", "small", "positive", "three")}
    return dict(ranking=ranking, misses=misses, calibration=training, budgets=results, domains=domains)


if __name__ == "__main__":
    r21.cli(run)
