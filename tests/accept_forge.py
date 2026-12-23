"""Приёмка на чистой машине с Bubblewrap. Запуск из корня через python3 -B tests/accept_forge.py."""

import errno
import json
import os
from pathlib import Path
import pty
import select
import sqlite3
import subprocess
import sys
import time
import unittest
import zipfile


ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / ".stand"
YES = "Подтверждаю"


def dialogue(folder, turns):
    # Терминал отделяет ответы. До появления нового вопроса ничего не отправляем.
    pid, fd = pty.fork()
    if pid == 0:
        os.chdir(folder)
        os.execv(sys.executable, [sys.executable, "-B", str(ROOT / "start.py"), "--forge"])
    deadline = time.monotonic() + 300
    pending = b""
    text = bytearray()
    turns = list(turns)
    try:
        while select.select([fd], [], [], max(0, deadline - time.monotonic()))[0]:
            try:
                block = os.read(fd, 8192)
            except OSError as error:
                if error.errno != errno.EIO:
                    raise
                break
            if not block:
                break
            text.extend(block)
            pending += block
            if turns and turns[0][0].encode() in pending:
                prompt, answer = turns.pop(0)
                os.write(fd, (answer + "\n").encode())
                pending = b""
        else:
            raise TimeoutError("Не получен итог диалога")
    finally:
        os.close(fd)
        output = text.decode(errors="replace")
        print(output, flush=True)
        status = os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1])
    if turns:
        raise AssertionError("Не задан вопрос " + turns[0][0])
    return status, output


class TerminalTest(unittest.TestCase):
    def test_owner(self):
        installation, = STATE.glob("forge-*")
        folder = installation / "tools/forge/desktop/orders"
        before = {f.name: f.read_bytes() for f in folder.iterdir()}
        calculator = [
            ("Что сделать?", "Сделай калькулятор стоимости заказа"),
            ("Какие величины", "цена количество доставка скидка"),
            ("пример 1.", "12 3 5 2 = 39"), ("пример 2.", "6 2 8 1 = 19"),
            ("пример 3.", "7 4 0 3 = 25"), ("пример 4.", ""),
            ("Контроль на других входах", "17 5 3 4 = 84"), ("пример 2.", ""),
        ]
        repair = [
            ("Что сделать?", "Исправь функцию выбора строки"),
            ("файлу Kotlin", "Pick.kt"), ("файлу Python", "pick.py"),
            ("Как называется", "pick"), ("Сколько строк", "2"),
            ("пример 1.", "А|Б|А"), ("пример 2.", ""),
            ("Контроль на других входах", "|Я|Я"), ("пример 2.", ""),
            ("Продолжить?", YES), ("Что вернуть", "x"), ("Добавить открытый ответ", YES),
        ]
        archives = lambda: set(STATE.glob("alexander-*/result.zip"))
        seen = archives()
        core, = STATE.glob("alexander-core-*/alexander.jar")
        saved = core.with_suffix(".missing")
        core.rename(saved)
        try:
            code, result = dialogue(folder, [("Открыть отдельный диалог", "Отмена")])
            self.assertEqual(code, 1)
            self.assertNotIn("Что сделать?", result)
            code, result = dialogue(folder, [("Открыть отдельный диалог", "Да"),
                                             *calculator, ("Продолжить?", "Отмена")])
            self.assertEqual(code, 1)
            self.assertIn("Я выполню это так", result)
            self.assertEqual(archives(), seen)
        finally:
            saved.rename(core)
        code, result = dialogue(folder, [("Что сделать?", "Создай приложение для заметок"),
                                         ("Приведи один пример", "Отмена")])
        self.assertEqual(code, 1)
        self.assertIn("Черновик проекта", result)
        self.assertNotIn("Передаю Кузнице", result)
        code, result = dialogue(folder, calculator + [("Продолжить?", "Отмена")])
        self.assertEqual(code, 1)
        self.assertIn("Архив не выдан", result)
        self.assertEqual(archives(), seen)
        for turns, member in ((calculator + [("Продолжить?", YES)], "kotlin/Main.kt"),
                              (repair, "repair.txt")):
            code, result = dialogue(folder, turns)
            self.assertEqual(code, 0)
            self.assertIn("Я выполню это так", result)
            new, = archives() - seen
            seen.add(new)
            self.assertIn(str(new), result)
            with zipfile.ZipFile(new) as z:
                self.assertIn(member, z.namelist())
                self.assertEqual(json.loads(z.read("receipt.json"))["status"], "passed")
                if member == "repair.txt":
                    self.assertIn(b'if (a != "") a else b', z.read("Solution.kt"))
            with sqlite3.connect(STATE / "journal.sqlite3") as db:
                row = db.execute("SELECT status FROM journal WHERE id=?", (new.parent.name,)).fetchone()
                self.assertEqual(row, ("passed",))
                steps = db.execute("""SELECT decision,grant_id,outcome,write_decision FROM alexander_steps
                                      WHERE order_id=? ORDER BY step""", (new.parent.name,)).fetchall()
                self.assertEqual(len(steps), 2 if member == "repair.txt" else 1)
                self.assertTrue(all(step[0] == "admit" for step in steps))
                self.assertEqual(len({step[1] for step in steps}), len(steps))
                self.assertEqual(steps[-1][2:], ("passed", "ALLOW"))
                if len(steps) == 2:
                    self.assertEqual(steps[0][2:], ("stopped", "NONE"))
            receipt = subprocess.check_output([sys.executable, "-B", str(ROOT / "start.py"),
                                               "--receipt", new.parent.name], cwd=folder, text=True)
            self.assertIn(str(new), receipt)
            self.assertNotIn("Передаю Кузнице", receipt)
            self.assertEqual(archives(), seen)
            if member == "kotlin/Main.kt":
                code, result = dialogue(folder, [
                    ("Что сделать?", "Исправь калькулятор"),
                    ("Введи номер заказа", new.parent.name),
                    ("На каких входах", "8 2 4 1 = 21"),
                ])
                self.assertEqual(code, 0)
                self.assertIn("19, ожидается 21", result)
                self.assertIn("Python · add, calculate, multiply, subtract", result)
                self.assertIn("Kotlin · add, calculate, multiply, subtract", result)
                self.assertNotIn("Передаю Кузнице", result)
                self.assertEqual(archives(), seen)
        self.assertEqual(before, {f.name: f.read_bytes() for f in folder.iterdir()})


if __name__ == "__main__":
    unittest.main()
