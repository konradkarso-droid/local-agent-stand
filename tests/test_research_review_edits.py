"""R33. Нельзя использовать совпадение входа как повторное свидетельство."""
from dataclasses import replace
from unittest.mock import patch
import unittest

from construction.research import catalogue_dialogue as cd, r33
from construction.research.review_edits import Review


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.case, self.goal = next(cd.corpus())
        self.review = Review()

    def issue(self, task="A", catalogue=1):
        ticket, _ = self.review.revise(task, self.case, self.goal, r33.OPEN, catalogue=catalogue)
        return r33.observe(ticket, self.case, self.goal)

    def test_equal_but_foreign_request(self):
        answer = self.issue()
        other, _ = Review().revise("A", self.case, self.goal, r33.OPEN)
        self.assertEqual(answer.request, other)
        self.assertEqual(self.review.judge(replace(answer, request=other)), "stale")
        self.assertEqual(self.review.judge(answer), "confirmed")
        self.assertEqual(self.review.judge(answer), "inactive")

    def test_no_old_right_after_error_or_refutation(self):
        old = self.issue()
        with self.assertRaises(ValueError):
            self.review.revise("A", self.case, self.goal, r33.OPEN, codes=cd.BASE[:-1])
        self.assertEqual(self.review.judge(old), "inactive")
        fresh = self.issue()
        (x, y), *remaining = self.case.rows
        bad = replace(self.case, rows=((x, y+1), *remaining))
        ticket, reason = self.review.revise("A", bad, self.goal, r33.OPEN)
        self.assertEqual((ticket, reason.kind), (None, "refuted"))
        self.assertEqual(self.review.judge(fresh), "inactive")

    def test_no_reading_or_sending_predictions(self):
        with patch.object(cd, "control", side_effect=AssertionError):
            ticket, _ = self.review.revise("A", self.case, self.goal, r33.OPEN)
        self.assertTrue(all(len(point) == 3 and all(type(x) is int for x in point)
                            for point in ticket.points))
        self.assertFalse(hasattr(ticket, "retained"))

    def test_shared_upstream_blocks_even_different_label(self):
        old = self.issue()
        fresh = self.issue()
        self.assertEqual(self.review.judge(old), "stale")
        answer = replace(fresh, origins=frozenset(("new_provider", "example")))
        self.assertEqual(self.review.judge(answer), "shared")
        self.assertEqual(self.review.judge(fresh), "inactive")

    def test_change_of_subject_requires_cold_search(self):
        old = self.issue()
        new = self.issue("B")
        self.assertEqual(self.review.judge(old), "stale")
        self.assertEqual(self.review.cost["identical"], 0)
        self.assertEqual(self.review.judge(new), "confirmed")
