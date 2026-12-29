"""R22. Смена данных не должна возвращать уже опровергнутый план."""
from unittest.mock import patch
import unittest

from construction.research import one_front as of, r21, r22, requirements as req
from construction.research.revised_front import Revisions


class RevisionTests(unittest.TestCase):
    def setUp(self):
        self.rules = [(i, 1) for i in range(1, 5)]
        self.due = dict.fromkeys(self.rules, 2)
        self.old = self.due.copy()
        self.questions = list(req.TERMS[:3])
        self.manager = Revisions()

    def choose(self, target=None):
        return self.manager.choose(self.rules, self.questions, self.due, self.old,
                                   mark=2, cap=2, target=target)

    def test_in_place_changes_and_undo(self):
        original = self.choose()
        self.old[1, 1] = 0
        self.assertEqual(self.choose()[1][4][1], 1)
        self.due[2, 1] = 1
        for _ in range(2):
            with self.assertRaises(of.Unreachable):
                self.choose()
        self.due[2, 1] = self.old[1, 1] = 2
        self.assertEqual(original, self.choose())
        self.questions.pop(1)
        with self.assertRaises(of.Unreachable):
            self.choose()
        self.assertEqual(self.manager.cost["corrections"], 3)
        self.assertEqual(self.manager.cost["rebuilds"], 2)

    def test_contradictions_then_repeated_goal(self):
        args = r21.control((16, 2, 11, 18))
        self.manager.choose(*args, mark=8, cap=9)
        with patch.object(of.Frontier, "_compute", side_effect=AssertionError):
            for target in [235, 231, 235, 241]:
                scores = self.manager.choose(*args, mark=8, cap=9, target=target)[1]
                self.assertEqual(scores[235], (2201, 2, 1, 9))
            with self.assertRaises(of.Unreachable):
                self.manager.choose(*args, mark=8, cap=9, target=236)
        self.assertEqual(self.manager.cost["searches"], 1)
        self.assertEqual(self.manager.cost["selections"], 6)

    def test_invalid_is_not_a_valid_cached_goal_or_deadline(self):
        expected = self.choose()
        for bad in (False, 4.0, -1, "4"):
            with self.assertRaises(ValueError) as error:
                self.choose(bad)
            self.assertNotIsInstance(error.exception, of.Unreachable)
        for bad in (None, True, 2.0, -1):
            self.due[1, 1] = bad
            with self.assertRaises(ValueError):
                self.choose()
        self.due[1, 1] = 2
        self.rules.append(self.rules[-1])
        with self.assertRaises(ValueError):
            self.choose()
        self.rules.pop()
        self.assertEqual(expected, self.choose())

    def test_all_changes_against_fresh_search(self):
        args = next(r22.small_series())
        result = r22.trial(list(r22.history(args, 3, 4)), 0)
        self.assertEqual(result["requests"], 17)
        self.assertGreater(result["failed"], 0)
        self.assertGreater(result["work"]["reuse"]["dropped"], 0)
