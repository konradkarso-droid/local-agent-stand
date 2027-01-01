"""R135. Перенос всего набора R134 до получения показаний и выбора будущей утраты."""
from collections import Counter
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path

from construction.research.loss124 import samples
from construction.research.measure134 import SAMPLES, rebuild_registry, snapshot, verify
from construction.research.moved130 import books, reverse
from construction.research.observe108 import observe
from construction.research.port135 import binding, port, read_history, registration
from construction.research.replay132 import requests
from construction.research.storage134 import describe_plans, load, save, slots
from construction.research.translate131 import bijection, link


def registry(folder, moved, revision, flipped):
    catalogue, registered = [], {}
    for sample in SAMPLES:
        path = (moved if flipped else folder) / (sample + ".verified")
        entries = {(b.name[1], b.case.key): b for b in books(folder, sample, path, revision, flipped)}
        for seed, case, _ in samples(folder, sample):
            if flipped:
                case = reverse(case)[0]
            book = entries.pop((seed, case.key), None)
            if book:
                if case != book.case:
                    raise ValueError("Чужая задача в реестре")
                registered[len(catalogue)] = book
            catalogue.append((seed, case.key, case.pool, case.inputs, case.outputs,
                              case.tests, book.labels if book else ()))
        if entries:
            raise ValueError("Не все задачи получили адрес")
    data = json.dumps(catalogue, separators=(",", ":")).encode()
    return sha256(data).digest(), registered, *rebuild_registry(data)


def transfer(old, new):
    stats = Counter()
    plans = {}
    if old.keys() != new.keys():
        raise ValueError("Изменился реестр")
    for address, a in old.items():
        b = new[address]
        expected = ("A", *a.name[1:]), ("B", *a.name[1:])
        plans[address] = port(a, b, expected)
        back = port(replace(b, plan=plans[address]), a, expected[::-1])
        if back != a.plan:
            raise ValueError("Обратный перенос не вернул исходные вопросы")
        match = link(a, b, expected)
        if match.paths != tuple(reversed(range(len(a.paths)))):
            raise ValueError("В контроле ожидалась обратная перестановка")
        stats["columns"] += len({q for pair in a.plan.values() for q in pair})
        first = slots({address: a.plan}).get(address)
        if first:
            stats["stored"] += 1
            last = slots({address: b.plan}).get(address, ())
            if len(first) == len(last) and all(
                    bijection(a.column(q), tuple(b.column(r)[j] for j in match.paths)) is not None
                    for q, r in zip(first, last)):
                stats["global"] += 1
    print("port", dict(stats))
    return plans


def rewrite(origin, target, block, groups, old, plans, mode):
    # Данных об исполнившемся пути и утрате здесь нет. Порядок значений
    # в каждой записи неизменен. Меняется только регистрация её вопросов.
    decoded, values = load(block, origin, groups, old)
    if decoded != old:
        raise ValueError("Чужой исходный план")
    before, after = slots(old), slots(plans)
    if tuple(before) != tuple(after):
        raise ValueError("Изменились адреса")
    result = {}
    for a, fields in before.items():
        result[a] = {r: values[a][q] for q, r in zip(fields, after[a], strict=True)}
    return save(target, plans, result, mode)


def run(folder, moved):
    a, first, tasks, groups = registry(folder, moved, "A", False)
    b, last, target, live = registry(folder, moved, "B", True)
    old = {address: book.plan for address, book in first.items()}
    new = transfer(first, last)
    origin = registration("A", a, old)
    scope = binding(origin, "B", b)
    if a == b or describe_plans(old) == describe_plans(new):
        raise ValueError("Нет смены каталога или вопросов")
    print("old", a.hex(), "tables", len(describe_plans(old)), len(describe_plans(new)))
    measured = observe(q for book in first.values() for q in requests(book))
    places = slots(old)
    for mode in ("full", "shared"):
        snapshots = []
        for i in range(max(len(t.paths) for t in tasks.values())):
            # Порядок путей обратный. Только испытатель выбирает мир,
            # чтобы в новом реестре сверить с тем же эталонным исполнением.
            values = snapshot(tasks, places, measured, -1-i)
            block = save(a, old, values, mode)
            changed = rewrite(a, scope, block, groups, old, new, mode)
            if rewrite(scope, a, changed, live, new, old, mode) != block:
                raise ValueError("Обратный перенос изменил блок")
            packet = origin + changed
            shared = None if mode == "full" else new
            other = registration("other", a, old)
            for raw, ref, rev in ((packet, other, "B"), (other + changed, other, "B"),
                                  (packet, origin, "A")):
                try:
                    read_history(raw, ref, rev, b, live, shared)
                except ValueError:
                    continue
                raise ValueError("Забыто происхождение записи")
            restored, digits = read_history(packet, origin, "B", b, live, shared)
            if restored != new:
                raise ValueError("Потеря плана при чтении")
            snapshots.append(digits)
        print(mode, "streams", len(snapshots), "before", len(block), "after", len(changed),
              "with_origin", len(packet), verify(target, restored, snapshots, measured))


if __name__ == "__main__":
    import sys
    run(*map(Path, sys.argv[1:]))
