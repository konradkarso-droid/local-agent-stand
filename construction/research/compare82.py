"""Сверка всех ветвей Follow82, включая повторное уточнение."""
import argparse
from collections import Counter
from pathlib import Path


def read(rows):
    stopped = set()
    trials = {}
    for row in rows:
        if row.startswith("{"):
            continue
        if row.startswith("skip "):
            _, key, decision = row.split()
            if decision != "BUDGET" or key in trials or key in stopped:
                raise ValueError(f"Лишняя остановка у {key}")
            stopped.add(key)
            continue
        kind, key, level, x, y, cost, result, price, question = row.split()
        branch = level, x, y
        trace = trials.setdefault(key, {})
        if kind != "reply" or key in stopped or branch in trace or level not in ("1", "2"):
            raise ValueError(f"Неизвестный или повторный ответ у {key}")
        if not (0 < int(cost) <= 43 and 0 < int(price) <= 43):
            raise ValueError(f"Превышение цены у {key}")
        if (result, question == "null") not in {("UNIQUE", True), ("AMBIGUOUS", False)}:
            raise ValueError(f"Ветвь не доведена до вопроса или программы у {key}")
        trace[branch] = (int(cost), result, int(price), question)
    for key, trace in trials.items():
        first = {x for level, x, _ in trace if level == "1"}
        follow = [q for _, result, _, q in trace.values() if result == "AMBIGUOUS"]
        second = {x for level, x, _ in trace if level == "2"}
        groups = Counter((level, x) for level, x, _ in trace)
        if len(first) != 1 or len(follow) > 1 or second != set(follow) or min(groups.values()) < 2:
            raise ValueError(f"Неполная развилка у {key}")
        if any(result != "UNIQUE" for (level, _, _), (_, result, _, _) in trace.items() if level == "2"):
            raise ValueError(f"Нет конечного ответа у {key}")
    return stopped, trials


def verify(old, new):
    stopped, before = old
    left, after = new
    if left or after.keys() != stopped | before.keys():
        raise ValueError("Разные задания или остались остановки")
    for key, trace in before.items():
        if after[key].keys() != trace.keys():
            raise ValueError(f"Заменён вопрос или ответ у {key}")
        for branch, (n, decision, m, q) in trace.items():
            a, result, b, ask = after[key][branch]
            if a > n or b > m or result != decision or ask != q:
                raise ValueError(f"Изменилась ветвь у {key}")
    return Counter((level, outcome) for key in stopped
                   for (level, _, _), (_, outcome, _, _) in after[key].items())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", nargs=2, type=Path)
    args = parser.parse_args()
    previous, current = [read(path.read_text(encoding="utf-8").splitlines()) for path in args.logs]
    if len(previous[0]) != 69 or len(previous[1]) != 30:
        raise ValueError("Неполный исходный журнал")
    print(verify(previous, current))
