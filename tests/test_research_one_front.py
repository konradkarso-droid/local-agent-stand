"""R21. Один расчёт всех целей, включая развилки с двумя версиями."""
from itertools import permutations
from random import Random
import unittest
from unittest.mock import patch

from construction.research import cheap_forks, one_front as of, r19, r21, requirements as req


class OneSearch(unittest.TestCase):
    def compare_all(self, args, mark, cap):
        kw = dict(mark=mark, cap=cap)
        front = of.Frontier(*args, **kw)
        try:
            expected = cheap_forks.plan(*args, **kw)
        except ValueError:
            self.assertEqual(front.scores, {})
            with self.assertRaises(of.Unreachable):
                front.select()
            return
        self.assertEqual(front.scores, expected[1])
        for n in expected[1]:
            result = front.select(n)
            self.assertEqual(result, r19.plan(*args, **kw, target=n)[:3])
            r21.verify(result, args[0], args[2], args[3], mark, n)
        self.assertEqual(front.cost["searches"], 1)

    def test_both_directions_discard_only_later_equivalents(self):
        rules = ((1, 1), (2, 2))
        questions = (req.Question(1, 1), req.Question(1, None),
                     req.Question(20, 2), req.Question(None, 2))
        for order in permutations(questions):
            for cap in (1, 2):
                due = dict.fromkeys(rules, cap)
                self.compare_all((rules, order, due, due), 1, cap)
        self.compare_all((rules, (), due, due), 1, 2)

    def test_irregular_deadlines_and_repeated_questions(self):
        gen = Random(2101)
        pool = [(i, j) for i in range(1, 5) for j in range(1, 6)]
        questions = (req.TERMS[:3] + req.TERMS[19:23] +
                     tuple(req.Question(*rule) for rule in pool))
        for i in range(96):
            rules = gen.sample(pool, gen.randint(1, 9))
            due = {r: gen.randint(0, 5) if i % 3 == 0 else 4 for r in rules}
            ref = {r: gen.randint(0, 5) for r in rules}
            self.compare_all((rules, gen.choices(questions, k=28), due, ref), 3, 5)

    def test_full_frontier_early_exit_counterexample(self):
        args = r21.control((16, 2, 11, 18))
        with patch.object(req.Question, "predicts_yes", side_effect=AssertionError), \
                patch.object(req, "respond", side_effect=AssertionError):
            f = of.Frontier(*args, mark=8, cap=9)
            selected = f.select(235)
        self.assertEqual(f.scores[235], (2201, 2, 1, 9))
        self.assertEqual(selected, cheap_forks.plan(*args, mark=8, cap=9, target=235)[:3])
        self.assertGreater(f.cost["shortcuts"], 0)

    def test_no_stale_public_results(self):
        rules = ((1, 1), (2, 2))
        due = dict.fromkeys(rules, 1)
        f = of.Frontier(rules, [req.Question(1, 1)], due, due, cap=1, mark=1)
        _, scores, use = f.select()
        scores.clear()
        use[0]["question"].clear()
        self.assertEqual(f.select()[1], {2: (2, 0, 1, 1)})
        self.assertEqual(f.select()[2][0]["question"], dict(units=1, km=1))
