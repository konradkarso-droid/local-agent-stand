"""R11. Проверка слепого выбора, учёта переносов и точности оптимизации."""
from collections import Counter
from fractions import Fraction
from itertools import product
import unittest

from construction.research import error_exchange as ex, r08, r11
from construction.research.comparison_boards import Boards
from construction.research.comparison_library import Site, Unit


def fixture():
    known = Site("Name", "int", "direct", "If")
    odd = Site("Name", "str", "Or", "If")
    boards = Boards()
    boards.extend(Unit(str(i), (known,), ("Gt" if i else "Lt",)) for i in range(3))
    return boards, (known, odd, known, odd)


def jobs():
    high = (Fraction(9, 10),) * 10
    mixed = (Fraction(0), Fraction(2, 3), Fraction(1, 4))
    return [ex.Job(0, 10, 2, high, high), ex.Job(1, 0, 0, mixed, mixed)]


class ErrorExchange(unittest.TestCase):
    def test_schedule_never_sees_answers(self):
        boards, sites = fixture()

        class Masked:
            @property
            def answers(self):
                raise AssertionError("Неоплаченный ответ")

        unit = Masked()
        unit.shape, unit.sites = "x", sites
        frozen = r08.freeze(boards.positive, [unit, unit])
        result = r11.schedule(frozen, boards, {})
        for label in ("Gt", "Lt"):
            changed = r08.freeze(boards.positive, [Unit("x", sites, (label,) * 4)])
            self.assertEqual(result, r11.schedule(changed, boards, {}))

    def test_reads_only_mask_once_in_original_coordinates(self):
        boards, sites = fixture()
        reads = []

        class Guarded:
            def __getitem__(self, j):
                if j not in (1, 2):
                    raise AssertionError("Неоплаченный знак")
                reads.append(j)
                return "Lt"

        frozen = r08.freeze(boards.positive, [Unit("x", sites, Guarded())])
        output = r11.apply(frozen, {(0, 0), (0, 3)})
        self.assertEqual(reads, [1, 2])
        self.assertEqual(output, (("Lt", None, "Gt", "Lt"),))

    def test_transfer_requires_opposite_directions_floor_and_cap(self):
        for removed, added in (
                ([(0, 2)], []), ([(0, 0)], [(1, 1)]), ([(0, 2)], [(0, 3)]),
                ([(0, 2)], [(1, 5)]), ([(0, 2), (0, 3)], [(1, 1), (1, 2)])):
            change = ex.Change(frozenset(removed), frozenset(added), Counter())
            with self.assertRaises(ValueError):
                r11.mask(jobs(), change)

    def test_probe_and_completion_have_same_cost_but_different_targets(self):
        source = jobs()
        variants = {m: ex.plan(source, m) for m in ex.MODES}
        for change in variants.values():
            selected = r11.mask(source, change)
            self.assertEqual(len(selected), 10)
            self.assertTrue({(0, 0), (0, 1)} <= selected)
        self.assertEqual(variants["probe"].added, {(1, 2)})
        self.assertEqual(variants["force"].added, {(1, 0)})
        self.assertEqual(variants["exchange"].added, {(1, 0)})
        self.assertEqual(variants["force"].removed, variants["probe"].removed)
        protected = [ex.Job(0, 10, 10, source[0].ordinary, source[0].fitted), source[1]]
        self.assertFalse(ex.plan(protected, "force").added)

    def test_frontier_matches_exhaustive_search_with_negative_gains(self):
        scores = ([0, -2, -3], [0, -4, -4, -4], [0, -2, -8])
        options = [(i, range(len(row)-1), row) for i, row in enumerate(scores)]
        for limit in range(9):
            best, trace = ex.frontier(options, limit, Counter())
            for n, value in enumerate(best):
                exhaustive = max(sum(row[t] for row, t in zip(scores, counts))
                                 for counts in product(*(range(len(r)) for r in scores))
                                 if sum(counts) == n)
                taken = ex.recover(trace, n)
                sizes = Counter(i for i, _ in taken)
                self.assertEqual(len(taken), n)
                self.assertEqual(sum(row[sizes[i]] for i, row in enumerate(scores)), value)
                self.assertEqual(value, exhaustive)

    def test_original_order_preserves_recipients_and_counts(self):
        change = ex.Change(frozenset({(0, 2)}), frozenset({(1, 2)}), Counter())
        control = ex.original_order(jobs(), change)
        self.assertEqual(change.removed, control.removed)
        self.assertEqual(control.added, {(1, 0)})

    def test_diagnostic_scores_wrong_hint_without_counting_a_blank(self):
        a, b = jobs()
        tags = ((0, "Lt", True, False), (1, "Gt", False, False))
        stats, repairs = r11.diagnostic([a, b], [((), (), ()), ((), (), tags)], {(1, 2)})
        self.assertEqual((stats["first"], stats["warned"], stats["fitted"]), (0, 0, 1))
        self.assertEqual((stats["tp"], stats["tn"], stats["errors"]), (1, 1, 1))
        self.assertEqual(repairs, [2])

    def test_training_overlap_fails_before_scoring(self):
        _, sites = fixture()
        unit = Unit("same", sites, ("Lt",) * len(sites))
        with self.assertRaisesRegex(ValueError, "Повтор"):
            r11.calibrate([[(0, (unit,)), (1, (unit,))]])

    def test_closed_loop_preserves_baseline_and_bound(self):
        boards, sites = fixture()
        units = [Unit(str(i+10), sites, ("Gt", "Eq", "Lt", "Lt")) for i in range(12)]
        prepared = r08.freeze(boards.positive, units)
        results = r11.assess(prepared, r11.schedule(prepared, boards, {}))
        for row in results["budgets"].values():
            for q in row["queues"].values():
                baseline = q["modes"]["base"]
                for stats in q["modes"].values():
                    self.assertLessEqual(stats["moved"], row["reads"] // 10)
                    self.assertLessEqual(stats["gained"], stats["gain_ceiling"])
                    self.assertEqual(stats["exact"] - baseline["exact"], stats["gained"] - stats["lost"])
                    self.assertEqual(stats["matched"] - baseline["matched"], stats["plus"] - stats["minus"])
