"""R28. Различающий контроль без чтения ответа при выборе проб."""
from dataclasses import replace
from unittest.mock import patch
import unittest

from construction.research import acceptance_probes as ap, catalogue_dialogue as cd, r28


class AcceptanceTests(unittest.TestCase):
    def setUp(self):
        cases = cd.corpus()
        next(cases)
        self.chosen = r28.candidate(*next(cases))

    def test_choice_without_answer_and_common_error(self):
        with patch.object(cd, "control", side_effect=AssertionError):
            plan = ap.propose(self.chosen)
        rows = r28.evidence(plan, self.chosen)
        self.assertEqual(ap.verdict(plan, self.chosen, rows, answer_revision=1, independent=True), "confirmed")
        self.assertEqual(ap.verdict(plan, self.chosen, rows, answer_revision=1, independent=False), "shared")
        self.assertEqual(ap.verdict(plan, self.chosen, rows, answer_revision=1, independent=1), "shared")
        self.assertFalse(plan.unresolved)

    def test_fixed_coordinate_cannot_disprove_some_formulas(self):
        old = ap.propose(self.chosen, window=True)
        other = replace(self.chosen, code="cab*-")
        self.assertEqual(old.probes, r28.evidence(old, other))
        new = ap.propose(self.chosen)
        self.assertNotEqual(new.probes, r28.evidence(new, other))

    def test_empty_or_wrong_evidence_is_not_confirmation(self):
        plan = ap.propose(self.chosen)
        self.assertEqual(ap.verdict(plan, self.chosen, (), answer_revision=1, independent=True), "missing")
        empty = replace(plan, probes=())
        self.assertEqual(ap.verdict(empty, self.chosen, (), answer_revision=1, independent=True), "incomplete")
        for value in (True, None, "нет"):
            point = plan.probes[0][0]
            rows = ((point, value), *plan.probes[1:])
            self.assertEqual(ap.verdict(plan, self.chosen, rows, answer_revision=1, independent=True), "invalid")

    def test_hard_boundary_and_both_axis_orders(self):
        for pair in ((100, 100), (-99, -99), (100, -99), (0, 0)):
            candidate = replace(self.chosen, pair=pair)
            plan = ap.propose(candidate)
            self.assertFalse(plan.unresolved)
            for x, _ in plan.probes:
                self.assertTrue(all(-100 <= k <= 100 for k in x))
                self.assertNotIn(x, candidate.occupied)
