from collections import Counter
import unittest

from construction import engine, study
from construction.research import r55
from construction.research.number_questions import Node


class RepeatRoute(unittest.TestCase):
    def test_exact_candidates_can_agree_on_weak_control(self):
        ordinary = ("+", ("*", 0, 1), 2)
        repeated = ("+", ("*", ("*", 0, 0), 1), 2)
        keys = {t: engine.signature(t) for t in (ordinary, repeated)}
        opening = (1, 3, 7)
        self.assertEqual({study.evaluate(k, opening) for k in keys.values()}, {10})
        results = dict(r55.outcomes(Node((ordinary,)), keys, opening, ((4, 3, 7),)))
        self.assertEqual(results[keys[ordinary]], ("right", 0, False, False))
        self.assertEqual(results[keys[repeated]], ("wrong", 0, False, True))

    def test_unmatched_reply_is_open_and_retry_uses_the_second_question(self):
        # У третьего и четвёртого правил одинаковое первое наблюдение.
        rows = ((1, 4), (2, 4), (3, 5), (3, 6))
        def build(mode):
            return r55.planner(lambda r, q: r[q[0]], set(rows[:2]), ((0,),), ((0,), (1,)),
                               mode, Counter())(rows)
        original = build("window")
        self.assertEqual(dict(original.branches)[3], Node(()))
        retried = build("retry")
        self.assertEqual(r55.r39.deadlines(retried), dict(zip(rows, (1, 1, 2, 2))))
        guarded = build("guard")
        self.assertEqual(r55.r39.deadlines(guarded), r55.r39.deadlines(retried))

    def test_automatic_expansion_survives_every_followup(self):
        # Обычный каталог исключён ещё на открытой строке.
        rows = ((1, 2), (1, 3), (2, 2), (2, 3))
        route = r55.planner(lambda r, q: r[q[0]], {(9, 9)}, ((0,),), ((0,), (1,)),
                            "window", Counter())
        self.assertEqual(r55.r39.deadlines(route(rows)), dict.fromkeys(rows, 2))

    def test_zero_budget_for_previously_unique_rule(self):
        rows = ((4, 3), (4, 5))
        work = Counter()
        route = lambda mode: r55.planner(lambda r, q: r[q[0]], {rows[0]}, ((0,),),
                                         ((0,), (1,)), mode, work)(rows)
        self.assertEqual(route("guard"), Node(rows[:1]))
        self.assertEqual(work["fallback"], 1)
        self.assertEqual(route("explicit").point, (1,))

    def test_hidden_and_used_inputs_forbidden(self):
        for row in ((1,), (2,)):
            tree = Node((0,), row, ((1, Node((0,))),))
            with self.assertRaises(ValueError):
                list(r55.outcomes(tree, {0: engine.signature(0)}, (1,), ((2,),)))

    def test_fresh_openings_and_windows_order(self):
        for n in (3, 4):
            rows = r55.openings(n)
            self.assertEqual(len(set(rows["next"])), 8)
            self.assertFalse(set(rows["next"]) & set(rows["F29"]))
            self.assertTrue(all(len(set(row)) == n for row in rows["next"]))
            self.assertEqual(r55.probes(n)[1], (1,) + (0,)*(n-1))
            self.assertEqual(set(r55.probes(n)), set(engine.ordinary(n)))

    def test_comparison_detects_missing_or_incorrect_values(self):
        groups = {"old": {"right": 1}, "new": {"right": 1}}
        data = [{"n": 3, "set": "F29", "results": {"window": groups, "explicit": groups}}]
        rows = [f"3 F29 {i} 1 0 0 0 0 0 0 1" for i in range(2)]
        self.assertEqual(r55.compare(rows, data)["first"], 0)
        self.assertRaises(ValueError, r55.compare, rows[:1], data)
        self.assertRaises(ValueError, r55.compare, rows[:1] + ["3 F29 1 0 0 1 0 0 0 0 1"], data)
