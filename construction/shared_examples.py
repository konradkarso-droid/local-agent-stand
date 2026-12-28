"""Задачи проверяющего. В графе правила видят суммы до внешних поправок."""
from itertools import combinations
from random import Random

import hierarchy_examples as trees


def target(spec, *, exclusive=False):
    jobs, groups, edges = spec
    pieces = [trees.items.target([job])[1] for job in jobs]

    def compute(node, x):
        if type(node) is int:
            return pieces[node](*x)
        l, r, (k, m, d) = node
        a, b = compute(l, x), compute(r, x)
        return a + b + (d if a >= k and b >= m else 0)

    def answer(*x):
        v = [compute(group, x) for group in groups]
        total = sum(v)
        seen = set()
        for i, j, (k, m, d) in edges:
            if v[i] >= k and v[j] >= m:
                if exclusive and (i in seen or j in seen):
                    continue
                total += d
                seen.update((i, j))
        return total

    return sum(len(job[0]) for job in jobs), answer


def cases(count, seed, rounds, *, wide=False, layout="mixed"):
    rng = Random(seed)
    for index, (jobs, _) in enumerate(trees.cases(count, seed+1, rounds, wide=wide)):
        shape = ("chain", "star", "clique", "random")[index % 4] if layout == "mixed" else layout

        def rule():
            if shape == "identical":
                return 42, 42, -2
            return rng.randint(1, 100), rng.randint(1, 100), rng.choice((-4, -2, -1, 1, 2, 4))

        groups = list(range(count))
        rng.shuffle(groups)
        size = count if shape == "flat" else rng.randint(3, count-1)
        while len(groups) > size:
            groups.append((groups.pop(rng.randrange(len(groups))),
                           groups.pop(rng.randrange(len(groups))), rule()))
        rng.shuffle(groups)
        if shape == "star":
            pairs = [(0, i) for i in range(1, size)]
        elif shape in ("clique", "identical"):
            pairs = list(combinations(range(size), 2))
        else:
            pairs = [(i, i+1) for i in range(size-1)]
            if shape in ("random", "flat"):
                pairs.extend((i, j) for i, j in combinations(range(size), 2)
                             if j > i+1 and rng.random() < 0.3)
        yield jobs, tuple(groups), tuple((i, j, rule()) for i, j in pairs)


# Первый отдел — товары 1 и 3. Оба внешних правила читают одну сумму.
SHOP = (trees.SHOP[0], ((0, 2, (50, 60, -3)), 1, 3),
        ((0, 1, (95, 60, -3)), (0, 2, (95, 70, 3))))
LARGE = (trees.largest()[0], tuple((i, i+8, (42, 42, -2)) for i in range(8)),
         tuple((0, i, (42, 42, 2 if i % 2 else -2)) for i in range(1, 8)))
DEMO = (SHOP, *[next(cases(k, 9281+k, 1, layout=s))
                for k, s in ((4, "identical"), (5, "chain"), (6, "star"), (7, "flat"),
                             (8, "clique"), (9, "random"), (12, "identical"), (16, "random"))],
        LARGE)
TASKS = [target(spec) for spec in DEMO]


def rows(n, index):
    yield from trees.rows(n, index)
    if index == 1:
        for a in (46, 47, 48):
            for b in (61, 62, 63):
                for c in (71, 72, 73):
                    yield (1, 1, 1, 1, a, b, 52, c, 0, 0, 0, 0)
