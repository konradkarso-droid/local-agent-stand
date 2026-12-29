"""R27. Редакция и текущие факты важнее истории совпадений."""
from dataclasses import replace
from unittest.mock import patch
import unittest

from construction.research import catalogue_dialogue as cd, r27
from construction.research.replay_session import Session, Snapshot


class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.case = next(cd.corpus())[0]
        self.start = Snapshot(1, self.case)
        self.session = Session()

    def test_return_and_stale(self):
        row = r27.replay(self.case)
        self.assertEqual(row["outcomes"], {"accepted": 12, "impossible": 3, "stale_rejected": 1})
        self.assertLess(row["cached"]["searches"], row["cold"]["searches"])

    def test_cached_choice_and_cancellation(self):
        tree, scores, _ = self.session.choose(self.start)
        with patch.object(cd, "possible", side_effect=AssertionError):
            self.session.choose(self.start, min(scores))
        self.session.cancel()
        again = self.session.choose(self.start)
        self.assertEqual(tree, again[0])
        self.assertEqual(self.session.cost["searches"], 2)

    def test_incomplete_answer_not_equal_to_zero(self):
        tree = self.session.choose(self.start)[0]
        q = tree[0]
        self.session.choose(replace(self.start, answers=((q, False),)))
        for bad in (None, 0, "нет"):
            with self.assertRaises(ValueError):
                self.session.choose(replace(self.start, answers=((q, bad),)))

    def test_changed_rows_are_not_a_cached_answer(self):
        self.session.choose(self.start)
        changed = replace(self.case, rows=self.case.rows[::-1])
        self.session.choose(replace(self.start, case=changed))
        self.assertEqual(self.session.cost["hits"], 0)
