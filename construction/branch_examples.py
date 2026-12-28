"""Независимые функции для проверки обеих версий консольных программ."""
import examples

CHANGES = (
    lambda a, b, c, d: 1 if a == 0 else 0,
    lambda a, b, c, d: -2 if b >= 50 else 0,
    lambda a, b, c, d: 3 if a > c else 0,
    lambda a, b, c, d: 4 if b == d else 0,
    lambda a, b, c, d: -1 if d == 42 else 0,
    lambda a, b, c, d: 2 if a >= -5 else 0,
    lambda a, b, c: 2 if b == 42 else 0,
    lambda a, b, c: -3 if a >= 50 else 0,
    lambda a, b, c: -4 if c == 0 else 0,
    lambda a, b, c: 3 if a == b else 0,
    lambda a, b, c: 1 if c > b else 0,
    lambda a, b, c, d: -2 if c >= -5 else 0,
    lambda a, b, c, d: -1 if d > a else 0,
    lambda a, b, c, d: 4 if c == b else 0,
    lambda a, b, c, d: -3 if c == 42 else 0,
    lambda a, b, c, d: 3 if d >= 50 else 0,
)

TASKS = [(n, lambda *x, t=t, add=add: t(*x) + add(*x))
         for (n, t), add in zip(examples.TASKS, CHANGES, strict=True)]
GRID = (-100, -6, -5, -4, -1, 0, 1, 41, 42, 43, 49, 50, 51, 100)
