"""R37. Переносится порядок видов проб, а ответы на новых условиях нужны заново."""
from collections import Counter
from dataclasses import dataclass
from itertools import product

from construction.research import number_context as nc


@dataclass(frozen=True)
class Task:
    width: int
    remainder: bool
    threshold: int
    amount: int
    domain: str

    def models(self):
        low, high = {"wide": (nc.MIN64, nc.MAX64), "small": (-100, 100),
                     "positive": (1, 100), "three": (nc.MIN64, nc.MAX64)}[self.domain]
        widths = (0, 32, 64) if self.domain == "three" else (0, self.width)
        return tuple(nc.Context(width, floor, self.remainder, inclusive, self.threshold,
                                self.amount, low, high)
                     for width, floor, inclusive in product(widths, (True, False), (True, False)))

    def probes(self):
        """Общий набор. Нельзя спрашивать там, где хотя бы одна версия должна отказать."""
        t = self.threshold
        edge = 46341 if self.width == 32 or self.domain == "three" else 3037000500
        cut = (t, 1, 0, (abs(t)+1)*(-1 if t < 0 else 1) if self.remainder else 1)
        options = {
            "small": (2, 3, 1, 4), "repeat": (9, 7, 5, 2), "plain": (15, 11, 3, 13),
            "minus": (-7, 1, 0, 3), "reverse": (7, 1, 0, -3), "cut": cut,
            "limit": (edge, edge, 0, 1), "limit_rem": (edge, edge, 1, 7),
            "limit_signed": (-edge, edge, 1, 13), "opposite": (edge, edge, -2, -17),
            "exact": (12, -5, 0, 3), "zero": (0, 1, 0, 3),
        }
        models = self.models()
        return {key: x for key, x in options.items() if all(m.contains(x) for m in models)}


def learn(tasks):
    """На калибровке учитываем только расхождения с обычной версией Python."""
    misses = Counter()
    work = Counter()
    for task in tasks:
        models = task.models()
        for key, point in task.probes().items():
            values = [nc.evaluate(m, point).answer for m in models]
            work["forecasts"] += len(values)
            misses[key] += sum(value != values[0] for value in values[1:])
            work["comparisons"] += len(values)-1
    return tuple(name for name, _ in misses.most_common()), misses, work


@dataclass(frozen=True)
class Node:
    models: tuple
    point: tuple | None = None
    branches: tuple = ()


def build(task, mode, budget, ranking=()):
    if mode not in ("order", "memory", "best") or type(budget) is not int or budget < 0:
        raise ValueError("Неверные условия")
    pool = task.probes()
    if mode == "memory":
        priority = tuple(dict.fromkeys((*ranking, *pool)))
        pool = {k: pool[k] for k in priority if k in pool}
    work = Counter()
    cache = {}

    def visit(models, points, left):
        if len(models) == 1 or left == 0:
            return Node(models)
        winner = None
        for point in points:
            groups = {}
            for m in models:
                key = m, point
                if key not in cache:
                    cache[key] = nc.evaluate(m, point).answer
                    work["forecasts"] += 1
                groups.setdefault(cache[key], []).append(m)
            work["partitions"] += 1
            if len(groups) < 2:
                continue
            sizes = list(map(len, groups.values()))
            score = max(sizes), sum(n*n for n in sizes)
            if winner is None or score < winner[0]:
                winner = score, point, groups
            if mode != "best":
                break
        if winner is None:
            return Node(models)
        _, question, groups = winner
        rest = tuple(p for p in points if p != question)
        return Node(models, question, tuple((answer, visit(tuple(group), rest, left-1))
                                            for answer, group in groups.items()))

    tree = visit(task.models(), tuple(dict.fromkeys(pool.values())), budget)
    del visit
    return tree, work


def respond(node, answer):
    """Пропуск, число вне ожидаемых и ответ после окончания не выбирают ветвь."""
    if node.point is None or type(answer) is not int:
        return None
    return dict(node.branches).get(answer)
