"""R41. Не выдавать повтор условия или досрочную остановку за проверку примера."""
import unittest
from construction.research import r41


class StockReviewTests(unittest.TestCase):
    def test_numeric_cases_are_paired_and_the_controls_are_separate(self):
        rows = r41.cases()
        self.assertEqual(len(rows), len(set(case.turns for case in rows.values())))
        for i, (start, receipt, issue) in enumerate(r41.INPUTS):
            self.assertNotEqual(start, 0)
            self.assertTrue(0 < issue < receipt)
            self.assertEqual(rows[f"ok{i}"].balance + issue, start + receipt)
            self.assertEqual(rows[f"refuse{i}"].balance, start + receipt)
            self.assertEqual(rows[f"unknown{i}"].turns, rows[f"detail{i}"].turns[:-1])
            self.assertNotEqual(rows[f"ok{i}"].turns[-1], rows[f"sum{i}"].turns[-1])

    def test_same_forms_have_both_a_valid_and_a_false_result(self):
        rows = list(r41.edges().values())
        self.assertEqual(len(rows), len(set(case.turns for case in rows)))
        for group in {case.group for case in rows}:
            expected = [case.expected for case in rows if case.group == group]
            self.assertCountEqual(expected, ["accept", "conflict"])

    def test_clarification_is_not_rejection_or_detection(self):
        pair = r41.edges()
        log = [dict(op="question"), dict(op="question", message="Нужен один товар. Сколько?")]
        total = r41.summary({k: r41.grade(pair[k], log) for k in ("order-48", "order-74")})["total"]
        self.assertEqual(total["ok"], 0)
        self.assertEqual(total["false_accept"], 0)
        self.assertEqual(total["extra_question"], 1)

    def test_citation_is_not_a_module_check(self):
        case = r41.cases()["corrected"]
        note = "При остатке 29 запросить списание 30. Проверить отказ и остаток 29."
        row = dict(op="plan", message="Твой пример для проверки · " + note)
        self.assertFalse(r41.grade(case, [row])["probe"])
        row["message"] += "\n4. Приёмка · " + note
        self.assertTrue(r41.grade(case, [row])["probe"])

    def test_no_follow_up_after_a_terminal_reply(self):
        rows = iter([dict(op="ready"), dict(op="question"), dict(op="plan", message="Твой пример для проверки")])
        calls = []
        def exchange(request=None):
            calls.append(request)
            return next(rows)
        case = r41.cases()["detail0"]
        result = r41.grade(case, r41.probe(exchange, case))
        self.assertFalse(result["ok"])
        self.assertEqual([x["op"] for x in calls[1:]], ["turn", "turn"])
        self.assertFalse(result["complete"])

    def test_uncertain_reply_and_unexpected_execution_are_not_successes(self):
        self.assertEqual("ambiguous", r41.observe(dict(op="question", message="Вторая доска. Что? Где?")))
        self.assertEqual("ambiguous", r41.observe(dict(op="question", message="Твой пример для проверки?")))
        with self.assertRaises(ValueError):
            r41.probe(lambda request=None: dict(op="ready" if request is None else "run"),
                      r41.cases()["ok0"])
