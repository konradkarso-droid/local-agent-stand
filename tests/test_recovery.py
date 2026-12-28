import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import core_setup
import forge_setup as forge
import freeze_inputs
import recovery
import windows_package


class Recovery(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.source = root / "inputs"
        self.work = root / "work"
        self.source.mkdir()
        for name in ("core", "forge", "sandbox"):
            (self.source / name).mkdir()
        (self.source / "json.jar").write_bytes(b"json")
        with zipfile.ZipFile(self.source / "compiler.zip", "w") as archive:
            archive.writestr("kotlinc/bin/kotlinc", "test")
        self.empty = hashlib.sha256().hexdigest()
        for module, name, value in ((core_setup, "SOURCES", self.empty), (forge, "SOURCES", self.empty),
                                    (core_setup, "JSON_SHA", forge.digest(self.source / "json.jar")),
                                    (forge, "KOTLIN_SHA", forge.digest(self.source / "compiler.zip"))):
            self.enterContext(patch.object(module, name, value))

    def test_isolated_copy(self):
        home = recovery.stage(self.source, self.work, self.empty)
        self.assertTrue((home / "bin/kotlinc").is_file())
        self.assertFalse((self.source / "kotlinc").exists())

    def test_extra_file(self):
        for name in ("core", "forge", "sandbox"):
            extra = self.source / name / "spare.kt"
            extra.touch()
            with self.assertRaises(RuntimeError):
                recovery.stage(self.source, self.work / name, self.empty)
            extra.unlink()

    def test_old_output(self):
        (self.source / "core/build").mkdir()
        with self.assertRaises(ValueError):
            recovery.stage(self.source, self.work, self.empty)

    def test_corrupt_compiler(self):
        (self.source / "compiler.zip").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "compiler"):
            recovery.stage(self.source, self.work, self.empty)
        self.assertFalse((self.work / "kotlinc").exists())

    def test_no_online_fallback(self):
        (self.source / "json.jar").unlink()
        jdk = self.work / "jdk"
        jdk.mkdir(parents=True)
        (jdk / "release").write_text('JAVA_VERSION="17.0.13"')
        with patch.dict("os.environ", JAVA_HOME=str(jdk)), patch.object(windows_package, "BOUNDARY_FILES", self.empty), \
                patch.object(windows_package.start, "STATE", self.work), \
                patch.object(forge, "compiler") as compiler, patch.object(forge, "checkout") as checkout, \
                patch.object(core_setup, "get_json") as download, self.assertRaisesRegex(ValueError, "json.jar"):
            windows_package.build(self.source, check_only=True)
        compiler.assert_not_called()
        checkout.assert_not_called()
        download.assert_not_called()

    def test_existing_cache(self):
        with self.assertRaises(FileExistsError):
            freeze_inputs.freeze(self.source, False)
