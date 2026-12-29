"""R12. Защита снятия, полное покрытие получателей, изоляция свежей проверки."""
from fractions import Fraction
from pathlib import Path
import unittest
from unittest.mock import patch

from construction.research import donor_guard as guard, r08, r11, r12
from construction.research.comparison_boards import Boards
from construction.research.comparison_library import Site, Unit
from construction.research.error_exchange import Job


def fixture(p=Fraction(19, 20), need=5):
    # 100 чтений. Первое место — пропуск, второе входит в защищённый префикс.
    chances = (Fraction(0), Fraction(1)) + (p,) * 8
    donors = [Job(1, 10, 2, chances, chances) for _ in range(10)]
    tail = (Fraction(0),) * need
    jobs = donors + [Job(need, 0, 0, tail, tail)]
    profiles = [((), (), ((4, "Eq", False, True),) * 9)] * 10 + [((), (), ())]
    return jobs, profiles


class DonorGuard(unittest.TestCase):
    def test_exact_threshold_and_sum_bound_protect_paid_prefix(self):
        jobs, profiles = fixture()
        change = guard.plan(jobs, profiles, guard.RULES["cautious"])
        self.assertEqual(change.costs["risk_millionths"], 250000)
        self.assertEqual(change.added, {(10, j) for j in range(5)})
        self.assertEqual(len({i for i, _ in change.removed}), 5)
        self.assertTrue(all(j >= 2 for _, j in change.removed))
        self.assertEqual(len(r11.mask(jobs, change)), 100)

    def test_no_partial_payment_if_smallest_target_too_large(self):
        for p, need in ((Fraction(19, 20), 6), (Fraction(949, 1000), 1)):
            jobs, profiles = fixture(p, need)
            change = guard.plan(jobs, profiles, guard.RULES["cautious"])
            self.assertFalse(change.removed or change.added)
            self.assertEqual(change.costs["smallest"], need)
            self.assertLess(change.costs["allowed"], need)

    def test_unused_checks_are_returned_to_their_owners(self):
        jobs, profiles = fixture(need=3)
        jobs.append(jobs[-1])
        profiles.append(profiles[-1])
        change = guard.plan(jobs, profiles, guard.RULES["cautious"])
        self.assertEqual(change.costs["allowed"], 5)
        self.assertEqual(change.costs["risk_millionths"], 150000)
        self.assertEqual(change.removed, {(i, 2) for i in range(3)})
        self.assertEqual(change.added, {(10, j) for j in range(3)})

    def test_diagnostic_changes_donors_only(self):
        jobs, profiles = fixture()
        first = guard.plan(jobs, profiles, guard.RULES["cautious"])
        supports = [(Fraction(i+1, 10),) * 9 for i in range(10)] + [()]
        second = guard.same_volume(jobs, supports, first)
        self.assertEqual(first.added, second.added)
        self.assertEqual(len(second.removed), len(first.removed))
        self.assertTrue(first.removed.isdisjoint(second.removed))

    def test_unanimity_does_not_override_warning_or_unfamiliar_context(self):
        jobs, profiles = fixture()
        for tag in ((4, "Eq", True, True), (4, "Eq", False, False), (3, "Eq", False, True)):
            profiles[:-1] = [((), (), (tag,) * 9)] * 10
            change = guard.plan(jobs, profiles, guard.RULES["unanimous"])
            self.assertFalse(change.added)

    def test_new_false_completion_must_match_lost_donor(self):
        base = dict(lost=1, new_false=1, blanks_returned=0, filled_wrong=2,
                    minus=1, errors_returned=1, gained=1, plus=2, moved=5,
                    costs=dict(risk_millionths=100000))
        modes = {key: base.copy() for key in (*guard.RULES, "votes")}
        modes["base"] = dict(filled_wrong=1)
        row = dict(budgets={2: dict(queues={"pooled": dict(modes=modes)})})
        r12.verify(row)
        modes["cautious"]["new_false"] = 0
        with self.assertRaisesRegex(RuntimeError, "защита получателя"):
            r12.verify(row)

    def test_schedule_cannot_use_any_label(self):
        known = Site("Name", "int", "direct", "If")
        new = Site("Call", "str", "Or", "If")
        boards = Boards()
        boards.extend(Unit(str(i), (known,), ("Gt",)) for i in range(4))

        class Hidden:
            @property
            def answers(self):
                raise AssertionError("Доступ до фиксации")

        unit = Hidden()
        unit.shape, unit.sites = "x", (new, known, new)
        frozen = r08.freeze(boards.positive, [unit])
        decision = r12.schedule(frozen, boards, {})
        for label in ("Gt", "Lt"):
            changed = r08.freeze(boards.positive, [Unit("x", unit.sites, (label,)*3)])
            self.assertEqual(decision, r12.schedule(changed, boards, {}))

    def test_fresh_set_excludes_training_previous_and_all_its_internal_duplicates(self):
        source = b"""
def a(x): return x < 0
def b(x): return x < 1
def c(x): return len(x) < 1
def d(x): return abs(x) > 2
def e(x): return min(x) == 1
"""
        units = list(r12.r06.units(source))
        old = [("old", False, ([(units[2], (0,))],))]
        with patch.object(r12, "read_sources", return_value=[source]):
            fresh, audit = r12.holdout(None, old, {units[3].shape})
        self.assertEqual(fresh, (units[4],))
        self.assertEqual((audit["previous"], audit["training"], audit["repeated"]), (1, 1, 2))

    def test_wrong_snapshot_stops_before_parsing(self):
        with patch.object(Path, "is_file", return_value=True), patch.object(
                Path, "read_bytes", return_value=b"not Python!!!"):
            with self.assertRaisesRegex(ValueError, "CPython"):
                r12.read_sources(Path("."))

    def test_abstention_and_missing_control_are_not_success(self):
        trial = dict(moved=0, gained=0, lost=0, new_false=0)
        queue = {"modes": {"cautious": trial}}
        row = dict(control="forge", novel=False, budgets={2: {"queues": {"pooled": queue}}})
        self.assertEqual(r12.verdict([row]), {"forge": "abstain", "stdlib": "unavailable"})
        trial.update(moved=7, gained=1)
        self.assertEqual(r12.verdict([row])["forge"], "passed")
        trial.update(lost=1, new_false=1)
        self.assertEqual(r12.verdict([row])["forge"], "failed")
