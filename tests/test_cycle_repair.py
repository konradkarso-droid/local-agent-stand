"""Регрессии на самовлияние, неоднозначность и необоснованную выдачу."""
from itertools import combinations, product
from random import Random
import unittest

from construction import cycle_repair as cr, repair_demo, repair_study
from construction.feedback_runtime import finish, retry, run

MASK = ((0, 1, 50, 50, -3, 0), (1, 2, 50, 50, 3, 2))
RING = ((0, 1, 50, 49, 1, 1), (1, 2, 50, 49, 1, 2),
        (0, 2, 49, 50, 1, 0), (0, 3, 50, 50, -1, 0))
START = (50, 49, 49, 50)


class RepairTests(unittest.TestCase):
    def test_isolation_and_minimum(self):
        probes = list(cr.isolate(3, MASK))
        self.assertEqual(probes, [(50, 50, 0), (0, 50, 50)])
        groups = cr.requirements(MASK, [(50,)*3, *probes, *probes])
        self.assertEqual([len(groups[k]) for k in ("cycle", "stable")], [2, 1])
        plan = cr.search(MASK, groups["cycle"]+groups["stable"], mode="guided")
        self.assertEqual(plan.patch, (0,))
        self.assertEqual(plan.costs["forced"], 1)
        self.assertEqual(finish((50,)*3, MASK, plan.patch), "candidate 3 2 2 150")
        self.assertEqual(finish((50,)*3, MASK), "cycle 3 2 -")

    def test_two_independent_failures_require_both_rules(self):
        arcs = (MASK[0], (1, 2, 50, 50, -2, 2))
        cases = cr.requirements(arcs, cr.isolate(3, arcs))["cycle"]
        for mode in ("all", "trace", "memory", "guided"):
            self.assertEqual(cr.search(arcs, cases, mode=mode).patch, (0, 1))
            self.assertEqual(cr.search(arcs, cases, mode=mode, depth=1).status, "depth")

    def test_ambiguity_is_not_resolved_by_voting(self):
        cases = cr.requirements(RING, [START, *cr.isolate(4, RING)])["cycle"]
        open_plan = cr.search(RING, cases, mode="guided")
        self.assertEqual(open_plan.status, "ambiguous")
        with self.assertRaises(ValueError):
            _ = open_plan.patch
        plan, alternatives = repair_demo.diagnose(RING, START, (50,)*4)
        self.assertEqual([sum(a["final"]) for a in alternatives], [200, 197, 197])
        self.assertEqual(plan.patch, (0, 3))
        other, _ = repair_demo.diagnose(RING, START, (49, 49, 49, 50))
        self.assertEqual(other.status, "ambiguous")
        wrong, _ = repair_demo.diagnose(RING, START, (51, 49, 50, 50))
        self.assertEqual(wrong.status, "impossible")  # та же сумма, другие модули

    def test_cycle_followed_by_cycle_returns_no_answer(self):
        self.assertEqual(finish(START, RING, (3,)), "cycle 6 3 -")
        self.assertIsNone(cr.convergence_bound(4, RING, (3,)))
        self.assertIsNone(cr.convergence_bound(3, MASK, ()))
        self.assertEqual(finish(START, RING, (0, 3)), "candidate 6 3 4 200")

    def test_original_success_and_limit_bypass_retry(self):
        for base in product((48, 49, 50, 51), repeat=4):
            first, second = retry(base, RING, (0, 3))
            if first.status == "stable":
                self.assertIsNone(second)
                self.assertEqual(finish(base, RING, (0, 3)), finish(base, RING))
        wave = tuple((i, i+1, 50 if i == 0 else 51, 50, 1, i+1) for i in range(32))
        self.assertEqual(finish((50,)*33, wave, (0,)), "limit 32 0 -")

    def test_no_partial_solution_when_budget_exhausted(self):
        cases = cr.requirements(RING, [START, *cr.isolate(4, RING)])["cycle"]
        plan = cr.search(RING, cases, mode="guided", budget=3)
        self.assertEqual((plan.status, plan.alternatives), ("budget", ()))
        with self.assertRaises(ValueError):
            _ = plan.patch
        stable = cr.Requirement((40,)*3, (40,)*3)
        self.assertEqual(cr.search(MASK, [stable]).status, "unchanged")
        with self.assertRaises(ValueError):
            cr.search(MASK, [stable, stable])
        for bad in (True, -1, 3):
            with self.assertRaises(ValueError):
                run((50,)*3, MASK, snapshot=(bad,))
        for arcs in (MASK+MASK, ((0, 1, 0, 50, 1, 0),)):
            with self.assertRaises(ValueError):
                list(cr.isolate(3, arcs))

    def test_selective_full_and_independent_execution(self):
        for snapshot in ((), (3,), (0, 3), (2, 3), (1, 3)):
            for base in product((48, 49, 50, 51), repeat=4):
                states = repair_study.replay(base, RING, snapshot)
                for selective in (True, False):
                    r = run(base, RING, selective=selective, snapshot=snapshot)
                    self.assertEqual(states, r.states)
                    bound = cr.convergence_bound(4, RING, snapshot)
                    if bound is not None:
                        self.assertEqual(r.status, "stable")
                        self.assertLessEqual(r.steps, bound)

    def test_compare_every_minimum_with_enumeration(self):
        rng = Random(606)
        for _ in range(80):
            arcs = tuple((i, j, rng.randint(1, 3), rng.randint(1, 3),
                          rng.choice((-2, -1, 1, 2)), rng.choice((i, j)))
                         for i, j in combinations(range(4), 2))
            boards = [tuple(rng.randint(1, 3) for _ in range(4)) for i in range(6)]
            groups = cr.requirements(arcs, boards)
            cases = groups["cycle"] + groups["stable"]
            expected = []
            for n in range(7):
                expected = [s for s in combinations(range(6), n)
                            if all(c.accepts(run(c.base, arcs, snapshot=s)) for c in cases)]
                if expected:
                    break
            for mode in ("trace", "memory", "guided"):
                plan = cr.search(arcs, cases, depth=6, mode=mode)
                if expected == [()]:
                    self.assertEqual(plan.status, "unchanged")
                elif not expected:
                    self.assertEqual(plan.status, "impossible")
                else:
                    self.assertEqual(set(plan.alternatives), set(expected))

    def test_closed_inputs_do_not_overlap(self):
        used = [(50,)*3]
        rows = repair_study.control(used, 32)
        self.assertEqual(len(set(rows)), 256)
        self.assertTrue(set(used).isdisjoint(rows))
        with self.assertRaises(ValueError):
            repair_study.control(used, 32, count=729)
