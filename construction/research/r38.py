"""R38. Новые цепочки, история разделяемых пар и отложенные ответы двух сред."""
from collections import Counter, defaultdict
from dataclasses import replace
from itertools import combinations
from pathlib import Path
from random import Random
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from construction.research import number_context as nc, number_questions as nq, r21, r35, r36, r37
from construction.research.number_reuse import Ledger

HOLDOUT = (-84, -45, -27, -22, -18, -12, -8, -3, 3, 8, 12, 18, 22, 27, 45, 84)
MODES = ("order", "memory", "pairs", "best")


def sequences(size=512):
    old_rows = {row for _, rows in r35.groups() for row in rows}
    rng = Random(3811)
    for _, rows in r35.groups(3812, size, old_rows):
        for row in rows:
            start = nc.Context(0, True)
            stages = [start]
            for _ in range(15):
                limit = rng.choice((100, 99999, nc.MAX64))
                stages.append(nc.Context(rng.choice((0, 32, 64)), bool(rng.getrandbits(1)),
                                         bool(rng.getrandbits(1)), bool(rng.getrandbits(1)),
                                         rng.choice(HOLDOUT), rng.choice((0, 1, 17, nc.MAX32)),
                                         -limit, limit))
            yield row, tuple(stages)


def category(task):
    return task.width, task.remainder, task.domain


def learn_pairs(tasks):
    """Сколько пар моделей разделял вид вопроса на прежних порогах этой группы."""
    scores = defaultdict(Counter)
    cost = Counter()
    for task in tasks:
        for name, row in task.probes().items():
            values = [nc.evaluate(m, row).answer for m in task.models()]
            scores[category(task)][name] += sum(a != b for a, b in combinations(values, 2))
            cost["forecasts"] += len(values)
            cost["comparisons"] += len(values)*(len(values)-1)//2
    orders = {key: tuple(k for k, _ in counts.most_common()) for key, counts in scores.items()}
    return orders, cost


def independent(tasks, machine):
    """Входы уже выбраны. Правильные значения выдаются только для контрольного обхода."""
    rows = tuple(dict.fromkeys((m, point) for task in tasks
                               for point in task.probes().values() for m in task.models()))
    kotlin = [(m, row) for m, row in rows if m.width]
    answers = {(m, row): nc.python_native(m, row) for m, row in rows if not m.width}
    answers.update(zip(kotlin, machine(kotlin), strict=True))
    for (model, point), trace in answers.items():
        r21.check(trace.status == "ok" and nc.evaluate(model, point) == trace,
                  "Расхождение независимой пробы")
    return answers, dict(python=len(answers)-len(kotlin), jvm=len(kotlin))


def wrong_first(tree, model, observed):
    """Один правдоподобный неверный ответ, дальше ответы настоящей версии."""
    total = Counter()
    if tree.point is not None:
        right = observed(model, tree.point)
        for value, branch in tree.branches:
            if value != right:
                status, _ = r37.solve(branch, model, observed)
                total[status] += 1
        for bad in (None, False, "3", nc.MAX64**3):
            r21.check(nq.respond(tree, bad) is None, "Ответ недопустимого вида принят")
            total["bad_type_or_value"] += 1
    return total


def try_questions(tasks, machine, budget, rankings, repeats):
    global_order, pair_orders = rankings

    def generate(mode, sample):
        if mode == "pairs":
            return [nq.build(t, "memory", budget, pair_orders[category(t)]) for t in sample]
        return [nq.build(t, mode, budget, global_order) for t in sample]

    plans = {m: generate(m, tasks) for m in MODES}
    answers, checks = independent(tasks, machine)

    def observed(model, point):
        return answers[model, point].answer

    totals, bad = {m: Counter() for m in MODES}, Counter()
    by_domain = {m: Counter() for m in MODES}
    examples = {}
    for i, task in enumerate(tasks):
        for mode, counts in totals.items():
            counts.update(plans[mode][i][1])
        for model in task.models():
            result = {}
            for mode, counts in totals.items():
                tree = plans[mode][i][0]
                status, paths = r37.solve(tree, model, observed)
                r21.check(status in ("correct", "uncertain"), "Ложное определение среды")
                result[mode] = status == "correct"
                counts[status] += 1
                counts["questions"] += len(paths)
                by_domain[mode][task.domain] += int(result[mode])
                counts["gain"] += int(result[mode] and not result["order"])
                counts["loss"] += int(result["order"] and not result[mode])
                if mode == "best":
                    bad.update(wrong_first(tree, model, observed))
            for key, a, b in (("loss_to_best", "best", "pairs"),
                              ("gain_over_best", "pairs", "best")):
                if result[a] and not result[b]:
                    totals["pairs"][key] += 1
                    examples.setdefault(key, dict(task=vars(task), model=vars(model)))

    times = {}
    if repeats:
        def checked(key, value):
            r21.check(value == plans[key], "План изменился при замере")
        methods = {m: (lambda key=m: generate(key, tasks)) for m in MODES}
        times = r21.summarize([r21.measure(methods, repeats, checked)])
    return dict(costs=totals, correct_by_domain=by_domain, control=checks,
                wrong_first=bad, timing=times, examples=examples)


def run(machine):
    jobs = tuple(sequences())
    ledger = Ledger()
    traces = [(ctx, row, ledger.calculate(ctx, row)) for row, contexts in jobs for ctx in contexts]
    arithmetic = r35.verify(traces, machine)
    comparisons = r36.compare(jobs, 5)
    calibration = tuple(r37.boards(r37.CALIBRATION))
    prior, _, learned = nq.learn(calibration)
    ranks, cost = learn_pairs(calibration)
    policies = prior, ranks
    tasks = tuple(r37.boards(HOLDOUT, amount=17))
    negative = tuple(replace(t, amount=0) for t in tasks)
    primary = try_questions(tasks, machine, 2, policies, 5)
    third = try_questions(tasks, machine, 3, policies, 0)
    no_effect = try_questions(negative, machine, 3, policies, 0)
    return dict(traces=arithmetic, transfer=comparisons, training=dict(memory=learned, pairs=cost),
                two=primary, three=third, zero=no_effect)


if __name__ == "__main__":
    r35.cli(run)
