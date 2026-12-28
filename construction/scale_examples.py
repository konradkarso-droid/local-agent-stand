"""Внешний модуль теперь передаёт значение в кольцо."""
import transfer_examples as previous


def incoming(case):
    (jobs, groups, arcs), known = case
    senders = {i if j == t else j for i, j, _, t in arcs}
    # У прежнего конечного модуля разворачиваем единственное ребро.
    changed = tuple((i, j, rule, t if t in senders else i+j-t) for i, j, rule, t in arcs)
    return (jobs, groups, changed), known


ORIGINAL = tuple(previous.ring(n, 9361+n, shift=1, tail=True) for n in (4, 7, 10, 14))
DEMO = tuple(map(incoming, ORIGINAL))
TASKS = [previous.reference(spec, known) for spec, known in DEMO]


def rows(n, index):
    # На особом входе дополнительный модуль остаётся в нуле в обоих заданиях.
    yield from previous.rows(n, index, ORIGINAL)
