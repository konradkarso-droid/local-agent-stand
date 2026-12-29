"""R20. Фронт и полное дерево при точном отсеве развилок."""
from collections import Counter
from itertools import product
from random import Random
import unittest
from unittest.mock import patch

from construction.research import cheap_forks as cf, requirements as req, r03, r19, r20


class CheapForks(unittest.TestCase):
    def test_scales_match_every_forecast_with_arbitrary_rule_order(self):
        rules = list(product(range(1, 21), repeat=2))
        Random(20).shuffle(rules)
        questions = req.TERMS + req.TOTALS
        masks = cf.price_masks(rules, questions, Counter())
        for q, actual in zip(questions, masks, strict=True):
            expected = sum(q.predicts_yes(r) << i for i, r in enumerate(rules))
            self.assertEqual(actual, expected)

    def test_inheritance_keeps_first_representative_and_both_directions(self):
        cuts = tuple(enumerate((0, 15, 5, 5, 10, 9, 6, 8)))
        for parent in range(1, 16):
            reduced = cf.restrict(parent, cuts, Counter())
            for group in range(1, 16):
                if group & parent == group:
                    self.assertEqual(cf.restrict(group, reduced, Counter()),
                                     cf.restrict(group, cuts, Counter()))

    def test_an_infeasible_question_at_the_root_is_required_in_both_children(self):
        rules = [(i, 1) for i in range(1, 5)]
        limits = dict.fromkeys(rules, 2)
        questions = tuple(req.Question(i, None) for i in (1, 2, 3))
        result = cf.plan(rules, questions, limits, limits, mark=2, cap=2)
        self.assertEqual(result[0].question, questions[1])
        self.assertEqual({n.question for n in result[0].branches}, {questions[0], questions[2]})
        self.assertEqual(result[1], {4: (8, 0, 0, 2)})
        # Удаление всех отвергнутых у корня вопросов уничтожает решение.
        with self.assertRaises(ValueError):
            cf.plan(rules, questions[1:2], limits, limits, mark=2, cap=2)

    def test_keep_first_not_cheapest_equivalent_question(self):
        rules = [(1, 1), (2, 1)]
        due = dict.fromkeys(rules, 1)
        questions = (req.Question(1, 1), req.Question(1, None))
        result = cf.plan(rules, questions, due, due, mark=1, cap=1)
        expected = r19.plan(rules, questions, due, due, mark=1, cap=1)
        self.assertEqual(result[:3], expected[:3])
        self.assertEqual(result[0].question, questions[0])

    def test_interior_deadlines_can_exhaust_capacity_before_cap(self):
        rules = [(i, 1) for i in range(1, 10)]
        deadlines = dict.fromkeys(rules, 3)
        with patch.object(cf, "restrict", side_effect=AssertionError):
            with self.assertRaises(ValueError):
                cf.plan(rules, req.TERMS, deadlines, deadlines, mark=2, cap=5)

    def test_exact_for_all_reachable_counts_and_unreachable_deadlines(self):
        rng = Random(2020)
        pool = tuple(product(range(1, 5), repeat=2))
        questions = (req.TERMS[:3] + req.TERMS[19:22] +
                     tuple(req.Question(n, r) for n, r in pool))
        accepted = rejected = 0
        for i in range(64):
            rules = rng.sample(pool, rng.randint(2, 9))
            choices = rng.sample(questions, len(questions))
            due = {r: rng.randint(1, 5) if i % 2 else 5 for r in rules}
            old = {r: rng.randint(1, 5) for r in rules}
            args = rules, choices, due, old
            try:
                reference = r19.plan(*args, mark=3, cap=5)
            except ValueError:
                rejected += 1
                with self.assertRaises(ValueError):
                    cf.plan(*args, mark=3, cap=5)
                continue
            accepted += 1
            for n in reference[1]:
                kw = dict(mark=3, cap=5, target=n)
                self.assertEqual(r19.plan(*args, **kw)[:3], cf.plan(*args, **kw)[:3])
        self.assertGreater(min(accepted, rejected), 0)

    def test_all_new_examples_are_distinct_with_the_same_number_of_orders(self):
        cases = tuple(r20.extra_controls())
        self.assertEqual(len(cases), 37)
        variants = [req.EXAMPLES]
        for a, b, c, d in (*r19.CONTROLS, *cases):
            variants.append(((req.Question(a, b), 0), (req.Question(c, d), 300)))
        sets = {tuple(r03.support(facts)) for facts in variants}
        self.assertEqual(len(sets), 42)
        self.assertEqual(set(map(len, sets)), {271})

    def test_old_ring_keeps_all_deadlines_without_future_answers(self):
        base = r19.audit(req.plan("joint", 9), req.EXAMPLES)
        old = r19.reference(base)
        row, _, _, _ = r20.compare(req.EXAMPLES, base, old, r19.RING, 10, flex=True)
        self.assertEqual((row["by_mark"], row["total"]), (247, 2204))
        self.assertEqual(row["slower"], [((6, 18), 7, 8), ((16, 5), 8, 10), ((17, 5), 8, 10)])
        self.assertLess(row["fast"]["common"], row["r19"]["common"])
        self.assertEqual(row["fast"]["splits"] + row["fast"]["inherited"],
                         row["r19"]["splits"])

    def test_coverage_bound_is_not_a_proof_for_other_goals(self):
        row = r20.control((16, 2, 11, 18), False)
        self.assertTrue(row["stop"] and row["same_tree"])
        self.assertEqual(row["changed"][235], ((2201, 4, 0, 9), (2201, 2, 1, 9)))
        self.assertEqual(row["auto"]["fast"], row["narrow"]["fast"])
