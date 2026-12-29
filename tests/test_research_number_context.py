"""R35. Условия деления, переполнение и отказ до расчётов."""
from dataclasses import replace
from itertools import product
import unittest

from construction.research import number_context as nc, r35


class NumberContexts(unittest.TestCase):
    def test_native_python_at_negative_denominators(self):
        for x, d, floor in product(range(-21, 22), range(-9, 10), (False, True)):
            row = (x, 1, 0, d)
            ctx = nc.Context(0, floor)
            self.assertEqual(nc.evaluate(ctx, row), nc.python_native(ctx, row))
        self.assertEqual(nc.division(-7, 3, nc.Context(32, False)), (-2, -1))
        self.assertEqual(nc.division(-7, 3, nc.Context(0, True)), (-3, 2))

    def test_overflow_division_add_and_final_discount(self):
        for width, minimum in ((32, nc.MIN32), (64, nc.MIN64)):
            ctx = nc.Context(width, False)
            self.assertEqual(nc.evaluate(ctx, (minimum, 1, 0, -1)).q, minimum)
            self.assertEqual(nc.evaluate(ctx, (-minimum-1, 1, 1, 3)).total, minimum)
        ctx = nc.Context(32, False, threshold=nc.MIN32, amount=1)
        self.assertEqual(nc.evaluate(ctx, (nc.MIN32, 1, 0, 1)).answer, nc.MAX32)

    def test_bounds_and_types(self):
        ctx = nc.Context(32, False, low=-100, high=100)
        self.assertEqual(nc.evaluate(ctx, (101, 2, 0, 0)).status, "outside")
        self.assertEqual(nc.evaluate(ctx, (-100, 2, 0, 0)).status, "zero")
        with self.assertRaises(ValueError):
            nc.evaluate(ctx, (True, 1, 0, 1))
        with self.assertRaises(ValueError):
            replace(ctx, width=8)
        with self.assertRaises(ValueError):
            replace(ctx, floor=1)

    def test_disjoint_inputs(self):
        all_rows = [r for _, rows in r35.groups() for r in rows] + list(r35.EXTREMES)
        self.assertEqual(len(set(all_rows)), 4114)
