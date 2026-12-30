from construction.research import r43
import unittest
from types import SimpleNamespace


class Probe(unittest.TestCase):
    def test_pairs(self):
        rows = dict(r43.samples(SimpleNamespace(STOCK=1, BUY=2, TRIP=3, Case=lambda *a:a)))
        self.assertEqual(len(rows), 27)
        for i in range(12):
            a, b = [rows[f'{i}.{k}'] for k in range(2)]
            self.assertEqual(a[1][1].replace(str(a[3]), str(a[3]+1)), b[1][1])

    def test_strict(self):
        rows = {f'{i}.{k}':dict(ok=k or i==3) for i in range(12) for k in range(2)}
        self.assertEqual(r43.count(rows), [3])
