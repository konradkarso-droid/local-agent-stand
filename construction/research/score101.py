"""Итог воспроизводимой серии R97–102 с реальными средствами agent-mobile."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path

from construction.research.monitor100 import frontier, missing, validate
from construction.research.recovery97 import archive, baseline, exact, measure, plan, varying


def load(path, count, new):
    entries = []
    ids = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.startswith("inside "):
            continue
        _, key, label, *paths = line.split()
        if label not in ("different", "equal"):
            raise ValueError("Нет сверки")
        if new and (key in ids or label != "different" or len(key.split("/")) != 4
                    or key.split("/")[2] != "0"):
            raise ValueError("Пропуск, повтор или другая начальная строка")
        ids.add(key)
        rows = tuple(tuple(map(int, s.split(","))) for s in paths)
        entries.append((key, label, rows))
    if len(entries) != count:
        raise ValueError(f"{path.name} содержит {len(entries)} запросов вместо {count}")
    return entries


def evaluate(rows, key, stats):
    from code_gap_map import split
    from task_scale import pack

    stats["baseline"].update(baseline(rows, split))
    targets = varying(rows)
    stats["total"].update(dict(paths=len(rows), gaps=len(targets),
                               worlds=len(rows) * len(targets), empty=int(not targets)))
    for policy in ("none", "local", "cuts", "joint"):
        stats["prefix." + policy].update(frontier(rows, policy))
    if not targets:
        return
    for kind in ("cut", "link", "any"):
        stats["stored." + kind].update(archive(rows, targets, kind, pack))
    for pos in targets:
        upper = exact(rows, pos)
        stats["exact"].update(upper)
        scores = {}
        for mode, schedule in (("cut", ("cut", "cut")), ("link", ("link", "link")),
                               ("forward", ("cut", "link")), ("back", ("link", "cut")),
                               ("one", ("any",)), ("joint", ("any", "any"))):
            tree = plan(rows, pos, schedule)
            scores[mode] = item = measure(rows, pos, tree)
            stats[mode].update(item)
            if item["ok"] > upper["ok"]:
                raise ValueError("Превышена граница наблюдения")
        for mode, item in scores.items():
            if item["ok"] > scores["joint"]["ok"]:
                raise ValueError("Потерян прежний план")
            stats["gains"][mode] += scores["joint"]["full"] - item["full"]
        for i, (guess, truth, reads) in enumerate(missing(rows, pos)):
            stats["omit"]["reads"] += reads
            outcome = "open" if guess is None else "right" if guess == truth else "wrong"
            stats["omit"][outcome] += 1
            if outcome == "wrong" and not reads:
                stats["omit"]["wrong_without_read"] += 1
            for mode in ("control", "changed", "copy", "unknown", "stale", "missing"):
                verdict = validate(key + (pos, i), guess, truth, mode)
                stats["gate." + mode][verdict] += 1
                if mode == "control":
                    if verdict != {"open": "open", "right": "match", "wrong": "conflict"}[outcome]:
                        raise ValueError("Ошибка внешней проверки")
                elif verdict not in ("invalid", "blocked", "open"):
                    raise ValueError("Испорченная проверка прошла")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", nargs=7, type=Path)
    parser.add_argument("--gates", required=True, type=Path)
    args = parser.parse_args()
    reports = defaultdict(lambda: defaultdict(Counter))
    for index, (path, count) in enumerate(zip(args.logs, (52, 32, 11, 113, 98, 54, 111))):
        entries = load(path, count, index >= 3)
        for j, (key, label, rows) in enumerate(entries):
            group = label if index < 3 else ("96" if index == 3 else str(97 + index))
            evaluate(rows, (index, j, key), reports[group])
    for seed in ("101", "102", "103"):
        for name, result in reports[seed].items():
            reports["fresh"][name].update(result)
    for group, stats in reports.items():
        for name, values in stats.items():
            print(group, name, dict(values))
    gates = Counter()
    for name, values in reports["fresh"].items():
        if name.startswith("gate."):
            gates.update(values)
    args.gates.write_text("".join(f"{k} {v}\n" for k, v in sorted(gates.items())), encoding="utf-8")


if __name__ == "__main__":
    main()
