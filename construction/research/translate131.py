"""Перенос двух старых показаний. Не выдаёт новую квитанцию и не опрашивает путь."""
from dataclasses import dataclass

from construction.research.joint125 import inner, recover
from construction.research.moved130 import Book
from construction.research.rebuild109 import rebuild


@dataclass(frozen=True)
class Link:
    old: Book
    new: Book
    paths: tuple  # старый номер -> новый
    slots: tuple


def bijection(left, right):
    if len(left) != len(right):
        return None
    pairs = set(zip(left, right))
    if len(set(left)) == len(pairs) == len(set(right)):
        return dict(pairs)
    return None


def link(old, new, expected):
    """Имена обеих регистраций задаёт владелец, независимо от записи.
    Одно имя всегда указывает на один проверенный неизменный снимок."""
    if old is None or new is None or (old.name, new.name) != expected:
        return None
    a, b = old.case, new.case
    if (old.name[1:] != new.name[1:] or old.name[-1] != a.key or a.key != b.key
            or sorted(a.pool) != sorted(b.pool) or sorted(a.tests) != sorted(b.tests)
            or sorted(a.inputs) != sorted(b.inputs)):
        return None
    for book in (old, new):
        c = book.case
        if (len(set(c.inputs)) != len(c.inputs) or len(set(c.pool)) != len(c.pool)
                or len(c.outputs) != len(c.inputs) or not book.paths
                or rebuild(c.pool, c.inputs, c.outputs) != (book.paths, c.rows)
                or len(book.labels) != len(book.paths) or any(len(r) != 3 for r in book.labels)):
            return None
    if set(old.paths) != set(new.paths):
        return None
    paths = tuple(new.paths.index(p) for p in old.paths)
    slots = tuple(4 * b.inputs.index(x) + s for x in a.inputs for s in range(4))
    if any(tuple(b.rows[j][p] for p in slots) != row for row, j in zip(a.rows, paths)):
        return None
    for k in range(3):
        if bijection(tuple(r[k] for r in old.labels), tuple(new.labels[j][k] for j in paths)) is None:
            return None
    return Link(old, new, paths, slots)


def group(book, masked):
    missing = tuple(i for i, v in enumerate(masked) if v is None)
    if len(missing) != 2 or missing not in book.masks:
        return (), ()
    ids = tuple(i for i, row in enumerate(book.case.rows)
                if all(v is None or v == row[p] for p, v in enumerate(masked)))
    return ids, book.plan.get((book.masks.index(missing), ids), ())


def stored(pair):
    return (len(pair) == 2 and not any(type(q) is int for q in pair)
            and not inner(pair[0]) and bool(inner(pair[1])))


@dataclass(frozen=True)
class Decoder:
    origin: tuple
    book: Book
    masked: tuple
    pair: tuple
    tables: tuple
    order: tuple

    def read(self, name, digits, *, max_errors=2):
        if name != self.origin or len(digits) != 2 or any(type(v) is not int for v in digits):
            return "open", None
        values = {q: mapping.get(v) for q, mapping, v in zip(self.pair, self.tables, digits)}
        state, answer = recover(self.book.case.rows, self.masked, self.book.masks,
                                self.book.plan, self.book.column, values.get, max_errors=max_errors)
        if state != "one":
            return state, None
        return state, tuple(answer[i] for i in self.order)


def prepare(linked, masked, mode, stats):
    """Маска и результат в новых координатах. Выбор до чтения обоих чисел."""
    if linked is None or len(masked) != len(linked.slots):
        return None
    old, new = linked.old, linked.new
    before = tuple(masked[p] for p in linked.slots)
    ids, pair = group(old, before)
    if not ids or not stored(pair):
        return None
    if mode == "archive":
        # Старый результат с перестановкой двух координат. Смысл и версия прежние.
        lost = [linked.slots[i] for i, v in enumerate(before) if v is None]
        order = tuple(lost.index(p) for p in sorted(lost))
        tables = tuple({v: v for v in old.column(q)} for q in pair)
        return Decoder(old.name, old, before, pair, tables, order)
    if mode not in ("blind", "global", "local"):
        raise ValueError(mode)
    live, ask = group(new, masked)
    if not stored(ask) or tuple(sorted(linked.paths[i] for i in ids)) != live:
        return None
    active = range(len(old.paths)) if mode == "global" else ids
    tables = []
    for q, r in zip(pair, ask):
        source = old.column(q)
        if mode == "blind":  # Только отрицательный контроль.
            tables.append({v: v for v in source})
            continue
        target = new.column(r)
        stats[mode + "_rows"] += len(active)
        table = bijection(tuple(source[i] for i in active),
                          tuple(target[linked.paths[i]] for i in active))
        if table is None:
            return None
        tables.append(table)
    return Decoder(old.name, new, masked, ask, tuple(tables), (0, 1))
