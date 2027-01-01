import unittest

from construction.research.compare82 import read, verify
from construction.research.panel82 import source


class AgreementTests(unittest.TestCase):
    def setUp(self):
        self.rows = [
            "reply a 1 4 0 42 UNIQUE 25 null",
            "reply a 1 4 1 42 AMBIGUOUS 31 -2",
            "reply a 2 -2 0 31 UNIQUE 40 null",
            "reply a 2 -2 2 31 UNIQUE 42 null",
        ]

    def test_new_question_ends_in_three_drafts(self):
        self.assertEqual({("1", "UNIQUE"): 1, ("1", "AMBIGUOUS"): 1, ("2", "UNIQUE"): 2},
                         verify(read(["skip a BUDGET"]), read(self.rows)))

    def test_rejects_lost_branch_changed_question_and_higher_cost(self):
        for changed in [self.rows[:-1], self.rows + self.rows[:1], [],
                        [row.replace("a 1 4", "a 1 6") for row in self.rows],
                        [row.replace("42 UNIQUE", "43 UNIQUE") for row in self.rows]]:
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                verify(read(self.rows), read(changed))

    def test_no_credit_for_unknown_or_unpaid_answer(self):
        for change in ["BUDGET 25 null", "AMBIGUOUS 25 null", "UNIQUE 44 null", "UNIQUE 25 0"]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                read([self.rows[0].replace("UNIQUE 25 null", change)] + self.rows[1:])

    def test_same_reference_code_with_new_inputs(self):
        text = source()
        self.assertEqual(text, source())
        self.assertEqual(24, text.count("        listOf(PanelPart82("))
        self.assertIn("options.map { run(it, question) }.distinct().size > 1", text)
        self.assertIn("1 shl 28", text)
