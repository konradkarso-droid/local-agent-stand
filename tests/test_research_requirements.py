"""R03. У заказа нет скрытой функции-образца и ответа по умолчанию."""
from dataclasses import replace
import unittest
from unittest.mock import patch

from construction.research import requirements as req, r03


class Requirements(unittest.TestCase):
    def test_examples_are_not_a_solution_and_silence_costs_one_question(self):
        before = req.plan("joint", 0)
        self.assertEqual((before.alternatives, before.rule), (271, None))
        step = req.plan("joint", 1)
        self.assertEqual(step.question, req.Question(None, 11))
        self.assertEqual([child.alternatives for child in step.branches], [136, 135])
        stop = req.respond(step, None)
        self.assertEqual((stop.status, stop.alternatives, stop.rule), ("missing", 271, None))
        totals = r03.summary(r03.assess(stop))
        self.assertEqual((totals["questions"], totals["missing"], totals["needs_human"]),
                         (271, 271, 271))
        with self.assertRaises(ValueError):
            req.respond(stop, True)

    def test_invalid_facts_conflicts_and_no_implicit_conversion_between_zero_and_no(self):
        contradiction = req.EXAMPLES + ((req.Question(17, 3), 300),)
        node = req.plan("joint", 8, contradiction)
        self.assertEqual((node.status, node.rule, node.question), ("conflict", None, None))
        for mode, value in (("terms", 0), ("totals", False), ("totals", 301)):
            with self.assertRaises(ValueError):
                req.respond(req.plan(mode, 1), value)
        for args in ((None, None), (21, 2), (1, False), (1, -3)):
            with self.assertRaises(ValueError):
                req.Question(*args)

    def test_matched_totals_and_terms_are_the_same_split_at_every_node(self):
        def compare(a, b):
            self.assertEqual((a.status, a.rule, a.alternatives, a.forecasts),
                             (b.status, b.rule, b.alternatives, b.forecasts))
            if a.status == "ask":
                self.assertEqual(b.question, req.Question(a.question.units or 20, a.question.km or 1))
            for left, right in zip(a.branches, b.branches, strict=True):
                compare(left, right)

        compare(req.plan("terms", 12), req.plan("matched", 12))

    def test_independent_replay_after_freeze_detects_a_forged_rule(self):
        with patch.object(r03, "support", side_effect=AssertionError):
            tree = req.plan("joint", 12)
        with patch.object(req.Question, "predicts_yes", side_effect=AssertionError):
            rows = r03.assess(tree)
            self.assertEqual(r03.summary(rows)["right"], 271)
            forged = replace(tree, status="candidate", rule=(17, 11), branches=(), question=None)
            self.assertEqual(r03.summary(r03.assess(forged))["wrong"], 271)

    def test_irreducible_ambiguity_and_a_question_that_distinguishes_two_orders(self):
        node = req.plan("limited", 12)
        for value in (300, 300, 300):
            node = req.respond(node, value)
        self.assertEqual((node.status, node.rule, node.alternatives), ("ambiguous", None, 50))
        for rule in ((17, 5), (17, 6)):
            self.assertTrue(r03.consistent(rule, req.EXAMPLES))
            self.assertTrue(r03.consistent(rule, tuple((q, 300) for q in req.LIMITED)))
        clause = ((req.Question(None, 6), True),)
        self.assertFalse(r03.consistent((17, 5), clause))
        self.assertTrue(r03.consistent((17, 6), clause))

    def test_same_menu_can_win_and_lose_under_the_same_budget(self):
        old = r03.assess(req.plan("term_first", 8))
        new = r03.assess(req.plan("joint", 8))
        changes = r03.compare(old, new)
        self.assertEqual((changes["gained"], changes["lost"]), (40, 12))
        self.assertEqual((old[17, 11][0], new[17, 11][:2]), ("right", ("budget", 2)))
        self.assertEqual((old[17, 14][0], new[17, 14][0]), ("budget", "right"))
        self.assertTrue(all(calls <= 8 for _, _, calls, _ in new.values()))
