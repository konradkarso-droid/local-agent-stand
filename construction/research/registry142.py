"""R142. Пересчёт и проверка одного и того же каталога R134."""
import gc
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
from statistics import median
from time import perf_counter
from types import MappingProxyType

from construction.research.loss124 import project
from construction.research.measure134 import Task, assignments, design, registry, snapshot
from construction.research.measure139 import peak, replay_first
from construction.research.observe108 import observe
from construction.research.pairs126 import requests
from construction.research.rebuild109 import rebuild
from construction.research.recovery97 import varying
from construction.research.storage134 import save, slots
from construction.research.stream139 import Registry, receipt


def _items(data):
    """Только канонический ASCII-массив массивов из measure134.registry."""
    if not data.startswith(b"[") or not data.endswith(b"]"):
        raise ValueError("Неполный реестр")
    decoder = json.JSONDecoder()
    pos = 1
    while pos < len(data) - 1:
        if data[pos:pos+1] != b"[":
            raise ValueError("Нужна запись задачи")
        size = 1024
        while True:
            try:
                entry, used = decoder.raw_decode(data[pos:pos+size].decode("ascii"))
                break
            except json.JSONDecodeError:
                if pos + size >= len(data):
                    raise
                size *= 2
        pos += used
        if pos == len(data) - 1:
            yield entry
            return
        if data[pos:pos+1] != b"," or pos + 1 >= len(data) - 1:
            raise ValueError("Неверная граница задачи")
        pos += 1
        yield entry


def _tasks(entries):
    # Ровно тот же пересчёт, что в rebuild_registry, без словаря всех задач.
    for a, (_, _, pool, xs, ys, _, labels) in enumerate(entries):
        paths, rows = rebuild(tuple(map(tuple, pool)), tuple(xs), tuple(ys))
        masks = tuple(combinations(varying(rows), 2))
        keys = project(rows, masks)[1]
        if keys and len(labels) != len(paths):
            raise ValueError("Неполная разметка каталога")
        yield a, Task(tuple(xs), paths, rows, tuple(map(tuple, labels)), masks), keys


def _from_catalog(catalog):
    for a, task in catalog.tasks.items():
        yield a, task, catalog.groups.get(a, ())


def _summary(items, keep=None):
    digest = sha256()
    tasks = groups = outcomes = 0
    for a, task, keys in items:
        digest.update(repr((a, task, keys)).encode("ascii"))
        tasks += 1
        groups += len(keys)
        outcomes += len(task.rows) * len(task.masks)
        if keep is not None and keys:
            active_tasks, active_groups = keep
            active_tasks[a] = task
            active_groups[a] = keys
    return tasks, groups, outcomes, digest.digest()


def checked(data, expected, mode):
    """Выдаёт итог только после проверки входа и полного пересчёта."""
    if type(data) is not bytes:
        raise ValueError("Нужны неизменяемые байты")
    scope, target = expected
    catalog = None
    if mode == "full":
        catalog = Registry.from_bytes(data)
        if catalog.scope != scope:
            raise ValueError("Другой реестр")
        actual = _summary(_from_catalog(catalog))
    else:
        if sha256(data).digest() != scope:
            raise ValueError("Другой реестр")
        entries = json.loads(data) if mode == "json" else _items(data)
        items = _tasks(entries)
        if mode == "all":
            tasks, groups = {}, {}
            for a, task, keys in items:
                tasks[a] = task
                if keys:
                    groups[a] = keys
            catalog = Registry(scope, MappingProxyType(tasks), MappingProxyType(groups))
            actual = _summary(_from_catalog(catalog))
        elif mode == "active":
            tasks, groups = {}, {}
            actual = _summary(items, (tasks, groups))
            catalog = Registry(scope, MappingProxyType(tasks), MappingProxyType(groups))
        elif mode in ("stream", "json"):
            actual = _summary(items)
        else:
            raise ValueError(mode)
    if actual != target:
        raise ValueError("Изменились задачи, пути или группы")
    return actual, catalog


def benchmark(operation, modes):
    for mode in modes:
        operation(mode)
    timings = {m: [] for m in modes}
    for i in range(4):
        k = i % len(modes)
        for mode in modes[k:] + modes[:k]:
            gc.collect()
            start = perf_counter()
            operation(mode)
            timings[mode].append(1000 * (perf_counter() - start))
    for mode in modes:
        print(mode, "ms", round(median(timings[mode]), 2),
              "peak_B", peak(lambda: operation(mode)), flush=True)


def run(folder):
    designs = design(folder)
    data = registry(folder, designs)
    original = Registry.from_bytes(data)
    if original.scope.hex() != "3ae3be049bf2452db187ffdf33e9c634677069f6f56b2c80f4123420bf869c4b":
        raise ValueError("Другой корпус R139")
    reference = _summary(_from_catalog(original))
    expected = original.scope, reference
    print("input_B", len(data), "tasks,groups,outcomes", reference[:3], reference[3].hex())
    for a, b in zip(_from_catalog(original), _tasks(_items(data)), strict=True):
        if a != b:
            raise ValueError("Данные задачи изменились")
    print("json_only_B", peak(lambda: json.loads(data)), flush=True)
    benchmark(lambda mode: checked(data, expected, mode), ("full", "json", "all", "stream"))

    plans = assignments(data, designs)["compact"]
    measured = observe(requests(designs.values()))
    values = snapshot(original.tasks, slots(plans), measured, 0)
    block = save(original.scope, plans, values, "full")
    owner = receipt(original, block)
    answer = replay_first(original, block, owner, "stream", measured)

    def verify(mode):
        _, catalog = checked(data, expected, mode)
        if replay_first(catalog, block, owner, "stream", measured) != answer:
            raise ValueError("Изменились результаты восстановления")

    print("first", answer, "active", len(original.groups), flush=True)
    benchmark(verify, ("full", "active"))


if __name__ == "__main__":
    import sys
    run(Path(sys.argv[1]))
