"""R13. Новый получатель, неприкосновенность ответов и причины отказа."""
from collections import Counter
from fractions import Fraction
from itertools import product
from pathlib import Path
import unittest
from unittest.mock import patch

from construction.research import next_evidence as e, r08, r13, r13_review
from construction.research.comparison_boards import Boards
from construction.research.comparison_library import Site, Unit
from construction.research.error_exchange import Change, Job, SCALE


def fixture():
    chances = (Fraction(3, 5),) * 9 + (Fraction(99, 100),)
    jobs = [
        Job(0, 10, 0, chances, chances),
        Job(0, 0, 0, (Fraction(1, 4),), (Fraction(1, 4),)),
        Job(2, 0, 0, (0, 0), (0, 0)),
    ]
    tags = ((4, "Lt", False, True),)
    profiles = [((), (), tags * 10), ((), (), tags), ((), (), ())]
    return jobs, profiles


class NextEvidence(unittest.TestCase):
    def test_one_spare_read_can_buy_an_unverified_function(self):
        jobs, profiles = fixture()
        old = e.plan(jobs, profiles, e.RULES["open_only"])
        new = e.plan(jobs, profiles, e.RULES["audit"])
        self.assertEqual(e.blocked(old, jobs), "budget")
        self.assertEqual(new.added, {(1, 0)})
        self.assertEqual(new.removed, {(0, 9)})
        self.assertEqual(len(e.mask(jobs, new)), 10)

    def test_nonpositive_gain_abstains(self):
        jobs, profiles = fixture()
        jobs[1] = Job(0, 0, 0, (1,), (Fraction(99, 100),))
        trial = e.plan(jobs, profiles, e.RULES["audit"])
        self.assertEqual(e.blocked(trial, jobs), "no_gain")
        self.assertEqual(e.mask(jobs, trial), {(0, n) for n in range(10)})

    def test_donor_eligibility_and_protected_prefix(self):
        jobs, profiles = fixture()
        profiles[0] = ((), (), ((4, "Lt", False, False),) * 10)
        self.assertEqual(e.blocked(e.plan(jobs, profiles, e.RULES["known"]), jobs), "threshold")
        donor = jobs[0]
        jobs[0] = Job(0, 10, 10, donor.ordinary, donor.fitted)
        self.assertEqual(e.blocked(e.plan(jobs, profiles, e.RULES["audit"]), jobs), "no_donor")

    def test_partial_wrong_way_or_duplicate_donor_stops(self):
        jobs, _ = fixture()
        for gone, new in (([(0, 0)], [(2, 0)]), ([(0, 0)], [(0, 9)]),
                          ([(1, 0)], [(0, 0)]), ([], [(1, 0)])):
            trial = Change(frozenset(gone), frozenset(new), Counter())
            with self.assertRaises(ValueError):
                e.mask(jobs, trial)

    def test_optimizer_matches_all_subsets_and_prefers_fewer_reads(self):
        items = [(0, 1, 20), (1, 2, 35), (2, 1, 15), (3, 3, 40)]
        for limit in range(7):
            charges = [Fraction(k*k, SCALE) for k in range(limit+1)]
            n, selected = e.optimize(items, charges, Counter())
            expected = []
            for flags in product((False, True), repeat=len(items)):
                cost = sum(w for i, w, _ in items if flags[i])
                gain = sum(v for i, _, v in items if flags[i])
                if cost <= limit:
                    expected.append((gain-cost*cost, -cost))
            self.assertEqual(sum(items[i][1] for i in selected), n)
            self.assertEqual((sum(items[i][2] for i in selected)-n*n, -n), max(expected))

    def test_scheduling_never_asks_for_answers(self):
        site = Site("Call", "int", "direct", "If")
        boards = Boards()
        boards.extend(Unit(str(i), (site,), ("Lt",)) for i in range(3))

        class Hidden:
            @property
            def answers(self):
                raise AssertionError("Ответ до фиксации плана")

        unit = Hidden()
        unit.shape, unit.sites = "x", (site,) * 12
        plan = r13.schedule(r08.freeze(boards.positive, [unit]), boards, {})
        for answer in ("Eq", "Lt"):
            changed = Unit("x", unit.sites, (answer,) * 12)
            self.assertEqual(plan, r13.schedule(r08.freeze(boards.positive, [changed]), boards, {}))

    def test_owner_locator_follows_unit_order_and_does_not_execute_source(self):
        raw = b"raise Exception()\nclass A:\n def f(self, n):\n  return n > 1\n"
        (shape, where), = r13_review.locations(raw, "case.py")
        self.assertEqual(where, dict(path="case.py", function="f", start=3, lines=[4]))
        self.assertEqual(len(shape), 12)

    def test_different_source_bytes_block_new_control(self):
        with patch.object(Path, "is_file", return_value=True), patch.object(
                Path, "read_bytes", return_value=b"raise Exception()"):
            with self.assertRaisesRegex(ValueError, "CPython"):
                r13.read_sources(Path("."))
