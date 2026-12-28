"""Закрытые задания для опыта. У конструктора нет доступа к разметке."""
from random import Random

import nested_examples as tasks


THREE = (7, 8, 9, 10, 11)
FOUR = (1, 2, 3, 4, 5, 6, 12, 13, 14, 15, 16)
SIZES = ((3, 3), (3, 4), (4, 4), (3, 3, 3), (3, 3, 4), (4, 4, 3), (4, 4, 4), (3, 3, 3, 3))


def cases(seed, rounds):
    rng = Random(seed)
    for _ in range(rounds):
        for sizes in SIZES:
            slots = list(range(sum(sizes)))
            rng.shuffle(slots)
            groups = []
            for n in sizes:
                i = rng.choice(THREE if n == 3 else FOUR)
                k, m = rng.randint(1, 100), rng.randint(1, 100)
                u, v = rng.sample((-4, -3, -2, -1, 1, 2, 3, 4), 2)
                groups.append((tuple(slots.pop() for _ in range(n)), i, k, m, u, v))
            yield tuple(groups)


def target(spec):
    fs = [(slots, tasks.task(i, *rule)[1]) for slots, i, *rule in spec]

    def total(*row):
        return sum(f(*(row[i] for i in slots)) for slots, f in fs)

    return sum(len(slots) for slots, _ in fs), total


def repeat(spec):
    used = {}
    return tuple((slots, *used.setdefault(len(slots), rule)) for slots, *rule in spec)


def singles(low=-2, high=-4):
    for i, (n, _) in enumerate(tasks.TASKS, 1):
        yield ((tuple(range(n)), i, 42, 30, low, high),)


def controls(n, used):
    probes = [(100,) * n, (-100,) * n, tuple(100 * (-1)**i for i in range(n)),
              tuple(-100 * (-1)**i for i in range(n))]
    rng = Random(774)
    rows = [x for x in probes if x not in used]
    while len(rows) < 5:
        x = tuple(rng.randint(-100, 100) for _ in range(n))
        if x not in used and x not in rows:
            rows.append(x)
    return rows


def rows(n, index):
    # Не используем 13**12 комбинаций. Границы каждого правила на фоне
    # ненулевых входов остальных функций плюс независимая случайная выборка.
    rng = Random(301 + index)
    for _ in range(4096):
        yield tuple(rng.randint(-100, 100) for _ in range(n))
    for slots, i, k, m, *_ in DEMO[index - 1]:
        (op, a, b), axis = tasks.SHAPES[i - 1]
        for x in (-100, -1, 0, 1, 6, 7, k-1, k, min(100, k+1), 100):
            for y in (-100, -1, 0, 1, 100):
                for z in (m-1, m, min(100, m+1)):
                    r = [rng.randint(-100, 100) for _ in range(n)]
                    r[slots[b]], r[slots[a]], r[slots[axis]] = y, x, z
                    yield tuple(r)


# Один тариф для двух панелей. У второй порядок входов отличается.
PANELS = (((0, 2, 4), 7, 42, 30, -2, -4), ((3, 5, 1), 7, 42, 30, -2, -4))
DEMO = (PANELS, *list(cases(368, 2))[1:8], *map(repeat, cases(239, 1)))
TASKS = [target(spec) for spec in DEMO]
