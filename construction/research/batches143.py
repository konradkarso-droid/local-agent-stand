"""Одно и то же чтение поправки с разным числом одновременно раскрытых задач."""
import gc
from hashlib import sha256
from itertools import islice, tee
from pathlib import Path
from statistics import median
from time import perf_counter
import tracemalloc

from construction.research.check138 import rejected, writer
from construction.research.delta138 import apply, corrected, difference, open_shared, store, unpack_patch
from construction.research.measure134 import verify
from construction.research.recipes136 import local, prepared, problems
from construction.research.registry142 import _items, _tasks
from construction.research.storage134 import describe_plans


def batched(data, patch, size):
    if type(size) is not int or size < 1:
        raise ValueError("Неверный размер группы")
    rule, raw = unpack_patch(patch)
    left, right = tee(_items(data))
    pairs = prepared(left, _tasks(right))
    base = {}
    while True:
        batch = list(islice(pairs, size))
        if not batch:
            break
        for address, problem in batch:
            if problem is not None:
                base[address] = rule(problem)
        del batch, problem
    return apply(base, raw)


def read(data, scope, patch, block, size):
    if sha256(data).digest() != scope:
        raise ValueError("Не тот реестр")
    plans = corrected(data, patch) if size is None else batched(data, patch, size)
    return plans, open_shared(data, plans, block)


def measure(operation, modes):
    times = {n: [] for n in modes}
    for size in modes:
        operation(size)
    for i in range(3):
        for size in modes[i:] + modes[:i]:
            gc.collect()
            start = perf_counter()
            operation(size)
            times[size].append(round(1000 * (perf_counter()-start)))
    for size in modes:
        gc.collect()
        tracemalloc.start()
        try:
            operation(size)
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        print("batch", size, "peak_B", peak, "ms", times[size], "median", median(times[size]), flush=True)


def run(folder):
    data, exact, tasks, measured, blocks = writer(folder)
    scope = sha256(data).digest()
    base = {a: local(p) for a, p in problems(data).items()}
    patch = store("local", difference(base, exact))
    modes = (None, 256, 32, 1)

    def operation(size):
        return read(data, scope, patch, blocks[0], size)

    rejected(lambda: read(data[:-1], scope, patch, blocks[0], 32))
    rejected(lambda: read(data, scope, b"", blocks[0], 32))
    for size in modes:
        plans, first = operation(size)
        if describe_plans(plans) != describe_plans(exact):
            raise ValueError("Неполный перенос")
        values = [first] + [open_shared(data, plans, b) for b in blocks[1:]]
        print(size, verify(tasks, plans, values, measured), flush=True)
    measure(operation, modes)


if __name__ == "__main__":
    import sys
    run(Path(sys.argv[1]))
