"""R42. Проверяем диалог без исполнителя на двух локальных сборках."""
from collections import Counter
from contextlib import closing
from dataclasses import dataclass
import argparse
import json
import os
from pathlib import Path
import re
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from construction.research.r41 import probe


STOCK = "Создай приложение для учёта материалов на компьютере, приход и списание, запрет ухода в минус"
BUY = "Создай приложение для расчёта стоимости покупки на компьютере по цене и количеству"
TRIP = "Создай приложение для расчёта расстояния на компьютере по скорости и времени"


@dataclass(frozen=True)
class Case:
    group: str
    turns: tuple[str, ...]
    expected: str
    answer: int | None = None
    revised: str | None = None


def cases():
    rows = {}
    def pair(name, group, task, template, result, mistake):
        assert result != mistake
        for expected, value in (("accept", result), ("conflict", mistake)):
            sample = "Например, " + template.format(value)
            rows[name + "_" + expected] = Case(group, (task, sample), expected, result)

    # Одно числовое изменение в паре. Ни одного запроса к образцу программы.
    for i, (start, receipt, issue, template) in enumerate((
        (37, 46, 28, "поступило 46, было 37, списали 28, осталось {}"),
        (33, 54, 22, "33 + 54 - 22 = {}"),
        (26, 39, 16, "было двадцать шесть, завезли тридцать девять, списано шестнадцать, итог {}"),
        (24, 58, 43, "было 24 кг, привезли 58 кг, выдали 43 кг, остаток {} кг"),
        (18, 67, 55, "в начале 18, получили 67, израсходовали 55, осталось {}"),
        (28, 36, 64, "приход 36, начальный остаток 28, списание 64, остаток {}"),
    )):
        pair(f"stock{i}", "stock", STOCK, template, start + receipt - issue, start + receipt + issue)

    for i, (price, count) in enumerate(((83, 7), (41, 12), (72, 0), (0, 22), (115, 3), (30, 17))):
        template = (f"количество {count} шт, цена {price} руб, стоимость {{}} руб" if i % 2 == 0
                    else f"цена {price}, количество {count}, итог {{}}")
        pair(f"purchase{i}", "purchase", BUY, template, price * count, price * count + 1)

    for i, (speed, hours) in enumerate(((53, 4), (61, 7), (0, 5), (79, 0), (112, 6), (38, 9))):
        template = (f"время {hours} ч, скорость {speed} км/ч, расстояние {{}} км" if i % 2 == 0
                    else f"скорость {speed}, время {hours}, путь {{}}")
        pair(f"trip{i}", "trip", TRIP, template, speed * hours, speed + hours)

    for i, (goal, sample) in enumerate((
        (STOCK, "было 9, списали 11, пришло 8, осталось 6"),
        (STOCK, "было 21, завезли 2, завезли 8, списали 1, осталось 30"),
        (STOCK, "было 13 кг, завезли 3 шт, списали 4, осталось 12"),
        (STOCK, "было 13, не завезли 3, списали 4, осталось 12"),
        (STOCK, "было 13, вывезли 3, списали 4, осталось 12"),
        (STOCK, "было 13, завезли двадцать одиннадцать, списали 4, осталось 40"),
        (STOCK, "21 + 18 − 7 = 32 или 34"),
        (STOCK, "21 + 18 − 7 = 32 + 1"),
        (BUY, "цена 23 руб, количество 4 кг, стоимость 92 руб"),
        (BUY, "цена 23, цена 24, количество 4, итог 92"),
        (BUY, "цена −23, количество 4, итог 92"),
        (TRIP, "время 30 мин, скорость 15 км/ч, путь 450 км"),
        (TRIP, "время 3 ч, скорость 15 м/с, путь 45 км"),
        (TRIP, "время 3, скорость 15, стоимость 45"),
    )):
        rows[f"guard{i}"] = Case("guard", (goal, "Например, " + sample), "clarify")
    rows.update(
        correct=Case("followup", (BUY, "Например, цена 46, количество 5, итог 235", "Итог 230"),
                     "accept", 230, "цена 46, количество 5, Итог 230"),
        missing=Case("followup", (TRIP, "Например, скорость 82, расстояние 164", "Два"),
                     "accept", 164, "скорость 82, расстояние 164, время Два"),
        cancel=Case("followup", (BUY, "Например, цена 54, количество 3, итог 163", "Отмена"), "cancel"),
        no_order=Case("control", ("Не делай калькулятор",), "stop"),
        calculator=Case("control", ("Сделай калькулятор",), "program"),
        expense=Case("control", ("Создай приложение для учёта расходов на компьютере",), "expense"),
    )
    return rows


def transfer():
    # Новые фразы после фиксации разбора. Смешиваем подписи и свободную речь.
    patterns = (
        (STOCK, "в начале 36, привезли 25, отпустили 54, осталось {}", 7, 115),
        (STOCK, "было 43, на склад поступило 59, выдали 15, осталось {}", 87, 117),
        (BUY, "цена за единицу 62 рубля, купили четыре штуки, всего {} рублей", 248, 249),
        (BUY, "взяли 15 штук по 34 рубля, получилось {} рублей", 510, 511),
        (TRIP, "время в пути семь часов, скорость 44 км/ч, проехали {} км", 308, 51),
        (TRIP, "ехали 11 часов со скоростью 24 км/ч, проехали {} км", 264, 35),
    )
    return {f"{i}_{expected}": Case("transfer", (task, "Например, " + template.format(value)),
                                   expected, right)
            for i, (task, template, right, wrong) in enumerate(patterns)
            for expected, value in (("accept", right), ("conflict", wrong))}


def observe(row, case):
    op = row["op"]
    text = row.get("message", "")
    if op == "mode":
        return row.get("mode")
    if op == "question":
        if "Твой пример" in text or text.count("?") != 1:
            return "ambiguous"
        verdict = text.partition("Вторая доска.")[2]
        if " = " in verdict:
            return "conflict" if re.search(rf" = {case.answer}(?!\d)", verdict) else "wrong_number"
        return "clarify"
    if op == "plan":
        if "Оставил проект" in text:
            return "cancel"
        if "120 и 80" in text:
            return "expense"
        if "Твой пример для проверки" in text:
            return "accept"
    return op


def examine(case, exchange):
    log = probe(exchange, case)
    actual = observe(log[-1], case)
    complete = len(log) == len(case.turns)
    if complete and actual == case.expected == "accept":
        # В плане должна остаться согласованная версия, включая последнюю поправку.
        marker = "Твой пример для проверки · "
        saved = [line[len(marker):] for line in log[-1]["message"].splitlines() if line.startswith(marker)]
        if saved != [case.revised or case.turns[1]]:
            actual = "wrong_example"
    return dict(group=case.group, expected=case.expected, actual=actual, complete=complete,
                ok=complete and actual == case.expected,
                questions=sum(row["op"] == "question" for row in log), log=log)


def summary(rows):
    groups = {}
    for row in rows.values():
        group = groups.setdefault(row["group"], Counter())
        group.update(cases=1, correct=int(row["ok"]), questions=row["questions"],
                     false_accept=int(row["actual"] == "accept" and row["expected"] in {"conflict", "clarify"}),
                     early=int(not row["complete"]))
    return groups


def run(folder, inputs):
    # Берём проверяющий и протокол из рабочей копии именно этой сборки.
    sys.path.insert(0, str(Path.cwd()))
    import core_setup
    from desktop_session import Coordinator, Guard

    guard = Guard(lambda: True, lambda message: print(message, file=sys.stderr))
    def check():
        if not guard():
            raise RuntimeError("Остановлено защитой стенда")

    check()
    core_setup.verify(folder, os.environ)
    reports = {}
    for key, case in inputs.items():
        check()
        with closing(Coordinator(folder, guard)) as core:
            def exchange(row=None):
                check()
                return core.exchange(row)
            reports[key] = examine(case, exchange)
    return dict(revision=core_setup.REVISION, summary=summary(reports), reports=reports)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--core", type=Path, required=True)
    parser.add_argument("--transfer", action="store_true", help="Отдельная серия на новых формулировках")
    args = parser.parse_args()
    print(json.dumps(run(args.core.resolve(), transfer() if args.transfer else cases()), ensure_ascii=False))
