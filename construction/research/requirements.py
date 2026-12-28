"""R03. Условный план беседы по публичным требованиям, без функции-образца."""
from dataclasses import dataclass
from itertools import product


@dataclass(frozen=True)
class Question:
    """Без километров спрашиваем только об объёме. Без количества — о расстоянии."""
    units: int | None
    km: int | None

    def __post_init__(self):
        fields = [v for v in (self.units, self.km) if v is not None]
        if not fields or any(type(v) is not int or not 1 <= v <= 20 for v in fields):
            raise ValueError("Недопустимый вопрос")

    @property
    def answers(self):
        return (300, 0) if self.units is not None and self.km is not None else (False, True)

    def index(self, answer):
        if type(answer) is not type(self.answers[0]) or answer not in self.answers:
            raise ValueError("Недопустимый ответ")
        return self.answers.index(answer)

    def predicts_yes(self, rule):
        minimum, radius = rule
        return ((self.units is None or self.units >= minimum)
                and (self.km is None or self.km <= radius))


EXAMPLES = ((Question(17, 3), 0), (Question(5, 14), 300))
TERMS = tuple(Question(n, None) for n in range(1, 20)) + tuple(
    Question(None, d) for d in range(2, 21))
MATCHED = tuple(Question(q.units or 20, q.km or 1) for q in TERMS)
TOTALS = tuple(Question(n, d) for n, d in product(range(1, 21), repeat=2))
LIMITED = tuple(Question(n, d) for n, d in product(range(5, 17), repeat=2))

# У первых двух смешанных стратегий сначала исчерпываются вопросы одного
# вида. Последняя сравнивает разбиения сразу по всему тому же набору.
POLICIES = {
    "totals": (TOTALS,), "terms": (TERMS,), "matched": (MATCHED,), "limited": (LIMITED,),
    "price_first": (LIMITED, TERMS), "term_first": (TERMS, LIMITED),
    "joint": (TERMS + LIMITED,),
}


@dataclass(frozen=True)
class Node:
    status: str
    alternatives: int
    rule: tuple | None = None
    question: Question | None = None
    branches: tuple = ()
    forecasts: int = 0


def plan(mode, budget, examples=EXAMPLES):
    """Рассматриваем обе возможные реплики. Ни одна из них ещё не получена."""
    if type(budget) is not int or not 0 <= budget <= 12 or mode not in POLICIES:
        raise ValueError("Неверные условия опыта")
    rules = list(product(range(1, 21), repeat=2))
    for q, value in examples:
        index = q.index(value)
        rules = [r for r in rules if q.predicts_yes(r) == index]

    def build(live, left):
        count = len(live)
        if not live:
            return Node("conflict", 0)
        if count == 1:
            return Node("candidate", 1, rule=live[0])
        if not left:
            return Node("budget", count)
        forecasts = 0
        for questions in POLICIES[mode]:
            best = None
            for q in questions:
                groups = ([], [])
                for r in live:
                    groups[q.predicts_yes(r)].append(r)
                forecasts += count
                worst = max(map(len, groups))
                if worst < count and (best is None or worst < best[0]):
                    best = worst, q, groups
            if best is not None:
                _, question, groups = best
                return Node("ask", count, question=question, forecasts=forecasts,
                            branches=tuple(build(group, left - 1) for group in groups))
        return Node("ambiguous", count, forecasts=forecasts)

    return build(rules, budget)


def respond(node, answer):
    """Отсутствие ответа не выбирает отрицательную ветвь."""
    if node.status != "ask":
        raise ValueError("Вопрос не задан")
    if answer is None:
        return Node("missing", node.alternatives, forecasts=node.forecasts)
    return node.branches[node.question.index(answer)]
