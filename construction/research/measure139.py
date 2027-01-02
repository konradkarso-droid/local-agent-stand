"""R139. Сравнение выдачи всех вопросов и значений после проверки целого блока."""
import gc
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
from struct import pack
import subprocess
import sys
from time import perf_counter
import tracemalloc

from construction.research.joint125 import encode, recover
from construction.research.measure134 import assignments, design, registry, snapshot, verify
from construction.research.observe108 import observe
from construction.research.pairs126 import requests
from construction.research.rebuild109 import evaluate
from construction.research.storage134 import describe_plans, save, slots
from construction.research.stream139 import Registry, collect, read, receipt


MODES = ("load", "stream", "collect")


def consume(catalog, block, expected, mode):
    """Получатель обрабатывает всё содержимое, не удерживая предыдущие задачи."""
    digest = sha256()
    for a, plan, stored in read(catalog, block, expected, mode):
        digest.update(describe_plans({a: plan}))
        digest.update(bytes(stored.values()))
    return digest.digest()


def replay_first(catalog, block, expected, mode, measured):
    """Первая история, непосредственно на выходе каждого из трёх читателей."""
    pairs = abstained = external = 0
    for a, plan, stored in read(catalog, block, expected, mode):
        task = catalog.tasks[a]
        row = task.rows[0]

        def column(q):
            if type(q) is int:
                return tuple(evaluate(path, q)[-1] for path in task.paths)
            return tuple(encode(q, tag, r) for tag, r in zip(task.labels, task.rows, strict=True))

        def answer(q):
            nonlocal external
            if type(q) is int:
                external += 1
                return measured[task.paths[0], q]
            return stored[q]

        for mask in task.masks:
            goal = "one", tuple(row[p] for p in mask)
            masked = tuple(None if p in mask else v for p, v in enumerate(row))
            args = task.rows, masked, task.masks, plan, column
            if recover(*args, answer, max_errors=1) != goal:
                raise ValueError(("Не та пара", a, mask))
            state = recover(*args, {}.__getitem__)
            if state == ("open", None):
                abstained += 1
            elif state != goal:
                raise ValueError("Ошибка режима общей порчи")
            pairs += 1
    return pairs, abstained, external


def peak(operation):
    gc.collect()
    tracemalloc.start()
    try:
        operation()
        return tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


def benchmark(operation):
    results = set(map(operation, MODES))
    if len(results) != 1:
        raise ValueError("Разные ответы при прогреве")
    elapsed = {key: [] for key in MODES}
    for i in range(9):
        k = i % len(MODES)
        for mode in MODES[k:] + MODES[:k]:
            gc.collect()
            start = perf_counter()
            operation(mode)
            elapsed[mode].append((perf_counter() - start) * 1000)
    for mode in MODES:
        extra = median(peak(lambda: operation(mode)) for _ in range(3))
        print(mode, "ms", round(median(elapsed[mode]), 2), "peak_B", extra)
    return results.pop()


def high_water():
    for line in Path("/proc/self/status").read_text().splitlines():
        if line.startswith("VmHWM:"):
            return int(line.split()[1])
    raise ValueError("Нет VmHWM")


def child(mode):
    # Отдельный интерпретатор без подготовки Kotlin, планов и WebAssembly.
    size = int.from_bytes(sys.stdin.buffer.read(4), "big")
    expected = sys.stdin.buffer.read(32)
    data = sys.stdin.buffer.read(size)
    block = sys.stdin.buffer.read()
    before = high_water()
    catalog = Registry.from_bytes(data)
    after = high_water()
    consume(catalog, block, expected, mode)
    print(json.dumps([before, after, high_water()]))


def with_registry(data, block, expected):
    print("registry_peak_B", peak(lambda: Registry.from_bytes(data)))
    for mode in ("load", "stream"):
        total = peak(lambda: consume(Registry.from_bytes(data), block, expected, mode))
        print(mode, "with_registry_peak_B", total)
        if Path("/proc/self/status").is_file():
            cmd = (sys.executable, "-B", "-m", "construction.research.measure139", "--rss", mode)
            raw = pack(">I", len(data)) + expected + data + block
            readings = [json.loads(subprocess.check_output(cmd, input=raw)) for _ in range(3)]
            print(mode, "VmHWM_KiB", readings, flush=True)


def run(folder):
    designs = design(folder)
    data = registry(folder, designs)
    catalog = Registry.from_bytes(data)
    tasks = catalog.tasks
    measured = observe(requests(designs.values()))
    print("catalog", len(data), catalog.scope.hex(), len(tasks), len(catalog.groups), len(measured))
    histories = range(max(len(task.paths) for task in tasks.values()))
    for name, plans in assignments(data, designs).items():
        places = slots(plans)
        restored = []
        for i in histories:
            values = snapshot(tasks, places, measured, i)
            for aligned in (False, True):
                block = save(catalog.scope, plans, values, "full", aligned)
                expected = receipt(catalog, block)
                for mode in MODES:
                    decoded, readings = collect(read(catalog, block, expected, mode))
                    if decoded != plans or readings != values:
                        raise ValueError(("Изменились вопросы или показания", name, i, aligned, mode))
                    if mode == "stream" and not aligned:
                        restored_plans = decoded
                        restored.append(readings)
                if i == 0 and not aligned:
                    print(name, "block_B", len(block), "receipt_B", len(expected), flush=True)
                    benchmark(lambda m: consume(catalog, block, expected, m))
                    if name == "compact":
                        with_registry(data, block, expected)
                        print("first_with_recovery")
                        result = benchmark(lambda m: replay_first(catalog, block, expected, m, measured))
                        print("pairs,abstained,external", result, flush=True)
        print(name, "streams", len(restored), verify(tasks, restored_plans, restored, measured), flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "--rss":
        child(sys.argv[2])
    else:
        run(Path(sys.argv[1]))
