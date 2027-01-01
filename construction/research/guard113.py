"""R113–115. Предельная цена, состав библиотеки и происхождение."""
from construction.research.rebuild109 import answer, evaluate, neighbours, rebuild, verify


def limited(rows, forecast, ids, pos, read, saved=None, code=None):
    """Только восстановление. Цель проверки на опровержение здесь отсутствует."""
    cost = 0
    if (saved is not None and saved.left == pos
            and len({saved.read(rows[j]) for j in ids}) == 2):
        if type(code) is not bool:
            return ("open", None), 0
        ids = tuple(j for j in ids if saved.read(rows[j]) == code)
        cost = 1
    result, used = verify(rows, forecast, ids, pos, read, "select", finish=True, limit=2-cost)
    return result, cost + len(used)


def thin_books(case):
    """Один и тот же индекс в исходной библиотеке исключён на всём запросе."""
    for k in range(len(case.pool)):
        pool = case.pool[:k] + case.pool[k+1:]
        paths, rows = rebuild(pool, case.inputs, case.outputs)
        predictions = tuple(tuple(evaluate(path, x)[-1] for x in case.tests) for path in paths)
        yield case.pool[k], rows, predictions


def removed(books, path, pos, masked, read, truth, stats):
    for lost, rows, profiles in books:
        if lost not in path:
            continue
        stats["tried"] += 1
        if not rows:
            stats["no_program"] += 1
            continue
        ids = neighbours(rows, pos, masked)
        if not ids:
            stats["no_neighbours"] += 1
            continue
        (state, result), used = verify(rows, profiles, ids, pos, read, "select")
        stats["reads"] += len(used)
        if state == "one":
            state = "right" if result == truth else "wrong"
        stats[state] += 1


def reverse_check(rows, forecast, ids, pos, column, actual, truth, stats):
    alternatives = {p[column] for p in forecast} - {actual}
    choices = {forecast[j][column] for j in ids}
    if actual not in choices:
        raise ValueError("Отказ на исправном результате")
    stats.update(clean=1, tried=len(alternatives), missed=len(alternatives & choices),
                 detected=len(alternatives - choices))
    for other in alternatives & choices:
        rest = tuple(j for j in ids if forecast[j][column] == other)
        state, value = answer(rows, rest, pos)
        stats["open" if state != "one" else "right" if value == truth else "wrong"] += 1


def check_sources(question, original, reported, mode, read):
    """Синтетическая запись контроля. До аудита и выбора источник не читаем."""
    from source_check import Scope, Trace, Receipt, audit, select

    scope = Scope("R110", "v1", question)
    first, other = Trace(scope, "inside", "a"), Trace(scope, "outside", "b")
    status = audit(first, Receipt(first, original), reported)
    if status != "same":
        return status
    graph = {"inside": ("catalogue",), "catalogue": (), "outside": ()}
    if mode == "shared":
        graph["outside"] = ("catalogue",)
    elif mode == "unknown":
        del graph["outside"]
    elif mode == "stale":
        other = Trace(Scope("R110", "v0", question), "outside", "b")
    elif mode not in ("separate", "hidden"):
        raise ValueError(mode)
    candidate = select(scope, [first], [other], graph, replay=True)
    if candidate is None:
        return "blocked"
    receipt = read(candidate)
    if not isinstance(receipt, Receipt) or audit(other, receipt, receipt.value) != "same":
        return "invalid"
    return "same" if receipt.value == reported else "conflict"


def origins(key, truth, stats):
    wrong = truth + 1 if truth != 2**31 - 1 else truth - 1
    from source_check import Receipt

    def forbidden(_):
        raise ValueError("Преждевременное чтение")

    for label, recorded, shown, mode, read, expected in (
        ("clean", truth, truth, "separate", lambda t: Receipt(t, truth), "same"),
        ("transit", truth, wrong, "separate", forbidden, "changed"),
        ("shared", wrong, wrong, "shared", forbidden, "blocked"),
        ("unknown", wrong, wrong, "unknown", forbidden, "blocked"),
        ("stale", wrong, wrong, "stale", forbidden, "blocked"),
        ("separate", wrong, wrong, "separate", lambda t: Receipt(t, truth), "conflict"),
        ("hidden", wrong, wrong, "hidden", lambda t: Receipt(t, wrong), "same"),
    ):
        result = check_sources(key, recorded, shown, mode, read)
        if result != expected:
            raise ValueError((label, result))
        stats[label + "." + result] += 1
