"""Выбор общей записи без сведений о случившейся утрате или верном пути."""
from dataclasses import dataclass
from itertools import combinations

from construction.research.paired117 import safe
from construction.research.record120 import Helper, Mark, records


@dataclass(frozen=True)
class Symbol:
    source: str
    positions: tuple
    alphabet: tuple

    def read(self, row):
        return self.alphabet.index(tuple(row[p] for p in self.positions))

    @property
    def bits(self):
        return (len(self.alphabet) - 1).bit_length()


def symbols(source, rows, columns, width, limit):
    # Равные разбиения различают одни и те же пары. Сначала короткие записи.
    seen = set()
    for size in range(1, min(width, len(columns)) + 1):
        for positions in combinations(columns, size):
            values = tuple(tuple(row[p] for p in positions) for row in rows)
            alphabet = tuple(dict.fromkeys(values))
            if len(alphabet) == 1 or len(alphabet) > limit:
                continue
            partition = tuple(alphabet.index(v) for v in values)
            if partition not in seen:
                seen.add(partition)
                yield Symbol(source, positions, alphabet)


def inner(q):
    if isinstance(q, Mark):
        return (q.pos,)
    if isinstance(q, Symbol) and q.source == "trace":
        return q.positions
    return ()


def encode(q, labels, row):
    if isinstance(q, Mark):
        return q.read(row[q.pos])
    if isinstance(q, Helper):
        return q.read(labels)
    return q.read(row if inner(q) else labels)


def cost(plan):
    saved = records(plan)
    return sum(q.bits for q in saved), sum(len(inner(q)) for q in saved)


def protected(rows, plan, column):
    return frozenset((k, i) for (k, ids), pair in plan.items()
                     for i in safe(ids, rows, k, tuple(zip(*map(column, pair), strict=True))))


def extend(rows, base, column, previous, candidates):
    """Каждая предлагаемая пара сохраняется сразу для всей задачи.
    Соседи определяют, читать её или две внешние пробы. Выигрыш
    на одной утрате не должен стоить потери на другой."""
    best = previous
    covered = protected(rows, base, column)
    keep = protected(rows, previous, column)
    score = len(keep)
    for pair in candidates:
        table = tuple(zip(*map(column, pair), strict=True))
        plan = base.copy()
        gain = set()
        for (k, ids) in base:
            before = {i for i in ids if (k, i) in covered}
            after = safe(ids, rows, k, table)
            if before < after:
                plan[k, ids] = pair
                gain.update((k, i) for i in after - before)
        if not keep.issubset(covered | gain):
            continue
        n = len(covered) + len(gain)
        if n > score or n == score and cost(plan) < cost(best):
            best, score = plan, n
    return best
