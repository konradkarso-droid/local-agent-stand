"""Две правдоподобные истории одного остатка. Проверяем предел на настоящих парах."""
from construction.research.double116 import confirm
from construction.research.guard113 import check_sources


def counterexample(rows, ids, k, table, i):
    truth = rows[i][k]
    for j in ids:
        if not all(a != b for a, b in zip(table[i], table[j])):
            continue
        state, other = confirm(rows, table, ids, k, (0, 1), table[j], True)
        if state == "one" and other != truth:
            return j
    return None


def audit(key, rows, ids, k, table, i, stats):
    from source_check import Receipt
    j = counterexample(rows, ids, k, table, i)
    if j is None:
        return
    other = rows[j][k]
    truth = rows[i][k]

    def forbidden(_):
        raise ValueError("Повтор измерения с общим предком должен быть запрещён")

    # Дополнительное чтение только в контрольных опытах R128. Раздельное
    # происхождение задаётся явно для сравнения, в основной серии его нет.
    for mode, read, expected in (
        ("shared", forbidden, "blocked"),
        ("unknown", forbidden, "blocked"),
        ("separate", lambda trace: Receipt(trace, truth), "conflict"),
        ("hidden", lambda trace: Receipt(trace, other), "same"),
    ):
        result = check_sources(key, other, other, mode, read)
        if result != expected:
            raise ValueError((mode, result))
        stats[mode + "." + result] += 1
