"""R02. Независимость контрольного числа и пределы проверки происхождения."""
from dataclasses import replace
import unittest
from unittest.mock import Mock

from construction.research import r02

if __package__:
    from .test_nested import SquareSample
else:
    from test_nested import SquareSample


class ResearchCourt(unittest.TestCase):
    def run_case(self, scenario, side=6, price=30):
        return r02.trial(SquareSample(), *r02.sources(side, price, scenario))

    def test_false_acceptance_with_shared_and_independent_standard_controls(self):
        for scenario in ("shared_fault", "independent"):
            raw, controls, reviews = self.run_case(scenario)
            self.assertEqual(raw["status"], "candidate")
            self.assertEqual(raw["plan"].outer, 49)
            self.assertEqual(len(controls), 3)
            self.assertEqual(reviews["checked"], ("boundary", [((6, 30, 0), 1076)]))
            if scenario == "shared_fault":
                self.assertEqual(reviews["strict"], ("shared", []))
                self.assertEqual(reviews["repeat"][0], "candidate")
                self.assertEqual(reviews["repeat"][1][0], ((6, 30, 0), 1080))
            else:
                self.assertEqual(reviews["strict"], ("candidate", []))
                self.assertEqual(reviews["repeat"], reviews["checked"])

    def test_two_fresh_rows_and_both_directions_of_the_shift(self):
        for side, price in r02.CASES:
            raw, controls, reviews = self.run_case("shared_fault", side, price)
            status, probes = reviews["checked"]
            self.assertEqual(status, "boundary")
            self.assertEqual(len(probes), 1 if price < 50 else 2)
            used = {row for row, *_ in raw["history"]} | set(controls)
            self.assertTrue(used.isdisjoint(row for row, _ in probes))
            self.assertEqual(reviews["repeat"][0], "candidate")

    def test_missing_stale_or_related_third_source_cannot_unlock_shared_result(self):
        first, second, third = r02.sources(6, 30, "shared_clean")
        forbidden = Mock(side_effect=AssertionError)
        for source in (None, replace(third, answer=forbidden, revision=1),
                       replace(third, answer=forbidden, origin=first.origin),
                       replace(third, answer=forbidden, origin="")):
            raw, _, reviews = r02.trial(SquareSample(), first, second, source)
            self.assertEqual(raw["status"], "candidate")
            self.assertEqual(reviews["checked"], ("unknown", []))
        forbidden.assert_not_called()

    def test_rejection_of_correct_candidates_and_failed_observations(self):
        raw, _, reviews = self.run_case("shared_clean")
        self.assertEqual((raw["plan"].outer, raw["plan"].inner), (36, 30))
        self.assertEqual(reviews["strict"], ("shared", []))
        self.assertEqual(reviews["checked"][0], "candidate")
        self.assertEqual(len(reviews["checked"][1]), 2)
        stale, _, reviews = self.run_case("stale")
        self.assertEqual(stale["plan"], raw["plan"])
        self.assertEqual(reviews["checked"], ("revision", []))
        for scenario, expected in (("flip", "veto"), ("missing_flag", "unanswered"),
                                   ("missing_check", "unanswered")):
            raw, _, reviews = self.run_case(scenario)
            self.assertNotIn("plan", raw)
            self.assertEqual(reviews["checked"], (expected, []))

    def test_independent_source_can_be_unavailable(self):
        a, b, c = r02.sources(6, 30, "shared_clean")
        _, _, reviews = r02.trial(SquareSample(), a, b, replace(c, answer=lambda row: None))
        self.assertEqual(reviews["checked"][0], "unanswered")
        self.assertEqual(len(reviews["checked"][1]), 1)
