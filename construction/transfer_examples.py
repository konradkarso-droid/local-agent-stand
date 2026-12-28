"""Новые задания. Отдельно заданы желаемые числа и скрытое поведение повтора."""
from random import Random

import feedback_examples as examples
from repair_examples import arguments, reference


def ring(length, seed, *, shift=0, tail=False):
    """Перенумерованное кольцо и один внешний модуль."""
    rng = Random(seed)
    size = length+1+int(tail)
    order = rng.sample(range(size), size)
    high = [rng.randint(47, 54) for _ in order]
    loss = rng.randint(2, 4)
    edges = []

    def add(src, dst, left, right, change):
        i, j = order[src], order[dst]
        if i < j:
            edges.append((i, j, (left, right, change), j))
        else:
            edges.append((j, i, (right, left, change), j))

    for i in range(length):
        j = (i+1) % length
        add(i, j, high[i], high[j]-rng.randint(1, 3), rng.randint(1, 4))
    add(length, 0, high[length], high[0]+shift, -loss)
    # Только для независимой проверки программы.
    known = (edges[0][:2], edges[-1][:2])
    if tail:
        src = rng.randrange(length)
        add(src, length+1, high[src]+2, high[-1], 2)
    rng.shuffle(edges)
    return examples.flat(size, edges), known


def goal(arcs, base):
    """На найденном цикле учесть каждый вклад между ненулевыми модулями один раз."""
    values = list(base)
    for i, j, k, m, d, t in arcs:
        if base[i] and base[j]:
            values[t] += d
    return tuple(values)


DEMO = tuple(ring(n, 7023+n, shift=n % 2) for n in (4, 5, 8, 15)) + (
    ring(10, 7751, shift=1, tail=True),)
TASKS = [reference(spec, known) for spec, known in DEMO]


def rows(n, index, suite=DEMO):
    rng = Random(6210+index)
    spec, known = suite[index-1]
    # Воспроизведение особого входа через первичные аргументы программы.
    high = [0]*(n//3)
    pulse = [0]*(n//3)
    senders = {i if j == t else j for i, j, _, t in spec[2]}
    for i, j, (k, m, d), t in spec[2]:
        high[i], high[j] = max(high[i], k), max(high[j], m)
        if t not in senders:
            continue
        sender, threshold = (i, k) if j == t else (j, m)
        pulse[sender] = threshold - int(d > 0)
    for i, j, (_, _, d), t in spec[2]:
        if (i, j) == known[1]:
            pulse[t] -= d
    # При нулевом первом аргументе и нулевых остальных модуль действительно
    # выдаёт ноль. Обычная подстановка (1, 2, 0) даёт 2 вместо нуля.
    width = len(pulse)
    raw = list(arguments(tuple(pulse)))
    for i, value in enumerate(pulse):
        if not value:
            raw[i] = raw[i+width] = 0
    yield tuple(raw)
    # Независимые входы около порогов, затем произвольные первичные данные.
    for _ in range(1024):
        yield arguments(tuple(k+rng.randint(-3, 4) for k in high))
    for _ in range(1024):
        yield tuple(rng.randint(-100, 100) for _ in range(n))
