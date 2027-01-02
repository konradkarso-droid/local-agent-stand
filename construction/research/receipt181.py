"""Драйвер R181. Происхождение объявляет испытатель до чтения ответа."""
import subprocess
import sys


def select_route(source, mode, goal, revision, code, used, held):
    def scope(x):
        return source.Scope(goal, revision, (code, x))

    graph = {"given": (), "copy": ("given",), "mirror": ("copy",), "reference": (), "sameMistake": ()}
    originals = [source.Trace(scope(x), "given", f"open-{x}") for x in used]
    copies = {
        "first": ["mirror"],
        "copy": ["mirror"],
        "both": ["mirror", "reference"],
        "absent": [],
        "common": ["sameMistake"],
    }[mode]
    available = [source.Trace(scope(held), name, f"held-{name}") for name in copies]
    if mode == "first":  # Сравнение без проверки происхождения.
        return available[0].source
    selected = source.select(scope(held), originals, available, graph)
    return selected.source if selected is not None else "none"


def replay(source, classpath):
    command = ["java", "-Xmx480m", "-cp", classpath, "com.uroboros.will.forge.Receipt181Kt"]
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          text=True, encoding="utf-8") as jvm:
        try:
            for line in jvm.stdout:
                if not line.startswith("SELECT\t"):
                    print(line, end="")
                    continue
                _, mode, goal, revision, code, used, held = line.rstrip("\n").split("\t")
                channel = select_route(source, mode, goal, revision, code, list(map(int, used.split(","))), int(held))
                print(channel, file=jvm.stdin, flush=True)
        finally:
            jvm.stdin.close()
        if jvm.wait():
            raise SystemExit("R181 failed")


if __name__ == "__main__":
    import os
    from construction.research.origins47 import load
    source_check = load(os.environ["R47_DESKTOP"])
    replay(source_check, sys.argv[1])
