"""Два чтения на одну потерю. Запись выбирается для всей задачи сразу."""
from dataclasses import dataclass

from construction.research.catalog119 import forecasts
from construction.research.double116 import choose
from construction.research.paired117 import prepare, safe
from construction.research.recovery97 import questions, varying


@dataclass(frozen=True)
class Mark:
    pos: int
    cuts: tuple

    def read(self, value):
        return sum(value > t for t in self.cuts)

    @property
    def bits(self):
        return len(self.cuts).bit_length()


@dataclass(frozen=True)
class Helper:
    question: int

    def read(self, labels):
        value = labels[self.question // 4]
        mode = self.question % 4
        return value if mode == 3 else int(value == mode)

    @property
    def bits(self):
        return 2 if self.question % 4 == 3 else 1


def predict(case, labels, questions):
    outside = dict(zip(case.tests, zip(*case.forecast), strict=True))
    def column(q):
        if isinstance(q, Helper):
            return tuple(map(q.read, labels))
        if isinstance(q, Mark):
            return tuple(q.read(row[q.pos]) for row in case.rows)
        return outside[q]
    return tuple(zip(*map(column, questions), strict=True))


def coverage(case, labels, plan):
    return frozenset((pos, i) for (pos, ids), pair in plan.items()
                     for i in safe(ids, case.rows, pos, predict(case, labels, pair)))


def external(case, paths, groups, reports, mode):
    plan = {}
    for g in groups:
        pos, ids = g
        extra = {"held": (), "fixed": reports[g].fixed, "regions": reports[g].regions,
                 "union": reports[g].fixed + reports[g].regions}[mode]
        xs = tuple(dict.fromkeys(case.tests + extra))
        table = case.forecast if not extra else forecasts(paths, xs)
        a, b = choose(case.rows, table, ids, pos, True)
        plan[g] = (xs[a], xs[b])
    return plan


def legacy(case, base):
    bit, changes, _ = prepare(case.rows, case.forecast)
    plan = base.copy()
    for group, k in changes.items():
        plan[group] = Mark(bit.left, (bit.right,)), case.tests[k]
    return plan


def records(plan):
    return frozenset(q for pair in plan.values() for q in pair if not isinstance(q, int))


def candidates(rows, reports, mode):
    if mode == "fixed":
        # Первая меняющаяся точка, наименьший порог и первый помощник.
        first = varying(rows)[0]
        yield Mark(first, (min(r[first] for r in rows),)), Helper(0)
        return
    if mode not in ("binary", "rank"):
        raise ValueError(mode)
    for pos in sorted({p for p, _ in reports}):
        cuts = tuple(bit.right for bit in questions(rows, (pos,)))
        marks = [Mark(pos, (cut,)) for cut in cuts]
        if mode == "rank" and len(cuts) == 2:
            marks.append(Mark(pos, cuts))
        slots = {k for (p, _), r in reports.items() if p == pos for k in r.slots}
        for mark in marks:
            for k in sorted(slots):
                if k % 4 != 3 or mode == "rank":
                    yield mark, Helper(k)


def assign(case, reports, base, previous, mode):
    labels = next(iter(reports.values())).labels
    if any(r.labels != labels for r in reports.values()):
        raise ValueError("Разные планы у одной задачи")
    keep = coverage(case, labels, previous)
    best, price, result = len(keep), 0, previous
    for mark, helper in candidates(case.rows, reports, mode):
        pair = mark, helper
        table = predict(case, labels, pair)
        plan = base.copy()
        for g in plan:
            pos, ids = g
            if pos != mark.pos:
                continue
            before = safe(ids, case.rows, pos, predict(case, labels, base[g]))
            if before < safe(ids, case.rows, pos, table):
                plan[g] = pair
        covered = coverage(case, labels, plan)
        cost = mark.bits + helper.bits
        if keep < covered and (len(covered) > best or len(covered) == best and cost < price):
            best, price, result = len(covered), cost, plan
    return result


def prefer_external(case, paths, labels, recorded, outside):
    # Равных итоговых чисел недостаточно. Целый план можно выбросить,
    # только если ни одна ранее защищённая пара (позиция, путь) не потеряна.
    keep = coverage(case, labels, recorded)
    available = frozenset((pos, i) for (pos, ids), pair in outside.items()
                          for i in safe(ids, case.rows, pos, forecasts(paths, pair)))
    return outside if keep <= available else recorded
