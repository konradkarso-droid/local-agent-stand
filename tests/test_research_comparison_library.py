"""R06. Вариант ответа не должен попасть в признаки, поиск или контроль."""
from dataclasses import replace
from pathlib import Path
import tempfile
import unittest

from construction.research import comparison_library as rules, r06


def unit(text):
    item, = rules.units(text)
    return item


class TransferTests(unittest.TestCase):
    def setUp(self):
        self.lib = rules.Library()

    def test_operator_and_spelling_are_hidden(self):
        corpus = [unit(f"def f{i}(v{i}):\n if v{i} {op} {i}: return {i}")
                  for i, op in enumerate(("<", "<=", ">", ">=", "==", "!=", "is", "is not", "in", "not in"))]
        self.assertEqual(len({u.answers for u in corpus}), 10)
        self.assertEqual(len({u.shape for u in corpus}), 1)
        self.assertEqual(len({u.sites for u in corpus}), 1)

    def test_no_import_or_double_counting_nested_functions(self):
        code = ("raise AssertionError()\nclass C:\n def f(self, x):\n"
                "  def inner(y): return y < 1\n  return x > 0 and 1 < x < 5")
        u = unit(code)
        self.assertCountEqual(u.answers, ("Lt", "Gt"))
        self.assertEqual(len(u.sites), 2)

    def test_copy_does_not_confirm_or_enter_control(self):
        a = unit("def f(x): return x == 4")
        b = unit("def g(y): return y == 9")
        self.lib.learn(a)
        self.lib.learn(b)
        self.assertEqual(self.lib.frequency.total(), 1)
        self.assertIsNone(self.lib.predict(b.sites[0], "cascade"))
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "copy.py"
            path.write_text("def f(z): return z != 4\ndef g(z): return len(z) != 4\n")
            retained = list(r06.holdout([path, path], self.lib.shapes))
        self.assertEqual(len(retained), 1)
        self.assertEqual(retained[0].sites[0].left, "Call:len")

    def test_single_specific_dissent_cannot_be_erased_by_broader_agreement(self):
        special = unit("def f(x):\n if x != 1: raise ValueError")
        self.lib.learn(special)
        self.lib.learn(unit("def f(x): return x == 9"))
        self.lib.learn(unit("def f(x):\n y = 0\n return x == 2"))
        site, = special.sites
        self.assertIsNone(self.lib.predict(site, "exact"))
        self.assertEqual(self.lib.predict(site, "cascade"), "Eq")
        self.assertIsNone(self.lib.predict(site, "checked"))

    def test_conflict_returns_to_unknown(self):
        a = unit("def f(x): return x == 2")
        b = unit("def f(y):\n x = y\n return x != 3")
        self.lib.learn(a)
        self.lib.learn(b)
        for mode in r06.MODES:
            self.assertIsNone(self.lib.predict(a.sites[0], mode))
        with self.assertRaises(ValueError):
            self.lib.predict(a.sites[0], "other")

    def test_scoring_never_updates_experience(self):
        a = unit("def f(x): return x == 2")
        self.lib.learn(a)
        self.lib.learn(unit("def f(x):\n x += 2\n return x == 3"))
        prior = (dict(self.lib.frequency), len(self.lib.seen))
        altered = replace(a, answers=("NotEq",))
        self.assertEqual(r06.score(self.lib, (a, altered), "checked")[1], ["right", "wrong"])
        self.assertEqual((self.lib.frequency, len(self.lib.seen)), prior)

    def test_matched_comparison_separates_coverage_and_regressions(self):
        old = ["right", "wrong", "missing", "right"]
        new = ["wrong", "right", "right", "missing"]
        self.assertEqual(r06.paired(old, new), {"common": 2, "before": 1, "after": 1})
        self.assertEqual(r06.compare(old, new), {"gained": 2, "lost": 2, "new_errors": 1})


class BoardTests(unittest.TestCase):
    def setUp(self):
        from construction.research import comparison_boards
        self.module = comparison_boards
        self.boards = comparison_boards.Boards()

    def test_past_wrong_answer_becomes_warning_only_in_next_snapshot(self):
        a = unit("def f(x): return x == 2")
        b = unit("def f(x):\n y = 2\n return x == 3")
        c = unit("def f(x):\n y = 2\n z = 0\n return x != 1")
        self.boards.extend([a, b])
        self.assertEqual(self.boards.warnings, {})
        self.boards.extend([c])
        site, = c.sites
        self.assertEqual(self.boards.warnings[site.keys()[0]], {"Eq"})
        self.assertEqual(self.boards.positive.predict(site, "cascade"), "Eq")
        simultaneous = self.module.Boards()
        simultaneous.extend([a, b, c])
        self.assertEqual(simultaneous.warnings, {})

    def test_alternation_consumes_each_place_once(self):
        hint = self.module.Hint
        entries = (hint(0, "Lt", 0.9, 3), hint(1, "In", 0.7, 2),
                   hint(2, "Gt", 0.5, 0), hint(3, "GtE", 0.6, 0))
        def ids(policy):
            return [h.index for h in self.module.order(entries, policy)]
        self.assertEqual(ids("negative_first"), [0, 2, 1, 3])
        self.assertEqual(ids("positive_first"), [2, 0, 3, 1])
        self.assertEqual(ids("positive"), [2, 3, 1, 0])
        self.assertEqual(ids("negative"), [0, 1, 2, 3])
        for policy in self.module.POLICIES:
            self.assertCountEqual(ids(policy), range(4))
        with self.assertRaises(ValueError):
            tuple(self.module.order(entries * 2, "negative_first"))

    def test_blank_is_not_a_checked_forecast_and_novelty_is_a_separate_filter(self):
        self.boards.extend([unit("def f(x): return x == 2"),
                            unit("def g(x):\n y = 2\n return x == 3")])
        observed = unit("def g(x):\n if x == 0: return x != 4\n return len(x) < 3")
        trial = self.module.trial(self.boards, [observed])
        self.assertEqual(trial["costs"]["hints"], 2)
        self.assertEqual(trial["costs"]["blank"], 1)
        self.assertEqual(trial["caught"][3]["checks"], 2)
        self.assertEqual(trial["exact"][3]["reads"], 3)
        for policy in self.module.POLICIES:
            self.assertEqual(trial["exact"][1][policy], 0)
            self.assertEqual(trial["exact"][3][policy], 1)
        novel = self.module.trial(self.boards, [observed], novel=True)
        self.assertEqual(novel["costs"]["gaps"], 2)
        self.assertFalse(self.boards.warnings)
