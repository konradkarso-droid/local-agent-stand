"""R41. Один и тот же протокол вопросов к двум проверенным локальным сборкам."""
import argparse
from contextlib import closing
from collections import Counter
from dataclasses import dataclass
import json
from pathlib import Path
import os
import re
import sys


GOAL = ("Создай приложение для учёта материалов на компьютере без сети, "
        "приход и списание, остаток, запрет ухода в минус, сохранение после перезапуска")
# Фиксированная серия. Ответы определены до запуска, текст плана в расчёте не используется.
INPUTS = ((6, 23, 8), (9, 47, 21), (11, 38, 19), (27, 44, 35), (32, 61, 29), (14, 53, 26))


@dataclass(frozen=True)
class Case:
    group: str
    expected: str
    turns: tuple
    balance: int | None = None


def cases():
    rows = {}
    for i, (start, receipt, issue) in enumerate(INPUTS):
        # Обычный последовательный расчёт. В обратный проверяющий ядра не заглядываем.
        available = start + receipt
        end = available - issue
        prefix = f"Например, было {start}, пришло {receipt}, "
        done = prefix + f"списали {issue}, осталось "
        excess = prefix + f"попытались списать {available + 3}, осталось "
        empty = f"Например, пришло {receipt}, списали {issue}, осталось {end}"
        rows[f"ok{i}"] = Case("верно", "accept", (GOAL, done + str(end)), end)
        rows[f"sum{i}"] = Case("сложение", "conflict", (GOAL, done + str(available + issue)))
        rows[f"lost{i}"] = Case("потерян старт", "conflict", (GOAL, done + str(receipt - issue)))
        rows[f"refuse{i}"] = Case("отказ", "accept", (GOAL, excess + str(available)), available)
        rows[f"zero{i}"] = Case("обнуление", "conflict", (GOAL, excess + "0"))
        rows[f"unknown{i}"] = Case("нет старта", "missing", (GOAL, empty))
        rows[f"detail{i}"] = Case("уточнение", "accept", (GOAL, empty, str(start)), end)
    sample = "Например, было 16, пришло 31, списали 18, осталось 29"
    wrong = sample.replace("29", "65")
    rows.update(
        corrected=Case("контроль", "accept", (GOAL, wrong, "Осталось 29"), 29),
        cancel=Case("контроль", "cancel", (GOAL, wrong, "Отмена")),
        clause=Case("контроль", "accept",
                    (GOAL.replace("запрет ухода в минус", "не допускай ухода в минус"), sample), 29),
        materials=Case("контроль", "accept", (GOAL.replace("учёта материалов", "учёта расходов материалов"),
                                             sample), 29),
        expense=Case("контроль", "expense", ("Создай приложение для учёта расходов на компьютере",)),
        mixed=Case("контроль", "incomplete", (GOAL, sample.replace("16", "16 кг").replace("31", "31 шт"))),
        vague=Case("контроль", "incomplete", (GOAL, "Например, пришло несколько ящиков")),
        notes=Case("контроль", "notes", ("Создай приложение для заметок на компьютере",
                                        "Например, сохранить слово и прочитать его снова")),
        veto=Case("контроль", "stop", ("Не создавай приложение для учёта материалов",)),
        stop=Case("контроль", "stop", ("Не делай калькулятор",)),
        calculator=Case("контроль", "program", ("Сделай калькулятор",)),
    )
    return rows


def edges():
    # Отдельная серия на перенос. Одинаковая арифметика, меняется только форма.
    # Не смешиваем с основной серией и не подбираем по ней правила чтения.
    patterns = {
        "labels": "изначально 19, поступило 42, списание 13, итог {}",
        "units": "было 19 кг, пришло 42 кг, списано 13 кг, остаток {} кг",
        "equation": "19 + 42 − 13 = {}",
        "order": "пришло 42, было 19, списано 13, осталось {}",
        "synonym": "было 19, завезли 42, списано 13, осталось {}",
        "words": "было девятнадцать, пришло сорок два, списали тринадцать, осталось {}",
    }
    return {f"{key}-{end}": Case(key, expected, (GOAL, "Например, " + body.format(end)),
                               48 if expected == "accept" else None)
            for key, body in patterns.items() for end, expected in ((48, "accept"), (74, "conflict"))}


def probe(exchange, case):
    if exchange() != {"op": "ready"}:
        raise ValueError("Нет готовности ядра")
    log = []
    for line in case.turns:
        row = exchange({"op": "turn", "text": line})
        if row.get("op") not in {"question", "plan", "stop", "mode"}:
            raise ValueError("Неизвестный ответ")
        log.append(row)
        if row["op"] != "question":
            break
    return log


def observe(row):
    op = row["op"]
    text = row.get("message", "")
    if op == "mode":
        return row.get("mode")
    if op == "question":
        if "Твой пример для проверки" in text or text.count("?") != 1:
            return "ambiguous"
        if "Сколько было до прихода" in text:
            return "missing"
        if "Вторая доска." in text:
            return "conflict"
        if "Нужен один товар" in text:
            return "incomplete"
    if op == "plan":
        if "Оставил проект" in text:
            return "cancel"
        if "120 и 80" in text:
            return "expense"
        if "Твой пример для проверки" in text:
            return "notes" if "сохранить слово" in text else "accept"
    return op


def grade(case, log):
    last = log[-1]
    result = observe(last)
    text = last.get("message", "")
    checks = "\n".join(re.findall(r"^\d+\. (.+)$", text, re.MULTILINE))
    complete = len(log) == len(case.turns)
    # Отдельный показатель. Цитата примера в ответе ничего не доказывает.
    n = case.balance
    probe_found = bool(n is not None and f"При остатке {n} запросить списание {n + 1}." in checks
                       and f"Проверить отказ и остаток {n}." in checks)
    return dict(group=case.group, expected=case.expected, result=result, complete=complete,
                ok=complete and result == case.expected,
                questions=sum(row["op"] == "question" for row in log),
                probe=probe_found, log=log)


def summary(reports):
    groups = {}
    for row in reports.values():
        counts = groups.setdefault(row["group"], Counter())
        counts["cases"] += 1
        counts["ok"] += int(row["ok"])
        counts["questions"] += row["questions"]
        counts["probe"] += int(row["probe"])
        counts["false_accept"] += int(row["result"] == "accept" and row["expected"] == "conflict")
        counts["extra_question"] += int(row["result"] == "incomplete" and row["expected"] == "accept")
    total = Counter()
    for counts in groups.values():
        total.update(counts)
    return dict(total=total, groups=groups)


def run(folder, inputs):
    # Запускаем из каталога соответствующей версии стенда. У каждой свои
    # исходники, закреплённая ревизия, проверка jar и режим --check.
    sys.path.insert(0, str(Path.cwd()))
    import core_setup
    from desktop_session import Coordinator, Guard

    guard = Guard(lambda: True, lambda line: print(line, file=sys.stderr))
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
            reports[key] = grade(case, probe(exchange, case))
    return dict(revision=core_setup.REVISION, summary=summary(reports), reports=reports)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--core", type=Path, required=True)
    parser.add_argument("--edges", action="store_true", help="Отдельные проверки формы записи")
    args = parser.parse_args()
    print(json.dumps(run(args.core.resolve(), edges() if args.edges else cases()), ensure_ascii=False))
