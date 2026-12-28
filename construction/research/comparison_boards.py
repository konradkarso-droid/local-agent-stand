"""R06. Порядок независимой сверки подсказок в одной функции."""
from collections import Counter, deque
from dataclasses import dataclass
from fractions import Fraction

from construction.research.comparison_library import Library, leader

POLICIES = ("queue", "positive", "negative", "negative_first", "positive_first")


@dataclass(frozen=True)
class Hint:
    index: int
    prediction: str
    support: Fraction
    risk: int


class Boards:
    def __init__(self):
        self.positive = Library()
        self.warnings = {}

    def extend(self, units):
        # Сначала прогноз всем новым функциям. До сверки не видим их знаков.
        batch = tuple(units)
        forecasts = [(unit, tuple(self.positive.predict(site, "cascade") for site in unit.sites))
                     for unit in batch if unit.shape not in self.positive.shapes]
        for unit, guesses in forecasts:
            for site, guess, observed in zip(unit.sites, guesses, unit.answers, strict=True):
                if guess is not None and guess != observed:
                    for key in site.keys():
                        self.warnings.setdefault(key, set()).add(guess)
        for unit in batch:
            self.positive.learn(unit)

    def hints(self, sites, costs):
        # Сначала ищем ранее опровергнутые продолжения. Предупреждение
        # относится к конкретному знаку и влияет только на порядок проверки.
        for index, site in enumerate(sites):
            risks = {}
            for key in site.keys():
                costs["warning_lookups"] += 1
                for sign in self.warnings.get(key, ()):
                    risks.setdefault(sign, len(key) - 1)
            counts = self.positive.evidence(site, "cascade", costs)
            prediction = leader(counts)
            if prediction is None:
                continue
            support = Fraction(counts[prediction], counts.total())
            yield Hint(index, prediction, support, risks.get(prediction, 0))


def order(hints, policy):
    if policy not in POLICIES or len({h.index for h in hints}) != len(hints):
        raise ValueError(policy)
    if policy == "queue":
        yield from hints
        return
    positive = deque(sorted(hints, key=lambda h: h.support))
    negative = deque(sorted((h for h in hints if h.risk), key=lambda h: -h.risk))
    seen = set()
    turn = policy in ("negative", "negative_first")
    while len(seen) < len(hints):
        queue = negative if turn else positive
        while queue and queue[0].index in seen:
            queue.popleft()
        if not queue:
            turn = not turn
            continue
        hint = queue.popleft()
        seen.add(hint.index)
        yield hint
        if policy.endswith("_first"):
            turn = not turn


def trial(boards, control, limits=(1, 2, 3), *, novel=False):
    costs = Counter()
    results = {n: Counter() for n in limits}
    complete = {n: Counter() for n in (0, *limits)}
    for unit in control:
        # Отдельный режим скрывает только места, где нет точной записи контекста.
        chosen = [i for i, site in enumerate(unit.sites)
                  if not novel or site.keys()[0] not in boards.positive.examples]
        if not chosen:
            continue
        hints = tuple(boards.hints([unit.sites[i] for i in chosen], costs))
        plans = {p: tuple(order(hints, p)) for p in POLICIES}
        blanks = len(chosen) - len(hints)
        # Сравнение открывается только после фиксации всех очередей.
        wrong = {h.index for h in hints if h.prediction != unit.answers[chosen[h.index]]}
        costs.update(functions=1, gaps=len(chosen), blank=blanks)
        costs.update(hints=len(hints), errors=len(wrong), warned=sum(h.risk > 0 for h in hints))
        for limit, row in results.items():
            row["checks"] += min(limit, len(hints))
            for policy, plan in plans.items():
                row[policy] += sum(h.index in wrong for h in plan[:limit])
        # Второй опыт с тем же лимитом. Сначала нужно заполнить пропуски,
        # дальше открываем по очереди сомнительные места. Считаем функцию
        # только при точном совпадении всех скрытых знаков.
        for limit, row in complete.items():
            row["reads"] += min(limit, len(chosen))
            for policy, plan in plans.items():
                reviewed = {h.index for h in plan[:max(0, limit - blanks)]}
                row[policy] += blanks <= limit and wrong <= reviewed
    return dict(costs=costs, caught=results, exact=complete)
