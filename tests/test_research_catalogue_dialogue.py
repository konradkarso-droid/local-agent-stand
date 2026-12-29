"""R25. Публичные строки и арифметика без формулы-ответа на входе поиска."""
from itertools import product
from unittest.mock import patch
import unittest

from construction.research import catalogue_dialogue as cd, r25


class CatalogueTests(unittest.TestCase):
    def test_exact_finite_grammar(self):
        self.assertEqual((len(cd.BASE), len(cd.IDS)), (26, 292))
        self.assertTrue(all(c+"d-" in cd.IDS for c in cd.BASE))
        for code in cd.IDS:
            n = (len(code)+1)//2
            for row in product((-100, 0, 100), repeat=n):
                self.assertEqual(cd.apply(code, row), cd.expanded(code, row))

    def test_inference_does_not_read_control(self):
        case, truth = next(cd.corpus())
        with patch.object(cd, "control", side_effect=AssertionError):
            live = cd.prepare(case)[0]
        self.assertEqual(live, cd.brute(case))
        self.assertIn(truth[1], live[truth[0]])
        self.assertEqual(r25.trial(case, truth)["cases"], 1)

    def test_wrong_rows_and_duplicate_input(self):
        for row in [((0, 0, 0), False), ((1, 2, 101), 3)]:
            with self.assertRaises(ValueError):
                cd.possible(cd.Case((0, 1), 1, (row,)))
        row = ((-100, -100, 0), 0)
        with self.assertRaises(ValueError):
            cd.possible(cd.Case((0, 1), 1, (row, row)))
        with self.assertRaises(ValueError):
            cd.prepare(cd.Case((0, 1), 1, (((0, 0, 0), 123456),)))

    def test_all_pairs_outside_small_planner(self):
        case = cd.Case((0, 1), 1, (((0, 0, 0), 0),))
        with self.assertRaises(ValueError):
            cd.prepare(case)
