"""R18. Время процесса на уже записанных путях. Запускать отдельно от выбора правил."""
import argparse
from collections import Counter
import json
from pathlib import Path
import statistics
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from construction.research import r18


def traces(forge):
    ws = r18.lab.lab.workshop_set(forge)
    refs = r18.lab.lab.references(ws)
    control = tuple(r18.holdout())
    for i, k, m, reverse in r18.holdout(r18.SEED + 1, 8, control):
        result, verdict, _ = r18.lab.attempt(ws, refs, i, k, m, 0, "result", swapped=reverse)
        if verdict != "right":
            raise RuntimeError("Не воспроизведено решение")
        history = result["history"]
        n = len(history[0][0])
        events, states = r18.r15.trace(ws[n], history)
        yield n, events, states


def batch(mode, p06, paths):
    write, first, rest = 0, 0, 0
    work = Counter()
    for n, events, states in paths:
        stream = iter(events)
        start = time.process_time_ns()
        tape = r18.scale.Recorder(mode, 256, n, states[0], p06)
        for _ in events:
            tape.step(stream.__next__)
        end = time.process_time_ns()
        write += end - start
        if tape.base.live != states[-1] or tape.cost["peak"] > 256:
            raise RuntimeError("Нарушена точность или лимит")
        start = time.process_time_ns()
        previous = tape.undo(work)
        middle = time.process_time_ns()
        for _ in range(len(events)-1):
            tape.undo(work)
        end = time.process_time_ns()
        first += middle - start
        rest += end - middle
        if previous != states[-2] or tape.base.live != states[0]:
            raise RuntimeError("Ошибка возврата")
    return dict(write=write, first=first, undo=first + rest, total=write + first + rest)


def run(folder):
    forge = r18.study.load_forge(folder)
    import level_choice
    paths = list(traces(forge))
    modes = ["replay", *r18.scale.FIXED, "age"]
    samples = {mode: [] for mode in modes}
    for mode in modes:
        batch(mode, level_choice, paths)
    # Каждый режим один раз занимает каждую позицию в порядке запуска.
    for offset in range(len(modes)):
        for mode in modes[offset:] + modes[:offset]:
            samples[mode].append(batch(mode, level_choice, paths))
    medians = {m: {k: round(statistics.median(r[k] for r in rows) / 1e6, 2) for k in rows[0]}
               for m, rows in samples.items()}
    return dict(tasks=len(paths), median_cpu_ms=medians, samples_cpu_ns=samples)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--forge", type=Path, required=True)
    print(json.dumps(run(parser.parse_args().forge)))
