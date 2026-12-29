"""R34. Новые диапазоны, ошибочные предложения и освобождение четвёртой пробы."""
from collections import Counter
import unittest

from construction.research import catalogue_dialogue as cd, r32, r34, r34_prices


class NewCasesTests(unittest.TestCase):
    def test_mixed_signs_and_distinct_regions(self):
        regions = set()
        codes = Counter()
        for case, (pair, code) in r34.fresh():
            self.assertTrue(pair[0] < 0 < pair[1])
            region = tuple(cd.possible(case))
            self.assertNotIn(region, regions)
            regions.add(region)
            codes[code] += 1
        self.assertEqual(len(regions), 520)
        self.assertEqual(set(codes.values()), {20})

    def test_repair_retract_restore(self):
        case, goal = next(r34.fresh())
        counts = r34.explicit(case, goal, 0)
        self.assertEqual((counts["editions"], counts["refuted"], counts["restored"]), (6, 1, 1))
        self.assertGreater(counts["new_rival"], 0)
        wrong = r34.wrong_goals(case, goal)
        self.assertEqual(wrong["trials"], wrong["refuted"])
        self.assertGreater(wrong["trials"], 0)

    def test_extreme_axes_and_occupied_probe(self):
        cases = tuple(r34.edges())
        self.assertEqual(len(cases), 312)
        for case, goal in cases[::41]:
            history = tuple(r32.axis_edits(case, goal, 16))
            r32.compare([(goal, history)], 0)
        self.assertEqual(r34.no_witness(),
                         [("unresolved", 0, 0), ("restored", 4, 3), ("unresolved", 0, 0)])


    def test_three_methods_on_identical_editions(self):
        report = r34_prices.compare(r34.fresh(), 0, count=2)
        self.assertEqual(report["states"], 12)
        self.assertEqual(set(report["forecasts"]), {"list", "cold", "reuse"})
        self.assertGreater(report["questions"], 0)
