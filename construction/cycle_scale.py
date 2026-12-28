"""Перенос пробы с выбором уровня P06. Контрольные ответы сюда не поступают."""
from collections import defaultdict

from construction import cycle_bounds, cycle_repair, cycle_transfer
from construction.feedback_runtime import LIMIT


LEVELS = ("rules", "rises")
ORDERS = {"rules": (0, 1), "rises": (1, 0)}


def narrow(arcs):
    # Сравниваем разброс порогов с наибольшим разовым изменением.
    thresholds = [q for i, j, k, m, d, t in arcs for q in (k, m)]
    return max(thresholds)-min(thresholds) <= max(abs(a[4]) for a in arcs)


def calibrate(graphs):
    evidence = defaultdict(list)
    for size, arcs in graphs:
        frozen = tuple(e for e, edge in enumerate(arcs) if edge[4] < 0)
        bound = cycle_repair.convergence_bound(size, arcs, frozen)
        if not frozen or bound is not None and bound <= LIMIT:
            continue
        row = tuple(v is not None and v <= LIMIT for _, v in cycle_bounds.check(arcs, frozen, LEVELS))
        if row:
            evidence[narrow(arcs)].append(row)
    return {shape: tuple(rows) for shape, rows in evidence.items()}


def windows(size, arcs, budget=4096):
    """Положительное кольцо и одно вычитание. Отсчёт от его получателя.
    Проекции перебираем до общей границы, без вызова расчёта.
    """
    if type(budget) is not int or not 0 <= budget <= 4096:
        raise ValueError("Неверный предел просмотра связей")
    outgoing = [[] for _ in range(size)]
    for e, (i, j, k, m, d, t) in enumerate(arcs):
        if d > 0:
            src, send, receive = (i, k, m) if j == t else (j, m, k)
            outgoing[src].append((e, t, send, receive))
    for e, (i, j, k, m, d, t) in enumerate(arcs):
        if d > 0:
            continue
        donor = i if t == j else j
        stack = [(t, (e,), {donor, t}, None, None)]
        while stack:
            sender, path, used, gate, start = stack.pop()
            for index, receiver, high, low in outgoing[sender]:
                if not budget:
                    return
                budget -= 1
                if gate is not None and gate >= high:
                    continue
                if receiver == t:
                    if start is not None and low < start:
                        yield tuple(arcs[x] for x in (*path, index))
                elif receiver not in used:
                    stack.append((receiver, (*path, index), used | {receiver}, low, start or high))


def score(arcs, view, row):
    """Сначала штрафуем уже включённые посторонние связи, затем возможные.
    Оценка влияет только на порядок проверки, ничего не доказывает."""
    gain = list(row)
    i, j, k, m, d, t = view[0]
    if row[i] < k or row[j] < m:
        return None
    gain[t] += d
    for _, _, _, _, amount, receiver in view[1:]:
        gain[receiver] += amount
    high = tuple(map(max, gain, row))
    # Чужие связи, которые могут сработать на повторе.
    side = active = 0
    for edge in arcs:
        if edge in view:
            continue
        i, j, k, m, d, t = edge
        active += int(row[i] >= k and row[j] >= m)
        if d > 0 and high[i] >= k and high[j] >= m:
            side += 1
    return (active, side, len(view))


class Selection:
    """Отдельный журнал одной сборки. Таблицы калибровки общие и неизменяемые."""
    def __init__(self, p06, evidence, pattern):
        self.p06, self.evidence, self.pattern = p06, evidence, pattern
        self.checked = []
        self.projection = None
        self.views = 0
        self.other_probes = ()

    def order(self, arcs):
        # P06 запрещает ускорение ценой замедления любого известного случая.
        first = self.p06.protect(ORDERS, self.evidence.get(narrow(arcs), ()), "rules")
        for index in ORDERS[first]:
            name = LEVELS[index]
            self.checked.append(name)
            yield name

    def choose(self, size, arcs):
        self.other_probes = ()
        full = cycle_transfer.propose(self.pattern, size, arcs)
        if full is not None:
            self.projection = self.pattern.scale
            return full
        costs = {}
        for view in windows(size, arcs):
            self.views += 1
            base = cycle_transfer.propose(self.pattern, size, view)
            if base is None:
                continue
            cost = score(arcs, view, base)
            if cost is not None and (base not in costs or cost < costs[base]):
                costs[base] = cost
        if not costs:
            return None
        self.projection = "window"
        first = self.p06.best_cost(costs, next(iter(costs)))
        # Сам выборщик по-прежнему проверяет только один вход.
        self.other_probes = tuple(row for row in sorted(costs, key=costs.get) if row != first)[:16]
        return first

    def diagnose(self, size, arcs, ask, *, budget=4096):
        return cycle_transfer.diagnose(size, arcs, self.choose, ask, budget=budget, scales=self.order)
