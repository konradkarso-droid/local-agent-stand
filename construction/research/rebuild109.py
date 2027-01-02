"""R107–109. Открытые строки и библиотека отдельно от проверочных показаний."""
from dataclasses import dataclass
from itertools import product
from pathlib import Path

from construction.research.recovery97 import columns, possible


@dataclass(frozen=True)
class Case:
    key: str
    pool: tuple
    inputs: tuple
    outputs: tuple
    tests: tuple
    rows: tuple
    forecast: tuple


def ints(word):
    return tuple(map(int, word.split(",")))


def cases(path, expected):
    tables, traces = {}, {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.startswith("table "):
            _, key, library, inputs, tests, *profiles = line.split()
            if key in tables:
                raise ValueError("Повтор таблицы")
            tables[key] = (tuple(map(ints, library.split(";"))), ints(inputs),
                           ints(tests), tuple(map(ints, profiles)))
        if line.startswith("inside "):
            _, key, label, *rows = line.split()
            if key in traces or label != "different":
                raise ValueError("Повтор или другая группа")
            traces[key] = tuple(map(ints, rows))
    if tables.keys() != traces.keys() or len(tables) != expected:
        raise ValueError("Панель оборвана")
    for key, (pool, inputs, tests, profiles) in tables.items():
        rows = traces[key]
        lib, group, first, values = key.split("/")
        if (first != "0" or not 2 <= len(pool) <= 3 or len(rows) < 2 or not tests
                or len(inputs) != len(ints(values)) or set(tests).intersection(inputs)
                or len(set(tests)) != len(tests) or len(profiles) != len(rows)
                or any(len(p) != len(tests) for p in profiles) or len(set(profiles)) == 1
                or any(len(p) != 3 or p[2] not in (0, 1) for p in pool)):
            raise ValueError("Нарушена область проверки")
        yield Case(key, pool, inputs, ints(values), tests, rows, profiles)


def evaluate(path, x):
    trace = []
    for a, b, clip in path:
        raw = (a*x + b + 2**31) % 2**32 - 2**31
        x = max(0, min(100, raw)) if clip else raw
        trace.append(x)
    return trace[0], trace[1], raw, x


def rebuild(pool, inputs, outputs):
    # Нет индекса удалённого пути, его показаний и таблицы правильных ответов.
    paths, rows = [], []
    for path in product(pool, repeat=3):
        trace = tuple(v for x in inputs for v in evaluate(path, x))
        if trace[3::4] == outputs:
            paths.append(path)
            rows.append(trace)
    return tuple(paths), tuple(rows)


def neighbours(rows, pos, masked):
    visible = tuple(j for j in columns(rows) if j != pos)
    return tuple(i for i, row in enumerate(rows) if all(row[j] == masked[j] for j in visible))


def answer(rows, ids, pos):
    values = possible(rows, ids, pos)
    if not values:
        return "conflict", None
    if len(values) != 1:
        return "open", None
    return "one", next(iter(values))


def verify(rows, forecast, ids, pos, read, mode, *, finish=False, limit=None):
    """read даёт одно показание. Выбор входа не видит отложенного ответа."""

    if mode not in ("none", "first", "select", "all"):
        raise ValueError(mode)
    available = list(range(len(forecast[0])))
    budget = {"none": 0, "first": 2, "select": 2, "all": len(available)}[mode]
    if limit is not None:
        budget = min(limit, budget)
    used = []
    while ids and available and len(used) < budget:
        if finish and len(possible(rows, ids, pos)) == 1:
            break
        pick = available[0]
        if mode == "select":
            from code_gap_map import split
            profiles, _, _ = split(ids, {i: forecast[i] for i in ids}, available)
            def value(j):
                relevant = sum(rows[a][pos] != rows[b][pos] for a, b in profiles[j])
                return relevant, len(profiles[j])
            pick = max(available, key=value)
        # Даже при единственном пути проверяем возможность опровержения.
        available.remove(pick)
        result = read(pick)
        if type(result) is not int:
            return ("open", None), tuple(used)
        used.append(pick)
        ids = tuple(i for i in ids if forecast[i][pick] == result)
    return answer(rows, ids, pos), tuple(used)
