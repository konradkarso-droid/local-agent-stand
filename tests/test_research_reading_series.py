"""R09. Разделяем факты от платных чтений, прогнозы и последующее измерение."""
from collections import Counter
from fractions import Fraction
import unittest

from construction.research import r08, r09, reading_series as series
from construction.research.comparison_library import Library, Site, Unit


def blank(sites):
    n = len(sites)
    return series.Card(tuple(sites), (None,) * n, (Fraction(0),) * n, n)


def sample():
    known = Site("Name", "int", "direct", "If")
    odd = Site("Name", "str", "Or", "If")
    lib = Library()
    for i in range(3):
        lib.learn(Unit(str(i), (known,), ("Gt" if i else "Lt",)))
    return lib, [Unit("a", (odd, known, known), ("Eq", "Lt", "Gt")),
                 Unit("b", (odd,) * 4, ("Eq", "Eq", "Eq", "Lt")),
                 Unit("c", (known,) * 2, ("Gt", "Gt"))]


class ReadingSeries(unittest.TestCase):
    def test_only_one_paid_access_per_position(self):
        lib, units = sample()
        batch, _, forecasts, *_ = r08.freeze(lib, units)
        meter = r09.Meter(batch, forecasts, 1)
        for i, j in ((-1, 0), (0, -1), (3, 0), (0, 3)):
            with self.assertRaises(IndexError):
                meter.ask(i, j)
        self.assertEqual(meter.ask(0, 0), "Eq")
        with self.assertRaisesRegex(ValueError, "Повтор"):
            meter.ask(0, 0)
        with self.assertRaisesRegex(ValueError, "сверх"):
            meter.ask(0, 1)
        self.assertEqual(meter.left, 0)

    def test_each_of_the_fifteen_modes_spends_exactly_the_budget(self):
        lib, units = sample()
        frozen = r08.freeze(lib, units)
        runs = r09.decide(frozen)
        self.assertEqual(runs, r09.decide(frozen))
        report = r09.compare(frozen, runs)
        for cap, trials in runs.items():
            self.assertEqual(len(trials), 15)
            budget = sum(min(cap, len(u.sites)) for u in units)
            row = report["budgets"][cap]
            for name, (_, _, _, log) in trials.items():
                self.assertEqual(len(log), budget)
                metrics = row["modes"][name]
                self.assertEqual(sum(metrics[k] for k in ("open", "wrong", "matched")), 9)
                if name in series.RULES and name != "free":
                    self.assertFalse(metrics["changes"]["weak"]["lost"])
                for ref, delta in metrics["changes"].items():
                    old = row["modes"][ref]
                    self.assertEqual(metrics["exact"] - old["exact"], delta["gained"] - delta["lost"])
                    self.assertEqual(metrics["matched"] - old["matched"], delta["plus"] - delta["minus"])

    def test_unpaid_sign_cannot_influence_any_plan(self):
        lib, units = sample()
        frozen = r08.freeze(lib, units)
        for cap, trials in r09.decide(frozen).items():
            for mode, trial in trials.items():
                altered = []
                for i, (unit, f) in enumerate(zip(units, frozen[2], strict=True)):
                    labels = list(unit.answers)
                    for j, p in enumerate(f.positions):
                        if (i, j) not in trial[-1]:
                            labels[p] = "IsNot" if labels[p] != "IsNot" else "In"
                    altered.append(Unit(unit.shape, unit.sites, tuple(labels)))
                repeat = r09.decide(r08.freeze(lib, altered))[cap][mode]
                self.assertEqual(trial, repeat)

    def test_prior_confirmation_changes_only_the_next_choice(self):
        hinted = series.Card(("a", "a", "b"), ("Eq", "Eq", "Lt"),
                             (Fraction(1, 3), Fraction(1, 3), Fraction(1, 2)), 0)
        cards = [hinted, blank("cdef")]
        for first, second in (("Eq", 2), ("Gt", 1)):
            log = []

            def ask(i, j):
                log.append((i, j))
                return first if j == 0 else "Lt"

            _, _, costs = series.run(cards, 1, ask, rule=series.RULES["live"])
            self.assertEqual(log, [(0, 0), (0, second)])
            self.assertEqual((costs["prior_reads"], costs["updated"]), (1, 1))

    def test_copy_is_a_fallible_guess_local_to_one_function(self):
        cards = [blank("aaa"), blank("aaa")]
        reads = set()

        def ask(i, j):
            reads.add((i, j))
            return ("Gt", "Eq")[i]

        result = series.run(cards, 1, ask, rule=series.RULES["live"])
        self.assertEqual(result[0], (("Gt",) * 3, ("Eq",) * 3))
        self.assertEqual(reads, {(0, 0), (1, 0)})
        metrics, exact, _ = r09.score((*result, reads), [("Gt", "Gt", "Lt"), ("Eq",) * 3])
        self.assertEqual((metrics["copies"], metrics["bad_copies"]), (4, 1))
        self.assertEqual(exact, {1})

    def test_first_blank_must_be_paid_before_its_copies_count(self):
        tail, chances, gains = series.order(blank("aab"), 0, series.RULES["echo"], (), Counter())
        self.assertEqual(tail, [0, 2, 1])
        self.assertEqual(sum(gains), 3)
        scores = series.utility(0, tail, chances, gains, 0)
        self.assertEqual(scores[0:2], [0, 0])
        self.assertEqual(scores[2], round(series.SCALE * Fraction(28, 36)))
        self.assertEqual(scores[3], series.SCALE)

    def test_duplicate_forms_are_excluded_and_conflicts_stop_reporting(self):
        lib, units = sample()
        unique = r08.freeze(lib, units)
        unit = units[0]
        conflict = Unit(unit.shape, unit.sites, ("Is",) * 3)
        duplicate = r08.freeze(lib, units + [conflict])
        runs = r09.decide(duplicate)
        self.assertEqual(r09.decide(unique), runs)
        with self.assertRaisesRegex(ValueError, "различными ответами"):
            r09.compare(duplicate, runs)
