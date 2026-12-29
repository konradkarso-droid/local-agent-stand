"""R31. Ищем одного совместимого соперника без разворачивания всех пар порогов."""
from collections import Counter
from dataclasses import dataclass
from itertools import combinations

from construction.research import acceptance_probes as ap, catalogue_dialogue as cd, r28


@dataclass(frozen=True)
class Decision:
    status: str
    probes: tuple = ()
    retained: tuple = ()


def constrain(bounds, difference, point, amount):
    """После положительной скидки снижается верхняя граница по обеим осям."""
    a, b, inactive = bounds
    x, y = point
    if difference == amount:
        return min(a, x), min(b, y), inactive
    if difference == 0:
        return a, b, inactive+(point,)
    return None


def allows(bounds, pair):
    if bounds is None:
        return False
    a, b, inactive = bounds
    x, y = pair
    return (-99 <= x <= a and -99 <= y <= b
            and not any(x <= u and y <= v for u, v in inactive))


def different(bounds, except_pair):
    """В непустой области всегда допустим верхний угол. Кроме него достаточно двух соседей."""
    if bounds is None:
        return None
    a, b, _ = bounds
    if not allows(bounds, (a, b)):
        return None
    if except_pair != (a, b):
        return a, b
    for p in ((a-1, b), (a, b-1)):
        if allows(bounds, p):
            return p
    return None


class Search:
    """Один полный пересчёт R28b. Ни ответов контроля, ни предыдущей выдачи."""

    def __init__(self, case, goal, cost=None):
        cd.validate(case)
        self.case = case
        self.goal = goal
        self.candidate = r28.candidate(case, goal)
        self.candidate.validate()
        self.cost = Counter() if cost is None else cost
        self.live = {}
        self._prices = {}

    def price(self, code, row, phase):
        x, y = row
        key = code, x
        if key not in self._prices:
            self._prices[key] = cd.apply(code, x)
            self.cost[phase] += 1
        return self._prices[key]-y

    def add(self, bounds, code, row, phase):
        x, _ = row
        i, j = self.case.axes
        return constrain(bounds, self.price(code, row, phase), (x[i], x[j]), self.case.amount)

    def filter_rows(self):
        for code in cd.BASE:
            current = (100, 100, ())
            for row in self.case.rows:
                current = self.add(current, code, row, "open")
                if current is None:
                    break
            if different(current, None) is not None:
                self.live[code] = current

    def proposal(self):
        plan = ap.propose(self.candidate)
        self.cost["proposal"] += plan.predictions
        return plan

    def witness(self, selected):
        pair, chosen = self.goal
        for code, bounds in self.live.items():
            current = bounds
            for row in selected:
                self.cost["intersections"] += 1
                current = self.add(current, code, row, "probe")
                if current is None:
                    break
            alternative = different(current, pair if code == chosen else None)
            if alternative is not None:
                return alternative, code
        return None

    def run(self):
        self.filter_rows()
        if not allows(self.live.get(self.goal[1]), self.goal[0]):
            return Decision("refuted")
        plan = self.proposal()
        if plan.unresolved:
            return Decision("unresolved")
        for size in range(1, len(plan.probes)+1):
            for subset in combinations(plan.probes, size):
                self.cost["subsets"] += 1
                if self.witness(subset) is None:
                    return Decision("planned", plan.probes, subset)
        return Decision("unresolved")
