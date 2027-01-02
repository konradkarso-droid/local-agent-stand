from dataclasses import replace
from hashlib import sha256
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from construction.research.catalog119 import Report
from construction.research.delta138 import apply, difference, open_shared, store, unpack_patch
from construction.research.joint125 import Symbol
from construction.research.recipes136 import Problem, refine, restore, select, unresolved
from construction.research.rebuild109 import Case
from construction.research.record120 import Helper, Mark
from construction.research.storage134 import describe_plans, save


class Recipes(unittest.TestCase):
    def setUp(self):
        # Для двух вариантов на стенде без desktop подаём явное разбиение.
        # Полный опыт check138 и повтор с desktop используют штатный split.
        try:
            import code_gap_map
        except ModuleNotFoundError as e:
            if e.name != "code_gap_map":
                raise
            def two(ids, table, slots):
                self.assertEqual(ids, (0, 1))
                profiles = {i: {(0, 1)} if table[0][i] != table[1][i] else set() for i in slots}
                return profiles, None, None
            self.enterContext(patch.dict(sys.modules, {"code_gap_map": SimpleNamespace(split=two)}))
        self.ids = (0, 1)
        self.g, self.h = (0, self.ids), (1, self.ids)
        case = Case("k", (), (0,), (0,), (3, 5), ((0, 0), (1, 1)), ((0, 0), (1, 0)))
        self.p = Problem(1, case, (), (), case, (self.g, self.h), ())

    def test_one_divergence_is_not_enough(self):
        self.assertTrue(unresolved(self.p.packed, (3, 5), self.g))
        self.assertEqual(select(self.p, "task"), ((), (self.g, self.h)))
        self.assertEqual(select(self.p, "group"), ((), (self.g,)))
        with self.assertRaises(ValueError):
            restore({5: self.p}, "task", None, {})

    def test_already_protected_skips_the_kernel(self):
        c = replace(self.p.case, forecast=((0, 0), (1, 1)))
        p = replace(self.p, case=c, packed=c)
        self.assertFalse(unresolved(c, (3, 5), self.g))
        for mode in ("task", "group"):
            stats = {}
            self.assertEqual(restore({5: p}, mode, None, stats),
                             {5: {self.g: (3, 5), self.h: (3, 5)}})
            self.assertEqual(stats["questions"], 0)

    def test_existing_single_query_can_supply_region_for_a_pair(self):
        p = replace(self.p, singles=(self.g,))
        self.assertEqual(select(p, "group"), ((self.g,), ()))

    def test_region_correction_discriminates_twice(self):
        # Из 0 и 1 только второй вход различает x и 0. Уточнение добавляет 2.
        identity, zero = (1, 0, 0), (0, 0, 0)
        paths = ((identity,) * 3, (zero,) * 3)
        rows = ((1, 1, 1, 1), (0, 0, 0, 0))
        c = replace(self.p.case, rows=rows, tests=(0, 1), forecast=((0, 1), (0, 0)))
        p = replace(self.p, paths=paths, case=c, packed=c, labels=((0, 0, 0), (1, 1, 1)))
        extra = Report(p.labels, (), (), (2,), ())
        plan = refine(p, {}, {self.g: extra})
        self.assertEqual(plan, {self.g: (1, 2), self.h: (1, 2)})

    def test_correction_includes_question_types_order_and_alphabet(self):
        base = {5: {self.g: (1, 2), self.h: (2, 1)}, 6: {self.g: (1, 2)}}
        pair = Symbol("plan", (1,), ((0,), (1,)), (1, 0)), Mark(2, (0,))
        exact = {5: {self.g: pair, self.h: (2, 1)}, 6: {self.g: (Helper(1), -5)}}
        raw = difference(base, exact)
        copy = apply(base, unpack_patch(store("local", raw))[1])
        self.assertEqual(describe_plans(copy), describe_plans(exact))
        self.assertEqual(base[5][self.g], (1, 2))
        with self.assertRaises(ValueError):
            difference(base, dict(reversed(exact.items())))
        for data in (raw[:-1], raw + b"x", b""):
            with self.assertRaises(ValueError):
                apply(base, data)
        patch = store("held", raw)
        with self.assertRaises(ValueError):
            unpack_patch(patch, limit=len(raw)-1)
        for data in (patch[:-1], b"other" + patch[5:]):
            with self.assertRaises(ValueError):
                unpack_patch(data)

    def test_same_size_or_same_coverage_cannot_authorise_a_different_plan(self):
        data = b"catalogue"
        plans = {4: {self.g: (1, 2)}}
        block = save(sha256(data).digest(), plans, {}, "shared")
        self.assertEqual(open_shared(data, plans, block), {})
        with self.assertRaises(ValueError):
            open_shared(data, {4: {self.g: (2, 1)}}, block)
        with self.assertRaises(ValueError):
            open_shared(data+b"x", plans, block)


if __name__ == "__main__":
    unittest.main()
