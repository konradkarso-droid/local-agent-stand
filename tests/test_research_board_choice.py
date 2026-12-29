"""R07. Выбор старта не видит исходных знаков. Проверка расходов и парных потерь."""
from dataclasses import replace
from fractions import Fraction
import unittest

from construction.research import comparison_boards as boards, first_board as fb, r07
from construction.research.comparison_library import Site, Unit


def fixture():
    lib = boards.Boards()
    sites = (Site("Name", "int", "direct", "If:Return"),
             Site("Attribute", "str", "Or", "If:Raise"))
    for i, labels in enumerate((("Eq", "Lt"), ("Eq", "Lt"), ("Gt", "Lt"))):
        lib.positive.learn(Unit(f"train-{i}", sites, labels))
    lib.warnings[sites[1].keys()[-1]] = {"Lt"}
    return lib, sites


class BoardChoice(unittest.TestCase):
    def test_blind_freeze_and_exact_boundary(self):
        lib, sites = fixture()

        class Masked:
            @property
            def answers(self):
                raise AssertionError("Ответ запрошен до фиксации")

        unit = Masked()
        unit.sites = (sites[0], replace(sites[1], branch="While"))
        (_, plan, selected), = r07.freeze(lib, [unit])
        self.assertEqual(plan.level, Fraction(5, 2))
        self.assertEqual(selected, fb.EXAMPLES)
        self.assertEqual(plan.costs["choice_lookups"], 3)
        unit.sites = (sites[0], replace(sites[1], role="And", branch="While"))
        (_, plan, selected), = r07.freeze(lib, [unit])
        self.assertEqual(plan.level, 2)
        self.assertEqual(selected, fb.RISKS)
        self.assertEqual(plan.costs["choice_lookups"], 4)

    def test_only_prepared_order_may_change_and_one_blank_costs_one_read(self):
        lib, sites = fixture()
        sites = (Site("List", "float", "And", "If"), sites[0], replace(sites[1], role="And"))
        one = Unit("A", sites, ("In", "Gt", "Lt"))
        two = replace(one, answers=("In", "Eq", "Gt"))
        before = (lib.positive.frequency.copy(), dict(lib.warnings))
        frozen = r07.freeze(lib, [one, two, one])
        self.assertEqual(frozen[0][1:], frozen[1][1:])
        self.assertEqual(frozen[0][2], fb.RISKS)
        trial = r07.compare(frozen)
        self.assertEqual(trial["costs"]["functions"], 2)
        self.assertEqual(trial["costs"]["blanks"], 2)
        self.assertEqual(trial["raw_lookups"]["choice_lookups"], 12)
        self.assertEqual(trial["costs"]["choice_lookups"], 8)
        row = trial["budgets"][2]
        self.assertEqual((row["checks"], row["reads"]), (4, 4))
        self.assertEqual(row["caught"][r07.AUTO], 2)
        self.assertEqual(row["exact"][r07.AUTO], 1)
        self.assertEqual(row["changes"][fb.EXAMPLES]["gained_functions"], 1)
        self.assertEqual(row["changes"][fb.EXAMPLES]["lost_functions"], 1)
        self.assertEqual(before, (lib.positive.frequency, lib.warnings))

    def test_fixed_orders_reproduce_previous_experiment_for_all_budgets_and_subsets(self):
        lib, sites = fixture()
        subjects = [Unit("A", sites, ("Eq", "Gt")),
                    Unit("B", tuple(replace(s, role="Other") for s in sites), ("Lt", "Lt")),
                    Unit("C", (Site("List", "List", "Or", "If"),), ("In",))]
        for novel in (False, True):
            old = boards.trial(lib, subjects, novel=novel)
            new = r07.compare(r07.freeze(lib, subjects, novel))
            for limit, row in new["budgets"].items():
                self.assertEqual(row["checks"], old["caught"][limit]["checks"])
                self.assertEqual(row["reads"], old["exact"][limit]["reads"])
                for policy in fb.FIXED:
                    self.assertEqual(row["caught"][policy], old["caught"][limit][policy])
                    self.assertEqual(row["exact"][policy], old["exact"][limit][policy])
                if novel:
                    self.assertEqual(row["exact"][r07.AUTO], row["exact"][fb.RISKS])

    def test_identical_orders_need_no_choice_and_missing_votes_are_not_hints(self):
        lib, sites = fixture()
        lib.warnings.clear()
        plan = fb.prepare(lib, sites)
        self.assertIsNone(plan.level)
        self.assertEqual(plan.costs["choice_lookups"], 0)
        empty = fb.prepare(boards.Boards(), sites)
        self.assertFalse(empty.hints)
        self.assertFalse(r07.review(empty, set(), fb.WEAK, 1)[1])
        self.assertTrue(r07.review(empty, set(), fb.WEAK, 2)[1])

    def test_calibration_does_not_accept_a_copy_in_another_fold(self):
        _, sites = fixture()
        unit = Unit("copy", sites, ("Eq", "Lt"))
        groups = [[(0, (unit,)), (1, (replace(unit, answers=("Gt", "Gt")),))]]
        with self.assertRaisesRegex(ValueError, "форма"):
            r07.calibrate(groups)

    def test_tie_prefers_fixed_start(self):
        _, sites = fixture()
        groups = [[(i, (Unit(str(i), sites, ("Eq", "Lt")),)) for i in range(r07.FOLDS)]]
        winner, _, _ = r07.calibrate(groups)
        self.assertEqual(winner, fb.Rule(0, fb.EXAMPLES))
