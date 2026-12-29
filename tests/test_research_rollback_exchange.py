"""R16. Пробная доска не читает ответы. Оплачивается только итоговая маска."""
from collections import Counter
from fractions import Fraction as F
import unittest

from construction.research import next_evidence as e, r08, r11, r16, rollback_exchange as board
from construction.research.comparison_library import Site, Unit


def fixture(donors=2):
    # Первый пакет стоит одно чтение. Второй по R11 лучше, но по R08 не окупается.
    jobs = [r11.ex.Job(0, 1, 0, (F(4, 5),), (F(24, 25),)) for _ in range(donors)]
    jobs.extend([r11.ex.Job(0, 0, 0, (F(1, 10),), (F(1, 4),)),
                 r11.ex.Job(0, 0, 0, (F(99, 100),) * 2, (F(1, 10),) * 2),
                 r11.ex.Job(18, 18, 18, (0,) * 18, (0,) * 18)])
    visible = [board.Evidence((i,) * j.size, (1,) * j.size, j.fitted, j.fitted, j.fitted)
               for i, j in enumerate(jobs)]
    return jobs, visible


class Exchange(unittest.TestCase):
    def test_trial_rejected_and_smaller_whole_package_restored(self):
        jobs, visible = fixture()
        ordinary = board.plan(jobs, visible, "direct")
        self.assertEqual(ordinary.added, {(3, 0), (3, 1)})
        result = board.plan(jobs, visible, "robust")
        self.assertEqual(result.added, {(2, 0)})
        self.assertEqual(result.removed, {(0, 0)})
        self.assertEqual(len(e.mask(jobs, result)), 20)
        self.assertEqual(result.costs["veto"], 1)
        self.assertEqual(result.costs["trials"], result.costs["undos"])
        self.assertEqual(result.costs["edits"], result.costs["inverse_edits"])

    def test_no_forced_choice_and_no_arbitrary_split_of_equal_donors(self):
        jobs, visible = fixture()
        visible[1] = visible[0]
        result = board.plan(jobs, visible, "robust")
        self.assertFalse(result.removed or result.added)
        self.assertEqual((result.costs["tied"], result.costs["veto"]), (1, 1))

    def test_order_does_not_change_physical_slots_and_protection_is_respected(self):
        jobs, visible = fixture()
        for order in r16.orders(len(jobs)):
            result = board.plan([jobs[i] for i in order], [visible[i] for i in order], "robust")
            self.assertEqual({(order[i], j) for i, j in result.added}, {(2, 0)})
            self.assertEqual({(order[i], j) for i, j in result.removed}, {(0, 0)})
        jobs[0] = r11.ex.Job(0, 1, 1, jobs[0].ordinary, jobs[0].fitted)
        self.assertEqual(board.plan(jobs, visible, "robust").removed, {(1, 0)})

    def test_no_control_answers_in_features_or_simulation(self):
        site = Site("Name", "Name", "direct", "If")
        log = Counter()

        class Locked:
            def __getitem__(self, pos):
                log[pos] += 1
                return "In"

        unit = Unit("hidden", (site, site), Locked())
        f = r08.Forecast(r08.pool.Job(0, (F(1), F(1))), (0, 1), ("Eq", "Eq"))
        prepared = ([(unit, (0, 1))], [], [f], {}, {})
        weights = {"stable": [(0, 0)], "audit": [(F(1), F(1))], "distinct": [(F(1), F(1))]}
        front, _ = board.visible(prepared, weights, {(site, "Eq"): 5}, set())
        self.assertEqual(front[0].direct, (1, 1))
        guarded, _ = board.visible(prepared, weights, {(site, "Eq"): 5}, {(site, "Eq")})
        self.assertEqual(guarded[0].direct, (0, 0))
        job = r11.ex.Job(0, 1, 0, (F(1),) * 2, (F(1),) * 2)
        result = board.plan([job], front, "robust")
        self.assertFalse(log)
        self.assertEqual(r11.apply(prepared, e.mask([job], result)), (("In", "Eq"),))
        self.assertEqual(log, {0: 1})

    def test_training_counts_files_once_and_any_counterexample_blocks(self):
        site = Site("Name", "Name", "direct", "If")
        unit = Unit("first", (site, site), ("Eq", "Eq"))
        conflict = Unit("second", (site,), ("NotEq",))
        pairs = [(0, [unit, unit]), (1, [unit])]
        self.assertEqual(board.witnesses([pairs])[0], {(site, "Eq"): 2})
        self.assertEqual(board.witnesses([pairs + [(2, [conflict])]])[0], {})

    def test_group_price_is_indivisible(self):
        jobs, profiles = fixture()
        items = list(board.receiver_groups([jobs[2]] * 2, [profiles[2]] * 2, set(), 2, Counter()))
        self.assertIsNone(board.package(items, 1, Counter()))
        self.assertEqual(board.package(items, 2, Counter())[1], (0, 1))
