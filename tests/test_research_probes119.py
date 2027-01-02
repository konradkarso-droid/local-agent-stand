from collections import Counter
import unittest

from construction.research.catalog119 import Report, forecasts, groups
from construction.research.double116 import confirm
from construction.research.rebuild109 import Case, evaluate
from construction.research.record120 import Helper, Mark, assign, coverage, predict, records, prefer_external
from construction.research.replay121 import prefix, trial
from construction.research.transfer119 import generate


class Probes119(unittest.TestCase):
    def make(self, n):
        first = tuple((1, v, 0) for v in range(1, n + 1))
        paths = tuple((v, (0, 0, 0), (1, 5, 0)) for v in first)
        rows = tuple(evaluate(path, 0) for path in paths)
        labels = tuple((i, 0, 0) for i in range(n))
        case = Case("zero", first, (0,), (5,), (-1, 1), rows, forecasts(paths, (-1, 1)))
        slots = (0, 1, 3) if n == 2 else (3,)
        reports = {g: Report(labels, slots, (), (), ()) for g in groups(rows)}
        base = {g: case.tests for g in reports}
        return case, paths, reports, labels, base

    def test_constant_finish_does_not_confirm_first_value(self):
        case, paths, reports, labels, base = self.make(2)
        self.assertFalse(coverage(case, labels, base))
        plan = assign(case, reports, base, base, "binary")
        self.assertEqual(2, sum(q.bits for q in records(plan)))
        self.assertEqual({(0, 0), (0, 1)}, coverage(case, labels, plan))
        self.assertEqual(plan, prefer_external(case, paths, labels, plan, base))
        table = predict(case, labels, plan[0, (0, 1)])
        stats = Counter()
        for i in range(2):
            self.assertTrue(trial(case.rows, (0, 1), 0, table, i, table[i], stats))
        self.assertEqual(8, stats["changed.conflict"])
        self.assertEqual(2, stats["joint_wrong_possible"])
        self.assertEqual(4, stats["missing"])
        self.assertEqual(("open", None), confirm(case.rows, table, (0, 1), 0, (0, 0), table[0], True))

    def test_three_distinct_levels_pay_for_two_symbols(self):
        case, _, reports, labels, base = self.make(3)
        self.assertEqual(base, assign(case, reports, base, base, "binary"))
        plan = assign(case, reports, base, base, "rank")
        self.assertEqual(4, sum(q.bits for q in records(plan)))
        self.assertEqual(3, len(coverage(case, labels, plan)))

    def test_record_is_chosen_only_once_for_two_possible_losses(self):
        rows = ((1, 0, 5, 5, 1, 0, 5, 5), (2, 0, 5, 5, 1, 0, 5, 5), (1, 0, 5, 5, 2, 0, 5, 5))
        labels = ((0, 0, 0), (1, 0, 0), (2, 0, 0))
        case = Case("two", (), (0, 1), (5, 5), (7, 8), rows, ((5, 5),) * 3)
        reports = {g: Report(labels, (0,), (), (), ()) for g in groups(rows)}
        base = {g: case.tests for g in reports}
        plan = assign(case, reports, base, base, "rank")
        self.assertEqual({Helper(0), Mark(0, (1,))}, records(plan))
        self.assertEqual({(0, 0), (0, 1)}, coverage(case, labels, plan))
        self.assertEqual(case.tests, plan[4, (0, 2)])

    def test_probe_keeps_raw_final_input_and_wrap(self):
        path = ((2, 0, 0), (1, -3, 0), (1, 120, 1))
        for x in (-2**31, 0, 2**31-1):
            for pos in range(3):
                job = prefix(path, Mark(pos, (1,)))
                self.assertEqual(evaluate(path, x)[pos], evaluate(job, x)[-1])
        with self.assertRaises(ValueError):
            prefix(path, Mark(3, (1,)))

    def test_panel_is_bounded(self):
        self.assertIn("BridgePart119", generate(119))
        with self.assertRaises(ValueError):
            generate(118)
