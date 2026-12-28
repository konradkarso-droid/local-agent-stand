"""Проверка сходимости. Не требует Кузницы при запуске программы."""
from bisect import bisect_right
from dataclasses import dataclass
from functools import lru_cache

LIMIT = 32


@dataclass(frozen=True)
class Run:
    status: str
    states: tuple
    period: int
    evaluations: int
    visits: int
    lookups: int

    @property
    def answer(self):
        return sum(self.states[-1]) if self.status == "stable" else None

    @property
    def steps(self):
        return len(self.states) - 1


@lru_cache(maxsize=1)
def schedule(size, arcs, selective, indexed):
    """Только структура последней программы. Значения и история сюда не попадают."""
    groups = [[] for _ in range(size)] if selective else []
    for e, (i, j, k, m, d, t) in enumerate(arcs):
        if not (0 <= i < j < size and t in (i, j)):
            raise ValueError("Недопустимый получатель")
        if selective:
            groups[i].append((e, k))
            groups[j].append((e, m))
    if indexed:
        for group in groups:
            group.sort(key=lambda pair: pair[1])
    watchers = tuple(tuple(group) for group in groups)
    thresholds = tuple(tuple(k for _, k in group) for group in watchers) if indexed else ()
    return watchers, thresholds


def run(base, arcs, limit=LIMIT, *, selective=True, indexed=True, reuse=True, snapshot=()):
    """Каждый раунд читает предыдущую доску. Базовые значения неизменны.
    Поправка заменяет прежнюю поправку этого же правила."""
    if type(limit) is not int or not 0 <= limit <= LIMIT:
        raise ValueError("Нужно от 0 до 32 раундов")
    snapshot = tuple(snapshot)
    if any(type(e) is not int or not 0 <= e < len(arcs) for e in snapshot):
        raise ValueError("Неверный номер правила")
    snapshot = frozenset(snapshot)
    initial = current = tuple(base)
    seen, states = {current: 0}, [current]
    prepare = schedule if reuse else schedule.__wrapped__
    watchers, thresholds = prepare(len(current), tuple(arcs), selective, indexed)
    previous = [0] * len(arcs)
    dirty = range(len(arcs))
    evaluations = visits = lookups = 0
    for step in range(1, limit+1):
        next_values = list(current)
        for e in dirty:
            i, j, k, m, d, t = arcs[e]
            source = initial if e in snapshot else current
            new = d if source[i] >= k and source[j] >= m else 0
            next_values[t] += new - previous[e]
            previous[e] = new
            evaluations += 1
        after = tuple(next_values)
        states.append(after)
        if after in seen:
            period = step - seen[after]
            return Run("stable" if period == 1 else "cycle", tuple(states), period, evaluations, visits, lookups)
        seen[after] = step
        if selective and step < limit:
            dirty = set()
            for i, (a, b) in enumerate(zip(current, after)):
                if a == b:
                    continue
                if indexed:
                    # Для проверки >= меняются только пороги из (min, max].
                    lo = bisect_right(thresholds[i], min(a, b))
                    hi = bisect_right(thresholds[i], max(a, b))
                    lookups += 2
                    visits += hi - lo
                    for index in range(lo, hi):
                        dirty.add(watchers[i][index][0])
                else:
                    for e, threshold in watchers[i]:
                        visits += 1
                        if (a >= threshold) != (b >= threshold):
                            dirty.add(e)
            dirty.difference_update(snapshot)
        current = after
    return Run("limit", tuple(states), 0, evaluations, visits, lookups)


def retry(base, arcs, snapshot):
    """Ровно одна попытка от исходной доски после доказанного цикла."""
    first = run(base, arcs)
    second = None
    if first.status == "cycle" and snapshot:
        second = run(base, arcs, snapshot=snapshot)
    return first, second


def finish(base, arcs, snapshot=()):
    result, second = retry(base, arcs, snapshot)
    if second is not None and second.status == "stable":
        return f"candidate {result.steps} {result.period} {second.steps} {second.answer}"
    value = result.answer if result.answer is not None else "-"
    return f"{result.status} {result.steps} {result.period} {value}"
