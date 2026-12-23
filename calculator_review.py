"""Возврат к выданной программе по квитанции. Сохранённые файлы не исполняются."""

from contextlib import closing
from dataclasses import dataclass
import hashlib
import io
import json
import os
import re
import sqlite3
import subprocess
import zipfile
import zlib

import program_build
import project
import repair_project


@dataclass
class Snapshot:
    key: str
    revision: str
    digest: str
    examples: list
    labels: list
    tree: object
    programs: dict


def original(state, key):
    if not re.fullmatch("alexander-[0-9a-f]{32}", key):
        raise ValueError("Нужен номер заказа Александра.")
    db_path = state / "journal.sqlite3"
    if state.is_symlink() or db_path.is_symlink() or not db_path.is_file():
        raise ValueError("Не вижу журнал.")
    with closing(sqlite3.connect(db_path.as_uri() + "?mode=ro", uri=True)) as db:
        row = db.execute("""SELECT result FROM journal WHERE id=? AND origin='alexander'
                            AND status='passed'""", (key,)).fetchone()
    if not row:
        raise ValueError("Нет успешного заказа с таким номером.")
    summary = json.loads(row[0], object_pairs_hook=project.unique)
    root = os.open(state, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        blob = project.read_file(root, key + "/result.zip", project.TOTAL_BYTES, binary=True)
    finally:
        os.close(root)
    return blob, summary


def snapshot(state, key):
    blob, summary = original(state, key)
    # Ничего не распаковываем на диск. Ни путь, ни имя модуля из ZIP не попадут в импорт.
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        members = archive.infolist()
        if (len(members) != 10 or len(set(archive.namelist())) != len(members)
                or any(f.file_size > project.FILE_BYTES or f.compress_type != zipfile.ZIP_DEFLATED
                       for f in members)):
            raise ValueError("Неожиданный формат архива.")
        name, files = project.selection(archive.read("project.json"))
        if set(archive.namelist()) != set(files) | {"README.txt", "examples.json", "project.json", "receipt.json"}:
            raise ValueError("Неожиданный набор файлов.")
        data = {path: archive.read(path) for path in files}
        receipt = json.loads(archive.read("receipt.json"), object_pairs_hook=project.unique)
        public = json.loads(archive.read("examples.json"), object_pairs_hook=project.unique)
    revision = project.describe(name, files, data)[1]
    if (name != "local" or not isinstance(receipt, dict) or not isinstance(summary, dict)
            or receipt.get("checked") != "calculate" or receipt.get("revision") != revision
            or receipt.get("status") != "passed"
            or any(summary[k] != receipt[k] for k in ("revision", "status", "open", "control"))):
        raise ValueError("Нет подтверждения этой версии программы.")
    if not isinstance(public, dict) or set(public) != {"inputs", "examples"}:
        raise ValueError("Неожиданный формат примеров.")
    labels, examples = public["inputs"], public["examples"]
    if (not isinstance(labels, list) or len(labels) not in (3, 4)
            or labels != [f"x{i+1}" for i in range(len(labels))]
            or not isinstance(examples, list) or not 1 <= len(examples) <= 18
            or not isinstance(receipt["open"], dict) or receipt["open"].get("total") != len(examples)):
        raise ValueError("Неожиданные параметры калькулятора.")
    for group in ("open", "control"):
        counts = receipt[group]
        if (not isinstance(counts, dict) or type(counts.get("total")) is not int
                or not 1 <= counts["total"] <= (18 if group == "open" else 16)
                or any(type(counts.get(lang)) is not int or counts[lang] != counts["total"]
                       for lang in program_build.LANGUAGES)):
            raise ValueError("Нет подтверждения проверок для обоих языков.")
    seen = set()
    for example in examples:
        if (not isinstance(example, list) or len(example) != 2
                or not program_build.valid_args(example[0], len(labels))
                or not program_build.int32(example[1]) or tuple(example[0]) in seen):
            raise ValueError("Некорректный открытый пример.")
        seen.add(tuple(example[0]))
    # В старой квитанции защищена редакция исходников, но не файл примеров.
    # Обе доски должны восстановить тот же расчёт, вплоть до каждого байта кода.
    tree = program_build.infer(len(labels), examples)
    if isinstance(tree, dict):
        raise ValueError("Не удалось восстановить единственный расчёт.")
    programs = {}
    expected = {p: text.encode() for p, text in program_build.launchers(len(labels)).items()}
    for lang in program_build.LANGUAGES:
        source = program_build.sources(tree, len(labels), lang)
        programs[lang] = {p: text.encode() for p, text in source.items()}
        expected.update({f"{lang}/{p}": content for p, content in programs[lang].items()})
    if data != expected or any(program_build.value(tree, args) != answer for args, answer in examples):
        raise ValueError("Открытые примеры и исходники не совпадают.")
    return Snapshot(key, revision, hashlib.sha256(blob).hexdigest(), examples, labels, tree, programs)


def read_line(guard, read, prompt):
    if not guard():
        return None
    line = read(prompt)
    if not guard() or not line or not line.isprintable():
        return None
    text = line.strip()
    if text.casefold() in ("стоп", "отмени", "отмена", "не надо", "отменить"):
        return None
    return text


def review(state, guard, read, show):
    """Проверка цели и места расхождения до плана ремонта."""
    try:
        key = read_line(guard, read, "Какой калькулятор проверить? Введи номер заказа alexander-…")
        if not key:
            return dict(status="cancelled")
        current = snapshot(state, key)
        if not guard():
            return dict(status="cancelled")
        formula = program_build.formula(current.tree, current.labels)
        show(f"Калькулятор {current.revision[:12]} · {formula}. "
             f"В архиве {len(current.examples)} открытых примеров. Код не запускал.")
        line = read_line(guard, read, "На каких входах он ошибается? Введи числа и ожидаемый ответ через =.")
        if not line:
            return dict(status="cancelled")
        values, _, answer = line.partition("=")
        args, target = [int(x) for x in values.split()], int(answer)
        if not program_build.valid_args(args, len(current.labels)) or not program_build.int32(target):
            raise ValueError("Некорректные числа.")
        actual = program_build.value(current.tree, args)
        if snapshot(state, key).digest != current.digest:
            return dict(status="stale")
        if not guard():
            return dict(status="cancelled")
        if actual == target:
            show(f"По формуле получается {actual}. На этом примере расхождения не вижу. "
                 "Для проверки нужен другой вход или описание ошибки при запуске.")
            return dict(status="reviewed")
        if any(old == args for old, _ in current.examples):
            show(f"На этом входе в архиве указан ответ {actual}, сейчас ожидается {target}. "
                 "Условия расходятся. Ремонт не запускал.")
            return dict(status="reviewed")
        lines = []
        for lang, sources in current.programs.items():
            if not guard():
                return dict(status="cancelled")
            _, routes = repair_project.analyze(lang, sources, [["calculate", args, target]])
            lines.append(f"{lang.capitalize()} · " + ", ".join(sorted(routes[0])))
        if not guard():
            return dict(status="cancelled")
        if snapshot(state, key).digest != current.digest:
            return dict(status="stale")
        if not guard():
            return dict(status="cancelled")
        show(f"По формуле получаю {actual}, ожидается {target}. "
             "Кузница нашла функции, от которых зависит результат.\n" + "\n".join(lines))
        show("План ремонта копии. Воспроизвести расхождение в Песочнице, сверить правку "
             "с открытыми примерами и проверить обе версии на новом отдельном контроле. "
             f"Поиск может занять до {repair_project.TRIALS} проб на язык. "
             "Пока выполнен только разбор. Программу не запускал, архив не менял.")
        return dict(status="reviewed")
    except (OSError, sqlite3.Error, ValueError, TypeError, KeyError, RecursionError, RuntimeError,
            zipfile.BadZipFile, zlib.error, subprocess.SubprocessError):
        show("Не смог проверить архив, номер заказа или пример. Нужен выданный стендом "
             "калькулятор с тремя или четырьмя целыми входами. Изменений нет.")
        return None
