"""Что происходит, если постановка задачи допускает неизвестное условие."""
from collections import Counter, defaultdict
from itertools import combinations, permutations
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from construction import engine, examples, study

# При том же бюджете проверяем ноль и равенство, два порядка и оба знака.
BOUNDARIES = ((0, 0, 0, 0), (-100, -90, -80, -70), (100, 90, 80, 70))


def guards(n):
    for i in range(n):
        yield "zero", lambda x, i=i: x[i] == 0
        yield "threshold", lambda x, i=i: x[i] >= 50
        yield "rare", lambda x, i=i: x[i] == 42
    for i, j in combinations(range(n), 2):
        yield "equal", lambda x, i=i, j=j: x[i] == x[j]
    for i, j in permutations(range(n), 2):
        yield "order", lambda x, i=i, j=j: x[i] > x[j]


def unseen(workshop, formula, control):
    # Рассматриваем каждое из 201 возможного значений, а не только 42.
    # Если надбавка ни разу не срабатывает на пути исходной задачи,
    # весь диалог и результат неизменны. Остальные случаи не оцениваем.
    n = workshop.size
    opening = (11, 13, 17, 19)[:n]
    checks = [(x[:n], formula(*x[:n])) for x in control]
    result = workshop.build([(opening, formula(*opening))], lambda x: formula(*x), lambda: checks)
    if result["status"] != "candidate":
        raise ValueError("Не решена исходная задача")
    path = [opening, *result["questions"], *(x for x, _ in checks)]
    return sum(201 - len(set(column)) for column in zip(*path, strict=True))


def run(forge):
    workshops = {n: engine.Constructor(forge, n) for n in (3, 4)}
    for label, control in (("ordinary", study.HELD), ("boundaries", BOUNDARIES)):
        stats = defaultdict(Counter)
        blind = Counter()
        for n, formula in examples.TASKS:
            opening = (11, 13, 17, 19)[:n]
            blind.update(cases=n * 201, missed_at_least=unseen(workshops[n], formula, control))
            for group, guard in guards(n):
                # Скрытая надбавка в одну единицу. Все такие функции вне
                # выбранного класса многочленов. Любая выдача ошибочна.
                def answer(x):
                    return formula(*x) + int(guard(x))

                def held():
                    return [(x[:n], answer(x[:n])) for x in control]

                result = workshops[n].build([(opening, answer(opening))], answer, held)
                status = result["status"]
                stats[group]["cases"] += 1
                stats[group]["false_pass" if status == "candidate" else status] += 1
        print(json.dumps({label: stats, "single_value": blind}), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--forge", type=Path, required=True)
    run(study.load_forge(parser.parse_args().forge))
