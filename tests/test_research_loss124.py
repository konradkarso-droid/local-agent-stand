from itertools import combinations, product
import unittest

from construction.research.double116 import confirm
from construction.research.joint125 import (Symbol, compact, conflicts, cost, extend,
                                              options, protected, recover, symbols)
from construction.research.loss124 import panel, project
from construction.research.origin128 import counterexample


class TwoMissing(unittest.TestCase):
    def test_equal_finals_do_not_identify_a_pair(self):
        rows = ((1, 0, 5, 5, 11, 0, 5, 5), (2, 0, 5, 5, 12, 0, 5, 5))
        targets, groups = project(rows, ((0, 4),))
        self.assertEqual(groups, ((0, (0, 1)),))
        self.assertEqual(project(rows, ((0,), (4,)))[1], ())
        ids = groups[0][1]
        args = targets, ((5, 5), (5, 5)), ids, 0, (0, 1)
        self.assertEqual(("open", None), confirm(*args, (5, 5), True))
        table = ((0, 0), (1, 1))
        args = targets, table, ids, 0, (0, 1)
        self.assertEqual(("one", 0), confirm(*args, (0, 0), True))
        self.assertEqual(("conflict", None), confirm(*args, (1, 0), True))
        self.assertEqual(("open", None), confirm(*args, (0, None), True))
        # Точно это же наблюдение соответствует исправной второй истории.
        self.assertEqual(("one", 1), confirm(*args, (1, 1), True))
        self.assertEqual(1, counterexample(targets, ids, 0, table, 0))

    def test_reuse_across_two_independent_choices(self):
        # Вторая координата остаётся видимой при стирании первой пары
        # и наоборот. Для 9 путей нужно различать только соседей по строке и столбцу.
        values = tuple(product(range(3), repeat=2))
        rows = tuple((a, a + 1, 0, 0, b, b + 1, 0, 0) for a, b in values)
        targets, groups = project(rows, ((0, 1), (4, 5)))
        base = {g: (10, 20) for g in groups}

        def column(q):
            return ((0,) * len(rows) if isinstance(q, int)
                    else tuple(q.read(v) for v in (values if q.source == "plan" else rows)))

        edges = conflicts(targets, base, column)
        self.assertEqual(18, len(edges))
        candidates = product(options("plan", values, (0, 1), edges),
                             options("trace", rows, (0, 4), edges))
        plan = extend(targets, base, column, base, candidates)
        self.assertEqual(18, len(protected(targets, plan, column)))
        self.assertEqual((4, 2), cost(plan))
        # При порядке по строкам первый свободный номер даёт четыре метки.
        # Три возможны, но не уменьшают число битов при фиксированной длине.
        for pair in plan.values():
            self.assertTrue(all(len(set(column(q))) == 4 for q in pair))
        shorter = tuple((a + b) % 3 for a, b in values)
        self.assertTrue(all(shorter[i] != shorter[j] for i, j in edges))

    def test_five_mutually_competing_values_do_not_fit_in_two_bits(self):
        values = tuple((n,) for n in range(5))
        q = Symbol("trace", (0,), values)
        edges = tuple(combinations(range(5), 2))
        self.assertIsNone(compact(q, values, edges))
        full = compact(q, values, edges, 5)
        self.assertEqual(3, full.bits)
        self.assertEqual(5, len(set(map(full.read, values))))
        with self.assertRaises(ValueError):
            full.read((9,))

    def test_same_partition_with_other_names_is_not_a_second_measurement(self):
        values = ((1, 20), (1, 20), (3, 10))
        self.assertEqual(1, len(list(symbols("trace", values, (0, 1), 2, 4))))
        q = Symbol("trace", (0,), ((1,), (3,)))
        self.assertIsNone(compact(q, values, {(0, 1)}))

    def test_decode_without_world_number_and_without_arithmetic(self):
        rows = (("left", "start", "yes"), ("right", "stop", "yes"))
        masks = ((0, 1),)
        plan = {(0, (0, 1)): ("action", "result")}
        readings = {"action": 2, "result": 0}
        predictions = {"action": (2, 1), "result": (0, 1)}
        args = rows, (None, None, "yes"), masks, plan, predictions.__getitem__
        self.assertEqual(("open", None), recover(*args, self.fail))
        self.assertEqual(("one", ("left", "start")), recover(*args, readings.get, max_errors=1))
        readings["result"] = 1
        self.assertEqual(("conflict", None), recover(*args, readings.get, max_errors=1))
        readings.pop("result")
        self.assertEqual(("open", None), recover(*args, readings.get, max_errors=1))
        readings.update(action=1, result=1)
        self.assertEqual(("one", ("right", "stop")), recover(*args, readings.get, max_errors=1))
        self.assertEqual(("open", None), recover(*args, self.fail))
        self.assertEqual(("conflict", None), recover(rows, (None, None, "no"), *args[2:], self.fail))

    def test_survivors_alone_can_determine_the_pair(self):
        rows = ((1, 2, 3), (2, 3, 5))
        args = rows, (None, None, 5), ((0, 1),), {}, self.fail, self.fail
        self.assertEqual(("one", (2, 3)), recover(*args))
        with self.assertRaises(ValueError):
            recover(*args, max_errors=True)

    def test_transfer_is_explicit(self):
        self.assertIn("BridgePart128", panel(128))
        self.assertIn("BridgePart136", panel(136))
        with self.assertRaises(ValueError):
            panel(127)
