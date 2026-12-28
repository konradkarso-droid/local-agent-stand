"""Открытые задания для воспроизведения. Эталонные функции видит только проверяющий."""


# Порядок первых шести задач совпадает с опытом Forge-From-Examples.
ORIGINAL = (
    lambda a, b, c, d: (a + b) * (c - d),
    lambda a, b, c, d: (a + b) - (c * d),
    lambda a, b, c, d: (a - b) * (c + d),
    lambda a, b, c, d: (a - b) + (c * d),
    lambda a, b, c, d: (a * b) - (c + d),
    lambda a, b, c, d: (a * b) + (c - d),
)

THREE = (
    lambda a, b, c: a * a * b + c,
    lambda a, b, c: (a + b) * (a - c),
    lambda a, b, c: a * b + b - c,
    lambda a, b, c: a * (b + c) - c,
    lambda a, b, c: (a - b) * (c - b),
)

FOUR = (
    lambda a, b, c, d: a * a * b + c - d,
    lambda a, b, c, d: (a + b) * (a - c) + d,
    lambda a, b, c, d: a * (b - c * d) + b,
    lambda a, b, c, d: (a * b - c) * (d + b),
    lambda a, b, c, d: (a + d) * (b + c) - d,
)

TASKS = [(4, f) for f in ORIGINAL] + [(3, f) for f in THREE] + [(4, f) for f in FOUR]
# Дополнительное условие только для отдельного опыта с ограничением.
# Пустой кортеж означает, что повторов нет. Номер разрешает одну копию.
REUSABLE = [()] * 6 + [(0,), (0,), (1,), (2,), (1,), (0,), (0,), (1,), (1,), (3,)]
GRID = (-100, -5, -1, 0, 1, 2, 100)
