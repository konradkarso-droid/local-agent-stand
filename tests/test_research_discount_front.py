"""R24. Порог скидки, неверная ориентация, одинаковые цены и крайние значения."""
import unittest
from unittest.mock import patch

from construction.research import discount_front as df, r24, requirements as req
from construction.research.one_front import Unreachable


class DiscountTransfer(unittest.TestCase):
    def test_numeric_totals_at_every_question_and_boundary(self):
        for point in df.QUESTIONS:
            q = df.translate(point)
            for rules in df.GRID:
                self.assertEqual(q.predicts_yes(df.encode(rules)), df.positive(rules, point))
        self.assertEqual(df.total((0, -1), (0, -1)), 25)
        self.assertEqual(df.total((0, -1), (0, -15)), 28)

    def test_planner_without_access_to_control_formula(self):
        rules = ((-99, -99), (0, 100), (100, 100), (3, 10))
        due = dict.fromkeys(rules, 3)
        args = rules, due, due, 2, 3
        with patch.object(df, "total", side_effect=AssertionError), \
                patch.object(req.Question, "predicts_yes", side_effect=AssertionError):
            plans, _ = r24.complete(*args)
        self.assertTrue(plans)
        self.assertEqual(plans, df.direct(*args))

    def test_distinct_sets_and_unreachable_deadlines(self):
        cases = [rules for _, group in r24.samples() for rules in group]
        self.assertEqual(len(set(cases)), 1024)
        rules = cases[0]
        due = dict.fromkeys(rules, 1)
        args = rules, due, due, 1, 2
        with self.assertRaises(Unreachable):
            df.transferred(*args).select()
        self.assertEqual(df.direct(*args), {})
        for r in ((0, True), (7, 0), (101, 100)):
            with self.assertRaises(ValueError):
                df.encode(r)

    def test_reversed_axis_would_produce_wrong_program(self):
        rules = ((0, -1), (0, 10))
        due = dict.fromkeys(rules, 1)
        f = df.transferred(rules, due, due, 1, 1)
        tree = df.decode(f.select()[0])
        df.audit(tree, rules, due, due, 1)
        q, first, second = tree
        with self.assertRaises(RuntimeError):
            df.audit((q, second, first), rules, due, due, 1)

    def test_better_early_count_can_delay_other_customers(self):
        rules = ((-61, 3), (-61, 79), (-15, 100), (-1, -1), (-1, 10), (-1, 28),
                 (3, -61), (10, -15))
        row = r24.trial(rules, 1, 0)
        self.assertEqual((row["by_mark"], row["max_plan"]), (0, 2))
        self.assertEqual((row["earlier"], row["later"]), (2, 4))
