"""R32. Переносим вычисления только с предыдущего публичного снимка."""
from dataclasses import dataclass

from construction.research import acceptance_probes as ap, catalogue_dialogue as cd, r28
from construction.research.threshold_witness import Search, different


@dataclass(frozen=True)
class Reason:
    kind: str
    witness: tuple | None = None


def explain(before, after, search):
    if after.status != "planned":
        return Reason(after.status)
    if before is None:
        return Reason("start")
    if before.status != "planned":
        return Reason("restored")
    if before.retained == after.retained:
        return Reason("same")
    if any(x in search.candidate.occupied for x, _ in before.retained):
        return Reason("occupied")
    rival = search.witness(before.retained)
    return Reason("new_rival", rival) if rival is not None else Reason("new_minimum")


class Update(Search):
    """Снимок ограничен одной программой, фиксированными осями и размером скидки."""

    def __init__(self, case, goal, cost, previous=None):
        super().__init__(case, goal, cost)
        if previous is not None and (previous.goal != goal or previous.case.axes != case.axes
                                     or previous.case.amount != case.amount):
            previous = None
        self.previous = previous
        self.blocked = {}
        self.plan = None
        self.answers = {}

    def price(self, code, row, phase):
        x, y = row
        key = code, x
        if key not in self._prices:
            if self.previous is not None and key in self.previous._prices:
                self._prices[key] = self.previous._prices[key]
                self.cost["price_hits"] += 1
            else:
                self._prices[key] = cd.apply(code, x)
                self.cost[phase] += 1
        return self._prices[key]-y

    def filter_rows(self):
        old = self.previous
        if old is not None:
            rows = set(self.case.rows)
            self.blocked = {c: row for c, row in old.blocked.items() if row in rows}
            self.cost["refutation_hits"] += len(self.blocked)
        for code in cd.BASE:
            if code in self.blocked:
                continue
            current = (100, 100, ())
            for row in self.case.rows:
                current = self.add(current, code, row, "open")
                if current is None:
                    # Одна строка исключает все пороги этой формулы.
                    self.blocked[code] = row
                    break
            if different(current, None) is not None:
                self.live[code] = current

    def proposal(self):
        old = self.previous.plan if self.previous else None
        if (old and not old.unresolved and len(old.probes) == 3
                and tuple(ap.selected_points(self.candidate)) == tuple(x for x, _ in old.probes)):
            self.cost["proposal_hits"] += 1
            self.plan = ap.Proposal(self.candidate, old.probes, (), 0)
        else:
            # При четырёх пробах могли освободиться более ранние точки подбора.
            self.plan = super().proposal()
        return self.plan

    def witness(self, selected):
        pair, chosen = self.goal
        old = self.previous
        for code, bounds in self.live.items():
            key = code, selected
            if key in self.answers:
                alternative = self.answers[key]
            elif old is not None and old.live.get(code) == bounds and key in old.answers:
                self.cost["proof_hits"] += 1
                alternative = self.answers[key] = old.answers[key]
            else:
                current = bounds
                for row in selected:
                    self.cost["intersections"] += 1
                    current = self.add(current, code, row, "probe")
                    if current is None:
                        break
                alternative = self.answers[key] = different(current, pair if code == chosen else None)
            if alternative is not None:
                return alternative, code
        return None


def step(case, goal, cost, previous=None):
    """Ни одной ссылки на более раннюю историю после завершения шага."""
    if previous is not None and previous.goal == goal and previous.case == case:
        cd.validate(case)
        r28.candidate(case, goal).validate()
        cost["identical"] += 1
        return previous, Reason(previous.result.status if previous.result.status != "planned" else "same")
    state = Update(case, goal, cost, previous)
    result = state.result = state.run()
    reason = explain(state.previous.result if state.previous else None, result, state)
    state.previous = None
    return state, reason
