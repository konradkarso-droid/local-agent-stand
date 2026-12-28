"""Испытание конструктора с одной скрытой поправкой. Истину знает только проверяющий."""
import argparse
from collections import Counter
import csv
from itertools import combinations, permutations, product
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from construction import branches, engine, examples, exceptions, study

# Одна и та же строка для всех задач серии, без указания переменной или операции.
TEXT = "В ведомости встречаются позиции 7, 42, 61 и 73."
NOISE = "В ведомости встречаются позиции 7, 43, 61 и 73."
MODES = ("queue", "coverage", "curious", "hybrid")


def checks(n, guess, used):
    """После остановки собираем новые входы. Меняются также посторонние величины."""
    if guess is None:
        return [row[:n] for row in study.HELD]
    rows = []
    for side in (-1, 0, 1):
        for seed in range(17):
            x = [71 - 7 * i - seed for i in range(n)]
            if guess.kind in ("order", "equal"):
                x[guess.other] = -12
                x[guess.i] = -12 + side
            else:
                x[guess.i] = max(-100, min(100, guess.other + side))
            row = tuple(x)
            if row not in used and row not in rows:
                rows.append(row)
                break
    return rows


def baseline(n):
    """Имена для сверки соответствуют исходному порядку exceptions.guards."""
    for i in range(n):
        yield ("value", i, 0)
        yield ("threshold", i, 50)
        yield ("value", i, 42)
    for i, j in combinations(range(n), 2):
        yield ("equal", i, j)
    for i, j in permutations(range(n), 2):
        yield ("order", i, j)


def cases(series):
    for index, (n, target) in enumerate(examples.TASKS, 1):
        if series == "plain":
            yield index, "plain", None, 0, lambda x: False
        elif series == "previous":
            for (name, predicate), expected in zip(exceptions.guards(n), baseline(n), strict=True):
                yield index, name, expected, 1, predicate
        elif index in (7, 16):
            for i in range(n):
                if series == "thresholds":
                    for k in range(-99, 100):
                        yield index, "threshold", ("threshold", i, k), -3, lambda x, i=i, k=k: x[i] >= k
                elif series == "isolated":
                    for k in range(-100, 101):
                        yield index, "value", ("value", i, k), 4, lambda x, i=i, k=k: x[i] == k


class Evaluator:
    def __init__(self, forge):
        self.workshops = {n: branches.Workshop(forge, n) for n in (3, 4)}
        self.reference = {}
        # Независимо находим ключ базовой формулы по значениям на сетке.
        for n, w in self.workshops.items():
            grid = tuple(product((-1, 0, 1), repeat=n))
            table = {tuple(forge.value(t, x) for x in grid): engine.signature(t) for t in w.trees}
            if len(table) != len(w.trees):
                raise ValueError("Не различены формулы")
            for i, (size, task) in enumerate(examples.TASKS, 1):
                if n == size:
                    self.reference[i] = table[tuple(task(*x) for x in grid)]

    def attempt(self, case, revision, archived=None, **options):
        index, name, expected, delta, predicate = case
        n, target = examples.TASKS[index - 1]
        opening = (11, 13, 17, 19)[:n]
        history, held = [], []

        def observed(x):
            return target(*x) + delta * int(predicate(x))

        def ask(x):
            if held or x in history or x == opening:
                raise ValueError("Чтение после контроля или повтор")
            history.append(x)
            return observed(x)

        def control(guess, used):
            if tuple(x for x in used if x == opening or x in history) != (opening, *history) or held:
                raise ValueError("Изменилась история")
            held.extend(checks(n, guess, used))
            return [(x, observed(x)) for x in held]

        # Отдельная серия имитирует заполненный журнал именно этой версии.
        # В нём нет контрольных строк, функции чтения и указания на исключение.
        archive = None
        if archived:
            source = observed if archived == "current" else lambda x: target(*x)
            rows = {k: source((k,) * n) for k in range(-100, 101)}
            archive = branches.Archive("old/v1" if archived == "old" else revision, rows)
        result = self.workshops[n].build((opening, observed(opening)), ask, control,
                                         archive=archive, revision=revision, **options)
        if result["questions"] != history or len(history) + len(held) > 15:
            raise ValueError("Превышен бюджет")
        status = result["status"]
        if status == "candidate":
            g = result["guard"]
            actual = (g.kind, g.i, g.other) if g else None
            good = (result["change"] == delta and expected == actual
                    and engine.signature(result["tree"]) == self.reference[index])
            status = "right" if good else "wrong"
        return status, result, held

    def run(self, series, mode, description, log, **options):
        total, groups = Counter(), {}
        branches.profiles.cache_clear()
        for w in self.workshops.values():
            w.hits.cache_clear()
            w.nearby.cache_clear()
            w.forecasts = w.formula_forecasts = 0
        for number, case in enumerate(cases(series), 1):
            index, name, expected, delta, predicate = case
            status, result, held = self.attempt(case, f"{series}/{number}/v2", policy=mode, **options)
            count = len(result["questions"])
            for counter in (total, groups.setdefault(name, Counter())):
                counter.update(cases=1, questions=count, controls=len(held),
                               reused=len(result["reused"]), overlap=result["overlap"],
                               prepared=201 if options.get("archived") else 0)
                counter[status] += 1
            if log:
                g = result.get("guard")
                log.writerow([series, mode, description, index, name, str(expected), delta, status,
                              count, json.dumps(result["questions"]), result["remaining"],
                              g.expression() if g else "", result.get("change", ""), json.dumps(held),
                              len(result["reused"]), result["overlap"]])
        cost = dict(formulas=sum(w.formula_forecasts for w in self.workshops.values()),
                    guards=sum(w.forecasts for w in self.workshops.values()),
                    plans=branches.profiles.cache_info().misses)
        print(json.dumps(dict(series=series, policy=mode, data=description, total=total,
                              groups=groups, predictions=cost)), flush=True)


def experiment(forge, log):
    ev = Evaluator(forge)
    prep = [w.pair for w in ev.workshops.values()]
    print(json.dumps(dict(preparation=sum(p.forecasts for p in prep),
                          comparisons=sum(p.comparisons for p in prep))), flush=True)
    for mode in MODES:
        ev.run("previous", mode, "open", log)
        ev.run("thresholds", mode, "open", log)
    for series in ("previous", "plain", "isolated"):
        if series != "previous":
            ev.run(series, "hybrid", "open", log)
        ev.run(series, "hybrid", "mentioned", log, hints=branches.mentions(TEXT))
        ev.run(series, "hybrid", "archive", log, archived="current")
        if series == "previous":
            ev.run(series, "hybrid", "noise", log, hints=branches.mentions(NOISE))
            ev.run(series, "hybrid", "old", log, archived="old")
            ev.run(series, "hybrid", "mislabeled", log, archived="mislabeled")
        if series != "isolated":
            # На обычных задачах контракт верен. Для 59 скрытых исключений
            # он намеренно неверен. Только эта серия получает такое обещание.
            ev.run(series, "hybrid", "zero_only", log, exact_values=(0,))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--forge", type=Path, required=True)
    parser.add_argument("--log", type=Path)
    args = parser.parse_args()
    forge = study.load_forge(args.forge)
    if args.log:
        with args.log.open("x", encoding="utf-8-sig", newline="") as stream:
            log = csv.writer(stream, delimiter="\t")
            log.writerow(["Серия", "Порядок", "Сведения", "Задача", "Тип", "Эталон", "Поправка",
                          "Исход", "Вопросов", "Входы вопросов", "Версий осталось", "Выбранное условие",
                          "Выбранная поправка", "Входы контроля", "Новых строк из архива", "Сверено повторов"])
            experiment(forge, log)
    else:
        experiment(forge, None)
