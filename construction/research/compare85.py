"""R85–87. Сверка F11 и всех развилок разговора до отдельного контроля."""
import argparse
from collections import Counter
from pathlib import Path

from construction.research.compare79 import details, verify


def searches(lines, count=42132):
    # При невозможном ответе на нуле не остаётся даже окончаний.
    # Только такие отказы допускают нулевую цену в этом опыте.
    empty = {}
    paid = []
    for line in lines:
        if line.startswith("case ") and line.rstrip().endswith(" EXHAUSTED 0"):
            _, key, decision, price = line.split()
            if key in empty:
                raise ValueError(f"Дубль у {key}")
            empty[key] = (decision, int(price))
        else:
            paid.append(line)
    cases, evidence = details(paid, count - len(empty))
    if cases.keys() & empty.keys():
        raise ValueError("Для одного задания есть два исхода")
    return cases | empty, evidence


def dialogues(lines, count=876):
    result = {}
    for line in lines:
        kind, key, steps, spent, *draft = line.rstrip().split(maxsplit=4)
        if key in result:
            raise ValueError(f"Повтор диалога {key}")
        if kind == "stop" and steps == "BUDGET" and not draft:
            result[key] = None
        elif kind == "done" and steps in {"0", "1", "2"} and draft:
            if not 0 < int(spent) <= 43 * (int(steps) + 1):
                raise ValueError(f"Неверная цена диалога {key}")
            result[key] = (int(steps), int(spent), draft[0])
        else:
            raise ValueError(f"Неверная строка диалога {key}")
    if len(result) != count:
        raise ValueError("Неполный журнал")
    return result


def compare_dialogues(before, after):
    if before.keys() != after.keys():
        raise ValueError("Разные задания")
    counts = Counter()
    for key, result in after.items():
        if result is None:
            raise ValueError(f"Осталась остановка у {key}")
        steps, cost, code = result
        if before[key] is not None:
            old_steps, old_cost, old_code = before[key]
            if steps != old_steps or code != old_code or cost > old_cost:
                raise ValueError(f"Изменилась завершённая ветвь у {key}")
        counts[steps] += 1
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    folder = parser.parse_args().directory

    def trace(name, read):
        with (folder / f"{name}.txt").open(encoding="utf-8") as lines:
            return read(lines)

    old, new = (trace(f"sweep-{v}", searches) for v in ("old", "new"))
    changes, evidence = verify(old, new)
    for version in (old, new):
        print(Counter(d for d, _ in version[0].values()), sum(n for _, n in version[0].values()))
    print(changes, evidence)
    if any(d == "BUDGET" for d, _ in new[0].values()):
        raise ValueError("Остались остановки F11")
    before, after = (trace(f"dialogue-{v}", dialogues) for v in ("old", "new"))
    print("stopped", sum(item is None for item in before.values()))
    print("questions", compare_dialogues(before, after))


if __name__ == "__main__":
    main()
