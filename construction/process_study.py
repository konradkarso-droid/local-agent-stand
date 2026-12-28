"""Цена уточнения о пройденном условии при сборке программ без циклов."""
import argparse
from collections import Counter
import json
from pathlib import Path
from random import Random
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import process_examples as samples
from construction import nested_demo, nested_study as lab, parts, process, study


def attempt(ws, refs, index, k, m, low, mode, *, swapped=False, budget=20, observer=None):
    n, target = samples.tasks.task(index, k, m, low, -4)
    oracle = samples.reader(index, k, m, low, swapped=swapped)
    seen, held = set(), []

    def read(x, channel):
        fields = {"result", "entered"} if channel == "both" else {channel}
        if channel == "order":
            fields = {"result", "order"}
        if held or any((x, key) in seen for key in fields):
            raise ValueError("Повтор или возврат к поиску после контроля")
        seen.update((x, key) for key in fields)
        return oracle(x, channel)

    def control(x):
        if x in held or any(x == row for row, _ in seen):
            raise ValueError("Повтор в контроле")
        held.append(x)
        return target(*x)

    result = process.solve(ws[n], read, control, low=low, mode=mode, budget=budget, observer=observer)
    verdict = lab.compare(result, index, (k, m, low, -4), refs[index])
    return result, verdict, held


def cases(series, swapped):
    if series not in ("mixed", "unseen"):
        for i, _, (k, m, _, _) in lab.series(series):
            yield i, k, m, swapped
        return
    # Отдельные задания после настройки контроля. Порог квадрата приводим
    # к достижимому значению и при проверке совпадений между сериями.
    def key(i, k, m):
        piece, _ = samples.tasks.SHAPES[i - 1]
        return i, parts.interval(piece, k)[1], m

    seen = {key(i, spec[0], spec[1]) for name in ("fresh", "edges", "demo")
            for i, _, spec in lab.series(name)}
    if series == "unseen":
        seen.update(key(i, k, m) for i, k, m, _ in cases("mixed", False))
    rng = Random(281226 if series == "mixed" else 725031)
    for i in range(1, len(samples.TASKS) + 1):
        orders = [False, True] * 8
        rng.shuffle(orders)
        for reverse in orders:
            while True:
                k, m = rng.randint(1, 100), rng.randint(1, 100)
                item = key(i, k, m)
                if item not in seen:
                    seen.add(item)
                    yield i, k, m, reverse
                    break


def report(ws, refs, series, mode, low=0, swapped=False):
    tally = Counter()
    for i, k, m, reverse in cases(series, swapped):
        result, verdict, held = attempt(ws, refs, i, k, m, low, mode, swapped=reverse)
        history = result["history"][1:]
        tally.update(result["costs"])
        calls = len(history) + len(held)
        tally.update(tasks=1, questions=len(history), controls=len(held), calls=calls)
        tally.update(q[1] for q in history)
        tally[verdict] += 1
        if verdict == "right":
            if calls <= 15:
                tally["including_controls_by15"] += 1
            for limit in (10, 12, 14, 16, 18):
                if len(history) <= limit:
                    tally[f"by{limit}"] += 1
    order = "mixed" if series == "mixed" else "reverse" if swapped else "normal"
    print(json.dumps(dict(series=series, mode=mode, low=low, order=order, **tally)), flush=True)


def demo(ws, refs, out, *, observer=None):
    if out.exists() or out.is_symlink():
        raise FileExistsError(out)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        folder = Path(tmp) / "programs"
        for i, (n, _) in enumerate(samples.TASKS, 1):
            mode = "paired" if observer is None else "either_order"
            result, verdict, held = attempt(ws, refs, i, 42, 30, 0, mode,
                                            observer=observer, swapped=observer is not None and i % 2 == 0)
            if verdict != "right":
                raise ValueError(f"Задание {i} не прошло проверку")
            files = nested_demo.programs(ws[n], result)
            files["observations.json"] = json.dumps(dict(
                history=result["history"], controls=held, costs=result["costs"]), indent=2) + "\n"
            for name, source in files.items():
                path = folder / f"{i:02d}" / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(source, encoding="utf-8", newline="\n")
        if out.exists() or out.is_symlink():
            raise FileExistsError(out)
        folder.rename(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--forge", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    ws = lab.workshop_set(study.load_forge(args.forge))
    refs = lab.references(ws)
    if args.out:
        demo(ws, refs, args.out)
    else:
        for series in ("fresh", "edges"):
            for mode in ("result", "choose", "paired", "either_order"):
                report(ws, refs, series, mode)
            report(ws, refs, series, "result", low=-2)
            report(ws, refs, series, "paired", low=-2)
            report(ws, refs, series, "paired", swapped=True)
            report(ws, refs, series, "either_order", swapped=True)
        for mode in ("result", "either_order"):
            report(ws, refs, "mixed", mode)
