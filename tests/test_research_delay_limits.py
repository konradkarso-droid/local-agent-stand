"""R26. Прибавка ранних ответов сохраняет не все прежние сроки."""
from itertools import islice
import unittest

from construction.research import catalogue_dialogue as cd, r26


class DelayLimits(unittest.TestCase):
    def test_strict_protection_and_relaxation(self):
        for case, _ in islice(cd.corpus(), 8):
            row = r26.compare(case)
            strict = row["locked"]
            self.assertEqual(strict["attainable"], 1)
            self.assertEqual(strict["old_questions"], strict["new_questions"])
            self.assertEqual(strict["slower"]+strict["faster"], 0)
            self.assertEqual(row["one"]["over_one"], 0)
            self.assertGreaterEqual(row["free"]["attainable"], row["one"]["attainable"])

    def test_program_counts_weight_the_threshold_pairs(self):
        first, _ = next(cd.corpus())
        row = r26.compare(first)["one"]
        self.assertEqual((row["gain_pairs"], row["gain_programs"], row["slower"]), (1, 4, 8))
