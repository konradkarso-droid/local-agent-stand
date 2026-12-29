from itertools import product
import unittest

from construction.research import r17, r03, requirements as req


class TestDialogUndo(unittest.TestCase):
    def test_deadlines_and_cost_of_finishing(self):
        rows = r17.run()
        self.assertEqual([(r["short"]["right"], r["total"]) for r in rows],
                         [(239, 2199), (244, 2204), (245, 2205), (247, 2213)])
        for row in rows:
            self.assertEqual(row["short"]["wrong"], 0)
            self.assertEqual(sum(row["depths"].values()), 271)
            self.assertGreater(row["cost"]["undo"], 0)
            self.assertGreater(row["forced"], 0)
        self.assertFalse(rows[0]["later"])
        self.assertEqual(len(rows[1]["later"]), 10)

    def test_silence_never_selects_a_branch(self):
        tree, _, _ = r17.build(8, 3, req.plan("joint", 8), req.POLICIES["joint"][0])
        for node in (tree, *tree.branches):
            missing = req.respond(node, None)
            self.assertEqual((missing.status, missing.alternatives, missing.rule),
                             ("missing", node.alternatives, None))
        with self.assertRaises(ValueError):
            r17.build(8, 3, tree, req.TERMS, req.EXAMPLES + ((req.Question(17, 3), 300),))

    def test_radius_requires_switching_from_price(self):
        a, b = (17, 5), (17, 6)
        self.assertTrue(all(q.predicts_yes(a) == q.predicts_yes(b) for q in req.LIMITED))
        _, node, _ = r17.build(8, 3, req.plan("joint", 8), req.POLICIES["joint"][0])
        for _ in range(8):
            q = node.question
            self.assertEqual(q.predicts_yes(a), q.predicts_yes(b))
            node = node.branches[q.predicts_yes(a)]
        self.assertEqual(node.question, req.Question(None, 6))
        self.assertFalse(node.question.predicts_yes(a))
        self.assertTrue(node.question.predicts_yes(b))

    def test_small_trees_against_full_enumeration(self):
        # Eight possible orders. Check every possible nontrivial split with sets,
        # without the mask bounds, precomputed answers or rollback cache.
        facts = ((req.Question(4, 19), 0),)
        questions = (req.Question(2, 20), req.Question(3, 20), req.Question(1, None),
                     req.Question(2, None), req.Question(3, None), req.Question(None, 20))
        orders = r03.support(facts)
        self.assertEqual(len(orders), 8)
        for limit, width in product((2, 3), (2, 3, 4)):
            base = req.plan("terms", limit, facts)
            previous = r03.assess(base, facts)

            def best(group, depth):
                if len(group) == 1:
                    return 1
                if any(previous[g][0] == "right" and previous[g][2] <= depth for g in group):
                    return -100
                if depth == limit:
                    return 0 if len(group) <= width else -100
                scores = []
                for q in questions:
                    parts = [[g for g in group if r03.consistent(g, ((q, value),))]
                             for value in q.answers]
                    if all(parts):
                        scores.append(sum(best(p, depth + 1) for p in parts))
                return max(scores, default=-100)

            tree, full, _ = r17.build(limit, width, base, questions, facts)
            self.assertEqual(r03.summary(r03.assess(tree, facts))["right"], best(orders, 0))
            self.assertEqual(r03.summary(r03.assess(full, facts))["right"], 8)
