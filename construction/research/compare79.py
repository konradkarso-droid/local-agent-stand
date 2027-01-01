"""Сверка R79. При одинаковом числе решений вопрос или черновик может измениться."""
import argparse
from collections import Counter
from pathlib import Path

from construction.research.compare75 import compare, read_trace


def details(lines, count):
    rows = list(lines)
    cases = read_trace(rows, count)
    evidence = {}
    for line in rows:
        kind, key, value = line.rstrip("\n").split(maxsplit=2)
        if kind == "case":
            continue
        required = {"draft": "UNIQUE", "ask": "AMBIGUOUS"}.get(kind)
        if not required or key not in cases or cases[key][0] != required or key in evidence:
            raise ValueError(f"Ошибка свидетельства у {key}")
        evidence[key] = (kind, value)
    for key, (outcome, _) in cases.items():
        if outcome == "UNIQUE" and key not in evidence:
            raise ValueError(f"Нет черновика у {key}")
    return cases, evidence


def verify(previous, current):
    before, old = previous
    after, new = current
    if before.keys() != after.keys():
        raise ValueError("Разные задания")
    missing = sum(before[k][0] != "BUDGET" and after[k][0] == "BUDGET" for k in before)
    questions = [key for key, (kind, _) in old.items() if kind == "ask"]
    lost = sum(key not in new for key in questions)
    different = sum(old[key] != new.get(key) for key in questions)
    if missing or different:
        raise ValueError(f"Утрачено завершённых проверок {missing}, "
                         f"утрачено вопросов {lost}, изменено вместе с утраченными {different}")
    changes = compare(before, after)
    for key, value in old.items():
        if new.get(key) != value:
            raise ValueError(f"Изменён черновик или число сравнений у {key}")
    return dict(changes), Counter(kind for kind, _ in new.values())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("versions", nargs="+", type=Path)
    args = parser.parse_args()
    with args.baseline.open(encoding="utf-8") as lines:
        previous = details(lines, 28924)
    for path in args.versions:
        with path.open(encoding="utf-8") as lines:
            current = details(lines, 28924)
        changes, evidence = verify(previous, current)
        print(path.name, sum(n for _, n in current[0].values()), changes, dict(evidence))


if __name__ == "__main__":
    main()
