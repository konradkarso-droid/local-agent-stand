"""Живое ядро и журнал. Ответы исполнителя заданы тестом, запуск исполнителя проверяет accept_forge."""
from contextlib import closing
import os
import shutil
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import core_setup
import desktop_session as desktop
import forge_setup
from journal import Journal


KEY = "alexander-" + "0" * 32
ONE = dict(total=1, python=1, kotlin=1)


class CoreTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("KOTLIN_HOME", str(forge_setup.compiler(False)))
        os.environ.setdefault("JAVA_HOME", str(forge_setup.jdk()))
        cls.folder = core_setup.prepare(False, os.environ)

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Journal(Path(folder.name) / "journal.sqlite3")
        with self.db.transaction() as cx:
            cx.execute("INSERT INTO journal VALUES (?, 'alexander','hash','running',NULL)", (KEY,))
        self.guard = Mock(return_value=True, zone="WARNING")
        self.core = self.enterContext(closing(desktop.Coordinator(self.folder, self.guard)))
        self.assertEqual(self.core.exchange(), dict(op="ready"))

    def route(self, text="Сделай калькулятор"):
        self.assertTrue(self.core.discuss(lambda _: text, print))

    def test_d01_disconnected_sandbox_has_no_archive(self):
        # Временный стенд с настоящим журналом, но без исполняющего компонента.
        # Ни обращения к модели, ни построения фиктивного успешного отчёта.
        root = self.db.path.parent
        source = desktop.start.STATE / ("forge-" + forge_setup.REVISION)
        sys.path.insert(0, str(source / forge_setup.DESKTOP))
        self.addCleanup(sys.path.pop, 0)
        import alexander_session
        shutil.copyfile(desktop.start.ROOT / "journal.py", root / "journal.py")
        self.route()
        answers = iter(["цена количество доставка скидка", "12 3 5 2 = 39",
                        "6 2 8 1 = 19", "7 4 0 3 = 25", "", "17 5 3 4 = 84", "", "Подтверждаю"])
        result = alexander_session.session(root, root, lambda _: next(answers), self.guard,
                                           lambda _: None, coordinator=self.core)
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(list(root.rglob("result.zip")), [])
        db = Journal(root / ".stand/journal.sqlite3")
        with db.transaction() as cx:
            self.assertEqual(cx.execute("SELECT outcome,write_decision FROM alexander_steps").fetchone(),
                             ("blocked", "NONE"))

    def test_project_questions_do_not_start_order(self):
        answer = self.core.exchange(dict(op="turn", text="Создай приложение для заметок"))
        self.assertEqual(answer["op"], "question")
        self.assertIn("Черновик проекта", answer["message"])
        self.assertIsNone(self.core.pending)

    def test_stock_example_is_checked_before_any_order(self):
        def answer(text, expected):
            row = self.core.exchange(dict(op="turn", text=text))
            self.assertEqual(row["op"], expected)
            self.assertIsNone(self.core.pending)
            self.assertIsNone(self.core.mode)
            return row["message"]

        goal = ("Создай приложение для учёта расходов материалов на компьютере, "
                "приход и списание, остаток, не допускай ухода в минус")
        self.assertIn("Расчёт остатка", answer(goal, "question"))
        sample = answer("Например, пришло 12, списали 5, осталось 17", "question")
        self.assertIn("Сколько было", sample)
        mismatch = answer("0", "question")
        self.assertIn("0 + 12 − 5 = 7", mismatch)
        self.assertNotIn("Твой пример", mismatch)
        result = answer("Осталось 7", "plan")
        self.assertIn("При остатке 7 запросить списание 8", result)
        self.assertNotIn("17", result)

    def test_stock_refusal_before_arrival_is_preserved_in_plan(self):
        for text, op, part in (
                ("Создай приложение для учёта материалов на компьютере, "
                 "приход и списание, остаток, не допускай ухода в минус", "question", "Расчёт остатка"),
                ("Например, было 9, попытались списать 11, пришло 8, осталось 6",
                 "question", "9 − 0 (отказ списать 11) + 8 = 17"),
                ("Осталось 17", "plan", "попытались списать 11, пришло 8, Осталось 17")):
            reply = self.core.exchange(dict(op="turn", text=text))
            self.assertEqual(op, reply["op"])
            self.assertIn(part, reply["message"])
            self.assertIsNone(self.core.pending)
            self.assertIsNone(self.core.mode)

    def test_stock_labels_can_follow_the_quantity_without_reordering_events(self):
        for text, op, part in (
                ("Создай приложение для учёта материалов, приход и списание, запрет ухода в минус",
                 "question", "Расчёт остатка"),
                ("Например, в наличии 9 шт, попытались списать 11 шт, 8 шт получили, итог 6 шт",
                 "question", "отказ списать 11"),
                ("9 шт было, 8 шт получили, 11 шт выдали, остаток 6 шт",
                 "plan", "9 шт было, 8 шт получили, 11 шт выдали, остаток 6 шт")):
            reply = self.core.exchange(dict(op="turn", text=text))
            self.assertEqual(op, reply["op"])
            self.assertIn(part, reply["message"])
            self.assertIsNone(self.core.mode)
            self.assertIsNone(self.core.pending)

    def test_equation_with_reordered_fields_is_only_a_draft(self):
        for line, op, part in (
                ("Создай приложение для учёта материалов", "question", "Расчёт остатка"),
                ("Например, пришло 21, было 13, списали пять, осталось 39", "question", "13 + 21 − 5 = 29"),
                ("13+21-5=29", "plan", "Твой пример для проверки")):
            reply = self.core.exchange(dict(op="turn", text=line))
            self.assertEqual(op, reply["op"])
            self.assertIn(part, reply["message"])
            self.assertIsNone(self.core.mode)
            self.assertIsNone(self.core.pending)

    def _linked_inputs(self, goal, inputs, wrong, fixed, calculation, probe):
        for text, op, part in (
                ("Создай приложение для расчёта " + goal, "question", "Черновик проекта"),
                (f"Например, {inputs}, {wrong}", "question", calculation),
                (fixed, "plan", probe)):
            reply = self.core.exchange(dict(op="turn", text=text))
            self.assertEqual(op, reply["op"])
            self.assertIn(part, reply["message"])
            self.assertIsNone(self.core.mode)
            self.assertIsNone(self.core.pending)

    def test_linked_price_survives_correction(self):
        self._linked_inputs("стоимости покупки по цене и количеству", "взяли 15 штук по 34 рубля",
                            "получилось 511 рублей", "Итог 510 руб", "34 × 15 = 510", "При цене 34 руб")

    def test_linked_speed_survives_correction(self):
        self._linked_inputs("расстояния по скорости и времени", "ехали 11 часов со скоростью 24 км/ч",
                            "проехали 265 км", "Путь 264 км", "24 × 11 = 264", "При скорости 24 км/ч")

    def test_trip_example_needs_consistent_units(self):
        for line, op, part in (
                ("Создай приложение для расчёта расстояния по скорости и времени", "question", "Расчёт расстояния"),
                ("Например, скорость 32 км/ч, время 15 мин, путь 480 км", "question", "в часах"),
                ("Например, скорость 32 км/ч, время 3 ч, путь 97 км", "question", "32 × 3 = 96"),
                ("Расстояние 96 км", "plan", "Твой пример для проверки")):
            reply = self.core.exchange(dict(op="turn", text=line))
            self.assertEqual(op, reply["op"])
            self.assertIn(part, reply["message"])
            self.assertIsNone(self.core.mode)
            self.assertIsNone(self.core.pending)

    def test_no_negative_request(self):
        self.assertFalse(self.core.discuss(lambda _: "Не делай калькулятор", print))
        self.assertIsNone(self.core.mode)

    def test_critical_veto(self):
        self.route()
        self.guard.zone = "CRITICAL"
        self.assertFalse(self.core.admit(self.db, KEY, "a"*64, 0, 1, 1))

    def test_fake_success_does_not_authorize_archive(self):
        self.route()
        self.assertTrue(self.core.admit(self.db, KEY, "a"*64, 0, 1, 1))
        self.assertFalse(self.core.verify("passed", ONE, dict(ONE, python=0)))

    def test_repair_uses_new_grant_and_verifies_new_counts(self):
        self.route("Исправь функцию выбора строки")
        self.assertEqual(self.core.mode, "repair")
        self.assertTrue(self.core.admit(self.db, KEY, "a"*64, 0, 1, 1))
        self.assertTrue(self.core.verify("stopped", None, None))
        self.assertTrue(self.core.admit(self.db, KEY, "b"*64, 1, 2, 1))
        self.assertTrue(self.core.verify("passed", dict(total=2, python=2, kotlin=2), ONE))
        with self.db.transaction() as cx:
            rows = cx.execute("SELECT grant_id,outcome,write_decision FROM alexander_steps ORDER BY step").fetchall()
        self.assertNotEqual(rows[0][0], rows[1][0])
        self.assertEqual([r[1:] for r in rows], [("stopped", "NONE"), ("passed", "ALLOW")])

    def test_broken_pipe_never_verifies(self):
        self.route("Напиши строковую функцию")
        self.assertTrue(self.core.admit(self.db, KEY, "a"*64, 0, 1, 1))
        self.core.process.kill()
        self.core.process.wait()
        with self.assertRaises((BrokenPipeError, EOFError)):
            self.core.verify("passed", ONE, ONE)
        with self.db.transaction() as cx:
            self.assertEqual(cx.execute("SELECT outcome FROM alexander_steps").fetchone(), (None,))


if __name__ == "__main__":
    unittest.main()
