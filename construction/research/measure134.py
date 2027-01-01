"""R134. Повтор R126 и проверка размера с чтением самих записанных байтов."""
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
from statistics import median
from time import perf_counter
import tracemalloc
import zlib

from construction.research.joint125 import encode, inner, recover
from construction.research.loss124 import project, samples
from construction.research.observe108 import observe
from construction.research.pairs126 import job, prepare, requests
from construction.research.rebuild109 import evaluate, rebuild
from construction.research.recovery97 import varying
from construction.research.storage134 import describe_plans, direct, load, save, slots, widths


SAMPLES = ("repeat", "fresh", "more")


@dataclass(frozen=True)
class Task:
    inputs: tuple
    paths: tuple
    rows: tuple
    labels: tuple
    masks: tuple


def design(folder):
    result = {}
    for sample in SAMPLES:
        with (folder / f"{sample}.verified").open(encoding="utf-8") as stream:
            for item in prepare(folder, sample, stream, Counter()):
                key = item[0], item[1].key
                if key in result:
                    raise ValueError("Повтор задачи")
                result[key] = item
    return result


def registry(folder, designs):
    ordered = []
    for sample in SAMPLES:
        for seed, case, _ in samples(folder, sample):
            d = designs.get((seed, case.key))
            ordered.append((seed, case.key, case.pool, case.inputs, case.outputs,
                            case.tests, d[5] if d else ()))
    return json.dumps(ordered, separators=(",", ":")).encode()


def rebuild_registry(data):
    """Без plans и файлов *.verified. Нумерация задач — позиция в каталоге."""
    tasks, groups = {}, {}
    for address, (_, _, pool, xs, ys, _, labels) in enumerate(json.loads(data)):
        paths, rows = rebuild(tuple(map(tuple, pool)), tuple(xs), tuple(ys))
        masks = tuple(combinations(varying(rows), 2))
        keys = project(rows, masks)[1]
        if keys:
            if len(labels) != len(paths):
                raise ValueError("Неполная разметка каталога")
            groups[address] = keys
        tasks[address] = Task(tuple(xs), paths, rows, tuple(map(tuple, labels)), masks)
    return tasks, groups


def assignments(data, designs):
    plans = {"compact": {}, "direct": {}, "dense": {}}
    for address, (seed, key, *_) in enumerate(json.loads(data)):
        if (seed, key) in designs:
            choices = designs[seed, key][6]
            for name in ("compact", "dense"):
                plans[name][address] = choices[name]
            plans["direct"][address] = direct(choices["compact"])

    def outside(policy):
        return {a: {g: tuple(q for q in pair if type(q) is int)
                    for g, pair in plan.items()} for a, plan in policy.items()}

    if outside(plans["dense"]) != outside(plans["compact"]):
        raise ValueError("Разные внешние вопросы")
    return plans


def snapshot(tasks, places, measured, i):
    result = {}
    for a, pair in places.items():
        t = tasks[a]
        k = i % len(t.paths)
        # Берём именно измеренные префиксы, до выбора маски.
        result[a] = {}
        for q in pair:
            row = {p: measured[job(t, t.paths[k], p)] for p in inner(q)}
            result[a][q] = encode(q, t.labels[k], row)
    return result


def verify(tasks, plans, snapshots, measured):
    stats = Counter()
    for a, task in tasks.items():
        @lru_cache(None)
        def column(q):
            if type(q) is int:
                return tuple(evaluate(path, q)[-1] for path in task.paths)
            return tuple(encode(q, tag, row) for tag, row in zip(task.labels, task.rows, strict=True))

        plan = plans.get(a, {})
        for i, row in enumerate(task.rows):
            stored = snapshots[i].get(a, {})

            def read(q):
                if type(q) is int:
                    stats["external"] += 1
                    return measured[task.paths[i], q]
                return stored[q]

            for mask in task.masks:
                expected = "one", tuple(row[p] for p in mask)
                masked = tuple(None if p in mask else v for p, v in enumerate(row))
                args = task.rows, masked, task.masks, plan, column
                # Восстановитель видит только показание по запросу, без i.
                if recover(*args, read, max_errors=1) != expected:
                    raise ValueError(("Не восстановлена пара", a, i, mask))
                state = recover(*args, {}.__getitem__)
                if state == ("open", None):
                    stats["abstained"] += 1
                elif state != expected:
                    raise ValueError("Ошибка режима общей порчи")
                stats["pairs"] += 1
    return dict(stats)


def latency(operation, count):
    operation()
    elapsed = []
    for _ in range(count):
        start = perf_counter()
        result = operation()
        elapsed.append((perf_counter() - start) * 1000)
        del result
    return round(median(elapsed), 2)


def benchmark(operation):
    ms = latency(operation, 11)
    tracemalloc.start()
    try:
        operation()
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    print("decode_ms", ms, "peak_B", peak)


def measure(tasks, groups, scope, plans, regenerated, measured):
    if {a: tuple(plan) for a, plan in plans.items()} != groups:
        raise ValueError("Не совпали группы каталога")
    places = slots(plans)
    useful = sum(widths(places, False))
    table = len(describe_plans(plans))
    print("records", len(places), "bits", useful, "table", table)
    restored = []
    # Перебираем локальные пути, не декартово произведение независимых задач.
    for i in range(max(len(t.paths) for t in tasks.values())):
        values = snapshot(tasks, places, measured, i)
        for mode in ("shared", "indexed", "full"):
            shared = None if mode == "full" else regenerated
            for aligned in (False, True):
                block = save(scope, plans, values, mode, aligned)
                decoded, readings = load(block, scope, groups, shared)
                if decoded != plans or readings != values:
                    raise ValueError("Блок не восстановлен точно")
                if i == 0:
                    print(mode, "aligned" if aligned else "bits", len(block),
                          "zlib9", len(zlib.compress(block, 9)))
                    if mode != "indexed" and not aligned:
                        benchmark(lambda: load(block, scope, groups, shared))
                if mode == "full" and not aligned:
                    restored.append(readings)
                    restored_plans = decoded
    print("verify", verify(tasks, restored_plans, restored, measured))
    return table, (useful + 7) // 8


def main(folder):
    folder = Path(folder)
    designs = design(folder)
    data = registry(folder, designs)
    tasks, groups = rebuild_registry(data)
    plans = assignments(data, designs)
    scope = sha256(data).digest()
    print("catalog", len(tasks), len(groups), len(data), len(zlib.compress(data, 9)), scope.hex())
    print("verified_B", sum((folder / f"{s}.verified").stat().st_size for s in SAMPLES))
    print("R126_prepare_ms", latency(lambda: design(folder), 3), flush=True)
    regenerated = assignments(data, design(folder))
    measured = observe(requests(designs.values()))
    print("jobs", len(measured))
    costs = {}
    for name, policy in plans.items():
        print(name)
        costs[name] = measure(tasks, groups, scope, policy, regenerated[name], measured)
    base_table, base_word = costs["compact"]
    for name in ("direct", "dense"):
        table, word = costs[name]
        # Одна схема на N отдельных, каждый раз выровненных блоков.
        extra, saved = base_table - table, word - base_word
        if saved > 0:
            print("breakeven", name, max(1, extra // saved + 1))
        changes = Counter()
        for a in groups:
            def size(policy):
                return sum(widths(slots({a: plans[policy][a]}), False))
            changes[size(name) - size("compact")] += 1
        print("saved_bits_by_task", name, dict(sorted(changes.items())))


if __name__ == "__main__":
    import sys
    main(*sys.argv[1:])
