"""Сводка R75 не должна скрывать потерю решения за ростом общего счётчика."""
import unittest
from construction.research.compare75 import compare, read_trace


class TraceTest(unittest.TestCase):
    def test_equal_totals_can_hide_a_lost_answer(self):
        before = {"a": ("UNIQUE", 43), "b": ("BUDGET", 41)}
        with self.assertRaises(ValueError):
            compare(before, {"b": before["a"], "a": before["b"]})
        with self.assertRaises(ValueError):
            compare(before, {"a": before["a"], "c": before["b"]})

    def test_duplicate_missing_or_over_budget(self):
        for text in ("case a UNIQUE 44", "case a UNIQUE 0", "case a NEW 5", "",
                     "case a UNIQUE 9\ncase a UNIQUE 9"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                read_trace(text.splitlines(), 1)

    def test_spare_probes_can_resolve_a_previous_stop(self):
        old = read_trace(["case a BUDGET 35", "case b EXHAUSTED 23"], 2)
        new = read_trace(["case b EXHAUSTED 23", "case a UNIQUE 42", "stops={}"], 2)
        self.assertEqual(compare(old, new)["BUDGET", "UNIQUE"], 1)
        new["b"] = ("EXHAUSTED", 24)
        with self.assertRaises(ValueError):
            compare(old, new)
