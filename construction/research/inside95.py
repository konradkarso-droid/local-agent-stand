"""R95. Что видно внутри связки при тех же открытых входах."""
import argparse
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from construction.research.reversible_steps import decode, encode


@dataclass(frozen=True)
class Branch:
    mask: int


def partition(traces, column):
    groups = {}
    for i, trace in enumerate(traces):
        value = trace[column]
        groups[value] = groups.get(value, 0) | (1 << i)
    return groups


def rollback(before, groups):
    """Каждая доска живёт внутри одного разговора с фиксированным каталогом."""
    seen = 0
    size = 0
    for kept in groups.values():
        if not kept or seen & kept or kept & ~before:
            raise ValueError("Разбиение теряет соответствие с путями")
        seen |= kept
        frame, _ = encode(b"L", 0, {0: before ^ kept})
        kind, removed = decode(frame, 0, [Branch(before)])
        lost = removed.get(0, 0)
        if kind != b"L" or lost & kept or (kept | lost) != before:
            raise ValueError("При откате изменился состав путей")
        size += len(frame)
    if seen != before:
        raise ValueError("Неполный набор ответов")
    return size


def observe(traces):
    if len(traces) < 2:
        raise ValueError("Нет альтернатив")
    width = len(traces[0])
    if not width or width % 4 or any(len(row) != width for row in traces):
        raise ValueError("Оборванный пример")
    positions = [partition(traces, i) for i in range(width)]
    if any(len(group) != 1 for group in positions[3::4]):
        raise ValueError("На открытом входе уже различается выход")
    result = Counter(total=1)
    for offset, name in enumerate(("first", "second", "beforeClamp")):
        result[name] += any(len(g) > 1 for g in positions[offset::4])
        result[name + ".single"] += any(len(g) == len(traces) for g in positions[offset::4])
    # Исход R94 и реальный ответ недоступны выбору.
    def worst(group):
        return max(mask.bit_count() for mask in group.values())
    chosen = min(positions, key=worst)
    if len(chosen) > 1:
        result["split"] = 1
        result["single"] = int(worst(chosen) == 1)
        result["bytes"] = rollback((1 << len(traces)) - 1, chosen)
        result["undo"] = len(chosen)
    return result


def summarize(lines, expected):
    counts = {key: Counter() for key in ("equal", "different")}
    for line in lines:
        if not line.startswith("inside "):
            continue
        _, _, label, *paths = line.split()
        report = observe([tuple(map(int, path.split(","))) for path in paths])
        if label not in counts:
            raise ValueError("Нет результата независимой сверки R94")
        counts[label].update(report)
    if sum(c["total"] for c in counts.values()) != expected:
        raise ValueError("Число ветвей не совпало")
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", nargs=3, type=Path)
    args = parser.parse_args()
    totals = {"equal": Counter(), "different": Counter()}
    for path, number in zip(args.logs, (52, 32, 11)):
        with path.open(encoding="utf-8") as lines:
            for label, stats in summarize(lines, number).items():
                totals[label].update(stats)
                print(path.name, label, dict(stats))
    for label, stats in totals.items():
        print("all", label, dict(stats))
