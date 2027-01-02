from collections import Counter
from dataclasses import replace
import unittest

from construction.research.catalog119 import forecasts
from construction.research.joint125 import Symbol, encode, recover
from construction.research.moved130 import Book
from construction.research.orders135 import exercise
from construction.research.port135 import binding, port, question, read_history, registration
from construction.research.rebuild109 import Case, rebuild
from construction.research.record120 import Helper, Mark
from construction.research.storage134 import save
from construction.research.translate131 import bijection, link, prepare


def example(revision, moved=False):
    a, b, reset = (1, 1, 0), (1, 2, 0), (0, 0, 0)
    pool = (b, a, reset) if moved else (a, b, reset)
    xs = (10, 0) if moved else (0, 10)
    outputs = (1, 1)
    paths, rows = rebuild(pool, xs, outputs)
    labels = tuple((i, 0, 0) for i in range(len(rows)))
    questions = (Symbol("plan", (0,), tuple((t[0],) for t in labels)),
                 Symbol("trace", (0,), tuple((r[0],) for r in rows)))
    plan = {(0, (0, 1, 2)): questions}
    case = Case("task", pool, xs, outputs, (3, 5), rows, forecasts(paths, (3, 5)))

    def column(q):
        return tuple(encode(q, t, r) for t, r in zip(labels, rows, strict=True))
    return Book((revision, 1, "task"), case, paths, ((0, 4),), plan, labels, column)


class Translate(unittest.TestCase):
    def setUp(self):
        self.a, self.b = example("A"), example("B", True)
        self.expected = self.a.name, self.b.name
        self.link = link(self.a, self.b, self.expected)
        self.masked = (None, 0, 1, 1, None, 0, 1, 1)

    def test_two_consistent_numbers_can_both_point_to_the_other_pair(self):
        rows = ((1, 0, 5, 5), (2, 0, 5, 5))
        plan = {(0, (0, 1)): ("plan", "trace")}
        def result(table):
            return recover(table, (None, None, 5, 5), ((0, 1),), plan,
                           lambda q: (0, 1), lambda q: 0, max_errors=1)
        self.assertEqual(result(rows), ("one", (1, 0)))
        self.assertEqual(result(rows[::-1]), ("one", (2, 0)))

    def test_old_values_in_new_coordinates(self):
        for mode in ("blind", "global", "local", "archive"):
            d = prepare(self.link, self.masked, mode, Counter())
            self.assertEqual(d.read(self.a.name, (0, 0)), ("open", None))
            expected = (12, 2) if mode == "blind" else (11, 1)
            self.assertEqual(d.read(self.a.name, (0, 0), max_errors=1), ("one", expected))
            for bad in ((0, None), (0, False), (1, 0), (0,), (0, 4)):
                self.assertIsNone(d.read(self.a.name, bad, max_errors=1)[1])
            self.assertIsNone(d.read(self.b.name, (0, 0), max_errors=1)[1])

    def test_local_relabelling_is_not_a_global_dictionary(self):
        self.assertIsNone(bijection((0, 1, 0), (1, 0, 2)))
        self.assertIsNone(bijection((1, 0, 2), (0, 1, 0)))
        self.assertEqual(bijection((0, 1), (1, 0)), {0: 1, 1: 0})

    def test_a_narrower_but_consistent_catalogue_is_not_a_permutation(self):
        b = self.b
        pool = b.case.pool[1:]
        paths, rows = rebuild(pool, b.case.inputs, b.case.outputs)
        self.assertTrue(paths)
        smaller = replace(b, case=replace(b.case, pool=pool, rows=rows), paths=paths)
        for wrong in (smaller, replace(b, labels=((0, 0, 0),) * len(b.paths)),
                      replace(b, case=replace(b.case, tests=(3,))),
                      replace(b, case=replace(b.case, inputs=(10, 10))), None):
            self.assertIsNone(link(self.a, wrong, self.expected))
            with self.assertRaises(ValueError):
                port(self.a, wrong, self.expected)
        self.assertIsNone(link(self.a, self.b, self.expected[::-1]))

    def test_prepared_plan_has_no_reference_to_the_missing_values(self):
        plan = port(self.a, self.b, self.expected)
        self.assertNotEqual(plan, self.b.plan)
        for k, j in enumerate(self.link.paths):
            digits = dict.fromkeys(next(iter(plan.values())), k)
            answer = recover(self.b.case.rows, self.masked, self.b.masks, plan,
                             self.b.column, digits.get, max_errors=1)
            self.assertEqual(answer, ("one", self.b.case.rows[j][::4]))
        back = port(replace(self.b, plan=plan), self.a, self.expected[::-1])
        self.assertEqual(back, self.a.plan)
        with self.assertRaises(ValueError):
            port(self.a, replace(self.b, plan={}), self.expected)
        with self.assertRaises(ValueError):
            port(self.a, replace(self.b, column=lambda q: (0, 0, 0)), self.expected)

    def test_all_orders_without_selecting_any_new_questions(self):
        saved = {q: self.a.column(q) for q in next(iter(self.a.plan.values()))}
        stats = Counter()
        exercise(self.a, saved, stats)
        self.assertEqual(stats, {"orders": 12, "restored": 36})

    def test_transfer_one_question_at_a_time(self):
        stages = ({0: 1, 1: 0},)
        self.assertEqual(question(Helper(0), (), stages), Helper(1))
        self.assertEqual(question(Mark(0, (8,)), (4,), stages), Mark(4, (8,)))
        self.assertEqual(question(17, (), stages), 17)
        with self.assertRaises(ValueError):
            question(Helper(3), (), stages)

    def test_history_does_not_authorise_a_different_revision(self):
        plans = {4: port(self.a, self.b, self.expected)}
        origin = registration("A", bytes(32), {4: self.a.plan})
        target = bytes([1]) * 32
        groups = {4: tuple(self.b.plan)}
        values = {4: dict.fromkeys(next(iter(plans[4].values())), 0)}
        block = save(binding(origin, "B", target), plans, values, "full")
        self.assertEqual(read_history(origin + block, origin, "B", target, groups), (plans, values))
        for ref, revision in ((bytes(32), "B"), (origin, "C")):
            with self.assertRaises(ValueError):
                read_history(ref + block, ref, revision, target, groups)
        with self.assertRaises(ValueError):
            read_history(origin + block, bytes(32), "B", target, groups)


if __name__ == "__main__":
    unittest.main()
