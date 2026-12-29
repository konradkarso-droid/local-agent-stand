"""R30. Замены, совместимые с предъявленными фактами, и отказ без свидетельства."""
from itertools import islice
import unittest

from construction.research import acceptance_probes as ap, catalogue_dialogue as cd, r30


class HoldoutTests(unittest.TestCase):
    def test_disjoint_physical_ranges(self):
        for holdout, n in ((False, 312), (True, 1040)):
            examples = list(cd.corpus(holdout))
            self.assertEqual(len(examples), n)
            self.assertEqual(len({case for case, _ in examples}), n)
            for _, (pair, _) in examples:
                self.assertEqual(min(pair) > 0, holdout)

    def test_compatible_rivals_change_the_window_result(self):
        totals = [r30.competing(case, goal)
                  for case, goal in islice(cd.corpus(holdout=True), 12)]
        self.assertTrue(any(r["window_raw_miss"] for r in totals))
        for row in totals:
            self.assertEqual(row["all_fit"], row["programmes"]-1)
            self.assertEqual(row["window_live_miss"]+row["new_live_miss"], 0)

    def test_fourth_or_no_witness(self):
        candidate = ap.Candidate(1, "ab*c+", (0, 0), (0, 1), 1, ((7, 8, 9),))
        row = r30.boundary(candidate)
        self.assertEqual((row["four"], row["ready30"], row["ready64"]), (1, 0, 1))
        self.assertEqual(r30.no_witness()["status"], "unresolved")
