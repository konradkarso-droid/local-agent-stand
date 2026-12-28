"""Граница без численного требования не открывает выдачу."""
from itertools import combinations, product
from random import Random
import unittest
from unittest.mock import Mock

from construction import cycle_bounds, cycle_scale, cycle_transfer, repair_study
from construction import scale_study, transfer_study
from construction.feedback_runtime import retry


class ScaleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pattern = transfer_study.archive()
        cls.old = {label: (arcs, len(boards[0])) for label, arcs, boards in repair_study.trials()}

    def selection(self):
        # В обычном CI может не быть пакета Forge. Проверяем контракт с P06.
        p06 = Mock()
        p06.protect.return_value = "rises"
        p06.best_cost.side_effect = lambda costs, current: min(costs, key=costs.get)
        return cycle_scale.Selection(p06, {True: ((False, True),)}, self.pattern)

    def test_select_once_and_stop_on_proof(self):
        auto = self.selection()
        arcs, size = self.old["close-16-6"]
        result = auto.diagnose(size, arcs, self.fail)
        self.assertEqual(auto.checked, ["rises"])
        auto.p06.protect.assert_called_once_with(cycle_scale.ORDERS, ((False, True),), "rules")
        self.assertEqual((result.status, result.bound), ("bounded", 13))
        self.assertEqual(result.evaluations, 0)
        with self.assertRaises(ValueError):
            _ = result.patch
        arcs, size = self.old["range-8-6"]
        auto = self.selection()
        result = auto.diagnose(size, arcs, self.fail)
        self.assertEqual(auto.checked, ["rises", "rules"])
        self.assertEqual(result.bound, 11)
        self.assertIsNone(result.probe)

    def test_no_proof_inside_limit(self):
        for label, bound in (("close-16-2", 71), ("close-16-10", 55), ("close-16-14", 47)):
            arcs, size = self.old[label]
            result = self.selection().diagnose(size, arcs, self.fail)
            self.assertEqual(result.bound, bound)
            with self.assertRaises(ValueError):
                _ = result.patch

    def test_witness_on_full_graph(self):
        arcs, size = self.old["range-16-6"]
        ask = Mock(return_value=None)
        auto = self.selection()
        result = auto.diagnose(size, arcs, ask)
        self.assertEqual(result.status, "need_goal")
        self.assertEqual(result.periods, (3, 3))
        self.assertEqual(result.probe, (0, 23, 30, 97, 0, 0, 0, 0, 0, 71))
        self.assertEqual(scale_study.audit(arcs, result.plan.patch, result.probe, None), (3, 3))
        ask.assert_called_once_with(result.probe)
        auto.p06.best_cost.assert_called_once()
        with self.assertRaises(ValueError):
            _ = result.patch

    def test_incoming_branch_and_shift(self):
        for spec, known in scale_study.scale_examples.DEMO:
            auto = self.selection()
            arcs = transfer_study.rules(spec)
            size = len(spec[1])
            self.assertIsNone(cycle_transfer.propose(self.pattern, size, arcs))
            self.assertEqual(list(cycle_scale.windows(size, arcs, budget=0)), [])
            result = auto.diagnose(size, arcs, lambda base: scale_study.transfer_examples.goal(arcs, base))
            self.assertEqual(auto.projection, "window")
            self.assertEqual({arcs[e][:2] for e in result.patch}, set(known))
        spec, _ = scale_study.transfer_examples.ring(5, 85, shift=6)
        result = self.selection().diagnose(6, transfer_study.rules(spec), self.fail)
        self.assertEqual(result.status, "bounded")
        with self.assertRaises(ValueError):
            _ = result.patch

    def test_no_fabricated_bound(self):
        arcs = transfer_study.rules(transfer_study.old.RING)
        self.assertFalse(dict(cycle_bounds.check(arcs, (), cycle_scale.LEVELS)))
        self.assertEqual(dict(cycle_bounds.check(arcs, (3,), cycle_scale.LEVELS)),
                         {"rises": None, "rules": None})
        with self.assertRaises(ValueError):
            list(cycle_bounds.check(arcs, (3,), ("unknown",)))
        base = transfer_study.old.START[3]
        self.assertEqual(retry(base, arcs, (3,))[1].period, 3)

    def test_small_graphs_against_independent_replay(self):
        # Отдельно проверяем оба доказательства для произвольных снимков,
        # в том числе замораживающих и положительные вклады.
        rng = Random(3783)
        for _ in range(160):
            arcs = tuple((i, j, rng.randint(1, 4), rng.randint(1, 4),
                          rng.choice((-2, -1, 1, 2)), rng.choice((i, j)))
                         for i, j in combinations(range(4), 2))
            patch = tuple(e for e, a in enumerate(arcs) if a[4] < 0 or rng.randrange(6) == 0)
            bounds = [v for _, v in cycle_bounds.check(arcs, patch, cycle_scale.LEVELS)
                      if v is not None]
            if not bounds:
                continue
            for base in product(range(5), repeat=4):
                states = repair_study.replay(base, arcs, patch)
                self.assertEqual(states[-1], states[-2])
                self.assertLessEqual(len(states)-1, min(bounds))
