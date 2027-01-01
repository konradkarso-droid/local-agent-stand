"""R75–78. Каждую версию сравниваем по тем же заданиям, включая прежние отказы."""
from collections import Counter
from pathlib import Path
import argparse


def read_trace(lines, expected):
    trace = {}
    for line in lines:
        if not line.startswith("case "):
            continue
        _, key, decision, spent = line.split()
        if key in trace or decision not in {"UNIQUE", "AMBIGUOUS", "EXHAUSTED", "BUDGET"}:
            raise ValueError(f"Дубль либо неизвестный исход у {key}")
        if not 0 < int(spent) <= 43:
            raise ValueError(f"Неверная цена у {key}")
        trace[key] = (decision, int(spent))
    if not trace or len(trace) != expected:
        raise ValueError(f"Ожидалось {expected} заданий, получено {len(trace)}")
    return trace


def compare(before, after):
    if before.keys() != after.keys():
        raise ValueError("Разные задания")
    changes = Counter()
    for key, (old, n) in before.items():
        new, m = after[key]
        if old != "BUDGET" and old != new:
            raise ValueError(f"Потерян прежний итог у {key}")
        if old != "BUDGET" and m > n:
            raise ValueError(f"Подорожала прежняя проверка у {key}")
        changes[old, new] += 1
    return changes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("count", type=int)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("versions", nargs="+", type=Path)
    args = parser.parse_args()
    with args.baseline.open(encoding="utf-8") as lines:
        baseline = read_trace(lines, args.count)
    for path in args.versions:
        with path.open(encoding="utf-8") as lines:
            trace = read_trace(lines, args.count)
        print(path.name, "проб", sum(n for _, n in trace.values()), dict(compare(baseline, trace)))


if __name__ == "__main__":
    main()
