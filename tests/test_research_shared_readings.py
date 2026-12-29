"""R08. Планирование без ответов и проверка обоих типов потолков."""
from fractions import Fraction
from itertools import product
import unittest

from construction.research import r08, shared_readings as pool
from construction.research.comparison_library import Library, Site, Unit


def fixture():
    library = Library()
    sites = (Site("Name", "int", "direct", "If"), Site("Call", "str", "Or", "If"))
    for j in range(3):
        library.learn(Unit(str(j), sites, ("Eq" if j else "Gt", "Lt")))
    blank = Site("Subscript", "float", "And", "If")
    return library, (sites[1], blank, sites[0])


class SharedReadings(unittest.TestCase):
    def test_blind_plans_match_even_if_all_answers_change(self):
        library, sites = fixture()

        class Masked:
            @property
            def answers(self):
                raise AssertionError("Раннее обращение к знакам")

        unit = Masked()
        unit.shape, unit.sites = "x", sites
        frozen = r08.freeze(library, [unit, unit])
        plan, = frozen[2]
        self.assertEqual(plan.positions, (1, 2, 0))
        self.assertEqual(plan.signs, ("Eq", "Lt"))
        for answers in (("Eq", "Gt", "Gt"), ("Lt", "Lt", "Eq")):
            new = r08.freeze(library, [Unit("x", sites, answers)])
            self.assertEqual(new[2:], frozen[2:])

    def test_conflicting_duplicates_stop_after_freeze(self):
        library, sites = fixture()
        subjects = [Unit("x", sites, (sign,) * 3) for sign in ("Eq", "Gt")]
        frozen = r08.freeze(library, subjects)
        with self.assertRaisesRegex(ValueError, "различными ответами"):
            r08.inspect(*frozen)

    def test_reliability_uses_out_of_fold_votes_and_no_test_data(self):
        _, sites = fixture()
        batch = [[(i, (Unit(str(i), sites, ("Lt", "Eq", "Gt")),)) for i in range(5)]]
        table, _ = r08.calibrate(batch)
        self.assertEqual(table[-1], (15, 15))
        self.assertEqual(r08.rates(table)[-1], Fraction(16, 17))
        batch[0].append((0, batch[0][1][1]))
        with self.assertRaisesRegex(ValueError, "Повтор формы"):
            r08.calibrate(batch)

    def test_zero_utility_until_every_blank_is_filled(self):
        job = pool.Job(2, (Fraction(1, 2), Fraction(1)))
        scores = pool.utilities(job, [Fraction(1, 2)] * 5)
        self.assertEqual(scores, (0, 0, 250000000, 500000000, 1000000000))

    def test_dynamic_program_matches_exhaustive_search_including_tie_break(self):
        values = [(0, 0, 9), (3, 5, 6, 9), (0, 1, 9)]
        for base in product(*(range(len(v)) for v in values)):
            for floor in (base, (0, 0, 0), (0, base[1], 0)):
                chosen, _ = pool.optimize(values, base, floor)

                def score(ns):
                    return (sum(v[n] for n, v in zip(ns, values)),
                            -sum(abs(n-k) for n, k in zip(ns, base)))

                options = product(*(range(lo, len(v)) for lo, v in zip(floor, values)))
                best = max(score(ns) for ns in options if sum(ns) == sum(base))
                self.assertEqual(sum(chosen), sum(base))
                self.assertEqual(score(chosen), best)

    def test_protected_preserves_every_possible_old_match(self):
        jobs = [pool.Job(3, ()), pool.Job(0, (Fraction(1),) * 4),
                pool.Job(1, (Fraction(1, 2), Fraction(1)))]
        for cap, schedules in pool.allocate(jobs, r08.rates(r08.FROZEN)).items():
            old = schedules["weak"][0]
            kept = schedules["protected"][0]
            for counts, _ in schedules.values():
                self.assertEqual(sum(counts), sum(old))
                self.assertTrue(all(0 <= n <= j.size for n, j in zip(counts, jobs)))
            for job, was, now in zip(jobs, old, kept):
                if job.blanks <= was:
                    self.assertGreaterEqual(now, was)
        self.assertEqual(cap, 3)

    def test_scarcity_and_bad_order_are_different_failures(self):
        library, sites = fixture()
        units = [
            Unit("covered", sites, ("Lt", "Eq", "Eq")),
            Unit("order", sites, ("Gt", "Eq", "Eq")),
            Unit("cost", sites, ("Gt", "Eq", "Gt")),
            Unit("blanks", (sites[1],) * 3, ("Eq",) * 3),
        ]
        out = r08.inspect(*r08.freeze(library, units))
        row = out["budgets"][2]
        self.assertEqual(row["weak"]["exact"], 1)
        self.assertEqual(row["fixed_ceiling"], 2)
        self.assertEqual((row["blanks_over"], row["errors_over"], row["missed"]), (1, 1, 1))
        self.assertEqual(row["pooled_ceiling"], 3)
        for key in ("weak", "short", "pooled", "protected"):
            r = row[key]
            self.assertEqual(r["exact"] + r["mistaken"] + r["incomplete"], 4)
            self.assertEqual(r["matched"] + r["open"] + r["wrong"], out["sites"])
            self.assertEqual(r["matched"] - row["weak"]["matched"],
                             r["gained_signs"] - r["lost_signs"])
            self.assertLessEqual(r["exact"], row["prefix_ceiling"])
            self.assertLessEqual(row["prefix_ceiling"], row["pooled_ceiling"])
