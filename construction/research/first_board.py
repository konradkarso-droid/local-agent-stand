"""R07. Выбор первой доски без доступа к контрольным знакам."""
from collections import Counter
from dataclasses import dataclass
from fractions import Fraction

from construction.research.comparison_boards import order

WEAK = "positive"
EXAMPLES = "positive_first"
RISKS = "negative_first"
FIXED = (WEAK, EXAMPLES, RISKS)


@dataclass(frozen=True)
class Rule:
    # Порог в половинах уровня. Ноль означает неизменный старт.
    half_steps: int
    familiar: str

    def choose(self, level):
        if not self.half_steps or 2 * level >= self.half_steps:
            return self.familiar
        return RISKS if self.familiar == EXAMPLES else EXAMPLES


CANDIDATES = tuple(Rule(h, board) for h in (0, 3, 4, 5, 6) for board in (EXAMPLES, RISKS))


@dataclass(frozen=True)
class Plan:
    chosen: tuple
    hints: tuple
    queues: dict
    level: Fraction | None
    costs: Counter

    def first(self, rule):
        # Если очереди одинаковы, не тратим поиски на выбор первой доски.
        return EXAMPLES if self.level is None else rule.choose(self.level)


def familiarity(library, sites, hints, costs):
    total = 0
    for hint in hints:
        for index, key in enumerate(sites[hint.index].keys()):
            costs["choice_lookups"] += 1
            if len(library.examples.get(key, ())) >= 2:
                total += 3 - index
                break
        else:
            raise RuntimeError("У подсказки нет двух подтверждающих форм")
    return Fraction(total, len(hints))


def prepare(boards, sites, *, novel=False):
    """План получает только открытые признаки. Индексы очередей локальны для среза."""
    costs = Counter()
    if novel:
        costs["filter_lookups"] = len(sites)
    chosen = tuple(i for i, site in enumerate(sites)
                   if not novel or site.keys()[0] not in boards.positive.examples)
    visible = tuple(sites[i] for i in chosen)
    hints = tuple(boards.hints(visible, costs))
    queues = {policy: tuple(h.index for h in order(hints, policy)) for policy in FIXED}
    level = None
    if queues[EXAMPLES] != queues[RISKS]:
        level = familiarity(boards.positive, visible, hints, costs)
    return Plan(chosen, hints, queues, level, costs)
