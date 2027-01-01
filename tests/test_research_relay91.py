import unittest

from construction.research.relay91 import follow, fresh, panel, recovered, wide
from construction.research.census87 import instrument


class Relay91(unittest.TestCase):
    def test_only_new_questions_after_limit(self):
        old = ["case a BUDGET 43", "case b AMBIGUOUS 39", "ask b 17", "case c BUDGET 43"]
        new = ["case a AMBIGUOUS 41", "ask a -10", "case b AMBIGUOUS 39", "ask b 17",
               "case c AMBIGUOUS 39"]
        self.assertEqual({"a"}, recovered(old, new, 3))
        for changed in [new[:-1], new[:3] + ["ask b 18"] + new[4:],
                        new[:2] + ["case b AMBIGUOUS 40"] + new[3:]]:
            with self.assertRaises(ValueError):
                recovered(old, changed, 3)

    def test_independent_walk_after_full_oracle(self):
        for template in (instrument(), wide(), fresh()):
            text = panel(template)
            self.assertEqual(1, text.count("audit.walk("))
            self.assertLess(text.index("check(question !in xs"), text.index("audit.wants(id)"))
            self.assertLess(text.index('println("case $id'), text.index("audit.finish()"))
            with self.assertRaises(ValueError):
                panel(template.replace('println("case $id', 'println("missing $id'))

    def test_follow_counts_savings_and_guards_both_steps(self):
        old = ["reply a 1 -10 3 39 AMBIGUOUS 41 1", "{dialogues=1}"]
        new = [old[0].replace("39", "19"), old[1]]
        self.assertEqual(1, follow(old, new, 1))
        for bad in [old[0] + "1", old[0].replace("41", "42"), new[0].replace("19", "0")]:
            with self.assertRaises(ValueError):
                follow(old, [bad, old[1]], 1)
        with self.assertRaises(ValueError):
            follow(old, new)
