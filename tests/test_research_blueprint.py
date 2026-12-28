"""R04. Снятие и восстановление без сети и компилятора. JVM проверяет r04.py."""
import json
from pathlib import Path
import tempfile
import unittest

from construction.research import r04, rebuild_feedback as builder


class FeedbackBlueprint(unittest.TestCase):
    def setUp(self):
        self.original, self.parts = r04.capture()
        self.recipe = json.loads((r04.HERE / "feedback_cases.json").read_bytes())

    def stage(self):
        tmp = tempfile.TemporaryDirectory(dir=r04.HERE)
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        for name, body in self.parts.items():
            (root / name).write_bytes(body)
        (root / "feedback_cases.json").write_bytes(json.dumps(self.recipe).encode())
        return root

    def test_removed_content_does_not_enter_parts_even_at_a_different_length(self):
        for name, cuts in zip(builder.FILES, r04.CUTS, strict=True):
            rows = self.original[name].splitlines(keepends=True)
            for start, end in cuts:
                for i in range(start - 1, end):
                    rows[i] = rows[i][:len(rows[i]) - len(rows[i].lstrip())] + b"NOT_CAPTURED\n"
            stripped = r04.remove(b"".join(rows), cuts)
            self.assertNotIn(b"NOT_CAPTURED", stripped)
            self.assertEqual(stripped, self.parts[name + ".part"])

    def test_restore_with_no_old_tree_in_the_package(self):
        root = self.stage()
        for name in builder.FILES:
            self.assertFalse((root / name).exists())
        exact = builder.restore(root, "exact")
        alternate = builder.restore(root, "behavior")
        for name, a, b in zip(builder.FILES, exact, alternate, strict=True):
            self.assertEqual(a, self.original[name])
            self.assertNotEqual(a, b)
        self.assertIn(b"next_values[t] = next_values[t] - previous[e] + new", alternate[1])

    def test_missing_example_yields_several_plans_before_hash_check(self):
        self.recipe["change"].pop(0)
        with self.assertRaisesRegex(ValueError, "решений: 5"):
            builder.infer(self.recipe)

    def test_impossible_example_and_plausible_but_unpinned_program(self):
        row = self.recipe["change"][0]
        row[-1] = 900
        with self.assertRaisesRegex(ValueError, "решений: 0"):
            builder.infer(self.recipe)
        row[-1] = 5
        self.recipe["report"][0][-1] = 2
        # Единственное решение теперь выбирает первый элемент вместо суммы.
        self.assertFalse(builder.infer(self.recipe)[5])
        for profile in builder.PINS:
            with self.assertRaisesRegex(ValueError, "редакция"):
                builder.restore(self.stage(), profile)

    def test_duplicate_slot_and_changed_remainder_fail(self):
        for marker, replacement, message in ((b"@1@", b"@0@", "шаблон"),
                                              (b"32", b"31", "редакция")):
            root = self.stage()
            path = root / "Feedback.kt.part"
            path.write_bytes(path.read_bytes().replace(marker, replacement, 1))
            with self.assertRaisesRegex(ValueError, message):
                builder.restore(root, "exact")

    def test_reference_has_independent_hand_checked_cycle_and_retry(self):
        case = (2, 3), ((0, 1, 2, 3, -1, 0),)
        self.assertEqual(r04.oracle(*case, (), 32),
                         (((2, 3), (1, 3), (2, 3)), "cycle 2 2 -", "cycle 2 2 -"))
        self.assertEqual(r04.oracle(*case, (0,), 1),
                         (((2, 3), (1, 3)), "limit 1 0 -", "candidate 2 2 2 4"))
        self.assertEqual(len(set(r04.cases())), 1870)
