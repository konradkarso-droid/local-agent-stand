"""Самодостаточные проверки формата, без сети, компилятора и снимка проекта."""
import hashlib
import json
import lzma
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "blueprint"), *sys.path]):
    import capture
    import profile_rules
    import rebuild


def example_core(spec):
    return ("            return " + rebuild.decide("effect", spec["effect"]) +
            "\n        }\n    }\n\n    enum class Decision\n" +
            "            val decision = " + rebuild.decide("selection", spec["selection"]) +
            "\n            return Selection(decision,").encode()


class Patterns(unittest.TestCase):
    def test_formula_removes_every_body_and_preserves_surrounding_code(self):
        source = formula_example(b"DO_NOT_INDEX")
        erased = capture.remove_bodies(source, formula=True)
        self.assertNotIn(b"DO_NOT_INDEX", erased)
        self.assertEqual(erased, capture.remove_bodies(formula_example(b"xyz"), formula=True))
        for i, marker in enumerate(capture.BLOCK_HOLES):
            self.assertEqual(erased.count(marker), 1)
            erased = erased.replace(marker, b" = DO_NOT_INDEX" + str(i).encode() + b"\n")
        self.assertEqual(erased, source)
        for damaged in (source + capture.BLOCK_HEADS[-1], source.replace(b"private val catalogue", b"val catalogue"),
                        source.replace(b" = DO_NOT_INDEX2", b"")):
            with self.assertRaises(ValueError):
                capture.remove_bodies(damaged, formula=True)

    def test_function_bodies_are_removed_before_indexing(self):
        value, fits = capture.SIGNATURES
        def fragment(a, b):
            return (value + a + b"\n" + fits + b + b"\n        fun format(names: List<String>)")
        erased = capture.remove_bodies(fragment(b" = SECRET_A\n", b" {\nSECRET_B\n}\n"))
        other = capture.remove_bodies(fragment(b" = different\n", b" = false\n"))
        self.assertEqual(erased, other)
        self.assertNotIn(b"SECRET", erased)
        for marker in capture.HOLES:
            self.assertEqual(erased.count(marker), 1)
        with self.assertRaises(ValueError):
            capture.remove_bodies(erased)
        with self.assertRaises(ValueError):
            capture.remove_bodies(fragment(b" = 1\n", b" = true\n") + fits)

    def test_links_types_and_spelling(self):
        def form(line):
            return capture.shape(line)[0]
        key = form(b"val speed = speed + 10\n")
        self.assertEqual(key, form(b"val area = area + 77\n"))
        self.assertNotEqual(key, form(b"val area = side + 77\n"))
        self.assertNotEqual(key, form(b"val area = area + size\n"))
        self.assertNotEqual(key, form(b"var area = area + 77\n"))
        self.assertIsNone(capture.shape(b"// val area = area + 77\n"))

    def test_identical_files_do_not_multiply_support(self):
        a = b"    val first = 22\n"
        b = b"    val second = 30\n"
        samples = {"a.kt": a, "b.kt": b, "a_copy.kt": a}
        self.assertEqual(capture.scan(samples, set()), (set(), set()))
        samples["third.kt"] = a + b
        self.assertEqual(capture.scan(samples, set()), ({capture.shape(a)[0]}, {a, b}))

    def test_decisions_from_cases(self):
        spec = rebuild.recipe()
        for name in ("effect", "selection"):
            rule = spec[name]
            expected = rebuild.decide(name, rule)
            rule["cases"].reverse()
            self.assertEqual(expected, rebuild.decide(name, rule))
            rule["cases"].pop()
            with self.assertRaises(ValueError):
                rebuild.decide(name, rule)
        changed = rebuild.recipe()["selection"]
        changed["cases"][-1][1] = "UNIQUE"
        with self.assertRaises(ValueError):
            rebuild.decide("selection", changed)

    def test_rule_mismatch_is_not_silently_stored(self):
        spec = rebuild.recipe()
        data = example_core(spec)
        seed = capture.skeleton(data, spec)
        self.assertIn(b"@selection@", seed)
        self.assertIn(b"@effect@", seed)
        self.assertNotIn(b"when {", seed)
        with self.assertRaises(ValueError):
            capture.skeleton(data.replace(b"BUDGET", b"UNIQUE"), spec)


def formula_example(secret):
    a, b, c, d = [head + b" = " + secret + str(i).encode() + b"\n"
                  for i, head in enumerate(capture.BLOCK_HEADS)]
    return (a + b"\n" + b + b"\n" + c + b"    }\n\n    fun value(x: List<Int>) = root.value(x)\n"
            + d + b"\n        private val catalogue by lazy { emptyList() }\n")


class Precision(unittest.TestCase):
    def test_restore_forwards_the_workload_and_budget(self):
        manifest = dict(kind="desktop", version=4, files=[])
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, JAVA_HOME=folder), \
                patch.dict(rebuild.TRUSTED, desktop=rebuild.tree_hash("desktop", [])), \
                patch.object(rebuild, "unpack", return_value=manifest), patch.object(rebuild, "assemble") as call:
            root = Path(folder)
            rebuild.restore(root, root, root / "new", precision="trace", changes=1, profile="catalogue")
            self.assertEqual(call.call_args.kwargs, dict(precision="trace", changes=1, profile="catalogue"))

    def test_exact_is_separate_and_flexible_needs_pinned_v4(self):
        manifest = dict(kind="desktop", version=4, files=[])
        rebuild.check_precision(manifest, "exact", None, "custom")
        with self.assertRaises(ValueError):
            rebuild.check_precision(manifest, "exact", None, None, "catalogue")
        for mode, changes, pin in (("behavior", 1, None), ("trace", 9, "custom"), ("exact", 0, None)):
            with self.assertRaises(ValueError):
                rebuild.check_precision(manifest, mode, changes, pin)
        with patch.dict(rebuild.TRUSTED, desktop=rebuild.tree_hash("desktop", [])):
            for mode in ("behavior", "trace"):
                for changes in (None, 0, 1, 9):
                    rebuild.check_precision(manifest, mode, changes, None)
                for changes in (-1, 10, True):
                    with self.assertRaises(ValueError):
                        rebuild.check_precision(manifest, mode, changes, None)
                for altered in (dict(version=3), dict(kind="mobile")):
                    with self.assertRaises(ValueError):
                        rebuild.check_precision({**manifest, **altered}, mode, None, None)
                with self.assertRaises(ValueError):
                    rebuild.check_precision(manifest, mode, None, rebuild.TRUSTED["desktop"])

    def test_only_fits_may_vary(self):
        self.assertEqual(rebuild.HOLES, capture.BLOCK_HOLES)
        skeleton = capture.remove_bodies(formula_example(b"OLD"), formula=True)
        fixed = formula_example(b"OLD").replace(b" = OLD1\n", rebuild.HOLES[1])
        with tempfile.TemporaryDirectory() as folder, patch.object(
                rebuild, "FIXED", hashlib.sha256(fixed).hexdigest()):
            root = Path(folder)
            for i in range(4):
                (root / str(i)).write_bytes(f" = OLD{i}\n".encode())
            (root / "1").write_bytes(b" = newRule()\n")
            self.assertEqual(rebuild.insert_bodies(skeleton, root),
                             formula_example(b"OLD").replace(b"OLD1", b"newRule()"))
            for damaged in (skeleton + b" ", skeleton + rebuild.HOLES[1],
                            skeleton.replace(rebuild.HOLES[2], b"")):
                with self.assertRaises(ValueError):
                    rebuild.insert_bodies(damaged, root)
            (root / "0").write_bytes(b" = otherRule()\n")
            with self.assertRaises(ValueError):
                rebuild.insert_bodies(skeleton, root)

    def test_reflection_recomputes_subtraction_and_checks_both_boards(self):
        class Forge:
            @staticmethod
            def rules(size):
                return [("-", ("+", 0, 1), ("*", 2, 3))] * 266

            @staticmethod
            def value(t, x):
                if type(t) is int:
                    return x[t]
                op, left, right = t
                a, b = Forge.value(left, x), Forge.value(right, x)
                return {"+": a + b, "-": a - b, "*": a * b}[op]

            @staticmethod
            def fits(t, x, goal):
                return Forge.value(t, x) == goal

        rows = list(profile_rules.profile(Forge))
        self.assertEqual(len(rows), 4257)
        self.assertEqual(rows[0], "10 4 21")
        self.assertEqual(rows[1], "ab0cd21 2 3 5 7 -30 -30")
        self.assertEqual(rows[2129], "dc2ba01 2 3 5 7 30 30")
        self.assertEqual(list(profile_rules.profile(Forge, "catalogue")), rows[:2129])
        with self.assertRaises(ValueError):
            list(profile_rules.profile(Forge, "other"))
        with patch.object(Forge, "fits", return_value=True), self.assertRaises(ValueError):
            list(profile_rules.profile(Forge))


class Format(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / "source"
        self.source.mkdir()

    def test_capture_exclusions(self):
        with self.assertRaises(ValueError):
            capture.capture(self.source, self.root / "output", "desktop", functions=True, formula=True)
        for name in ["test.keystore", "notes.db", "model.gguf", ".env", "private.pem"]:
            with self.subTest(name=name):
                (self.source / name).touch()
                with self.assertRaises(ValueError):
                    capture.capture(self.source, self.root / "output", "desktop")
                (self.source / name).unlink()
        with self.assertRaises(FileExistsError):
            capture.capture(self.source, self.source / "own", "desktop")
        (self.source / "file.kt").touch()
        with self.assertRaisesRegex(ValueError, "WindowsRules"):
            capture.capture(self.source, self.root / "output", "mobile", functions=True)

    def test_paths(self):
        for path in ["../run", "a/../b", "/a", "C:/bad", "one\\two", "a/nUL.txt",
                     "a/b.", "a/.. ", ".git/config", "x//file", ".stand/file"]:
            with self.subTest(path=path), self.assertRaises(ValueError):
                rebuild.safe_path(path)
        rebuild.safe_path("inputs/пример файла.kt")

    def test_no_overwrite(self):
        with self.assertRaises(FileExistsError):
            rebuild.restore(self.root / "absent", self.root, self.source)

    def test_self_contained_and_library_versions_have_one_target(self):
        prefix = rebuild.ROOTS["desktop"]
        spec = rebuild.recipe()
        core = example_core(spec)
        texts = dict(zip(rebuild.SEEDS, [core, b"fold", b"class Reader {\n}\nobject LemmaHolder {"]))
        texts["memory/desk/Promises.kt"] = "".join(
            f"    const val {name} = {yes}\n" for name, (_, yes, _) in spec["constants"].items()
        ).encode()
        texts["Extra.kt"] = b"    val example = 23\n"
        texts["Other.kt"] = texts["Extra.kt"] * 2
        book = self.root / "phone"
        for name, body in texts.items():
            path = self.source / prefix / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(body)
            external = book / rebuild.BASE / name
            external.parent.mkdir(parents=True, exist_ok=True)
            external.write_bytes(body if name != "Other.kt" else b"different")
        standalone = capture.capture(self.source, self.root / "full", "desktop")
        partial = capture.capture(self.source, self.root / "partial", "desktop", library=book)
        self.assertEqual(standalone["tree_sha256"], partial["tree_sha256"])
        self.assertEqual(partial["reference_files"], 1)
        self.assertEqual(partial["reference_bytes"], len(texts["Extra.kt"]))
        for name in ("full", "partial"):
            work = self.root / (name + "-check")
            work.mkdir()
            manifest = rebuild.unpack(self.root / name, work, standalone["tree_sha256"])
            rebuild.seed(work, manifest)
            self.assertEqual((work / "ForgeCore.kt").read_bytes(), core)

        # Two different bodies, same declarations. Only the inventory (the final
        # external check) may change. No slot in any of the four streams can depend
        # on the erased text, its shape, length or its repetitions.
        target = self.source / capture.TARGET
        for i, secret in enumerate([b"FIRST", b"A_LONGER_UNRELATED_NAME"]):
            target.write_bytes(capture.SIGNATURES[0] + b" = " + secret + b"\n\n" +
                               capture.SIGNATURES[1] + b" = " + secret + b"\n\n" +
                               b"        fun format(names: List<String>)")
            data = self.root / str(i)
            stats = capture.capture(self.source, data, "desktop", functions=True)
            self.assertGreater(stats["function_bytes"], 0)
            self.assertEqual(rebuild.unpack(self.root / str(i), self.fresh(), stats["tree_sha256"])["version"], 3)
        for part in ("book", "values", "parts", "plan", "inventory"):
            def read(i):
                return (self.root / str(i) / (part + ".xz")).read_bytes()
            self.assertEqual(read(0) == read(1), part != "inventory")

        for i, secret in enumerate([b"FIRST", b"A_LONGER_UNRELATED_NAME"]):
            target.write_bytes(formula_example(secret))
            data = self.root / ("block" + str(i))
            stats = capture.capture(self.source, data, "desktop", formula=True)
            self.assertEqual(stats["function_bytes"], 4 * (len(secret) + 5))
            self.assertEqual(rebuild.unpack(data, self.fresh(), stats["tree_sha256"])["version"], 4)
        for part in ("book", "values", "parts", "plan", "inventory"):
            first, second = [(self.root / name / (part + ".xz")).read_bytes()
                             for name in ("block0", "block1")]
            self.assertEqual(first == second, part != "inventory")

    def fresh(self):
        return Path(tempfile.mkdtemp(dir=self.root))

    def pack(self, rows):
        manifest = dict(kind="desktop", version=1, book=2, files=rows)
        for part in ("book", "inventory", "parts", "plan", "values"):
            raw = json.dumps(manifest).encode() if part == "inventory" else b""
            (self.source / (part + ".xz")).write_bytes(lzma.compress(raw, preset=0))
        return self.fresh()

    def test_pin_covers_path_mode_size_and_content(self):
        rows = [["one", 4, "0" * 64, False]]
        pin = rebuild.tree_hash("desktop", rows)
        self.assertEqual(rebuild.unpack(self.source, self.pack(rows), pin)["files"], rows)
        for i, other in enumerate(["two", 5, "1" * 64, True]):
            row = rows[0].copy()
            row[i] = other
            with self.assertRaisesRegex(ValueError, "дерево"):
                rebuild.unpack(self.source, self.pack([row]), pin)

    def test_alias_collision_even_with_new_pin(self):
        rows = [[name, 4, "0" * 64, False] for name in ("Test.kt", "test.kt")]
        with self.assertRaisesRegex(ValueError, "список"):
            rebuild.unpack(self.source, self.pack(rows), rebuild.tree_hash("desktop", rows))

    def test_external_module_is_pinned_before_compile(self):
        body = b"pass"
        row = ["inputs/core/unit.kt", len(body), hashlib.sha256(body).hexdigest(), False]
        manifest = dict(kind="desktop", version=2, book=2, files=[row], references=[0])
        target = self.root / "out"
        compiler = self.root / "missing.zip"
        with self.assertRaisesRegex(ValueError, "library"):
            rebuild.assemble(self.root, target, manifest, compiler, {})
        (self.source / "unit.kt").write_bytes(b"fail")
        with self.assertRaisesRegex(ValueError, "другой редакции"):
            rebuild.assemble(self.root, target, manifest, compiler, {}, self.source)

    def test_references_are_unique_and_bounded(self):
        rows = [["inputs/core/Test.kt", 4, "0" * 64, False]]
        pin = rebuild.tree_hash("desktop", rows)
        for indices in [[True], [1], [-1], [0, 0], []]:
            work = self.pack(rows)
            raw = dict(kind="desktop", version=2, book=2, files=rows, references=indices)
            (self.source / "inventory.xz").write_bytes(lzma.compress(json.dumps(raw).encode(), preset=0))
            with self.subTest(indices=indices), self.assertRaisesRegex(ValueError, "ссылки"):
                rebuild.unpack(self.source, work, pin)
