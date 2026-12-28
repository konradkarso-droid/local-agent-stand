"""R01. Изоляция серий, допуск до ответа и парные итоги вместе с контролем."""
from collections import Counter
import unittest
from unittest.mock import Mock

from construction import observations, process, process_study
from construction.research import budget, r01

if __package__:
    from .test_observations import P06, SquareSample
else:
    from test_observations import P06, SquareSample


class ResearchBudget(unittest.TestCase):
    def test_holdout_has_no_repeated_rule_even_if_order_or_square_threshold_changes(self):
        cases = list(r01.holdout())
        self.assertEqual(cases, list(r01.holdout()))
        self.assertEqual(Counter((i, order) for i, _, _, order in cases),
                         Counter({(i, o): 8 for i in range(1, 17) for o in (False, True)}))
        self.assertEqual(r01.key(7, 37, 10, True), r01.key(7, 49, 10, False))
        keys = {r01.key(*case) for case in cases}
        self.assertEqual(len(keys), 256)
        for series in ("fresh", "edges", "varied", "demo", "mixed", "unseen"):
            self.assertTrue(keys.isdisjoint(r01.key(*c) for c in process_study.cases(series, False)))

    def test_admission_rejects_small_buckets_ties_cost_increases_and_full_losses(self):
        changes = dict(gained15=5, lost15=3, saved_calls=1, lost_full=0, new_wrong=0)
        self.assertTrue(r01.admit(16, changes))
        self.assertFalse(r01.admit(15, changes))
        for bad in (dict(lost15=4), dict(lost15=5), dict(saved_calls=0),
                    dict(saved_calls=-1), dict(lost_full=1), dict(new_wrong=1)):
            self.assertFalse(r01.admit(16, changes | bad))

    def test_only_live_shape_is_consulted_once_and_selected_log_is_preserved(self):
        def solve(observer, reverse):
            read = process_study.samples.reader(7, 42, 30, 0, swapped=reverse)
            held = []

            def control(x):
                held.append(x)
                return read(x, "result")[0]

            result = process.solve(SquareSample(), read, control, mode="either_order",
                                   observer=observer)
            self.assertEqual(result["status"], "candidate")
            self.assertTrue(3 <= len(held) <= 6)
            return result["history"], held, result["plan"]

        for allow in (True, False):
            for reverse in (True, False):
                permits = Mock(return_value=allow)
                gate = budget.Gate(P06, permits)
                actual = solve(gate, reverse)
                permits.assert_called_once_with((6, 1))
                self.assertEqual(actual, solve(observations.Observer(P06, allow), reverse))
                orders = [flag for _, channel, _, flag in actual[0] if channel == "order"]
                self.assertEqual(orders, [reverse] if allow else [])

    def test_budget_includes_controls_excludes_opening_and_requires_correctness(self):
        def trial(controls, verdict="right"):
            return r01.Trial(verdict, [None] * 13, [None] * controls, None, {})

        short, long, wrong = trial(3), trial(4), trial(3, "wrong")
        self.assertEqual((short.calls, long.calls), (15, 16))
        self.assertTrue(short.by15)
        self.assertFalse(long.by15 or wrong.by15)
        self.assertEqual(r01.differences([short, long, short], [long, short, wrong]),
                         dict(gained15=1, lost15=2, saved_calls=0, lost_full=1, new_wrong=1))
        with self.assertRaises(ValueError):
            r01.differences([short], [])
