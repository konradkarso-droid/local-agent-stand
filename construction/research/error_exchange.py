"""R11. Закрытые ответы недоступны. Выбираем перенос между двумя непересекающимися группами."""
from collections import Counter
from dataclasses import dataclass
from fractions import Fraction
from math import prod


SCALE = 10 ** 9
MODES = ("base", "blind", "probe", "force", "exchange", "balanced", "guard")


@dataclass(frozen=True)
class Job:
    # Порядок R08. Нулевые шансы на местах, где подсказки нет.
    blanks: int
    start: int
    floor: int
    ordinary: tuple
    fitted: tuple

    @property
    def size(self):
        return len(self.fitted)

    @property
    def unfinished(self):
        return self.start < self.blanks


@dataclass(frozen=True)
class Change:
    removed: frozenset
    added: frozenset
    costs: Counter


def offers(job, mode, cost):
    """Каждый вариант — префикс снимаемых или добавляемых чтений."""
    p = job.ordinary if mode == "blind" else job.fitted
    k = job.start
    pending = job.unfinished
    if pending:
        tail = sorted(range(job.blanks, job.size), key=p.__getitem__)
        cost["sort_items"] += len(tail)
        order = list(range(k, job.blanks)) + tail
        if mode == "probe":
            order = tail
    else:
        order = list(reversed(range(job.floor, k)))
        if mode == "guard":
            order = [j for j in order if j >= job.blanks]
        order.sort(key=p.__getitem__, reverse=True)
        cost["sort_items"] += len(order)

    # В сторону увеличения числа чтений непрочитанный суффикс сокращается.
    # В сторону уменьшения на каждом шаге добавляется ещё один прогноз.
    exact = [Fraction(0)] * (1 + len(order))
    if pending:
        if mode != "probe":
            exact[-1] = Fraction(1)
            for i in reversed(range(len(order))):
                exact[i] = p[order[i]] * exact[i+1]
    else:
        exact[0] = prod(p[k:], start=Fraction(1))
        for i, j in enumerate(order):
            exact[i+1] = exact[i] * p[j]

    signs = Fraction(0)
    scores = []
    for i, chance in enumerate(exact):
        if i:
            signs += (1 if pending else -1) * (1 - p[order[i-1]])
        value = chance
        if mode == "probe" and pending:
            value = signs
        elif mode == "balanced":
            value = 8 * chance + signs
        scores.append(round(value * SCALE))
    cost["values"] += len(scores)
    return order, [s - scores[0] for s in scores]


def frontier(options, limit, cost):
    """Лучшая сумма при каждом объёме переноса, с восстановлением решения."""
    best, trace = [0], []
    for index, order, scores in options:
        size = min(limit + 1, len(best) + len(order))
        next_best, steps = [None] * size, [0] * size
        for take, gain in enumerate(scores[:size]):
            stop = min(size - take, len(best))
            cost["transitions"] += stop
            for prev in range(stop):
                pos = prev + take
                now = best[prev] + gain
                if next_best[pos] is None or now > next_best[pos]:
                    next_best[pos], steps[pos] = now, take
        trace.append((index, order, steps))
        best = next_best
    return best, trace


def recover(trace, n):
    selected = set()
    for i, order, steps in reversed(trace):
        count = steps[n]
        selected.update((i, j) for j in order[:count])
        n -= count
    if n:
        raise RuntimeError("Невозможно восстановить перенос")
    return frozenset(selected)


def plan(jobs, mode):
    if mode not in MODES:
        raise ValueError(mode)
    costs = Counter(transitions=0, sort_items=0, values=0)
    if mode == "base":
        return Change(frozenset(), frozenset(), costs)

    donors, receivers = [], []
    for i, job in enumerate(jobs):
        if not job.unfinished and job.start == job.floor:
            continue
        order, scores = offers(job, mode, costs)
        if order:
            (receivers if job.unfinished else donors).append((i, order, scores))
    limit = sum(j.start for j in jobs) // 10
    if mode in ("probe", "force"):
        # Одинаковое число переносов даже там, где среди пропусков мало подсказок.
        limit = min(limit, sum(j.size - j.blanks for j in jobs if j.unfinished))
    losses, exits = frontier(donors, limit, costs)
    gains, entries = frontier(receivers, limit, costs)
    bound = min(len(losses), len(gains)) - 1
    n = bound if mode in ("probe", "force") else max(
        range(bound + 1), key=lambda k: losses[k] + gains[k])
    return Change(recover(exits, n), recover(entries, n), costs)


def original_order(jobs, exchange):
    """Диагностика. Тот же перенос по функциям, но внутри них остаётся очередь R08."""
    counts = Counter(i for i, _ in exchange.added)
    added = frozenset((i, j) for i, n in counts.items()
                      for j in range(jobs[i].start, jobs[i].start + n))
    return Change(exchange.removed, added, Counter(exchange.costs, reordered=len(added)))
