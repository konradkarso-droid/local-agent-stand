"""Проверка по старой квитанции. Реальный разбор F33, без запуска сохранённой программы."""
from contextlib import closing
import io
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import forge_setup
import core_setup
import desktop_session as desktop

sys.path.insert(1, str(ROOT / ".stand" / ("forge-" + forge_setup.REVISION) / forge_setup.DESKTOP))
import calculator_review as review
import program_build as program
from journal import Journal

KEY = "alexander-" + "0"*32


class ReviewTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Граф Kotlin нужен ещё до первого запуска диалога JVM. Как и в
        # --forge, используем проверенную версию компилятора из установки.
        java = forge_setup.jdk()
        kotlin = forge_setup.compiler(False).resolve()
        env = forge_setup.environment(java, kotlin)
        context = patch.dict(os.environ, env)
        context.start()
        cls.addClassCleanup(context.stop)

    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.state = Path(work.name)
        job = dict(project="local", inputs=["x1", "x2", "x3", "x4"])
        public = [[[12,3,5,2],39], [[6,2,8,1],19], [[7,4,0,3],25]]
        scores = dict(open=dict(total=3, python=3, kotlin=3), control=dict(total=1, python=1, kotlin=1))
        tree = program.infer(4, public)
        programs = {lang: program.sources(tree, 4, lang) for lang in program.LANGUAGES}
        report, self.archive = program.package(job, public, programs, scores, tree)
        self.path = self.state / KEY / "result.zip"
        self.path.parent.mkdir()
        self.path.write_bytes(self.archive)
        self.db = Journal(self.state / "journal.sqlite3")
        with self.db.transaction() as cx:
            cx.execute("INSERT INTO journal VALUES (?, 'alexander','hash','passed',?)", (KEY, json.dumps(report)))
        self.output = []

    def request(self, *answers, guard=lambda: True):
        values = iter(answers)
        with patch("repair_project.observe", side_effect=AssertionError("execution")), \
                patch("repair_project.repair", side_effect=AssertionError("repair")):
            return review.review(self.state, guard, lambda _: next(values), self.output.append)

    def test_request_goes_through_live_alexander_and_stops_before_execution(self):
        core = core_setup.prepare(False, os.environ)
        answers = iter(["Исправь калькулятор", KEY, "8 2 4 1 = 21"])
        with patch.object(desktop.start, "STATE", self.state), \
                patch("desktop_session.temperature", return_value="WARNING"):
            report = desktop.converse(core, lambda: True, lambda _: next(answers), self.output.append,
                                      lambda *a, **k: self.fail("Открыт новый исполняемый заказ"))
        self.assertEqual(report, dict(status="reviewed"))
        self.assertIn("19, ожидается 21", "\n".join(self.output))
        self.assertEqual(self.path.read_bytes(), self.archive)

    def test_graph_both_languages_no_execution_or_writes(self):
        result = self.request(KEY, "8 2 4 1 = 21")
        self.assertEqual(result, {"status": "reviewed"}, self.output)
        output = "\n".join(self.output)
        self.assertIn("19, ожидается 21", output)
        self.assertIn("Kotlin · add, calculate, multiply, subtract", output)
        self.assertIn("Python · add, calculate, multiply, subtract", output)
        self.assertEqual(self.path.read_bytes(), self.archive)
        with closing(sqlite3.connect(self.db.path)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM journal").fetchone()[0], 1)
        self.assertEqual(list(self.state.rglob("*.zip")), [self.path])

    def test_matching_or_contradictory_answers_do_not_start_analysis(self):
        with patch("repair_project.analyze") as analyze:
            self.request(KEY, "8 2 4 1 = 19")
            self.assertIn("расхождения не вижу", self.output[-1])
            self.request(KEY, "12 3 5 2 = 1")
            self.assertIn("Условия расходятся", self.output[-1])
            self.request(KEY, "invalid")
            analyze.assert_not_called()

    def test_cancel_revoke_or_unknown(self):
        self.assertEqual(self.request(KEY, "Отмена")["status"], "cancelled")
        self.assertEqual(self.request(KEY, guard=lambda: False)["status"], "cancelled")
        for value in ("../" + KEY, KEY[:-1] + "1"):
            self.request(value)
            self.assertIn("Не смог проверить", self.output[-1])
        self.db.finish(KEY, "unknown", "{}")
        self.request(KEY)
        self.assertIn("Не смог проверить", self.output[-1])

    def test_changed_files_and_links_are_rejected(self):
        for changed in ("examples.json", "python/calculation.py", "project.json", "receipt.json"):
            with self.subTest(changed=changed), zipfile.ZipFile(io.BytesIO(self.archive)) as original:
                with zipfile.ZipFile(self.path, "w", zipfile.ZIP_DEFLATED) as copy:
                    for member in original.namelist():
                        data = original.read(member)
                        if member == changed:
                            data = data.replace(b"39", b"42") if member == "examples.json" else b"{}"
                        copy.writestr(member, data)
                self.request(KEY)
                self.assertIn("Не смог проверить", self.output[-1])
        self.path.unlink()
        (self.state / "other").write_bytes(self.archive)
        self.path.symlink_to(self.state / "other")
        self.request(KEY)
        self.assertIn("Не смог проверить", self.output[-1])

    def test_revocation_prevents_disclosure_or_further_analysis(self):
        permission = iter([True, True, False])
        result = self.request(KEY, guard=lambda: next(permission))
        self.assertEqual(result["status"], "cancelled")
        self.assertEqual(self.output, [])

    def test_revision_changed_while_typing(self):
        def read(prompt):
            if "номер" in prompt:
                return KEY
            self.path.write_bytes(self.archive + b"changed")
            return "8 2 4 1 = 21"
        with patch("repair_project.analyze") as analyze:
            result = review.review(self.state, lambda: True, read, self.output.append)
            self.assertEqual(result["status"], "stale")
            analyze.assert_not_called()


if __name__ == "__main__":
    unittest.main()
