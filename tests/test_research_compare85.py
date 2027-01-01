import unittest

from construction.research.compare85 import compare_dialogues, dialogues, searches, verify


class Search85(unittest.TestCase):
    def test_only_empty_rejection_may_cost_zero(self):
        rows = ["case a EXHAUSTED 0", "case b AMBIGUOUS 12", "ask b 11"]
        cases, evidence = searches(rows, 2)
        self.assertEqual(("EXHAUSTED", 0), cases["a"])
        self.assertEqual(("ask", "11"), evidence["b"])
        for bad in ["case a BUDGET 0", "case a AMBIGUOUS 0", "case a EXHAUSTED 45"]:
            with self.assertRaises(ValueError):
                searches([bad, *rows[1:]], 2)
        for extra in [rows[0], "case a EXHAUSTED 1"]:
            with self.assertRaises(ValueError):
                searches([*rows, extra], 3)

    def test_prior_question_and_cost_are_protected(self):
        old = searches(["case a AMBIGUOUS 42", "ask a -10"], 1)
        for n, x in [(12, 11), (43, -10)]:
            with self.assertRaises(ValueError):
                verify(old, searches([f"case a AMBIGUOUS {n}", f"ask a {x}"], 1))

    def test_same_branches_and_drafts(self):
        old = dialogues(["stop a BUDGET 43", "done b 1 57 code"], 2)
        after = dialogues(["done a 2 77 draft", "done b 1 52 code"], 2)
        self.assertEqual({2: 1, 1: 1}, compare_dialogues(old, after))
        for bad in ["stop b BUDGET 43", "done b 1 58 code", "done b 1 52 other", "done b 2 52 code"]:
            with self.assertRaises(ValueError):
                compare_dialogues(old, dialogues(["done a 2 77 draft", bad], 2))
        with self.assertRaises(ValueError):
            dialogues(["done a 2 130 draft"], 1)
        with self.assertRaises(ValueError):
            dialogues(["done a 0 43 draft", "done a 0 43 draft"], 2)
