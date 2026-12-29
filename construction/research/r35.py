"""R35. Независимая сверка с локальными Python и Kotlin. Передаются только числа."""
import argparse
from collections import Counter
from itertools import product
import json
import os
from pathlib import Path
from random import Random
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from construction.research import number_context as nc, r21

HERE = Path(__file__).resolve().parent
EXTREMES = (
    (-7, 1, 0, 3), (7, 1, 0, -3), (-7, 1, 0, -3), (0, 1, 0, 0),
    (nc.MIN32, 1, 0, -1), (nc.MIN64, 1, 0, -1),
    (nc.MAX32, 1, 1, 1), (nc.MAX64, 1, 1, 1),
    (46341, 46341, 0, 1), (3037000500, 3037000500, 0, 1),
    (nc.MIN32, 1, 0, 1), (nc.MIN64, 1, 0, 1),
    (nc.MIN32, -1, -1, 3), (nc.MIN64, -1, -1, 3),
    (100, 1, 0, 2), (-100, 1, 0, 2), (101, 1, 0, 2), (-101, 1, 0, 2),
)


def groups(seed=3501, count=1024, excluded=()):
    rng = Random(seed)
    used = set(EXTREMES) | set(excluded)
    for name in ("positive", "signed", "int32", "int64"):
        rows = []
        while len(rows) < count:
            if name == "positive":
                row = tuple(rng.randint(1, 100) for _ in range(4))
            elif name == "signed":
                row = tuple(rng.randint(-100, 100) for _ in range(4))
            else:
                center = 46341 if name == "int32" else 3037000500
                x, y = (rng.choice((-1, 1))*(center+rng.randint(-75, 75)) for _ in range(2))
                row = (x, y, rng.randint(-999999, 999999), rng.randint(-13, 13))
            if row not in used:
                used.add(row)
                rows.append(row)
        yield name, tuple(rows)


def contexts():
    for width, floor, remainder in product((0, 32, 64), (False, True), (False, True)):
        yield nc.Context(width, floor, remainder)
        yield nc.Context(width, floor, remainder, inclusive=False, threshold=-4, amount=13,
                         low=-100, high=100)
        yield nc.Context(width, floor, remainder, threshold=nc.MIN32, amount=nc.MAX32)


def compile_probe(jdk, kotlin, jar):
    subprocess.run([str(jdk/"bin/java"), "-cp", str(kotlin/"lib/*"),
                    "org.jetbrains.kotlin.cli.jvm.K2JVMCompiler", "-kotlin-home", str(kotlin),
                    "-jvm-target", "17", "-no-reflect", str(HERE/"ArithmeticProbe.kt"),
                    "-d", str(jar)], check=True, timeout=90)


def jvm(jdk, kotlin, jar, jobs):
    def record(ctx, row):
        nc.validate(row)
        if ctx.width not in (32, 64):
            raise ValueError("Нужен тип JVM")
        values = (ctx.width, int(ctx.floor), int(ctx.remainder), int(ctx.inclusive),
                  ctx.threshold, ctx.amount, ctx.low, ctx.high, *row)
        return " ".join(map(str, values))+"\n"
    blob = "".join(record(ctx, row) for ctx, row in jobs)
    cp = os.pathsep.join(map(str, (jar, kotlin/"lib/kotlin-stdlib.jar")))
    lines = subprocess.run([str(jdk/"bin/java"), "-cp", cp, "ArithmeticProbeKt"],
                           input=blob, capture_output=True, check=True, text=True,
                           timeout=120).stdout.splitlines()
    r21.check(len(lines) == len(jobs), "Потеряны строки JVM")
    for line in lines:
        status, *values = line.split()
        yield nc.Trace(status, *map(int, values))


def verify(jobs, machine):
    """Все контроли выполняются после фиксации прогнозов данного пакета."""
    counts = Counter()
    pending = []
    for ctx, row, trace in jobs:
        counts[trace.status] += 1
        if ctx.width:
            pending.append((ctx, row, trace))
            if len(pending) < 8192:
                continue
        else:
            r21.check(nc.python_native(ctx, row) == trace, "Расхождение с Python")
            counts["python"] += 1
            continue
        check_batch(pending, machine, counts)
        pending.clear()
    if pending:
        check_batch(pending, machine, counts)
    return counts


def check_batch(pending, machine, counts):
    rows = [(ctx, row) for ctx, row, _ in pending]
    for (ctx, row, trace), actual in zip(pending, machine(rows), strict=True):
        if actual != trace:
            raise RuntimeError(f"Расхождение с JVM {ctx} {row} {trace} {actual}")
        counts[f"jvm{ctx.width}"] += 1


def run(machine):
    data = dict(groups(), edge=EXTREMES)
    result = {}
    for key, rows in data.items():
        values = [(ctx, x, nc.evaluate(ctx, x)) for ctx in contexts() for x in rows]
        counts = verify(values, machine)
        for width, rem, row in product((32, 64), (False, True), rows):
            py = nc.evaluate(nc.Context(0, True, rem), row)
            kt = nc.evaluate(nc.Context(width, False, rem), row)
            counts[f"pairs_{width}"] += 1
            if (py.status, py.answer) != (kt.status, kt.answer):
                counts[f"different_{width}"] += 1
            elif py != kt:
                counts[f"hidden_{width}"] += 1
        result[key] = counts
    return result


def cli(main):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jdk", type=Path, required=True)
    parser.add_argument("--kotlin", type=Path, required=True)
    args = parser.parse_args()
    jdk, kotlin = args.jdk.resolve(), args.kotlin.resolve()
    with tempfile.TemporaryDirectory(dir=HERE) as tmp:
        jar = Path(tmp)/"probe.jar"
        compile_probe(jdk, kotlin, jar)
        print(json.dumps(main(lambda rows: jvm(jdk, kotlin, jar, rows)), sort_keys=True))


if __name__ == "__main__":
    cli(run)
