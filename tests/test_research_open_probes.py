from dataclasses import replace
from itertools import combinations
import unittest
from unittest.mock import patch

from construction.research import acceptance_probes as ap, catalogue_dialogue as cd, r28, r28b


class FixedExamplesTest(unittest.TestCase):
    def setUp(self):
        self.case, self.goal = next(iter(cd.corpus()))
        self.plan = ap.propose(r28.candidate(self.case, self.goal))
        self.saved = r28b.snapshot(self.case)

    def test_require_a_fresh_input_even_without_competition(self):
        self.assertEqual((0,), r28b.shortest([], 3))
        self.assertIsNone(r28b.shortest([0], 3))
        self.assertEqual((1,), r28b.shortest([3, 6], 3))
        self.assertEqual((0, 1, 2), r28b.shortest([1, 2, 4], 3))

    def test_invalidate_on_changed_output_or_revision(self):
        (x, y), *remaining = self.case.rows
        changed = replace(self.case, rows=((x, y+1), *remaining))
        self.assertIsNone(r28b.reduce_probes(changed, self.plan, self.saved))
        for bad in (replace(self.plan, candidate=replace(self.plan.candidate, revision=2)),
                    replace(self.plan, unresolved=("competitor",))):
            self.assertIsNone(r28b.reduce_probes(self.case, bad, self.saved))

    def test_selection_does_not_read_control(self):
        with patch.object(cd, "control", side_effect=AssertionError):
            retained, _ = r28b.reduce_probes(self.case, self.plan, self.saved)
        self.assertTrue(retained)
        self.assertTrue(set(retained) <= set(self.plan.probes))

    def test_independent_minimum_for_all_proposals_including_incorrect_ones(self):
        # На каждом из 12 заказов предлагаем каждую допустимую программу,
        # даже если её не выбирал генератор.
        for case, _ in list(cd.corpus())[:12]:
            saved = r28b.snapshot(case)
            candidates = [r28.candidate(case, (p, code))
                          for p, codes in saved[1].items() for code in codes]
            for chosen in candidates:
                plan = ap.propose(chosen)
                result = r28b.reduce_probes(case, plan, saved)
                if result is None:
                    self.assertTrue(plan.unresolved)
                    continue
                rows, _ = result
                self.assertEqual(1, sum(r28.evidence(replace(plan, probes=rows), rival) == rows
                                        for rival in candidates))
                for size in range(1, len(rows)):
                    for shorter in combinations(plan.probes, size):
                        self.assertGreater(sum(r28.evidence(replace(plan, probes=shorter), rival)
                                               == shorter for rival in candidates), 1)

    def test_retractions_are_a_real_limit(self):
        totals = r28b.run()
        self.assertEqual(0, totals["unresolved"] + totals["window_compatible_misses"])
        self.assertEqual(5743, totals["live_rivals"])
        self.assertEqual((936, 582), (totals["initial"], totals["retained"]))
        self.assertEqual((509, 0), (totals["lost_after_removal"], totals["full_after_removal"]))
