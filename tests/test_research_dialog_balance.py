from itertools import product
import unittest

from construction.research import requirements as req, r03, r19
from construction.research.dialog_balance import plan


class TestDialogBalance(unittest.TestCase):
    def test_exact_costs_against_small_independent_enumeration(self):
        # Nine versions. Evaluate every possible cut with the second implementation.
        facts = ((req.Question(3, 18), 0),)
        group = r03.support(facts)
        self.assertEqual(len(group), 9)
        questions = (req.Question(1, None), req.Question(2, None),
                     req.Question(None, 19), req.Question(None, 20),
                     req.Question(1, 19), req.Question(2, 20))
        old = r19.audit(req.plan("terms", 5, facts), facts)

        def enumerate_all(rows, step):
            if len(rows) == 1:
                return {(int(step <= 3), step, int(step > old[rows[0]]))}
            if step >= min(due[r] for r in rows):
                return set()
            choices = set()
            for q in questions:
                sides = [[r for r in rows if r03.consistent(r, ((q, value),))]
                         for value in q.answers]
                if all(sides):
                    for left, right in product(*(enumerate_all(s, step+1) for s in sides)):
                        choices.add(tuple(a+b for a, b in zip(left, right)))
            return choices

        for cap in (4, 5):
            due = {r: min(cap, old[r]) if old[r] < 4 else cap for r in group}
            expected = enumerate_all(group, 0)
            tree, options, _, _ = plan(group, questions, due, old, mark=3, cap=cap)
            self.assertEqual(set(options), {count for count, _, _ in expected})
            for count, best in options.items():
                self.assertEqual(best[:2], min(v[1:] for v in expected if v[0] == count))
            depths = r19.audit(tree, facts)
            self.assertEqual(sum(d <= 3 for d in depths.values()), max(options))
            self.assertTrue(all(depths[r] <= due[r] for r in depths))
            self.assertEqual(req.respond(tree, None).status, "missing")

    def test_no_candidate_if_indistinguishable_or_deadline_missed(self):
        rules = [(17, 5), (17, 6)]
        targets = dict.fromkeys(rules, 2)
        with self.assertRaises(ValueError):
            plan(rules, req.LIMITED, targets, targets, mark=1, cap=2)
        with self.assertRaises(ValueError):
            plan(rules, req.TERMS, {rules[0]: 0, rules[1]: 2}, targets, mark=1, cap=2)

    def test_early_group_and_actual_delays(self):
        base = r19.audit(req.plan("joint", 9), req.EXAMPLES)
        old = r19.reference(base)
        self.assertEqual((len(base), sum(old.values())), (271, 2213))
        self.assertEqual(sum(1 << (12 - t) for t in old.values()), 1 << 12)
        one = (req.Question(7, 17),)
        fast = r19.compare(req.EXAMPLES, base, old, one, 10, flex=True)
        self.assertEqual((fast["by8"], fast["total"]), (247, 2204))
        self.assertEqual(fast["depths"], {8: 247, 9: 12, 10: 12})
        self.assertEqual(fast["slower"], [((6, 18), 7, 8), ((16, 5), 8, 10), ((17, 5), 8, 10)])
        self.assertEqual(fast["gained"], [(7, 19), (7, 20)])
        guarded = r19.compare(req.EXAMPLES, base, old, (req.Question(7, 20),),
                              11, target=247, delay=1)
        self.assertEqual(guarded["total"], 2210)
        self.assertTrue(all(end - start == 1 for _, start, end in guarded["slower"]))

    def test_fork_with_identical_continuation_options(self):
        pairs = r19.fork()
        self.assertEqual([[(x["size"], x["by8"]) for x in p["branches"]] for p in pairs],
                         [[(9, 7), (9, 5)], [(10, 6), (8, 8)]])

    def test_range_stops_at_bound_or_pays_for_both_plans(self):
        rows = list(r19.controls())
        self.assertEqual([row["auto"]["by8"] for row in rows], [241, 233, 241, 241])
        for row in rows:
            expected = row["joint"]["cost"].copy()
            if row["joint"]["by8"] < 241:
                expected.update(row["ring"]["cost"])
            self.assertEqual(expected, row["auto"]["cost"])
            self.assertEqual(row["ring"]["by8"], row["auto"]["by8"])
            self.assertFalse(row["auto"]["lost"])
