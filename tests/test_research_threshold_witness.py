"""R31. Допустимый угол, соседи и полный список программ после отзыва."""
from itertools import product
from random import Random
import unittest
from unittest.mock import patch

from construction.research import catalogue_dialogue as cd, r31, threshold_witness as tw


class ThresholdWitnessTests(unittest.TestCase):
    def test_corner_matches_entire_domain(self):
        gen = Random(3101)
        for _ in range(32):
            a, b = gen.randint(-100, 100), gen.randint(-100, 100)
            no = tuple((gen.randint(-100, 100), gen.randint(-100, 100)) for _ in range(3))
            bounds = a, b, no
            allowed = {p for p in product(range(-99, 101), repeat=2) if tw.allows(bounds, p)}
            for excluded in (None, (a, b), (-99, -99)):
                other = tw.different(bounds, excluded)
                self.assertEqual(other is not None, bool(allowed-{excluded}))
                if other is not None:
                    self.assertIn(other, allowed-{excluded})

    def test_only_one_predecessor_remains(self):
        self.assertEqual(tw.different((0, 0, ((-1, 0),)), (0, 0)), (0, -1))
        self.assertEqual(tw.different((0, 0, ((0, -1),)), (0, 0)), (-1, 0))
        self.assertIsNone(tw.different((-99, -99, ()), (-99, -99)))
        self.assertIsNone(tw.different((100, 100, ((100, 100),)), None))

    def test_open_examples_only(self):
        case, goal = next(cd.corpus())
        for tag, current in r31.changes(case):
            expected, _ = r31.reference(current, goal)
            with patch.object(cd, "control", side_effect=AssertionError), \
                    patch.object(cd, "possible", side_effect=AssertionError):
                actual = tw.Search(current, goal).run()
            self.assertEqual(expected, actual)
            self.assertEqual(actual.status, "refuted" if tag == "change" else "planned")
