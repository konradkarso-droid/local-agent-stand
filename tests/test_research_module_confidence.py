"""R14. Независимость голосов, устойчивость порога, изоляция контроля."""
from fractions import Fraction
from pathlib import Path
import unittest
from unittest.mock import patch

from construction.research import module_confidence as mc, r08, r11, r14
from construction.research.comparison_boards import Boards
from construction.research.comparison_library import Site, Unit


def fixture():
    known = Site("Name", "int", "direct", "If")
    other = Site("Call", "int", "direct", "If")
    boards = Boards()
    boards.extend(Unit(str(i), (known,), ("Gt",)) for i in range(3))
    return known, other, boards


class ModuleConfidence(unittest.TestCase):
    def test_equal_nested_groups_do_not_amplify_support(self):
        for symbol in ("Eq", "NotIn", "Gt"):
            key = (2, symbol, True, True)
            table = {(2,): dict(hits=114, total=156)}
            table.update({key[:n]: dict(hits=8, total=8) for n in (2, 3, 4)})
            expected = (8 + 8 * Fraction(115, 158)) / 16
            self.assertEqual(mc.distinct(key, table), expected)
            self.assertLess(mc.distinct(key, table), Fraction(19, 20))
            self.assertGreater(r11.reliability(key, table), Fraction(19, 20))
            table[key] = dict(hits=4, total=4)
            self.assertEqual(mc.distinct(key, table), (4 + 8 * expected) / 12)

    def test_file_weights_and_worst_removal_match_exhaustive_search(self):
        files = {i: dict(total=n, hits=k) for i, (n, k) in enumerate(
            [(1000, 1000), (3, 2), (1, 0), (1, 1), (10, 9)])}
        rates = [Fraction(r["hits"], r["total"]) for r in files.values()]
        expected = min((sum(rates)-p) / (len(rates)-1) for p in rates)
        self.assertEqual(mc.worst_without_one(files), expected)
        files[0] = dict(total=1, hits=1)
        self.assertEqual(mc.worst_without_one(files), expected)
        files.pop(1)
        self.assertIsNone(mc.worst_without_one(files))

    def test_missing_leaf_and_warning_have_separate_vetoes(self):
        high = Fraction(49, 50)
        absent = mc.Estimate(high, high, None, False)
        warned = mc.Estimate(high, high, Fraction(1), True)
        self.assertEqual(absent.confidence("audit", False), high)
        self.assertFalse(absent.confidence("files", False))
        self.assertEqual(warned.confidence("files", False), high)
        self.assertFalse(warned.confidence("stable", False))
        clean = mc.Estimate(high, high, Fraction(24, 25), False)
        self.assertEqual(clean.confidence("stable", True), Fraction(24, 25))
        self.assertFalse(clean.confidence("strict", True))

    def test_negative_requires_the_same_context_and_predicted_sign(self):
        known, other, boards = fixture()
        frozen = r08.freeze(boards.positive, [Unit("x", (known,), ("Lt",))])
        profiles, _ = r11.features(frozen, boards, {})
        key = profiles[0][2][0]
        cell = mc.Estimate(Fraction(1), Fraction(1), Fraction(1), False)
        for error, expected in (((known, "Gt"), 0), ((other, "Gt"), 1), ((known, "Lt"), 1)):
            scores, _ = mc.weights(frozen, profiles, {key: cell}, {error})
            self.assertEqual(scores["negative"][0][0], expected)
            self.assertEqual(scores["audit"][0][0], 1)

    def test_control_uses_visible_features_only(self):
        site, other, boards = fixture()

        class Masked:
            @property
            def answers(self):
                raise AssertionError("Скрытый ответ")

        unit = Masked()
        unit.shape, unit.sites = "x", (site, other) * 7
        frozen = r08.freeze(boards.positive, [unit])
        decision = r14.schedule(frozen, boards, {}, {}, set())
        for sign in ("Eq", "Gt"):
            new = r08.freeze(boards.positive, [Unit("x", unit.sites, (sign,) * 14)])
            self.assertEqual(decision, r14.schedule(new, boards, {}, {}, set()))

    def test_cross_sample_and_within_sample_duplicates_both_removed(self):
        def unit(shape):
            return Unit(shape, (), ())
        groups = {"a": [unit(k) for k in "aabcde"], "b": [unit(k) for k in "df"]}
        kept, counts = r14.split(groups, {"b"}, {"c"})
        self.assertEqual(kept, {"a": (unit("e"),), "b": (unit("f"),)})
        self.assertEqual(counts["a"], dict(raw=6, training=1, previous=1, repeated=3, unique=1))

    def test_bytes_are_verified_before_parsing(self):
        with patch.object(Path, "is_file", return_value=True), patch.object(
                Path, "read_bytes", return_value=b"raise Exception()"):
            with self.assertRaisesRegex(ValueError, "CPython"):
                r14.read(Path("."), ["a"], "wrong digest")

    def test_divergence_between_calibration_and_file_totals_stops_run(self):
        with self.assertRaisesRegex(RuntimeError, "Опора"):
            mc.estimates({(3, "Lt", False, True): dict(hits=2, total=3)}, {})

    def test_abstention_is_not_evidence_of_gain(self):
        trial = dict(moved=0, matched=10, gained=0, lost=0, new_false=0)
        modes = {"base": dict(matched=10), "stable": trial}
        rows = [dict(control=name, novel=False, budgets={2: {"queues": {"pooled": {"modes": modes}}}})
                for name in r14.SAMPLES]
        self.assertEqual(set(r14.verdict(rows).values()), {"abstain"})
        trial.update(moved=1, gained=1)
        self.assertEqual(set(r14.verdict(rows).values()), {"passed"})
        trial.update(lost=1, new_false=1)
        self.assertEqual(set(r14.verdict(rows).values()), {"failed"})
