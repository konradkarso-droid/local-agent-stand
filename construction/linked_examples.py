"""Скрытый расчёт при совместном заказе. Числа видит только проверяющий."""
from random import Random

import composition_examples as items


def target(spec, rule):
    first, second = spec
    n, _ = items.target(spec)
    _, left = items.target([first])
    _, right = items.target([second])
    k, m, d = rule

    def total(*row):
        a, b = left(*row), right(*row)
        return a + b + (d if a >= k and b >= m else 0)

    return n, total


def cases(seed, rounds, panels):
    rng = Random(seed)
    for spec in items.cases(seed + 1, rounds):
        if len(spec) != 2:
            continue
        if panels:
            order = list(range(6))
            rng.shuffle(order)
            spec = tuple((tuple(order[i] for i in slots), index, *rest)
                         for slots, index, *rest in items.PANELS)
        yield spec, (rng.randint(1, 100), rng.randint(1, 100), rng.choice((-4, -2, 1, 3)))


DEMO = ((items.PANELS, (60, 80, -3)), *list(cases(842, 5, False)))
TASKS = [target(spec, rule) for spec, rule in DEMO]


def rows(n, index):
    rng = Random(489 + index)
    for bound in (100, 8):
        for _ in range(4096):
            yield tuple(rng.randint(-bound, bound) for _ in range(n))
    if index == 1:
        for first in (59, 60, 61):
            for second in (79, 80, 81):
                for price in (0, 10, 20):
                    yield 1, second - 2 * price, price, 2, first - price, price // 2
