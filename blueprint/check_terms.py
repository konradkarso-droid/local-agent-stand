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


def experiments(command, rows, compact):
    def probe(table):
        with tempfile.TemporaryDirectory() as folder:
            p = subprocess.run(command, cwd=folder, input="\n".join(table) + "\n",
                               text=True, capture_output=True, timeout=30)
            counts = [int(x) for x in re.findall(r"remaining=(\d+)", p.stdout)]
            if len(counts) != 6:
                raise RuntimeError(p.stderr)
            before = "none" if 0 in counts else "multiple" if max(counts) > 1 else "single"
            out = Path(folder)
            if p.returncode:
                if any(out.iterdir()) or not re.search(r"\b(?:EXHAUSTED|AMBIGUOUS)\b", p.stderr):
                    raise RuntimeError(p.stderr)
                return before, None
            return before, tuple((out / str(i)).read_bytes() for i in range(2))

    def verify(ok, message):
        if not ok:
            raise RuntimeError(message)

    verify(len(rows) == 18 and len(compact) == 3, "unexpected dataset")
    baseline, reference = probe(rows)
    verify(baseline == "single" and reference is not None, "reference")
    verify(probe(compact) == ("multiple", reference), "three examples")
    verify(probe(rows[::-1])[1] == reference, "row order")
    for i in range(3):
        verify(probe(compact[:i] + compact[i + 1:])[1] is None, "missing tag")

    for mode in ("drop", "flip"):
        before, after = Counter(), Counter()
        for i, row in enumerate(rows):
            altered = [] if mode == "drop" else [row[:-1] + str(1 - int(row[-1]))]
            status, result = probe(rows[:i] + altered + rows[i + 1:])
            before[status] += 1
            after["stopped" if result is None else "same" if result == reference else "different"] += 1
        print(mode, dict(before), dict(after))
        if mode == "drop":
            verify(before == {"single": 13, "multiple": 5} and after == {"same": 18}, mode)
        else:
            verify(before == {"single": 3, "multiple": 2, "none": 13} and after == {"stopped": 18}, mode)

    # A shared permutation of the two channels can pass their agreement test.
    # This run only compares emitted text. Nothing produced here gets executed.
    swapped = [row[0].translate(str.maketrans("01", "10")) + row[1:] for row in rows]
    other = probe(swapped)[1]
    verify(other is not None and all(a != b for a, b in zip(other, reference)), "swapped tags")
    print("changed labels: both methods changed, external check required")


def check(project):
    project = project.resolve(strict=True)
    package = project / ".stand/Alexander"
    lib = package / ("app" if os.name == "nt" else "lib/app")
    java = Path(os.environ["JAVA_HOME"]) / "bin" / ("java.exe" if os.name == "nt" else "java")
    runner = [java, "-Xmx384m", "-cp", lib / "*", HERE / "TermCheck.java"]
    subprocess.run(runner, check=True, timeout=120)
    samples = subprocess.check_output([*runner, "--sample"], text=True, timeout=60).splitlines()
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
                        HERE / "Synthesize.kt", "-d", jar], cwd=folder, check=True, timeout=180)
        cp = os.pathsep.join((str(jar), str(home / "lib/kotlin-stdlib.jar")))
        experiments([java, "-Xmx128m", "-cp", cp, "com.uroboros.will.forge.SynthesizeKt"],
                    samples, (HERE / "term.txt").read_text(encoding="ascii").splitlines())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    check(parser.parse_args().project)
