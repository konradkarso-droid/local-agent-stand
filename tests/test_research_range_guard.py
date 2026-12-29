"""R23. Перенос между масштабами и достаточное условие остановки."""
import unittest
from unittest.mock import patch

from construction.research import r23, r23_guard as guard


class RangeGuard(unittest.TestCase):
    def test_all_new_areas_are_distinct(self):
        seen = set()
        for lo, pairs in (*r23.samples(), *r23.reserve(), *guard.holdout()):
            for p in pairs:
                a, b, c, d = p
                self.assertTrue(a > c and b < d)
                n = a*(21-b)-c*(21-d)
                self.assertGreaterEqual(n, lo)
                self.assertNotEqual(n, 271)
                # Восстанавливаем силуэт множества по наименьшему допустимому
                # радиусу для каждого минимума или пустой строке.
                outline = tuple((b, d-1) if i <= c else (b, 20) for i in range(1, a+1))
                self.assertNotIn(outline, seen)
                seen.add(outline)
        self.assertEqual(len(seen), 2880)

    def test_impossible_before_any_split(self):
        rules = ((1, 1), (2, 1), (3, 1))
        due = dict.fromkeys(rules, 1)
        with patch.object(r23, "solve", side_effect=AssertionError):
            result, cost = guard.guarded((rules, due, due, 2))
        self.assertIsNone(result)
        self.assertEqual(cost["load_terms"], len(rules))

    def test_exact_load_can_still_require_the_wider_vocabulary(self):
        rules = ((1, 6), (4, 4), (4, 3), (6, 4))
        due = dict.fromkeys(rules, 2)
        data = (rules, due, due, 2)
        self.assertIsNone(r23.solve(data, False)[0])
        value, cost = guard.guarded(data)
        self.assertEqual(cost["fallback"], 1)
        self.assertEqual(cost["searches"], 2)
        self.assertEqual(value, r23.solve(data, True)[0])
        self.assertEqual(value[1], {0: (8, 0, 1, 2)})

    def test_loose_problem_needs_a_full_frontier(self):
        data, _ = r23.prepare((8, 9, 7, 17), False)
        old, _ = r23.automatic(data)
        new, cost = guard.guarded(data)
        self.assertEqual(max(old[1]), max(new[1]))
        self.assertEqual(old[1][56], (418, 3, 0, 7))
        self.assertEqual(new[1][56], (418, 1, 1, 7))
        self.assertEqual(cost["slack"], 1)
        self.assertEqual(cost["searches"], 1)
