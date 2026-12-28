"""После --build. Проверить готовые функции и повторить опыты с пропусками."""
import argparse
from collections import Counter
import os
from pathlib import Path
import re
import subprocess
import tempfile
import zipfile

from rebuild import HERE, KOTLIN, ROOTS, SEEDS, digest


def experiments(command, rows, compact, observe):
    def probe(table, *, evidence=None):
        trial = table + ([observation] if evidence is None else evidence)
        with tempfile.TemporaryDirectory() as folder:
            p = subprocess.run(command, cwd=folder, input="\n".join(trial) + "\n",
                               text=True, capture_output=True, timeout=30)
            counts = [int(x) for x in re.findall(r"remaining=(\d+)", p.stdout)]
            if len(counts) != 9:
                raise RuntimeError(p.stderr)
            # Keep the original three forward and three left-hand tests as the baseline.
            previous = counts[:6]
            before = "none" if 0 in previous else "multiple" if max(previous) > 1 else "single"
            out = Path(folder)
            if p.returncode:
                if any(out.iterdir()) or not re.search(r"\b(?:EXHAUSTED|AMBIGUOUS)\b", p.stderr):
                    raise RuntimeError(p.stderr)
                return before, None, p.stdout
            return before, tuple((out / str(i)).read_bytes() for i in range(2)), p.stdout

    def verify(ok, message):
        if not ok:
            raise RuntimeError(message)

    verify(len(rows) == 18 and len(compact) == 4, "unexpected dataset")
    observation = compact[-1]
    compact = compact[:-1]
    _, bare, log = probe(compact, evidence=[])
    verify(bare is None and "outputs=8 traces=8 decision=AMBIGUOUS" in log, log)
    query = next(line.split()[1:] for line in log.splitlines() if line.startswith("ask "))
    verify(observe("--presence", *query) == [observation], "capture changed")
    result_only = observation.rsplit(" ", 1)[0]
    bit_only = observation.rsplit(" ", 2)[0] + " ? !a"
    _, partial, log = probe(compact, evidence=[result_only])
    verify(partial is None and "outputs=3 traces=3 decision=AMBIGUOUS" in log, log)
    baseline, reference, log = probe(rows)
    verify(baseline == "single" and reference is not None, "reference")
    verify("walk=TREE inverse=LEFT" in log, log)
    verify(probe(compact)[:2] == ("multiple", reference), "three examples and a trace")
    _, minimal, log = probe(compact, evidence=[bit_only])
    verify(minimal == reference and "outputs=8 traces=1" in log, log)
    verify(probe(compact, evidence=[result_only + " +a"])[1] is None, "positive bit is ambiguous")
    # Counterfactual traces must change the implementation, not just a label.
    for trace, direction in (("ab", "RIGHT"), ("abcd", "COMPARE")):
        _, alternative, log = probe(compact, evidence=[result_only + " " + trace])
        verify("inverse=" + direction in log and alternative is not None and
               reference[0] == alternative[0] and reference[1] != alternative[1], log)
    verify(probe(compact, evidence=[result_only + " ac"])[1] is None, "impossible trace")
    verify(probe(compact, evidence=[observation, result_only + " ab"])[1] is None, "inconsistent traces")
    grid = observe("--sweep", *query[1:])
    verify(len(set(grid)) == 27, "expected 27 balanced expressions")
    ties, bits = Counter(), Counter()
    for row in grid:
        _, answer, log = probe(compact, evidence=[row])
        verify(answer == reference or (answer is None and "decision=AMBIGUOUS" in log), log)
        ties[int(re.search(r"traces=(\d+)", log)[1])] += 1
        prefix, _, trace = row.rsplit(" ", 2)
        one = prefix + (" ? +a" if "a" in trace else " ? !a")
        _, answer, log = probe(compact, evidence=[one])
        verify(answer == reference or (answer is None and "decision=AMBIGUOUS" in log), log)
        bits[int(re.search(r"traces=(\d+)", log)[1])] += 1
    verify(ties == {1: 27} and bits == {5: 12, 1: 15}, "grid results changed")
    print("traversal: 8 -> 3 -> 1, grid survivors, full", dict(ties), "one bit only", dict(bits))
    verify(probe(rows[::-1])[1] == reference, "row order")
    for i in range(3):
        verify(probe(compact[:i] + compact[i + 1:])[1] is None, "missing tag")

    for mode in ("drop", "flip"):
        before, after = Counter(), Counter()
        for i, row in enumerate(rows):
            altered = [] if mode == "drop" else [row[:-1] + str(1 - int(row[-1]))]
            status, result, _ = probe(rows[:i] + altered + rows[i + 1:])
            before[status] += 1
            after["stopped" if result is None else "same" if result == reference else "different"] += 1
        print(mode, dict(before), dict(after))
        if mode == "drop":
            verify(before == {"single": 13, "multiple": 5} and after == {"same": 18}, mode)
        else:
            verify(before == {"single": 3, "multiple": 2, "none": 13} and after == {"stopped": 18}, mode)

    # Swapping both channels passes arithmetic agreement. The separate probe
    # catches this substitution, unless the same permutation also changes its tags.
    swapped = [row[0].translate(str.maketrans("01", "10")) + row[1:] for row in rows]
    verify(probe(swapped)[1] is None, "independent observation ignored")
    without_value = probe(swapped, evidence=[bit_only])[1]
    verify(without_value is not None and without_value != reference, "lost external anchor")
    fields = observation.split()
    fields[1] = fields[1].translate(str.maketrans("01", "10"))
    other = probe(swapped, evidence=[" ".join(fields)])[1]
    verify(other is not None and all(a != b for a, b in zip(other, reference)), "swapped tags")
    print("swapped tags stopped by separate probe; coordinated swap still requires external check")


def check(project):
    project = project.resolve(strict=True)
    package = project / ".stand/Alexander"
    lib = package / ("app" if os.name == "nt" else "lib/app")
    java = Path(os.environ["JAVA_HOME"]) / "bin" / ("java.exe" if os.name == "nt" else "java")
    runner = [java, "-Xmx384m", "-cp", lib / "*", HERE / "TermCheck.java"]
    subprocess.run(runner, check=True, timeout=120)

    def observe(*args):
        return subprocess.check_output([*runner, *args], text=True, timeout=60).splitlines()

    samples = observe("--sample")
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        compiler = project / "inputs/compiler.zip"
        if digest(compiler) != KOTLIN:
            raise ValueError("Kotlin 1.9.22")
        with zipfile.ZipFile(compiler) as archive:
            archive.extractall(folder)
        home = folder / "kotlinc"
        jar = folder / "search.jar"
        subprocess.run([java, "-Xmx1g", "-cp", home / "lib/*", "org.jetbrains.kotlin.cli.jvm.K2JVMCompiler",
                        "-kotlin-home", home, "-nowarn", project / ROOTS["desktop"] / SEEDS[0],
                        HERE / "Synthesize.kt", HERE / "Traversal.kt", "-d", jar],
                       cwd=folder, check=True, timeout=180)
        cp = os.pathsep.join((str(jar), str(home / "lib/kotlin-stdlib.jar")))
        experiments([java, "-Xmx128m", "-cp", cp, "com.uroboros.will.forge.SynthesizeKt"],
                    samples, (HERE / "term.txt").read_text(encoding="ascii").splitlines(), observe)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    check(parser.parse_args().project)
