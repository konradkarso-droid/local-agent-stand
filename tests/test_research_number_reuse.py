"""R36. Не переносить старые переполнения, границы или режим округления."""
from dataclasses import replace
from itertools import product
import unittest

from construction.research import number_context as nc, r35
from construction.research.number_reuse import Ledger


class ReuseTests(unittest.TestCase):
    def test_all_ordered_pairs_at_the_edges(self):
        for row in r35.EXTREMES:
            for a, b in product(r35.contexts(), repeat=2):
                ledger = Ledger(count=False)
                ledger.calculate(a, row)
                self.assertEqual(ledger.calculate(b, row), nc.evaluate(b, row))

    def test_source_domain_is_not_a_certificate_for_next_domain(self):
        ledger = Ledger()
        ctx = nc.Context(0, True)
        row = (101, 2, 3, 5)
        first = ledger.calculate(ctx, row)
        self.assertEqual(ledger.calculate(replace(ctx, high=100), row).status, "outside")
        self.assertEqual(ledger.calculate(ctx, row), first)
        with self.assertRaises(ValueError):
            ledger.calculate(ctx, (101, True, 3, 5))

    def test_correction_in_both_directions_without_division(self):
        for row in ((-7, 1, 0, 3), (7, 1, 0, -3)):
            ledger = Ledger()
            for floor in (True, False, True):
                ctx = nc.Context(0, floor)
                self.assertEqual(ledger.calculate(ctx, row), nc.python_native(ctx, row))
            self.assertEqual((ledger.cost["divmod"], ledger.cost["corrections"]), (1, 2))

    def test_naive_must_fail_and_correct_key_must_not(self):
        row = (-7, 1, 0, 3)
        py, kt = nc.Context(0, True), nc.Context(32, False)
        for mode in ("naive", "exact", "partial"):
            ledger = Ledger(mode)
            ledger.calculate(py, row)
            self.assertEqual(ledger.calculate(kt, row) == nc.evaluate(kt, row), mode != "naive")
            ledger.reset()
            self.assertEqual(ledger.calculate(kt, row), nc.evaluate(kt, row))
