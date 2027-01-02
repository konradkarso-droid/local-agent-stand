"""Полная схема и показания из пакета реестра, без исходного JSON у потребителя."""
from pathlib import Path

from construction.research.batches143 import batched, measure
from construction.research.check138 import rejected, writer
from construction.research.codec148 import package, read
from construction.research.delta138 import difference, open_shared, store
from construction.research.measure134 import verify
from construction.research.reader149 import read_links
from construction.research.recipes136 import local, problems
from construction.research.storage134 import describe_plans


def restore(mode, packet, patch, block):
    if mode in ("buffer", "row"):
        data = read_links(*packet, by_row=mode == "row")
    elif mode in ("raw", "links"):
        data = read(*packet)
    else:
        raise ValueError("Неизвестный читатель")
    plans = batched(data, patch, 1)
    return plans, open_shared(data, plans, block)


def run(folder):
    data, exact, tasks, measured, blocks = writer(folder)
    base = {a: local(p) for a, p in problems(data).items()}
    patch = store("local", difference(base, exact))
    raw = package(data, "raw")
    links = package(data, "links")
    sources = {"raw": raw, "links": links, "buffer": links, "row": links}
    for mode, packet in sources.items():
        size = sum(map(len, packet)) + len(patch)
        print(mode, "one_B", size + len(blocks[0]), "all_B", size + sum(map(len, blocks)), flush=True)
        rejected(lambda: restore(mode, (packet[0], b""), patch, blocks[0]))
        rejected(lambda: restore(mode, packet, b"", blocks[0]))
        rejected(lambda: restore(mode, packet, patch, blocks[-1][:-1]))
        plans, first = restore(mode, packet, patch, blocks[0])
        if describe_plans(plans) != describe_plans(exact):
            raise ValueError("Различие схем")
        values = [first]
        for block in blocks[1:]:
            again, result = restore(mode, packet, patch, block)
            if again != plans:
                raise ValueError("Изменение схемы между потоками")
            values.append(result)
        print(mode, verify(tasks, plans, values, measured), flush=True)

    def operation(mode):
        return restore(mode, sources[mode], patch, blocks[0])

    measure(operation, tuple(sources))


if __name__ == "__main__":
    import sys
    run(Path(sys.argv[1]))
