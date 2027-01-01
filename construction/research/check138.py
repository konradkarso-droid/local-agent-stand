"""Полная проверка R136–138. Журналы и эталон остаются у писателя и проверяющего."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
from statistics import median
from time import perf_counter
import zlib

from construction.research.delta138 import corrected, difference, open_shared, store
from construction.research.joint125 import encode, protected
from construction.research.loss124 import FRESH, MORE
from construction.research.measure134 import (assignments, design, rebuild_registry, registry,
                                               snapshot, verify)
from construction.research.observe108 import observe
from construction.research.pairs126 import requests
from construction.research.rebuild109 import evaluate
from construction.research.recipes136 import initial, local, problems, restore, select
from construction.research.storage134 import describe_plans, save, slots


def matches(p, plan):
    def column(q):
        if type(q) is int:
            return tuple(evaluate(path, q)[-1] for path in p.paths)
        return tuple(encode(q, tag, row) for tag, row in zip(p.labels, p.case.rows, strict=True))
    return len(protected(p.packed.rows, plan, column)) == sum(len(ids) for _, ids in p.hard)


def compare(items, exact, mode, base):
    counts = {"repeat": Counter(), "fresh": Counter(), "more": Counter()}
    for a, p in items.items():
        name = "more" if p.seed in MORE else "fresh" if p.seed in FRESH else "repeat"
        changed = sum(q != base[a][g] for g, q in exact[a].items())
        s, d = select(p, "group")
        counts[name].update(tasks=1, groups=len(p.hard), changed_tasks=int(changed > 0),
                            changed_groups=changed, calls=len(s)+len(d),
                            same_coverage_different=int(changed > 0 and matches(p, base[a])))
    for name, result in counts.items():
        print(mode, name, dict(result))


def rejected(f):
    try:
        f()
    except ValueError:
        return
    raise AssertionError("Нет остановки на плохом входе")


def writer(folder):
    designs = design(folder)
    data = registry(folder, designs)
    plans = assignments(data, designs)["compact"]
    tasks, _ = rebuild_registry(data)
    measured = observe(requests(designs.values()))
    scope = sha256(data).digest()
    blocks = []
    for i in range(max(len(t.paths) for t in tasks.values())):
        values = snapshot(tasks, slots(plans), measured, i)
        blocks.append(save(scope, plans, values, "shared"))
        if i == 0:
            full = save(scope, plans, values, "full")
            print("registry", len(data), "schema", len(describe_plans(plans)),
                  "full", len(full), "full_zlib9", len(zlib.compress(full, 9)))
    return data, plans, tasks, measured, blocks


def run(folder, cp):
    data, exact, tasks, measured, blocks = writer(folder)
    print("shared", len(blocks[0]), "streams", len(blocks))
    items = problems(data)
    patches = {}
    for mode, build in (("held", initial), ("local", local)):
        base = {a: build(p) for a, p in items.items()}
        compare(items, exact, mode, base)
        raw = difference(base, exact)
        patch = patches[mode] = store(mode, raw)
        print(mode, "delta", len(raw), "stored", len(patch), "total", len(patch) + len(blocks[0]))
        rejected(lambda: open_shared(data, base, blocks[0]))
        rejected(lambda: corrected(data, patch[:-1]))
        rejected(lambda: corrected(data, patch[:4] + b"\x02" + patch[5:]))
        rejected(lambda: corrected(data, patch[:-5] + bytes([patch[-5] ^ 1]) + patch[-4:]))
    rejected(lambda: open_shared(data + b" ", exact, blocks[0]))
    rejected(lambda: open_shared(data, exact, blocks[0][:-1]))

    # Новый старт JVM на каждый вызов. Входит разбор реестра, без времени
    # первой сборки ядра, записи потока или проверки ответов испытателем.
    modes = ["held", "local", "full", "task", "group"]
    times = {mode: [] for mode in modes}
    for i in range(3):
        for mode in modes[i:] + modes[:i]:
            stats = {}
            start = perf_counter()
            plans = (corrected(data, patches[mode]) if mode in patches
                     else restore(problems(data), mode, cp, stats))
            times[mode].append(round(1000 * (perf_counter()-start)))
            if plans != exact or describe_plans(plans) != describe_plans(exact):
                raise ValueError(("Не та схема", mode))
            if i == 0:
                readings = [open_shared(data, plans, block) for block in blocks]
                print(mode, stats, verify(tasks, plans, readings, measured), flush=True)
    for mode in modes:
        print(mode, "ms", times[mode], "median", median(times[mode]))


if __name__ == "__main__":
    import sys
    run(Path(sys.argv[1]), sys.argv[2])
