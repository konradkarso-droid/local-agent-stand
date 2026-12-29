"""R10. Проверяем изоляцию, фиксированные чтения и ошибки завершения."""
from collections import Counter
import unittest

from construction.research import r08, r10, residual_votes as rv
from construction.research.comparison_boards import Boards
from construction.research.comparison_library import Site, Unit


def fixture():
    known = Site("Name", "int", "direct", "If")
    new = Site("Call", "int", "direct", "If")
    units = [Unit(str(i), (known,), ("Eq" if i else "Gt",)) for i in range(4)]
    boards = Boards()
    boards.extend(units)
    return known, new, boards, units


class ResidualVotes(unittest.TestCase):
    def test_blind_exclusion_by_shape_including_all_new_duplicates(self):
        class Masked:
            def __init__(self, shape):
                self.shape = shape

            @property
            def answers(self):
                raise AssertionError("Ответ до исключения")

        fresh, audit = r10.fresh_units(tuple(map(Masked, "abcdefab")), {"c"}, {"d", "e"})
        self.assertEqual([u.shape for u in fresh], ["f"])
        self.assertEqual(audit, dict(raw=8, training=1, previous=2, repeated=4, unique=1))

    def test_actual_access_is_the_paid_prefix_in_original_coordinates(self):
        known, new, boards, _ = fixture()
        sites = known, new, known, new
        plan = r08.forecast(boards.positive, [sites[j] for j in (0, 3, 1)], Counter())
        log = []

        class Guarded:
            def __getitem__(self, i):
                log.append(i)
                if i != 3:
                    raise AssertionError("Знак не оплачен")
                return "Lt"

        u = Unit("x", sites, Guarded())
        row = r10.purchase(u, (0, 3, 1), plan, 1)
        self.assertEqual(row.before, ("Lt", None, "Eq"))
        self.assertEqual(log, [3])
        for indices, n in (((0, 3, 1), 4), ((0, 3, 1), -1), ((0, 1, 1), 1)):
            with self.assertRaises(ValueError):
                r10.purchase(u, indices, plan, n)
        self.assertEqual(log, [3])

    def test_consensus_uses_only_paid_signs_and_refuses_conflict(self):
        _, new, boards, units = fixture()
        votes = rv.Votes(boards, units)
        for before, mode, last in (
                (("Gt", "Gt", None), "local", "Gt"),
                (("Gt", "Gt", None), "blend", "Gt"),
                (("Gt", "Lt", None), "blend", None),
                (("Gt", "Lt", None), "local", None)):
            row = rv.Row((new,) * 3, before, 2)
            result = rv.propose(votes, row, mode, r10.FROZEN, Counter())
            self.assertEqual(result, (*before[:2], last))
        unverified = rv.Row((new, new), (None, "Eq"), 0)
        self.assertEqual(rv.propose(votes, unverified, "local", r10.FROZEN, Counter()),
                         unverified.before)

    def test_backoff_requires_distinct_training_forms_and_obeys_warning(self):
        known, new, boards, units = fixture()
        copied = rv.Votes(boards, [units[1]] * 10)
        self.assertIsNone(copied.backoff(new, r10.FROZEN, Counter()))
        votes = rv.Votes(boards, units)
        costs = Counter()
        self.assertEqual(votes.backoff(new, r10.FROZEN, costs), "Eq")
        self.assertEqual(costs["level_3"], 1)
        self.assertEqual(costs["votes"], 4)
        self.assertEqual(votes.backoff(known, r10.FROZEN, Counter()), "Eq")
        boards.warnings[new.keys()[-1]] = {"Eq"}
        for mode in ("warning", "blend"):
            self.assertIsNone(votes.suggest(new, {}, mode, r10.FROZEN, Counter()))
        self.assertIsNone(votes.suggest(new, {new: {"Eq"}}, "blend", r10.FROZEN, Counter()))
        self.assertEqual(votes.suggest(new, {}, "supported", r10.FROZEN, Counter()), "Eq")

    def test_false_completion_due_to_old_error_counts_even_when_new_sign_right(self):
        rows = [rv.Row(("a", "b"), (None, "Gt"), 0)] * 4
        proposals = [("Eq", "Gt"), ("Gt", "Gt"), ("Eq", "Gt"), (None, "Gt")]
        labels = [("Eq", "Lt"), ("Eq", "Gt"), ("Eq", "Gt"), ("Eq", "Gt")]
        result = r10.measure(rows, proposals, labels, list("abcd"))
        self.assertEqual((result["gained"], result["false_fills"], result["old_only"]), (1, 2, 1))
        self.assertEqual((result["added_right"], result["added_wrong"], result["wrong"]), (2, 1, 2))
        self.assertEqual((result["loss"], result["saving"], result["left"]), (4, 0, 1))
        proposals[0] = labels[0]
        with self.assertRaisesRegex(RuntimeError, "прежний знак"):
            r10.measure(rows, proposals, labels, list("abcd"))

    def test_frozen_queues_and_oracle_upper_bound(self):
        known, new, boards, units = fixture()
        votes = rv.Votes(boards, units)
        control = [
            Unit("a", (new, new, known), ("Eq", "Eq", "Gt")),
            Unit("b", (new, new, known), ("Eq", "Eq", "Eq")),
            Unit("c", (known,), ("Eq",)),
        ]
        prepared = r08.freeze(boards.positive, control)
        decisions = r10.decide(prepared, votes)
        result = r10.assess(prepared, decisions)
        for cap, schedules in decisions.items():
            for name, (rows, variants) in schedules.items():
                self.assertEqual(tuple(row.paid for row in rows), prepared[3][cap][name][0])
                self.assertEqual(set(variants), set(rv.MODES))
                q = result["budgets"][cap]["queues"][name]
                self.assertTrue(all(v["gained"] <= q["repairable"] for v in q["modes"].values()))
        q = result["budgets"][1]["queues"]["weak"]
        self.assertEqual((q["open_functions"], q["repairable"], q["open_with_reads"]), (2, 1, 2))
        self.assertEqual(q["modes"]["local"]["gained"], 1)
        self.assertEqual(q["modes"]["local"]["false_fills"], 1)

    def test_success_requires_both_metrics_and_no_new_false_completion(self):
        none = {"left": 2}
        primary = {"saving": 1, "gained": 1, "false_fills": 0}
        queue = {"modes": {"none": none, r10.PRIMARY: primary}}
        rows = [dict(control="external", novel=False, budgets={2: {"queues": {"pooled": queue}}})]
        self.assertEqual(r10.verdict(rows), "confirmed")
        for key in ("saving", "gained", "false_fills"):
            old = primary[key]
            primary[key] = 1 - old
            self.assertEqual(r10.verdict(rows), "failed")
            primary[key] = old
        none["left"] = 0
        self.assertEqual(r10.verdict(rows), "no_residual")
