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
    codes: tuple = ()

    def read(self, row):
        index = self.alphabet.index(tuple(row[p] for p in self.positions))
        return self.codes[index] if self.codes else index

    @property
    def bits(self):
        return (max(self.codes) if self.codes else len(self.alphabet) - 1).bit_length()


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


def conflicts(rows, base, column):
    # В полностью решённых снаружи группах ни одна метка не участвует.
    done = protected(rows, base, column)
    return {(i, j) for k, ids in base if any((k, i) not in done for i in ids)
            for i, j in combinations(ids, 2) if rows[i][k] != rows[j][k]}


def compact(symbol, values, edges, limit=4):
    """Переиспользуем один номер у вариантов, которые после потери
    не могут быть соперниками. Жадный проход, без обещания минимума."""
    indices = tuple(map(symbol.read, values))
    adjacent = [set() for _ in symbol.alphabet]
    for i, j in edges:
        a, b = indices[i], indices[j]
        if a == b:
            return None
        adjacent[a].add(b)
        adjacent[b].add(a)
    codes = []
    for neighbours in adjacent:
        taken = {codes[j] for j in neighbours if j < len(codes)}
        pick = next((i for i in range(limit) if i not in taken), None)
        if pick is None:
            return None
        codes.append(pick)
    return Symbol(symbol.source, symbol.positions, symbol.alphabet, tuple(codes))


def options(source, values, positions, edges):
    if not edges:
        return
    for q in symbols(source, values, positions, 2, len(values)):
        result = compact(q, values, edges)
        if result is not None:
            yield result


def recover(rows, masked, masks, plan, column, read, *, max_errors=2):
    """Два None вместо пропавших значений. Никакого номера верного варианта.
    Каталог, остальные значения и схема чтения считаются исправными.
    По умолчанию оба показания могут быть неверны одновременно."""
    from construction.research.double116 import confirm

    if type(max_errors) is not int or max_errors not in (1, 2):
        raise ValueError("Нужна граница числа ошибок")
    missing = tuple(p for p, v in enumerate(masked) if v is None)
    if len(missing) != 2 or missing not in masks:
        return "open", None
    if not rows or any(len(row) != len(masked) or None in row for row in rows):
        return "conflict", None
    ids = tuple(i for i, row in enumerate(rows)
                if all(v is None or v == row[p] for p, v in enumerate(masked)))
    if not ids:
        return "conflict", None
    goals = tuple((tuple(row[p] for p in missing),) for row in rows)
    if len({goals[i][0] for i in ids}) == 1:
        return "one", goals[ids[0]][0]
    # При двух ошибках одинаковую пару показаний можно получить
    # от любого из оставшихся вариантов. Чтения здесь бесполезны.
    if max_errors == 2:
        return "open", None
    pair = plan.get((masks.index(missing), ids), ())
    if len(pair) != 2 or pair[0] == pair[1]:
        return "open", None
    table = tuple(zip(*map(column, pair), strict=True))
    if len(table) != len(rows):
        raise ValueError("Неполная таблица")
    return confirm(goals, table, ids, 0, (0, 1), tuple(map(read, pair)), True)
