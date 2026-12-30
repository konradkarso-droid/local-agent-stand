"""R39. Сначала фиксируем все деревья. Затем читаем результаты Python и JVM."""
from collections import Counter, defaultdict
from itertools import combinations
from dataclasses import replace
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from construction.research import number_context as nc, number_questions as nq, protected_questions as pq
from construction.research import r21, r35, r37, r38, r38_check as audit

REVISION = "R39-v1"
FRESH = tuple(sign * n for sign in (-1, 1) for n in (33, 38, 53, 60, 67, 74, 79, 91))
FINAL = tuple(sign * n for sign in (-1, 1) for n in (35, 41, 49, 56, 63, 70, 77, 88))
MODES = ("order", "pairs", "best", "veto", "unprotected", "short", "no_skip", "full", "companion")


class NewDomain(nq.Task):
    def models(self):
        low, high = {"wide": (-3100000000, 3100000000), "three": (-90000, 90000),
                     "small": (-64, 64), "positive": (1, 64)}[self.domain]
        return tuple(replace(m, low=low, high=high) for m in super().models())


class LastDomain(nq.Task):
    def models(self):
        low, high = {"wide": (-3200000000, 3200000000), "three": (-55000, 55000),
                     "small": (-80, 80), "positive": (1, 80)}[self.domain]
        return tuple(replace(m, low=low, high=high) for m in super().models())


def train(tasks):
    """Те же прогнозы, что у R38. Дополнительно считаем одиночки после двух ответов."""
    pairs, together, work = defaultdict(Counter), defaultdict(Counter), Counter()
    for task in tasks:
        key = r38.category(task)
        models = task.models()
        table = {k: [nc.evaluate(m, x).answer for m in models] for k, x in task.probes().items()}
        for name, col in table.items():
            pairs[key][name] += sum(a != b for a, b in combinations(col, 2))
            work["forecasts"] += len(col)
            work["comparisons"] += len(col)*(len(col)-1)//2
            if name != "cut" and "cut" in table:
                cells = Counter(zip(col, table["cut"], strict=True))
                together[key][name] += sum(n == 1 for n in cells.values())
                work["grouped"] += len(col)
    normal, paired = {}, {}
    for key, scores in pairs.items():
        rank = tuple(name for name, _ in scores.most_common())
        normal[key] = paired[key] = rank
        counts = together[key]
        if counts and not any(counts[name] for name in rank[:2]):
            winner = max(rank, key=counts.__getitem__)
            if counts[winner]:
                paired[key] = tuple(dict.fromkeys((rank[0], winner, *rank)))
                work["changed"] += 1
    return (normal, paired), work


def boards(fresh=False):
    if fresh:
        return tuple(NewDomain(**vars(task)) for task in r37.boards(FRESH, amount=17))
    return tuple(r37.boards(r38.HOLDOUT, amount=17))


def plan(tasks, mode, budget, rankings):
    trees = []
    cost = Counter()
    for task in tasks:
        rank = rankings[mode == "companion"][r38.category(task)]
        if mode in ("order", "pairs", "best"):
            tree, work = nq.build(task, "memory" if mode == "pairs" else mode, budget, rank)
        else:
            saved, work = pq.build(task, "short" if mode == "companion" else mode, budget, rank, REVISION)
            tree = saved.current(REVISION, task)
        trees.append(tree)
        cost.update(work)
    return trees, cost


def freeze(tasks, budget, rankings, repeats):
    methods = {m: (lambda key=m: plan(tasks, key, budget, rankings)) for m in MODES}
    data = {m: f() for m, f in methods.items()}

    def check(mode, actual):
        r21.check(data[mode] == actual, "План изменён")
    times = r21.measure(methods, repeats, check) if repeats else {}
    return data, r21.summarize([times])


def observations(tasks, alternatives, machine):
    keys = tuple(dict.fromkeys((m, point) for task, checks in zip(tasks, alternatives, strict=True)
                               for point in (*task.probes().values(), *checks.values())
                               for m in task.models()))
    kotlin = [(m, row) for m, row in keys if m.width]
    actual = {(m, row): nc.python_native(m, row).answer for m, row in keys if not m.width}
    actual.update((key, result.answer) for key, result in zip(kotlin, machine(kotlin), strict=True))
    other = {key: audit.rational(*key) for key in keys}
    r21.check(actual == other and None not in actual.values(), "Расхождение на контрольных входах")
    return actual, other, dict(python=len(keys)-len(kotlin), jvm=len(kotlin), rational=len(other))


def score(tasks, frozen, answers, other, alternatives, budget, inject):
    totals = {m: work.copy() for m, (_, work) in frozen.items()}
    altered = {key: Counter() for key in ("short", "companion")}
    recovered = []
    by_profile = {mode: [] for mode in frozen}
    for i, task in enumerate(tasks):
        for model in task.models():
            dates = {}
            for mode, (trees, _) in frozen.items():
                status, path = r37.solve(trees[i], model, lambda m, x: answers[m, x])
                r21.check(status in ("correct", "uncertain") and len(path) <= budget, "Неверное решение")
                dates[mode] = len(path) if status == "correct" else None
                by_profile[mode].append(str(len(path)) if status == "correct" else ".")
                work = totals[mode]
                work[status] += 1
                work["questions"] += len(path)
                work["longest"] = max(work["longest"], len(path))
                if status == "correct":
                    work[f"at_{len(path)}"] += 1
            for mode, date in dates.items():
                for ref in ("order", "pairs", "best", "full"):
                    old = dates[ref]
                    totals[mode][f"gain_{ref}"] += int(old is None and date is not None)
                    totals[mode][f"loss_{ref}"] += int(old is not None and date is None)
                    totals[mode][f"late_{ref}"] += int(old is not None and date is not None and date > old)
                if mode in ("short", "no_skip", "veto", "full", "companion") and dates["order"] is not None:
                    r21.check(date is not None and date <= dates["order"], "Сорван срок исходного плана")
            if dates["order"] is not None and dates["pairs"] is None:
                recovered.append([model.threshold, task.width, model.width, model.floor,
                                  model.inclusive, model.remainder, task.domain, dates["short"]])
            if inject:
                first = audit.Source(lambda x: answers[model, x], frozenset({"profile", "runtime"}))
                second = audit.Source(lambda x: other[model, x], frozenset({"profile", "fraction"}))
                for key, counts in altered.items():
                    counts.update(audit.trial(frozen[key][0][i], model, alternatives[i], first, second))
    return dict(counts=totals, recovered=recovered, control=altered,
                profiles={mode: "".join(row) for mode, row in by_profile.items()})


def study(tasks, rankings, machine, repeats=5, inject=True):
    frozen = {b: freeze(tasks, b, rankings, repeats) for b in (2, 3)}
    alternatives = tuple(audit.echoes(task) for task in tasks)
    actual, other, checks = observations(tasks, alternatives, machine)
    result = {"observations": checks}
    for b, (data, timing) in frozen.items():
        result[str(b)] = dict(**score(tasks, data, actual, other, alternatives, b, inject), timing=timing)
    return result


def run(machine):
    calibration = tuple(r37.boards(r37.CALIBRATION))
    ranks, cost = train(calibration)
    original = r38.learn_pairs(calibration)
    r21.check(ranks[0] == original[0], "Нарушена калибровка R38")
    methods = {"pairs": lambda: r38.learn_pairs(calibration), "companion": lambda: train(calibration)}
    def check(mode, actual):
        r21.check(actual == (original if mode == "pairs" else (ranks, cost)), "Смена порядка")
    times = r21.measure(methods, 5, check)
    tasks = boards()
    return dict(calibration=dict(counts=cost, timing=r21.summarize([times])),
                old=study(tasks, ranks, machine), fresh=study(boards(True), ranks, machine),
                final=study(tuple(LastDomain(**vars(t)) for t in r37.boards(FINAL, amount=19)), ranks, machine),
                zero=study(tuple(replace(t, amount=0) for t in tasks), ranks, machine, 0, False))


if __name__ == "__main__":
    r35.cli(run)
