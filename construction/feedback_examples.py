"""Независимый расчёт по исходным заданиям. Все правила читают один снимок."""
from random import Random

import shared_examples as shared


def cases(n, seed, count, *, close=False):
    rng = Random(seed)
    for jobs, groups, edges in shared.cases(n, seed+1, count):
        rules = []
        for i, j, (k, m, d) in edges:
            if close:
                k, m = rng.randint(48, 52), rng.randint(48, 52)
            rules.append((i, j, (k, m, d), rng.choice((i, j))))
        yield jobs, groups, tuple(rules)


def initial(spec):
    jobs, groups, arcs = spec
    return jobs, groups, tuple((i, j, rule) for i, j, rule, _ in arcs)


def model(spec):
    jobs, groups, arcs = spec
    formulas = [shared.target((jobs, (node,), ()))[1] for node in groups]

    def slots(node):
        if type(node) is int:
            return jobs[node][0]
        return slots(node[0]) + slots(node[1])

    ports = {slot: p for p, node in enumerate(groups) for slot in slots(node)}

    def trace(x, steps=32):
        origin = tuple(f(*x) for f in formulas)
        rows = [origin]
        for _ in range(steps):
            prev = rows[-1]
            new = list(origin)
            for i, j, (k, m, d), t in arcs:
                if prev[i] >= k and prev[j] >= m:
                    new[t] += d
            end = tuple(new)
            if end in rows:
                return tuple(rows + [end])
            rows.append(end)
        return tuple(rows)
    return ports, trace


def summary(states):
    if states[-1] == states[-2]:
        return f"stable {len(states)-1} 1 {sum(states[-1])}"
    if states[-1] in states[:-1]:
        period = len(states)-1-states.index(states[-1])
        return f"cycle {len(states)-1} {period} -"
    return f"limit {len(states)-1} 0 -"


def target(spec):
    ports, trace = model(spec)
    return len(ports), lambda *x: summary(trace(x))


def flat(n, edges):
    jobs = tuple(((i, i+n, i+2*n), 10, 42, 30, -2, -4) for i in range(n))
    return jobs, tuple(range(n)), tuple(edges)


# Во всех первых четырёх примерах на особом входе каждый модуль начинает с 50.
MASK = flat(3, [(0, 1, (50, 50, -3), 0), (1, 2, (50, 50, 3), 2)])
CHAIN = flat(4, [(2, 3, (52, 51, -2), 3), (0, 3, (51, 49, 3), 3),
                 (0, 2, (50, 52, 2), 0), (1, 2, (49, 48, 3), 2),
                 (0, 1, (50, 52, 3), 0), (1, 3, (52, 52, 2), 1)])
SEVEN = flat(4, [(0, 2, (49, 49, 2), 0), (2, 3, (49, 49, -2), 2),
                 (1, 2, (51, 52, -3), 2), (1, 3, (52, 51, -3), 1),
                 (0, 1, (52, 50, -3), 0), (0, 3, (49, 48, -3), 3)])
WAVE = flat(16, [(i, i+1, (50 if i == 0 else 51, 50, 1), i+1) for i in range(15)])
LARGE = (*shared.LARGE[:2], tuple((*e, e[1]) for e in shared.LARGE[2]))
DEMO = (MASK, CHAIN, SEVEN, WAVE,
        *[next(cases(k, 1400+k, 1)) for k in (4, 6, 8, 12, 16)], LARGE)
TASKS = [target(spec) for spec in DEMO]


def rows(n, index):
    if index <= 4:
        size = n // 3
        yield (1,)*size + (52,)*size + (0,)*size
        rng = Random(999+index)
        for _ in range(512):
            yield (1,)*size + tuple(rng.randint(49, 55) for i in range(size)) + (0,)*size
    rng = Random(200+index)
    for limit in (100, 8):
        for _ in range(1024):
            yield tuple(rng.randint(-limit, limit) for _ in range(n))
