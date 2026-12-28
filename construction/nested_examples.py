"""Закрытые правила проверяющего. Конструктор видит только конечные числа."""
import operator
import examples

# Задания с теми же базовыми расчётами, что в первых опытах.
SHAPES = (
    (("+", 0, 1), 2), (("+", 0, 1), 3), (("-", 0, 1), 2), (("-", 0, 1), 3),
    (("+", 2, 3), 0), (("-", 2, 3), 1), (("*", 0, 0), 1), (("+", 0, 1), 2),
    (("-", 1, 2), 0), (("+", 1, 2), 0), (("-", 2, 1), 0), (("*", 0, 0), 3),
    (("-", 0, 2), 1), (("*", 2, 3), 0), (("*", 0, 1), 2), (("+", 1, 2), 0),
)


def task(index, k, m, low=-2, high=-4):
    n, base = examples.TASKS[index - 1]
    (op, a, b), axis = SHAPES[index - 1]
    combine = {"+": operator.add, "-": operator.sub, "*": operator.mul}[op]

    def answer(*x):
        value = base(*x)
        if combine(x[a], x[b]) >= k:
            value += high if x[axis] >= m else low
        return value

    return n, answer


TASKS = [task(i, 42, 30) for i in range(1, 17)]
GRID = (-100, -1, 0, 1, 6, 7, 29, 30, 31, 41, 42, 43, 100)
