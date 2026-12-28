
"""Поиск минимальной правки на предъявленных примерах. Исходная карта неизменна."""
from collections import Counter
from dataclasses import dataclass

from construction.feedback_runtime import run


@dataclass(frozen=True)
class Requirement:
    base: tuple
    # None требует сходимости. Конкретный вектор дополнительно защищает ответ.
    expected: tuple | None

    def accepts(self, result):
        return result.status == "stable" and (
            self.expected is None or self.expected == result.states[-1])


def requirements(arcs, inputs):
    """Отмечаем отдельно случаи с исчерпанным лимитом. Не считаем их циклами."""
    groups = {"stable": [], "cycle": [], "limit": []}
    for base in dict.fromkeys(map(tuple, inputs)):
        result = run(base, arcs)
        expected = result.states[-1] if result.status == "stable" else None
        groups[result.status].append(Requirement(base, expected))
    return groups


@dataclass(frozen=True)
class Plan:
    status: str
    alternatives: tuple
    costs: dict

    @property
    def patch(self):
        if self.status != "candidate" or len(self.alternatives) != 1:
            raise ValueError("Нет однозначной минимальной правки")
        return self.alternatives[0]


def sensitive(arcs, states, costs):
    """Все правила, изменявшие решение относительно исходного снимка.
    Рассматривается и путь ДО входа в цикл. Последняя доска уже не читалась."""
    mask = 0
    base = states[0]
    for e, (i, j, k, m, d, t) in enumerate(arcs):
        first = base[i] >= k and base[j] >= m
        for row in states[1:-1]:
            costs["comparisons"] += 1
            if (row[i] >= k and row[j] >= m) != first:
                mask |= 1 << e
                break
    return mask


def indices(mask):
    while mask:
        bit = mask & -mask
        yield bit.bit_length() - 1
        mask ^= bit


def isolate(size, arcs):
    """По одному входу на пару. Положительные пороги изолируют её от остальных."""
    seen = set()
    for i, j, k, m, d, t in arcs:
        if not (0 <= i < j < size and t in (i, j) and k > 0 and m > 0 and d
                and (i, j) not in seen):
            raise ValueError("Нужны разные пары с положительными порогами")
        seen.add((i, j))
        base = [0] * size
        base[i], base[j] = k, m
        yield tuple(base)


def search(arcs, cases, *, depth=4, budget=4096, mode="memory"):
    """Равная цена у всех правил. Первый полностью просмотренный успешный
    уровень даёт ВСЕ правки минимального размера в этом семействе.

    Если две правки совпадают на маске отказа, их траектории на этом
    примере совпадут по индукции. Начало одно. На каждом шаге вне маски
    прежнее и исходное чтение дают одинаковую поправку. Поэтому любая
    успешная надстройка должна добавить хотя бы одно правило из маски.
    """
    if (type(depth) is not int or not 0 <= depth <= 128 or type(budget) is not int
            or not 1 <= budget <= 65536 or mode not in ("all", "trace", "memory", "guided")):
        raise ValueError("Недопустимый режим или предел")
    arcs, cases = tuple(arcs), tuple(cases)
    if not cases or not arcs:
        raise ValueError("Нужны правила и требования")
    size = len(cases[0].base)
    seen = set()
    for case in cases:
        if (len(case.base) != size or case.base in seen
                or case.expected is not None and len(case.expected) != size):
            raise ValueError("Неверная или повторная доска")
        seen.add(case.base)
    costs = Counter()
    # Никакие отказы не переносятся между редакциями и задачами.
    negatives = {}
    pending = {0}
    if mode == "guided":
        # Начальные отказы — тоже опыт. Узкие ограничения проверяем первыми.
        failures = set()
        for case in cases:
            initial = run(case.base, arcs)
            costs["diagnoses"] += 1
            costs["diagnostic_rules"] += initial.evaluations
            if not case.accepts(initial):
                failures.add(sensitive(arcs, initial.states, costs))
        for flags in sorted(failures, key=lambda x: (x.bit_count(), x)):
            negatives[flags] = {0}
        # Отказ зависит ровно от одного правила. Оно обязано измениться
        # в любой успешной правке. Его цена входит в общий предел.
        forced = sum(m for m in failures if m.bit_count() == 1)
        costs["forced"] = forced.bit_count()
        pending = {forced}

    def stop(reason, choices=()):
        return Plan(reason, tuple(choices), dict(costs))

    if costs["forced"] > depth:
        return stop("depth")
    for level in range(costs["forced"], depth+1):
        solutions = []
        children = set()
        clipped = False
        for mask in sorted(pending):
            if costs["plans"] >= budget:
                return stop("budget")
            costs["plans"] += 1
            reject = None
            if mode in ("memory", "guided"):
                for flags, patterns in negatives.items():
                    costs["lookups"] += 1
                    if (mask & flags) in patterns:
                        reject = flags
                        costs["recalled"] += 1
                        break
            if reject is None:
                patch = tuple(indices(mask))
                for case in cases:
                    result = run(case.base, arcs, snapshot=patch)
                    costs["runs"] += 1
                    costs["rules"] += result.evaluations
                    if case.accepts(result):
                        continue
                    costs["regression" if result.status == "stable" else result.status] += 1
                    if mode == "all":
                        reject = (1 << len(arcs)) - 1
                    else:
                        reject = sensitive(arcs, result.states, costs)
                        if mode in ("memory", "guided"):
                            negatives.setdefault(reject, set()).add(mask & reject)
                    break
                if reject is None:
                    solutions.append(patch)
                    continue
            if solutions:
                continue
            for index in indices(reject & ~mask):
                child = mask | (1 << index)
                if child in children:
                    continue
                if level == depth or len(children) >= budget - costs["plans"]:
                    clipped = True
                    break
                children.add(child)
        if solutions:
            if not level:
                return stop("unchanged")
            return stop("candidate" if len(solutions) == 1 else "ambiguous", solutions)
        if clipped:
            return stop("depth" if level == depth else "budget")
        if not children:
            return stop("impossible")
        pending = children
    raise AssertionError("Необработанный уровень")


def convergence_bound(size, arcs, snapshot):
    """Достаточное условие сходимости для второго прохода с точной арифметикой.
    Возвращает число раундов с последней сверкой или None без доказательства.
    """
    from graphlib import CycleError, TopologicalSorter

    predecessors = [set() for _ in range(size)]
    incoming = Counter()
    for e, (i, j, k, m, d, t) in enumerate(arcs):
        if not (0 <= i < j < size and t in (i, j)):
            raise ValueError("Неверная связь")
        if e in snapshot:
            continue
        if d < 0:
            return None
        predecessors[t].add(i if j == t else j)
        incoming[t] += 1
    ready = {}
    try:
        for i in TopologicalSorter(dict(enumerate(predecessors))).static_order():
            # После стабилизации соседей новое значение монотонно по старому
            # и принимает не более числа входящих правил плюс один значений.
            start = max((ready[p] for p in predecessors[i]), default=0)
            ready[i] = start + 1 + incoming[i]
    except CycleError:
        return None
    return max(ready.values()) + 1
