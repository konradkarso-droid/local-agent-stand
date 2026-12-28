
"""Четыре учебных задания. Требования к значениям заданы отдельно от поиска."""
from random import Random

import feedback_examples as examples

DOUBLE = examples.flat(3, [(0, 1, (50, 50, -3), 0), (1, 2, (50, 50, -2), 2)])
CHAIN = examples.flat(16, [(0, 1, (50, 50, -3), 0)] +
                      [(i, i+1, (50 if i == 1 else 51, 50, 1), i+1) for i in range(1, 15)])
RING = examples.flat(4, [(0, 1, (50, 49, 1), 1), (1, 2, (50, 49, 1), 2),
                         (0, 2, (49, 50, 1), 0), (0, 3, (50, 50, -1), 0)])
DEMO = (examples.MASK, DOUBLE, CHAIN, RING)
START = ((50,)*3, (50,)*3, (50,)*16, (50, 49, 49, 50))
GOAL = ((47, 50, 53), (47, 50, 48), (47, 50)+(51,)*14, (50,)*4)
# Спецификация проверяющего. На повторе эти пары считают по исходным значениям.
READ_INITIAL = (((0, 1),), ((0, 1), (1, 2)), ((0, 1),), ((0, 1), (0, 3)))


def reference(spec, pairs, start=None, goal=None):
    _, trace = examples.model(spec)

    def answer(*x):
        first = trace(x)
        original = examples.summary(first)
        if not original.startswith("cycle "):
            return original
        states = [first[0]]
        for _ in range(32):
            after = list(first[0])
            for i, j, (k, m, d), t in spec[2]:
                board = first[0] if (i, j) in pairs else states[-1]
                if board[i] >= k and board[j] >= m:
                    after[t] += d
            states.append(tuple(after))
            if states[-1] == states[-2]:
                if first[0] == start and states[-1] != goal:
                    raise AssertionError("Ошибка контрольного задания")
                _, steps, period, _ = original.split()
                return f"candidate {steps} {period} {len(states)-1} {sum(after)}"
            if states[-1] in states[:-1]:
                break
        return original

    return 3*len(spec[0]), answer


def target(index):
    return reference(DEMO[index], READ_INITIAL[index], START[index], GOAL[index])


TASKS = [target(i) for i in range(len(DEMO))]


def arguments(base):
    n = len(base)
    return (1,)*n + tuple(x+2 for x in base) + (0,)*n


def rows(n, index):
    yield arguments(START[index-1])
    rng = Random(765+index)
    for _ in range(1024):
        yield arguments(tuple(rng.randint(47, 54) for _ in range(n//3)))
    for _ in range(1024):
        yield tuple(rng.randint(-100, 100) for _ in range(n))
