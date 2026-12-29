"""R10. Предложения только для пустых мест после фиксированной очереди R08."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from fractions import Fraction

from construction.research.comparison_library import leader


@dataclass(frozen=True)
class Cut:
    forms: int
    share: Fraction


GRID = tuple(Cut(n, p) for n in (1, 2, 4)
             for p in (Fraction(1, 2), Fraction(2, 3), Fraction(3, 4), Fraction(4, 5), Fraction(1)))
MODES = ("none", "local", "loose", "supported", "warning", "blend")


def scales(site):
    """После трёх уровней R06 убираем левый операнд, затем логическую роль."""
    return (*site.keys(), ("right_role", site.right, site.role), ("right", site.right))


class Votes:
    """У формы не более одного голоса за знак на уровне, как в R06."""
    def __init__(self, boards, units):
        self.warnings = boards.warnings
        self.table = defaultdict(dict)
        self.build = Counter()
        for u in units:
            self.build["units"] += 1
            for site, answer in zip(u.sites, u.answers, strict=True):
                for key in scales(site):
                    self.table[key].setdefault(u.shape, set()).add(answer)
                    self.build["insertions"] += 1
        self.build["contexts"] = len(self.table)

    def backoff(self, site, cut, costs):
        for depth, key in enumerate(scales(site)):
            costs["lookups"] += 1
            votes = self.table.get(key, {})
            if len(votes) < cut.forms:
                continue
            counts = Counter(sign for signs in votes.values() for sign in signs)
            costs["votes"] += counts.total()
            sign = leader(counts)
            if sign is not None and counts[sign] >= cut.share * counts.total():
                costs[f"level_{depth}"] += 1
                return sign
        return None

    def danger(self, site, sign, costs):
        for key in site.keys():
            costs["warning_lookups"] += 1
            if sign in self.warnings.get(key, ()):
                costs["vetoes"] += 1
                return True
        return False

    def suggest(self, site, paid, mode, cut, costs):
        if mode not in MODES:
            raise ValueError(mode)
        if mode == "none":
            return None
        if mode in ("local", "blend"):
            costs["local_lookups"] += 1
            labels = paid.get(site, set())
            if len(labels) > 1:
                costs["conflicts"] += 1
                return None
            if labels:
                costs["local_hits"] += 1
                sign, = labels
                if mode == "blend" and self.danger(site, sign, costs):
                    return None
                return sign
            if mode == "local":
                return None
        sign = self.backoff(site, GRID[0] if mode == "loose" else cut, costs)
        if sign and mode in ("warning", "blend") and self.danger(site, sign, costs):
            return None
        return sign


@dataclass(frozen=True)
class Row:
    # Неоплаченных ответов в карточке нет. Прочитанное стоит первым в порядке R08.
    sites: tuple
    before: tuple
    paid: int


def propose(votes, row, mode, cut, costs):
    evidence = defaultdict(set)
    if mode in ("local", "blend") and None in row.before:
        for i in range(row.paid):
            evidence[row.sites[i]].add(row.before[i])
            costs["paid_indexed"] += 1
    result = list(row.before)
    for i, sign in enumerate(row.before):
        if sign is None:
            result[i] = votes.suggest(row.sites[i], evidence, mode, cut, costs)
    return tuple(result)
