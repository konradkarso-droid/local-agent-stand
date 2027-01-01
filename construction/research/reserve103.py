"""R103. Сохранять ровно один бит на задачу лишь там, где он нужен."""
from collections import Counter

from construction.research.monitor100 import missing
from construction.research.recovery97 import columns, plan, possible, questions, trace, varying


def recovered(rows, pos, tree, saved=None):
    good = set()
    reads = 0
    # Архив кодируется до исчезновения точки, по одному биту в каждом мире.
    codes = [saved.read(row) for row in rows] if saved else [None] * len(rows)
    for i, world in enumerate(rows):
        masked = world[:pos] + (None,) + world[pos+1:]
        path = list(trace(tree, masked, pos, saved, codes[i]))
        reads += len(path) - 1
        if i not in path[-1] or len(path) > 3:
            raise ValueError("Неверное разбиение или перерасход")
        if len(possible(rows, path[-1], pos)) == 1:
            good.add(i)
    return good, reads


def reserve(rows):
    targets = varying(rows)
    result = Counter()
    best = None
    for pos in targets:
        tree = plan(rows, pos, ("any", "any"))
        good, reads = recovered(rows, pos, tree)
        result.update(ok=len(good), full=int(len(good) == len(rows)), reads=reads,
                      base_ok=len(good), base_full=int(len(good) == len(rows)), base_reads=reads)
        if len(good) == len(rows):
            continue
        # При утрате i != j порог о j и так можно спросить за одно чтение.
        # Отдельная запись способна усилить только позицию j.
        for saved in questions(rows, (pos,)):
            result["trials"] += 1
            candidate = plan(rows, pos, ("any", "any"), saved)
            more, cost = recovered(rows, pos, candidate, saved)
            if not good < more:
                continue
            score = (int(len(more) == len(rows)), len(more - good), reads - cost)
            if best is None or score > best:
                best = score
    if best:
        result.update(full=best[0], ok=best[1], reads=-best[2], saved=1)
    return result


def detect(rows):
    result = Counter()
    for pos in varying(rows):
        visible = [j for j in columns(rows) if j != pos]
        for i, (guess, truth, _) in enumerate(missing(rows, pos)):
            if guess is None:
                result["open"] += 1
                continue
            # Контроль видит только точные соседние значения. Истина нужна
            # ниже только для подсчёта ошибок и никогда для решения.
            matching = any(k != i and all(row[j] == rows[i][j] for j in visible)
                           for k, row in enumerate(rows))
            status = "right" if guess == truth else "wrong"
            result[status + (".pass" if matching else ".stop")] += 1
            result["control_values"] += len(visible)
    return result
