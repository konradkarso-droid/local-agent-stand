"""R148. Полная цена хранения одного реестра, без внешнего словаря."""
from hashlib import sha256
from itertools import combinations, product
import json
from pathlib import Path
from random import Random
from statistics import median
from time import perf_counter
import zlib

from construction.research import codec148
from construction.research.codec148 import MODES, dump, package, read, transform
from construction.research.loss124 import project
from construction.research.measure139 import peak
from construction.research.rebuild109 import evaluate, rebuild
from construction.research.recovery97 import varying
from construction.research.registry142 import _items, _summary, _tasks


def record(panel, lib, index, pool, xs, tests):
    # Нет номера правильного пути. Ищем несколько путей с общими открытыми
    # выходами и хотя бы одним различием на контрольном входе.
    candidates = {}
    for path in product(pool, repeat=3):
        ys = tuple(evaluate(path, x)[-1] for x in xs)
        candidates.setdefault(ys, set()).add(evaluate(path, tests[0])[-1])
    choices = [ys for ys, values in candidates.items() if len(values) > 1]
    if not choices:
        return None
    ys = choices[index % len(choices)]
    paths, rows = rebuild(pool, xs, ys)
    labels = []
    if project(rows, tuple(combinations(varying(rows), 2)))[1]:
        classes = [{}, {}, {}]
        for path in paths:
            labels.append([book.setdefault(q, len(book)) for q, book in zip(path, classes, strict=True)])
    key = f"{lib}/{index}/0/" + ",".join(map(str, ys))
    return panel, key, pool, xs, ys, tests, labels


def distinct():
    rng = Random(14801)
    selected = []
    seen = {j: set() for j in (2, 3, 5, 6)}
    for trial in range(4096):
        pool = tuple((rng.randrange(-3, 4), rng.randrange(-156, 157), rng.randrange(2))
                     for _ in range(3))
        if len(set(pool)) != 3:
            continue
        tests = (0, -1, *rng.sample(range(-10000, -256), 10))
        row = record(150, trial, 0, pool, (rng.randrange(1, 100), 200 + trial), tests)
        if row is None or any(dump(row[j]) in known for j, known in seen.items()):
            continue
        for j, known in seen.items():
            known.add(dump(row[j]))
        selected.append(row)
        if len(selected) == 64:
            break
    return selected, trial + 1


def synthetic():
    rng = Random(148)
    # При xs >= 50 три положительных прибавления с ограничением дают
    # 100, но на нуле 3a <= 96 и 3b >= 99. Набор choices не пуст.
    params = list(product(range(17, 33), range(33, 50), range(1, 97)))
    pools = [((1, a, 1), (1, b, 1), (1, -c, 1)) for a, b, c in rng.sample(params, 1088)]

    def controls():
        return (0, -1, *rng.sample(range(-10000, -1), 10))

    near, changed = [], []
    for lib, pool in enumerate(pools[:64]):
        tests = controls()
        edited = list(tests)
        for i in range(16):
            row = record(148, lib, i, pool, (50 + i, 91 + lib), tests)
            near.append(row)
            if i:
                edited[2 + i % 10] = -20000 - 16 * lib - i
            changed.append((*row[:5], tuple(edited), row[6]))
    yield "near", dump(near)
    yield "far", dump([near[lib*16+i] for i in range(16) for lib in range(64)])
    yield "changed", dump(changed)
    unique = [record(149, i, 0, pool, (50 + i % 16, 91 + i), controls())
              for i, pool in enumerate(pools[64:])]
    yield "unique", dump(unique)
    yield "one", dump([(149, "другое имя", *unique[0][2:])])
    rows, trials = distinct()
    print("distinct_trials", trials)
    yield "distinct", dump(rows)


def benchmark(data):
    samples = {"raw": [], "best": []}
    for i in range(5):
        for mode in (("raw", "best") if i % 2 == 0 else ("best", "raw")):
            start = perf_counter()
            block, ref = package(data, mode)
            written = perf_counter()
            restored = read(block, ref)
            done = perf_counter()
            if restored != data:
                raise ValueError("Разные реестры")
            if i:
                samples[mode].append((1000*(written-start), 1000*(done-written)))
    for mode, times in samples.items():
        block, ref = package(data, mode)
        print(mode, "write/read_ms", *(round(median(t), 2) for t in zip(*times)),
              "write/read_peak_B", peak(lambda: package(data, mode)), peak(lambda: read(block, ref)))


def compare(name, data):
    plain = len(zlib.compress(data, 9))
    print(name, "bytes", len(data), "zlib9", plain, "sha256", sha256(data).hexdigest())
    before = _summary(_tasks(_items(data)))
    costs = {}
    for mode in (*MODES, "best"):
        packet, expected = package(data, mode)
        restored = read(packet, expected)
        if restored != data:
            raise ValueError(("Потеря данных", name, mode))
        costs[mode] = len(packet) + len(expected)
    shortest = min(MODES, key=costs.get)
    if costs["raw"] != plain + 45 or costs["best"] != costs[shortest] or MODES[packet[4]] != shortest:
        raise ValueError("Неверный учёт служебных байтов")
    if _summary(_tasks(_items(restored))) != before:
        raise ValueError("Изменились пути или группы")
    columns = transform(json.loads(data), "patch")
    fields = [v for j in (2, 3, 5, 6) for v in columns[j]]
    print("tasks,groups,outcomes", before[:3], "links", sum(type(v) is int for v in fields),
          "patches", sum(type(v) is dict for v in fields))
    print("total", costs, "winner", MODES[packet[4]], flush=True)
    benchmark(data)


def historical(path):
    if path.is_file():
        data = path.read_bytes()
    else:
        from construction.research.measure134 import design, registry
        data = registry(path, design(path))
    if sha256(data).hexdigest() != "3ae3be049bf2452db187ffdf33e9c634677069f6f56b2c80f4123420bf869c4b":
        raise ValueError("Не тот реестр R134")
    compare("R134", data)


if __name__ == "__main__":
    import sys
    source = Path(codec148.__file__).read_bytes()
    print("codec_B", len(source), "codec_zlib9_B", len(zlib.compress(source, 9)))
    if len(sys.argv) > 1:
        historical(Path(sys.argv[1]))
    else:
        for kind, raw in synthetic():
            compare(kind, raw)
