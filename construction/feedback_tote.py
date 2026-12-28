"""Дополнительная сверка Kotlin-контроллера с закреплённым ToteEngine."""
import argparse
from collections import Counter
import os
from pathlib import Path
from random import Random
import subprocess
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import feedback_examples as examples
import forge_setup


def compile_probe(repo, compiler, folder):
    if forge_setup.digest(compiler) != forge_setup.KOTLIN_SHA:
        raise ValueError("Нужен проверенный compiler.zip")
    with zipfile.ZipFile(compiler) as archive:
        archive.extractall(folder)
    home = folder / "kotlinc"
    lib = home / "lib"

    def source(name):
        key = forge_setup.REVISION + ":app/src/main/java/com/uroboros/" + name + ".kt"
        return subprocess.check_output(["git", "-C", repo, "show", key]).decode("utf-8")

    for name in ("will/ToteEngine", "will/EnergyBudget", "will/PendingQuerySource",
                 "safety/SafetyZoneSource", "will/QueryUrgencyClassifier", "util/ImperativeForm"):
        (folder / (name.split("/")[-1] + ".kt")).write_text(source(name), encoding="utf-8")
    # Только перечисление зон. На стенде нет Android-датчиков и внешних запросов.
    watchdog = source("safety/DeviceSafetyWatchdog")
    start = watchdog.index("enum class SafetyZone {")
    end = watchdog.index("\n}", start) + 2
    (folder / "Zone.kt").write_text("package com.uroboros.safety\n" + watchdog[start:end], encoding="utf-8")
    (folder / "Unused.kt").write_text(
        'package com.uroboros.memory\nobject RiskTrigger {\n'
        '    fun textSimilarity(a: String, b: String): Double = error("Unexpected query")\n}\n',
        encoding="utf-8")
    jar = folder / "probe.jar"
    cp = lib / "kotlinx-coroutines-core-jvm.jar"
    subprocess.run(["java", "-Xmx1g", "-Dfile.encoding=UTF-8", "-cp", lib / "*",
                    "org.jetbrains.kotlin.cli.jvm.K2JVMCompiler", "-kotlin-home", home,
                    "-cp", cp, "-nowarn", *sorted(folder.glob("*.kt")),
                    HERE / "Feedback.kt", HERE / "ToteFeedback.kt", "-d", jar],
                   check=True, timeout=180)
    return ["java", "-Xmx256m", "-cp", os.pathsep.join(map(str, (jar, lib / "kotlin-stdlib.jar", cp))),
            "ToteFeedbackKt"]


def rows():
    for seed, close in ((581, False), (873, True)):
        for n in (4, 8, 16):
            for index, (jobs, groups, arcs) in enumerate(examples.cases(n, seed+n, 16, close=close)):
                rng = Random(4839+100*n+index)
                # Пропускаем те же полные входы, что в feedback_study.
                size = sum(len(job[0]) for job in jobs)
                for _ in range(32*size):
                    rng.randint(-100, 100)
                # Порядок корней у конструктора задаётся первым входом.
                ports, _ = examples.model((jobs, groups, arcs))
                order = list(dict.fromkeys(ports[i] for i in range(size)))
                wire = ";".join(",".join(map(str, (i, j, *rule, t))) for i, j, rule, t in arcs)
                for _ in range(128):
                    values = {i: rng.randint(48, 52) for i in order}
                    base = tuple(values[i] for i in range(len(groups)))
                    states = [base]
                    for _ in range(32):
                        current = states[-1]
                        after = tuple(b + sum(d for i, j, (k, m, d), t in arcs
                                              if t == p and current[i] >= k and current[j] >= m)
                                      for p, b in enumerate(base))
                        states.append(after)
                        if after in states[:-1]:
                            break
                    yield ",".join(map(str, base)) + "|" + wire, examples.summary(states)


def verify(repo, compiler):
    with tempfile.TemporaryDirectory() as tmp:
        command = compile_probe(repo, compiler, Path(tmp))
        data = list(rows())
        answer = subprocess.check_output(command, input="".join(x+"\n" for x, _ in data),
                                         timeout=120, text=True)
        if answer.splitlines() != [y for _, y in data]:
            raise ValueError("Расхождение с TOTE")
        print(Counter(y.split()[0] for _, y in data))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mobile", type=Path, required=True)
    parser.add_argument("--compiler", type=Path, required=True)
    args = parser.parse_args()
    verify(args.mobile, args.compiler)
