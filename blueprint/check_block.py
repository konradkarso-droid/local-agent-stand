"""Verify the assembled formula block and replay isolated observations on JDK 17."""
import argparse
from collections import Counter
import os
from pathlib import Path
import re
import subprocess
import tempfile
import zipfile

from rebuild import HERE, KOTLIN, ROOTS, SEEDS, digest

FIELDS = {"value": 7, "read": 8, "first": 9, "text": 10}


def require(ok, detail):
    if not ok:
        raise RuntimeError(detail)


def run_solver(command, rows):
    with tempfile.TemporaryDirectory() as folder:
        process = subprocess.run(command, cwd=folder, input="\n".join(rows) + "\n",
                                 text=True, capture_output=True, timeout=30)
        status = dict(re.findall(r"(\w+)=(\w+)", process.stdout))
        require("joint" in status, process.stdout + process.stderr)
        questions = [line.split()[1:] for line in process.stdout.splitlines() if line.startswith("ask ")]
        require(len(questions) <= 1, questions)
        outputs = sorted(Path(folder).iterdir())
        if process.returncode:
            require(not outputs and status["decision"] in {"AMBIGUOUS", "EXHAUSTED"}
                    and status["decision"] in process.stderr, process.stdout + process.stderr)
            return status, None, questions[0] if questions else None
        require(not questions and status["decision"] == "UNIQUE"
                and [p.name for p in outputs] == list("0123"), process.stdout)
        return status, tuple(p.read_bytes() for p in outputs), None


def replay(command, guards, grid, reference):
    # The observer holds the grid. A fresh process sees only one original example
    # and the individual fields that its own earlier requests have unlocked.
    oracle = {tuple(row[:7]): row for row in (line.split(" ", 10) for line in grid)}
    require(len(grid) == len(oracle) == 144, "grid")
    cost = Counter()
    fields = Counter()
    extra_formulas = Counter()
    forecasts = 0
    for start in oracle.values():
        rows = [start.copy()]
        for turn in range(16 - len(guards)):
            status, bodies, question = run_solver(command, guards + [" ".join(row) for row in rows])
            forecasts += int(status["forecast"])
            if bodies is not None:
                require(bodies == reference, (start, status))
                cost[turn] += 1
                extra_formulas[len(rows) - 1] += 1
                break
            require(status["decision"] == "AMBIGUOUS", (start, status))
            if not question:
                cost["open"] += 1
                break
            i, field, *alternative = question
            row = rows[int(i)]
            if alternative:
                row = [row[0], alternative[0], *row[2:7], "?", "?", "?", "?"]
                rows.append(row)
            col = FIELDS[field]
            require(row[col] == "?", (question, row))
            row[col] = oracle[tuple(row[:7])][col]
            fields[field] += 1
        else:
            raise RuntimeError("request limit")
    print("extra fields per case", dict(cost), "requested", dict(fields),
          "extra formulas per case", dict(extra_formulas), "forecasts", forecasts)
    require(cost == {0: 70, 1: 24, 2: 50} and fields == {"value": 74, "read": 50}
            and forecasts == 300, (cost, fields, forecasts))

def check(project, sweep=True):
    project = project.resolve(strict=True)
    lib = project / ".stand/Alexander" / ("app" if os.name == "nt" else "lib/app")
    java = Path(os.environ["JAVA_HOME"]) / "bin" / ("java.exe" if os.name == "nt" else "java")
    runtime = [java, "-Xmx384m", "-Dfile.encoding=UTF-8", "-cp"]
    normal = [*runtime, lib / "*"]

    def observe(*args, runner=normal):
        return subprocess.check_output([*runner, HERE / "BlockCheck.java", *args],
                                       text=True, timeout=90).splitlines()

    rows = (HERE / "formula.txt").read_text(encoding="ascii").splitlines()
    require(observe() == rows, "observation changed")
    print(*observe("--verify"), sep="\n")
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        compiler = project / "inputs/compiler.zip"
        require(digest(compiler) == KOTLIN, "Kotlin 1.9.22")
        with zipfile.ZipFile(compiler) as archive:
            archive.extractall(folder)
        home = folder / "kotlinc"
        compile_kt = [java, "-Xmx1g", "-Dfile.encoding=UTF-8", "-cp", home / "lib/*",
                      "org.jetbrains.kotlin.cli.jvm.K2JVMCompiler", "-kotlin-home", home]
        jar = folder / "solver.jar"
        subprocess.run([*compile_kt, project / ROOTS["desktop"] / SEEDS[0], HERE / "Synthesize.kt",
                        HERE / "Traversal.kt", HERE / "FormulaBlock.kt", "-d", jar],
                       cwd=folder, check=True, timeout=180)
        cp = os.pathsep.join(map(str, (jar, home / "lib/kotlin-stdlib.jar")))
        command = [java, "-Xmx128m", "-XX:TieredStopAtLevel=1", "-XX:ActiveProcessorCount=2",
                   "-cp", cp, "com.uroboros.will.forge.FormulaBlockKt"]
        guards = rows[:-1]
        example = rows[-1].split(" ", 10)
        status, original, _ = run_solver(command, rows)
        require(original and status["mirror"] == "false" and status["inverse"] == "LEFT", status)
        require([int(status[k]) for k in ("syntax", "values", "reads", "numeric", "joint")] ==
                [2, 6, 2, 1, 1], status)

        def changed(field, replacement):
            copy = example.copy()
            copy[FIELDS[field]] = replacement
            return " ".join(copy)

        for field, count in zip(FIELDS, (20, 3, 2, 24)):
            status, bodies, question = run_solver(command, guards + [changed(field, "?")])
            require(bodies is None and int(status["joint"]) == count and question == ["0", field], status)
        for i in range(len(guards)):
            status, bodies, _ = run_solver(command, rows[:i] + rows[i + 1:])
            require(bodies is None and int(status["joint"]) == 2, status)
        for extra in [changed("first", "!a"), changed("value", "-47"), changed("text", "wrong")]:
            status, bodies, _ = run_solver(command, rows + [extra])
            require(bodies is None and status["decision"] == "EXHAUSTED", status)
        require(run_solver(command, rows[::-1])[1] == original, "order dependence")

        # Compile the mirror only after both searches are over. This copy and
        # its classes stay in the temporary directory, outside the restored image.
        inverted = guards + [changed("first", "!a")]
        status, mirror, _ = run_solver(command, inverted)
        require(mirror and all(a != b for a, b in zip(original, mirror))
                and status["mirror"] == "true" and status["inverse"] == "RIGHT", status)
        source = (project / "WindowsRules.kt").read_bytes()
        for body, replacement in zip(original, mirror):
            require(source.count(body) == 1, "unexpected assembled body")
            source = source.replace(body, replacement)
        copy = folder / "WindowsRules.kt"
        copy.write_bytes(source)
        alternative = folder / "mirror.jar"
        jars = os.pathsep.join(str(p) for p in sorted(lib.glob("*.jar")))
        subprocess.run([*compile_kt, "-classpath", jars, "-Xfriend-paths=" + str(lib / "alexander.jar"),
                        copy, "-d", alternative], cwd=folder, check=True, timeout=180)
        runner = [*runtime, os.pathsep.join(map(str, (alternative, lib / "*")))]
        require(observe(runner=runner) == inverted, "wrong or unloaded mirror")
        print("mirror", *observe("--verify", runner=runner), sep="\n")
        for image in (normal, runner):
            subprocess.run([*image, HERE / "TermCheck.java"], check=True, timeout=120)
        if sweep:
            replay(command, guards, observe("--sweep"), original)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("--quick", action="store_true", help="Пропустить серию из 144 наблюдений")
    args = parser.parse_args()
    check(args.project, not args.quick)
