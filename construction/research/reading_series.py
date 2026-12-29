"""R09. Планировщик получает только открытые карточки и функцию платного чтения."""
from collections import Counter
from dataclasses import dataclass
from fractions import Fraction

from construction.research import shared_readings as pool


# Пять разбиений обучения R07. Первый знак уже прочитан в этой же функции.
REPEATS = {"empty": (27, 34), "agree": (121, 142), "disagree": (13, 66)}
CHANCE = {key: Fraction(h + 1, n + 2) for key, (h, n) in REPEATS.items()}
SCALE = 10 ** 9


@dataclass(frozen=True)
class Card:
    # Индексы в порядке R07. Сначала пропуски, затем слабейшие подсказки.
    sites: tuple
    guesses: tuple
    chances: tuple
    blanks: int

    @property
    def size(self):
        return len(self.sites)


@dataclass(frozen=True)
class Rule:
    guard: str = "old"
    hints_first: bool = False
    weight: int = 0  # 0 означает оценку только целых функций.
    echo: bool = False
    feedback: bool = False


RULES = {
    "quick": Rule(guard="shortest"),
    "reserve": Rule(guard="one"),
    "long": Rule(guard="long"),
    "hints": Rule(hints_first=True),
    "mix": Rule(weight=8),
    "feedback": Rule(weight=8, feedback=True),
    "echo": Rule(weight=8, echo=True),
    "live": Rule(weight=8, echo=True, feedback=True),
    "signs": Rule(weight=1, echo=True, feedback=True),
    "whole": Rule(echo=True, feedback=True),
    "free": Rule(guard="none", weight=8, echo=True),
}


def minimum(card, k, guard):
    if guard == "none":
        return 0
    if card.blanks <= k or (guard == "long" and card.size >= 4 * k):
        return k
    return min(k, 1) if guard == "one" else 0


def order(card, floor, rule, prefix, cost):
    """Префикс оплачен. На этом шаге видны только ответы из него."""
    chances = list(card.chances)
    if rule.feedback:
        seen = {}
        for j, sign in enumerate(prefix):
            seen.setdefault(card.sites[j], sign)
        for j in range(max(floor, card.blanks), card.size):
            if card.sites[j] in seen:
                confirmed = card.guesses[j] == seen[card.sites[j]]
                chances[j] = CHANCE["agree" if confirmed else "disagree"]
                cost["updated"] += 1

    missing, other, copies = [], [], {}
    for j in range(floor, card.size):
        if j >= card.blanks:
            other.append(j)
        elif rule.echo and card.sites[j] in copies:
            copies[card.sites[j]].append(j)
            chances[j] = CHANCE["empty"]
            other.append(j)
        else:
            missing.append(j)
            copies[card.sites[j]] = [j]

    gains = [1 - chance for chance in chances]
    if rule.echo:
        for group in copies.values():
            # Чтение первого закрывает место и даёт прогноз по остальным.
            gains[group[0]] += (len(group) - 1) * CHANCE["empty"]
        missing.sort(key=lambda j: -gains[j])
        cost["sort_items"] += len(missing)
    if rule.echo or rule.feedback:
        other.sort(key=lambda j: (chances[j], j))
        cost["sort_items"] += len(other)
    tail = other + missing if rule.hints_first else missing + other
    return tail, chances, gains


def utility(floor, tail, chances, gains, weight):
    """Шанс точной функции и ожидаемая прибавка правильных знаков."""
    scores = [0] * (floor + len(tail) + 1)
    exact, extra = Fraction(1), sum((gains[j] for j in tail), Fraction(0))
    for k in range(len(tail), -1, -1):
        value = weight * exact + extra if weight else exact
        scores[floor + k] = round(SCALE * value)
        if k:
            j = tail[k-1]
            exact *= chances[j]
            extra -= gains[j]
    return scores


def quick(cards, floors, budget, cost):
    left = budget - sum(floors)
    counts = list(floors)
    cost["sort_items"] += len(cards)
    for i in sorted(range(len(cards)), key=lambda i: cards[i].size - floors[i]):
        n = min(left, cards[i].size - floors[i])
        counts[i] += n
        left -= n
    return counts


def run(cards, cap, ask, *, rule=None, reference=None):
    """Режимы не обмениваются показаниями. Все чтения проходят через ask."""
    if (reference is None) == (rule is None):
        raise ValueError("Нужен один режим")
    cost = Counter(transitions=0, sort_items=0, updated=0, prior_reads=0, utilities=0)
    initial = tuple(min(cap, c.size) for c in cards)
    if reference is not None:
        counts, cost["transitions"] = reference
        rule = Rule()
        floors = [0] * len(cards)
    else:
        floors = [minimum(c, k, rule.guard) for c, k in zip(cards, initial, strict=True)]

    paid = [{j: ask(i, j) for j in range(f)} for i, f in enumerate(floors)]
    tails = [range(f, c.size) for c, f in zip(cards, floors, strict=True)]
    if reference is None:
        if rule.guard == "shortest":
            counts = quick(cards, floors, sum(initial), cost)
        else:
            tables, tails = [], []
            for card, floor, reads in zip(cards, floors, paid, strict=True):
                prefix = tuple(reads.values()) if rule.feedback else ()
                cost["prior_reads"] += len(prefix)
                tail, chances, gains = order(card, floor, rule, prefix, cost)
                tails.append(tail)
                tables.append(utility(floor, tail, chances, gains, rule.weight))
                cost["utilities"] += 1 + len(tail)
            counts, cost["transitions"] = pool.optimize(tables, initial, floors)

    output, copied = [], []
    for i, (card, f, n, tail) in enumerate(zip(cards, floors, counts, tails, strict=True)):
        if not f <= n <= card.size:
            raise RuntimeError("Нарушена защита")
        for j in tail[:n-f]:
            paid[i][j] = ask(i, j)
        result = list(card.guesses)
        sources = {}
        for j, sign in paid[i].items():
            result[j] = sign
            if rule.echo and j < card.blanks:
                sources.setdefault(card.sites[j], sign)
        for j in range(card.blanks):
            if j not in paid[i] and card.sites[j] in sources:
                result[j] = sources[card.sites[j]]
                copied.append((i, j))
        output.append(tuple(result))
    return tuple(output), tuple(copied), cost
