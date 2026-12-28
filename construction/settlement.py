"""Верхнее правило по итогам двух функций. Их значения не даны во входах."""
from dataclasses import dataclass
from itertools import product

from construction import branches


@dataclass(frozen=True)
class Link:
    first: int
    second: int
    amount: int

    def apply(self, a, b):
        return self.amount if a >= self.first and b >= self.second else 0


def probes(call, forge, costs, *, negative=False):
    """Ищем прообразы 1…100 для конкретной восстановленной функции.
    Неудача ограниченного поиска не доказывает недостижимость."""
    found = {}
    n = len(call.slots)
    for fixed in product((0, 1, -1), repeat=n - 1):
        for axis in range(n):
            for v in range(-100, 101):
                row = (*fixed[:axis], v, *fixed[axis:])
                y = forge.value(call.plan.root, row) + call.plan.adjustment(row)
                costs["inverse"] += 1
                if 1 <= y <= 100 or (negative and y == -100):
                    found.setdefault(y, row)
                if len(found) == 100 + int(negative):
                    return found
    return found


def infer(calls, forge, read, costs):
    """При сумме и ненулевой поправке одна и та же проба на верхних
    границах различает эти варианты. Для двух порогов нужны два поиска."""
    left, right = calls
    a, b = (probes(c, forge, costs) for c in calls)

    def difference(x, y):
        if x not in a or y not in b:
            return None
        row = [0] * (len(a[x]) + len(b[y]))
        for slots, values in ((left.slots, a[x]), (right.slots, b[y])):
            for i, v in zip(slots, values, strict=True):
                row[i] = v
        return read(tuple(row), "joint") - x - y

    return infer_rule(difference)


def infer_rule(difference):
    amount = difference(100, 100)
    if amount is None:
        return "unresolved", None
    if not amount:
        return "ok", None
    if abs(amount) > branches.MAX_CHANGE:
        return "conflict", None
    boundaries = []
    for axis in range(2):
        lo, hi = 1, 100
        while lo < hi:
            mid = (lo + hi) // 2
            diff = difference(mid, 100) if axis == 0 else difference(100, mid)
            if diff is None:
                return "unresolved", None
            if diff == amount:
                hi = mid
            elif diff == 0:
                lo = mid + 1
            else:
                return "conflict", None
        boundaries.append(lo)
    return "ok", Link(*boundaries, amount)
