"""R130–132. Повтор с неизменными битами, включая контроль бесполезной перенумерации."""
from collections import Counter
from dataclasses import replace
from pathlib import Path

from construction.research.joint125 import encode, inner, recover
from construction.research.moved130 import books
from construction.research.observe108 import observe
from construction.research.pairs126 import job
from construction.research.record120 import records
from construction.research.translate131 import group, link, prepare, stored


def requests(book):
    for q in records(book.plan):
        for p in inner(q):
            for path in book.paths:
                yield job(book.case, path, p)
    for (_, ids), pair in book.plan.items():
        for q in pair:
            if type(q) is int:
                for i in ids:
                    yield book.paths[i], q


def capture(book, measured):
    saved = {}
    for q in records(book.plan):
        saved[q] = tuple(encode(q, tag, {p: measured[job(book.case, path, p)] for p in inner(q)})
                         for path, tag in zip(book.paths, book.labels, strict=True))
        if saved[q] != book.column(q):
            raise ValueError("Разные показания записи и таблицы")
    return saved


def baseline(book, saved, measured, masked, index, truth):
    _, pair = group(book, masked)
    if not stored(pair) and not (len(pair) == 2 and all(type(q) is int for q in pair)):
        raise ValueError("Нужна пара записей либо две внешние пробы")
    values = {q: saved[q][index] if q in saved else measured[book.paths[index], q] for q in pair}
    outcome = recover(book.case.rows, masked, book.masks, book.plan, book.column,
                      values.get, max_errors=1)
    if outcome != ("one", truth):
        raise ValueError("Чистая база не повторилась")
    return stored(pair)


def rejects(old, new, expected, stats):
    c = new.case
    changed = (123456789, 987654321, 0)
    if changed in c.pool:
        raise ValueError("Заменитель совпал с участником")
    for mode, book in {
        "lost": replace(new, case=replace(c, pool=c.pool[:-1])),
        "added": replace(new, case=replace(c, pool=c.pool + (changed,))),
        "changed": replace(new, case=replace(c, pool=(changed,) + c.pool[1:])),
        "test": replace(new, case=replace(c, tests=c.tests[:-1])),
        "foreign": replace(new, name=(*new.name[:-1], "foreign")),
        "revision": replace(new, name=("stale", *new.name[1:])),
        "absent": None
    }.items():
        if link(old, book, expected) is not None:
            raise ValueError(mode)
        stats["blocked"] += 1


def exercise(decoder, mode, old, pair, digits, truth, stats):
    if decoder is None:
        stats[mode + "_stop"] += 1
        return
    def check(values):
        return decoder.read(old.name, values, max_errors=1)
    state, value = check(digits)
    verdict = "stop" if state != "one" else "correct" if value == truth else "wrong"
    stats[mode + "_" + verdict] += 1
    if mode == "blind":
        return
    if verdict != "correct":
        raise ValueError((mode, verdict))
    if (decoder.read(old.name, digits) != ("open", None)
            or decoder.read(("foreign",), digits, max_errors=1) != ("open", None)):
        raise ValueError("Нет границы доверия")
    stats[mode + "_open"] += 1
    for j, q in enumerate(pair):
        for v in (set(old.column(q)) - {digits[j]}) | {None}:
            outcome, answer = check(digits[:j] + (v,) + digits[j+1:])
            if outcome == "one" and (answer != truth or v is None):
                raise ValueError("Ложное подтверждение")
            stats[mode + ("_missing" if v is None else "_sub")] += 1
            if outcome == "one":
                stats[mode + "_sub_correct"] += 1


def replay(old, new, measured, stats):
    expected = old.name, new.name
    forward = link(old, new, expected)
    backward = link(new, old, expected[::-1])
    if not forward or not backward or not link(old, old, (old.name, old.name)):
        raise ValueError(("Потеря регистрации", old.name))
    for sequence, inverse in ((forward.slots, backward.slots), (forward.paths, backward.paths)):
        if any(inverse[j] != i for i, j in enumerate(sequence)):
            raise ValueError("Необратимая перестановка")
    stats["tasks"] += 1
    stats["checked_paths"] += len(old.paths)
    saved = capture(old, measured)
    fresh = capture(new, measured)  # Только контроль новой записи.
    if saved:
        stats["stored"] += 1
        rejects(old, new, expected, stats)
    for (k, ids), pair in old.plan.items():
        missing = old.masks[k]
        moved = tuple(sorted(forward.slots[p] for p in missing))
        def mask(row, lost):
            return tuple(None if p in lost else v for p, v in enumerate(row))
        # Группа известна по соседям. Все её варианты получают одни и те же таблицы.
        masked = mask(new.case.rows[forward.paths[ids[0]]], moved)
        decoders = {}
        if stored(pair):
            stats["groups"] += 1
            for mode in ("blind", "global", "local", "archive"):
                decoders[mode] = prepare(forward, masked, mode, stats)
        for i in ids:
            j = forward.paths[i]
            row, new_row = old.case.rows[i], new.case.rows[j]
            if masked != mask(new_row, moved):
                raise ValueError("Группа определяется скрытым ответом")
            truth = tuple(new_row[p] for p in moved)
            before = baseline(old, saved, measured, mask(row, missing), i, tuple(row[p] for p in missing))
            after = baseline(new, fresh, measured, masked, j, truth)
            stats["clean"] += 1
            stats["switch"] += before != after
            if not before:
                stats["external"] += 1
                continue
            digits = tuple(saved[q][i] for q in pair)
            for mode, decoder in decoders.items():
                exercise(decoder, mode, old, pair, digits, truth, stats)


def experiment(folder, moved, sample):
    first = books(folder, sample, Path(folder) / (sample + ".verified"), "A", False)
    last = books(folder, sample, Path(moved) / (sample + ".verified"), "B", True)
    tasks = list(zip(first, last, strict=True))
    measured = observe(q for pair in tasks for book in pair for q in requests(book))
    stats = Counter()
    for a, b in tasks:
        replay(a, b, measured, stats)
    return stats


if __name__ == "__main__":
    import sys
    total = Counter()
    for name in ("repeat", "fresh", "more"):
        result = experiment(*sys.argv[1:], name)
        print(name, dict(sorted(result.items())), flush=True)
        total.update(result)
    print("total", dict(sorted(total.items())))
