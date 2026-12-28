"""R05. Полнота таблиц и изоляция восстановления для всех размеров."""
from pathlib import Path
import tempfile
import unittest

from construction.research import r05 as lab
from construction.research import restore_predicates as builder


class SharedBuilder(unittest.TestCase):
    def test_all_prefixes_match_frozen_bytes_and_have_one_builder(self):
        same = None
        for n in lab.SIZES:
            original = lab.sources(n)
            self.assertEqual(len(original), n + 1)
            self.assertEqual(builder.digest(original), lab.PINS[n])
            parts, rules, tool = lab.package(original)
            self.assertEqual(len(tool), 1)
            if same is None:
                same = tool
            self.assertEqual(tool, same)
            self.assertTrue(all(b"\0" in part for part in parts.values()))
            restored = builder.restore({Path(k).stem: v for k, v in parts.items()},
                                       rules["rules.bin"], lab.PINS[n])
            self.assertEqual(restored, original)
            self.assertEqual(lab.archive(original), lab.archive(dict(reversed(original.items()))))

    def test_truth_tables_from_operations_agree_with_the_capture_codes(self):
        for kotlin, count in ((False, 12), (True, 8)):
            table = builder.vocabulary(kotlin)
            self.assertEqual(len(table), count)
            for code, text in table.items():
                self.assertEqual(lab.CODES[text], code)

    def test_structure_excludes_literals_comments_and_for_binding(self):
        source = ('s = "не сравнивать == здесь"\n'
                  'for x in data:  # x > 2\n'
                  '    if 1 <= x < 3 and x not in ignored:\n'
                  '        pass\n').encode()
        part, codes = lab.capture("sample.py", source)
        self.assertEqual(codes, bytes([3, 1, 24, 50]))
        self.assertIn(b" == ", part)
        self.assertIn(b"for x in data:  # x > 2", part)
        with self.assertRaises(ValueError):
            lab.capture("sample.py", b"match x:\n    case 1: pass\n")
        with self.assertRaises(ValueError):
            lab.capture("sample.kt", b"a > b")

    def test_altered_table_even_when_valid_never_exposes_partial_result(self):
        files = {"a.py": b"flag = x < y\n", "b.py": b"flag = x == y\n"}
        parts, rules, tool = lab.package(files)
        self.assertEqual(rules["rules.bin"], bytes([1, 2]))
        with tempfile.TemporaryDirectory(dir=lab.HERE) as tmp:
            for i, (new, reason) in enumerate(((b"\x01\x04", "целостность"),
                                               (b"\x01", "операция"),
                                               (b"\x01\xff", "операция"),
                                               (b"\x01\x02\x02", "целостность"))):
                lab.deploy(parts | {"rules.bin": new} | tool, Path(tmp) / str(i),
                           builder.digest(files), reason)

    def test_export_refuses_an_existing_directory_before_processing(self):
        with tempfile.TemporaryDirectory(dir=lab.HERE) as tmp:
            with self.assertRaises(FileExistsError):
                lab.experiment(None, Path(tmp))

    def test_rebuild_rejects_access_to_originals_and_runs_with_only_the_archive(self):
        original = lab.sources(2)
        parts, rules, tool = lab.package(original)
        with tempfile.TemporaryDirectory(dir=lab.HERE) as tmp:
            child = Path(tmp) / "bundle"
            restored = lab.deploy(tool | parts | rules, child, lab.PINS[2])
            self.assertEqual(restored, original)
            result = lab.isolated(child, "Path(sys.argv[1]).read_bytes()",
                                  str(lab.HERE.parent / "feedback_runtime.py"))
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("PermissionError: outside package", result.stderr)
            check = lab.isolated(child, lab.SMOKE, "2")
            self.assertEqual(check.returncode, 0, check.stderr)
            self.assertEqual(check.stdout.splitlines(), list(lab.reference()))
