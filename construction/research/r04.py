"""R04. Отдельное снятие, автономная сборка и проверка блока обратной связи."""
import argparse
from collections import Counter
import hashlib
import io
from itertools import product
import json
import lzma
from pathlib import Path
import runpy
import subprocess
import sys
import tarfile
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from construction import verify
from construction.research import rebuild_feedback as builder

# Номера строк закреплённой редакции. Отступ первой строки остаётся в шаблоне.
CUTS = (((37, 39), (45, 45), (64, 64), (79, 79), (82, 82)),
        ((20, 20), (66, 68), (74, 74), (103, 103), (110, 110)))


def remove(body, cuts):
    lines = body.splitlines(keepends=True)
    for i, (start, end) in reversed(list(enumerate(cuts))):
        line = lines[start - 1]
        indent = line[:len(line) - len(line.lstrip())]
        lines[start - 1:end] = [indent + f"@{i}@\n".encode()]
    return b"".join(lines)


def capture():
    original, parts = {}, {}
    for name, cuts, digest in zip(builder.FILES, CUTS, builder.PINS["exact"], strict=True):
        body = (HERE.parent / name).read_bytes()
        if hashlib.sha256(body).hexdigest() != digest:
            raise ValueError("Другой исходный блок")
        original[name] = body
        parts[name + ".part"] = remove(body, cuts)
    return original, parts


def archive(files):
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for name, body in sorted(files.items()):
            info = tarfile.TarInfo(name)
            info.size = len(body)
            tar.addfile(info, io.BytesIO(body))
    return lzma.compress(stream.getvalue(), preset=6)


def cases():
    for a, b, (k, m), amount, target, snap, limit in product(
            range(5), range(5), ((1, 3), (3, 1)), (-2, 1), (0, 1), ((), (0,)), (0, 1, 2, 32)):
        yield (a, b), ((0, 1, k, m, amount, target),), snap, limit
    links = ((0, 1, 2, 1, 2, 1), (1, 2, 3, 1, -2, 2),
             (0, 2, 1, 2, -1, 0), (0, 1, 1, 3, -1, 1))
    for base, snap, limit in product(product(range(1, 4), repeat=3),
                                     ((), (0,), (1,), (0, 3), (1, 2, 3)), (1, 32)):
        yield base, links, snap, limit


def oracle(base, arcs, snapshot, limit):
    """Пересчёт с нуля без отслеживания порогов и без хранения прежних вкладов."""
    def trace(frozen, budget):
        states = [base]
        for _ in range(budget):
            after = list(base)
            for e, (i, j, k, m, delta, target) in enumerate(arcs):
                source = base if e in frozen else states[-1]
                if source[i] < k or source[j] < m:
                    continue
                after[target] += delta
            row = tuple(after)
            if row in states:
                period = len(states) - states.index(row)
                status = "stable" if row == states[-1] else "cycle"
                return states + [row], status, period
            states.append(row)
        return states, "limit", 0

    def report(states, status, period):
        value = sum(states[-1]) if status == "stable" else "-"
        return f"{status} {len(states)-1} {period} {value}"

    path = trace(snapshot, limit)
    first, status, period = trace((), 32)
    result = report(first, status, period)
    if status == "cycle" and snapshot:
        second, end, _ = trace(snapshot, 32)
        if end == "stable":
            result = f"candidate {len(first)-1} {period} {len(second)-1} {sum(second[-1])}"
    return tuple(path[0]), report(*path), result


PROBE = """
fun main() {
    generateSequence(::readLine).forEach { line ->
        fun numbers(text: String) = text.split(',').map(String::toInt)
        val (values, rules, frozen, limit) = line.split('|')
        val base = numbers(values)
        val arcs = rules.split(';').map {
            val r = numbers(it)
            Arc(r[0], r[1], r[2], r[3], r[4], r[5])
        }
        val snap = if (frozen.isEmpty()) emptySet() else numbers(frozen).toSet()
        val board = Feedback(base, arcs, limit.toInt(), snap)
        val path = mutableListOf(board.current)
        while (board.status == "running") {
            board.step()
            path.add(board.current)
        }
        println(path.joinToString(";") { it.joinToString(",") } + "|" +
                board.report() + "|" + retryCycle(base, arcs, snap))
    }
}
"""


def line(values):
    return ",".join(map(str, values))


def check(folder, home, samples):
    runtime = runpy.run_path(str(folder / builder.FILES[1]))
    data, answers = [], []
    for (base, arcs, snap, limit), expected in samples:
        run = runtime["run"](base, arcs, limit=limit, snapshot=snap)
        value = run.answer if run.answer is not None else "-"
        report = f"{run.status} {run.steps} {run.period} {value}"
        if (run.states, report, runtime["finish"](base, arcs, snap)) != expected:
            raise RuntimeError("Python расходится с независимой проверкой")
        data.append("|".join((line(base), ";".join(map(line, arcs)), line(snap), str(limit))))
        states, report, final = expected
        answers.append("|".join((";".join(map(line, states)), report, final)))
    probe = folder / "Probe.kt"
    probe.write_text(PROBE, encoding="utf-8")
    cmd = verify.compile_sources(home, folder, [folder / builder.FILES[0], probe])
    actual = subprocess.check_output([*cmd, "ProbeKt"], text=True,
                                     input="\n".join(data) + "\n", timeout=60)
    if actual.splitlines() != answers:
        raise RuntimeError("Kotlin расходится с независимой проверкой")


def deploy(files, folder, profile, *, damaged=False):
    folder.mkdir()
    with tarfile.open(fileobj=io.BytesIO(archive(files)), mode="r:xz") as tar:
        tar.extractall(folder, filter="data")
    result = subprocess.run([sys.executable, "-IBS", "-X", "utf8", "rebuild_feedback.py", profile],
                            cwd=folder, capture_output=True, timeout=30)
    if damaged:
        if result.returncode == 0 or any((folder / f).exists() for f in builder.FILES):
            raise RuntimeError("Повреждение не остановило сборку")
        if b"ValueError" not in result.stderr:
            raise RuntimeError(result.stderr)
    else:
        result.check_returncode()


def experiment(compiler):
    source, parts = capture()
    rules = {"feedback_cases.json": (HERE / "feedback_cases.json").read_bytes()}
    tool = {"rebuild_feedback.py": (HERE / "rebuild_feedback.py").read_bytes()}
    bundle = parts | rules | tool
    samples = [(case, oracle(*case)) for case in cases()]
    for label, files in (("original", source), ("parts", parts), ("rules", rules),
                         ("builder", tool), ("payload", parts | rules), ("full", bundle)):
        print(label, sum(map(len, files.values())), len(archive(files)), flush=True)
    with tempfile.TemporaryDirectory(dir=HERE) as tmp:
        work = Path(tmp)
        home = verify.kotlin_home(compiler, work)
        for profile in builder.PINS:
            folder = work / profile
            deploy(bundle, folder, profile)
            restored = {name: (folder / name).read_bytes() for name in builder.FILES}
            if (source == restored) != (profile == "exact"):
                raise RuntimeError("Нарушена точность восстановления")
            check(folder, home, samples)
            print(profile, {name: len(data) for name, data in restored.items()},
                  "Python + Kotlin", len(samples), flush=True)
        invalid = json.loads(rules["feedback_cases.json"])
        invalid["change"][0][-1] = 900
        deploy(bundle | {"feedback_cases.json": json.dumps(invalid).encode()},
               work / "wrong", "behavior", damaged=True)
        key = "Feedback.kt.part"
        deploy(bundle | {key: parts[key].replace(b"limit: Int = 32", b"limit: Int = 31")},
               work / "altered", "exact", damaged=True)
        print("rejected", 2, "outcomes", dict(Counter(x[2].split()[0] for _, x in samples)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", required=True, type=Path)
    experiment(parser.parse_args().compiler)
