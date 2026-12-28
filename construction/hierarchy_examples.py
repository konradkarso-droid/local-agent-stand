"""Задачи проверяющего. Входы переставлены как внутри функций, так и между ними."""
from random import Random

import composition_examples as items


CONNECTED = (1, 3, 8, 10, 11, 14, 15, 16)


def cases(count, seed, rounds, *, wide=False, shared=False, shape=None):
    rng = Random(seed)
    for index in range(rounds):
        styles = ("balanced", "chain", "random")
        style = shape or styles[index % len(styles)]
        types = tuple(range(1, 17)) if wide else CONNECTED
        choices = [rng.choice(types) for _ in range(count)]
        widths = [items.tasks.TASKS[i-1][0] for i in choices]
        slots = list(range(sum(widths)))
        rng.shuffle(slots)
        jobs = []
        for i, size in zip(choices, widths):
            change = rng.sample((-4, -3, -2, -1, 1, 2, 3, 4), 2)
            jobs.append((tuple(slots.pop() for _ in range(size)), i, rng.randint(1, 100),
                         rng.randint(1, 100), *change))

        def group(ids):
            if len(ids) == 1:
                return ids[0]
            cut = (len(ids)//2 if style == "balanced" else 1 if style == "chain"
                   else rng.randrange(1, len(ids)))
            rule = (42, 42, -2) if shared else (rng.randint(1, 100), rng.randint(1, 100),
                                               rng.choice((-4, -1, 1, 2, 3)))
            return group(ids[:cut]), group(ids[cut:]), rule

        yield tuple(jobs), group(list(range(count)))


def target(spec, *, hidden=None):
    jobs, tree = spec
    pieces = [items.target([job])[1] for job in jobs]

    def compute(node, x):
        if type(node) is int:
            return pieces[node](*x)
        l, r, (k, m, d) = node
        a, b = compute(l, x), compute(r, x)
        # Отрицательный контроль. Один товар оплачивается, но не
        # участвует в определении права на общую скидку.
        eligible = a - pieces[hidden](*x) if node is tree and hidden is not None else a
        return a + b + (d if eligible >= k and b >= m else 0)

    return sum(len(job[0]) for job in jobs), lambda *x: compute(tree, x)


# В четырёх позициях одна формула n × (цена + упаковка) − упаковка.
# Две пары образуют отделы. Общая поправка зависит от итогов отделов.
SHOP = (tuple((slots, 10, 42, 30, -2, -4) for slots in
              ((0, 4, 8), (1, 5, 9), (2, 6, 10), (3, 7, 11))),
        ((0, 2, (50, 60, -3)), (1, 3, (60, 70, -2)), (95, 95, -4)))


def largest():
    rng = Random(9348)
    slots = list(range(64))
    rng.shuffle(slots)
    jobs = tuple((tuple(slots.pop() for _ in range(4)), i, 42, 30, -2, -4)
                 for i in (1, 3, 14, 16) * 4)
    _, tree = next(cases(16, 951, 1, shared=True))
    return jobs, tree


DEMO = (SHOP, *[next(cases(k, 712 + k, 1, shape=s, shared=s == "balanced"))
                for k, s in ((3, "chain"), (4, "balanced"), (5, "random"), (7, "chain"),
                             (8, "balanced"), (9, "random"), (12, "balanced"), (16, "random"))],
        largest())
TASKS = [target(spec) for spec in DEMO]


def rows(n, index):
    rng = Random(index + 19)
    for limit in (100, 8):
        for _ in range(1024):
            yield tuple(rng.randint(-limit, limit) for _ in range(n))
    if index == 1:
        for i in (0, 1, 2, 3):
            for value in (0, 1, 29, 30, 42, 49, 50, 59, 60, 69, 70, 95, 100):
                row = [1] * 4 + [50, 60, 60, 70] + [0] * 4
                row[4+i] = value
                yield tuple(row)
