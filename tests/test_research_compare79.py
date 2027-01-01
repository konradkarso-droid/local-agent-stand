"""Проверка того, что рост числа успехов не скрывает утраты прежнего вопроса."""
import unittest

from construction.research.compare79 import details, verify


class ProtectionTest(unittest.TestCase):
    def test_existing_question_is_protected_even_with_same_verdict(self):
        rows = ["case a AMBIGUOUS 39", "ask a -10"]
        for modified in (rows[:1], [rows[0], "ask a 0"]):
            with self.assertRaises(ValueError):
                verify(details(rows, 1), details(modified, 1))

    def test_lost_questions_are_visible_even_if_another_trial_became_costlier(self):
        old = details(["case a UNIQUE 16", "draft a 4 x", "case b AMBIGUOUS 39", "ask b 0"], 2)
        new = details(["case a UNIQUE 19", "draft a 4 x", "case b BUDGET 43"], 2)
        with self.assertRaisesRegex(ValueError, "утрачено вопросов 1"):
            verify(old, new)

    def test_archive_replay_keeps_comparisons_and_code(self):
        rows = ["case b UNIQUE 25", "draft b 9 fun x() = 0"]
        for change in ("draft b 8 fun x() = 0", "draft b 9 fun x() = 1"):
            with self.assertRaises(ValueError):
                verify(details(rows, 1), details([rows[0], change], 1))

    def test_invalid_or_duplicate_evidence(self):
        for rows in (["case a UNIQUE 21"], ["case b BUDGET 42", "ask b 1"],
                     ["case b AMBIGUOUS 33", "ask b 1", "ask b 1"]):
            with self.assertRaises(ValueError):
                details(rows, 1)

    def test_recovered_question_is_allowed(self):
        before = details(["case q BUDGET 43"], 1)
        after = details(["case q AMBIGUOUS 29", "ask q 0"], 1)
        self.assertEqual(verify(before, after)[1]["ask"], 1)
