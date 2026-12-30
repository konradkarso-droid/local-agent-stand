"""R40. Только диалог с локальным ядром Кузницы. Команды исполнения не отправляются."""
import argparse
import json
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import core_setup
from desktop_session import Coordinator, Guard


GOAL = ("Создай приложение для учёта материалов на компьютере без сети, "
        "приход и списание, остаток, запрет ухода в минус, сохранение после перезапуска")
EXAMPLE = "Например, пришло 12 единиц, списано 5, остаток 7"
CASES = {
    "direct": (GOAL, EXAMPLE),
    "without_rule": (GOAL.replace("запрет ухода в минус, ", ""), EXAMPLE),
    "different_example": (GOAL, "Например, пришло 12 единиц, списано 5, остаток 17"),
    "without_storage": (GOAL.replace(", сохранение после перезапуска", ""), EXAMPLE),
    "detail": ("Создай приложение на компьютере",
               "Чтобы учитывать приход и списание материалов без сети, показывать остаток, "
               "запрещать уход в минус и сохранять данные после перезапуска", EXAMPLE),
    "negative_balance": (GOAL.replace("запрет ухода в минус", "не допускай ухода в минус"), EXAMPLE),
    "outgoings": (GOAL.replace("учёта материалов", "учёта расходов материалов"), EXAMPLE),
    "generic": ("Создай приложение для хранения заметок на компьютере без сети с сохранением записей",
                "Например, сохранить заметку и открыть её снова"),
    "cancel": ("Создай приложение на компьютере", "Отмена"),
    "calculator": ("Сделай калькулятор стоимости заказа",),
    "refusal": ("Не делай калькулятор",),
}


def modules(message):
    # Исходное поручение и пример цитируются самим ядром. Содержание поручения
    # не является доказательством, что оно превратилось в проверки модулей.
    return re.findall(r"^\d+\. (.+)$", message, re.MULTILINE)


def probe(exchange, turns):
    if exchange() != {"op": "ready"}:
        raise ValueError("Ядро не готово")
    log = []
    for line in turns:
        row = exchange({"op": "turn", "text": line})
        if row.get("op") not in {"question", "plan", "stop", "mode"}:
            raise ValueError("Неизвестный ответ")
        log.append(row)
        if row["op"] != "question":
            break
    last = log[-1]
    return dict(turns=log, end=last["op"], modules=modules(last.get("message", "")),
                questions=sum(row["op"] == "question" for row in log))


def compare(reports):
    base = reports["direct"]["modules"]
    if not base:
        raise ValueError("Нет частей исходного плана для сравнения")
    return {key: bool(row["modules"]) and row["modules"] == base
            for key, row in reports.items() if key != "direct"}


def run(folder):
    guard = Guard(lambda: True, lambda message: print(message, file=sys.stderr))
    def check():
        if not guard():
            raise RuntimeError("Остановлено защитой стенда")

    check()
    core_setup.verify(folder, os.environ)
    reports = {}
    for key, turns in CASES.items():
        check()
        core = Coordinator(folder, guard)
        def exchange(request=None):
            check()
            return core.exchange(request)
        try:
            reports[key] = probe(exchange, turns)
        finally:
            core.close()
    if reports["calculator"]["turns"][-1].get("mode") != "program" or reports["refusal"]["end"] != "stop":
        raise RuntimeError("Не подтверждены контрольные пути")
    return dict(revision=core_setup.REVISION, cases=reports, same_modules=compare(reports))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--core", type=Path, required=True, help="Проверенная местная сборка ядра")
    print(json.dumps(run(parser.parse_args().core.resolve()), ensure_ascii=False))
