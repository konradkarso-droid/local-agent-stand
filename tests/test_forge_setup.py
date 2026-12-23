import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import forge_setup as forge
import start


class ForgeSetupTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.state = Path(folder.name) / ".stand"
        self.root = self.state / ("forge-" + forge.REVISION)
        self.enterContext(patch.object(start, "STATE", self.state))
        self.enterContext(patch.object(start, "CHECKOUT", self.state / "Sandbox"))
        self.enterContext(patch.dict(os.environ))
        os.environ.pop("KOTLIN_HOME", None)
        self.output = io.StringIO()
        self.enterContext(patch("sys.stdout", self.output))
        self.enterContext(patch("sys.stderr", self.output))
        self.temperature = self.enterContext(patch("desktop_session.temperature", return_value="WARNING"))
        self.env = dict(JAVA_HOME="/usr/lib/jvm/test", KOTLIN_HOME="/opt/kotlin")

    def build(self):
        src = self.root / "source.py"
        src.parent.mkdir(parents=True)
        src.write_bytes(b"pass")
        expected = hashlib.sha256(b"source.py\0" + hashlib.sha256(b"pass").digest()).hexdigest()
        self.enterContext(patch.object(forge, "SOURCES", expected))
        path = self.root / "build"
        path.mkdir()
        for name in forge.OUTPUTS:
            (path / name).write_bytes(b"compiled")
        (path / "installation.json").write_text(json.dumps(forge.manifest(self.root, self.env)))

    def test_check_without_installation_does_not_create_or_download(self):
        with patch.object(forge, "jdk", side_effect=RuntimeError("JDK")), patch("subprocess.run") as run:
            self.assertEqual(forge.launch(install=False, chat=False), 2)
            run.assert_not_called()
        self.assertFalse(self.state.exists())
        self.assertIn("--prepare-forge", self.output.getvalue())

    def test_corrupt_compiler_is_not_extracted(self):
        def download(cmd, check):
            self.assertEqual(cmd[0], "curl")
            Path(cmd[-2]).write_bytes(b"corrupt")
        with patch("subprocess.run", download), self.assertRaisesRegex(RuntimeError, "сумма"):
            forge.compiler(True)
        self.assertEqual(list(self.state.iterdir()), [])

    def test_wrong_git_revision_is_not_built(self):
        self.state.mkdir()
        with patch.object(start, "git", return_value="other"), patch("subprocess.run") as run:
            with self.assertRaisesRegex(RuntimeError, "версию"):
                forge.install_sources(self.root, self.env)
            run.assert_not_called()
        self.assertEqual(list(self.state.iterdir()), [])

    def test_second_start_checks_files_without_download_or_rebuild(self):
        self.build()
        with patch.object(start, "git") as git, patch("subprocess.run") as run:
            forge.install_sources(self.root, self.env)
            run.assert_not_called()
            git.assert_not_called()

    def test_changed_or_extra_sources_are_rejected(self):
        self.build()
        for path in (self.root / "extra.py", self.root / "source.py"):
            with self.subTest(path=path):
                path.write_bytes(b"change")
                with self.assertRaisesRegex(RuntimeError, "исходников"):
                    forge.verify_build(self.root, self.env)
                path.unlink()

    def test_links_are_rejected_even_in_build(self):
        self.build()
        (self.root / "build/link").symlink_to(self.root / "source.py")
        with self.assertRaisesRegex(RuntimeError, "ссылка"):
            forge.verify_build(self.root, self.env)

    def test_missing_changed_or_relocated_build_is_rejected(self):
        self.build()
        with self.assertRaises(RuntimeError):
            forge.verify_build(self.root, dict(self.env, JAVA_HOME="/other"))
        path = self.root / "build/mixed.jar"
        path.write_bytes(b"edited")
        with self.assertRaises(RuntimeError):
            forge.verify_build(self.root, self.env)
        path.unlink()
        with self.assertRaises(RuntimeError):
            forge.verify_build(self.root, self.env)

    def host(self):
        self.build()
        self.enterContext(patch("start.prepare", return_value=start.CHECKOUT))
        self.enterContext(patch.object(forge, "jdk", return_value=Path(self.env["JAVA_HOME"])))
        self.enterContext(patch.object(forge, "compiler", return_value=Path(self.env["KOTLIN_HOME"])))
        self.enterContext(patch.object(forge, "environment", return_value=self.env))
        self.core = self.enterContext(patch("core_setup.prepare", return_value=self.state / "core"))
        self.exec = self.enterContext(patch("os.execve"))
        return self.enterContext(patch.object(forge, "isolation"))

    def test_blocked_sandbox_never_starts_chat(self):
        self.host().side_effect = RuntimeError("Невозможно создать изоляцию")
        self.assertEqual(forge.launch(install=True, chat=True), 2)
        self.exec.assert_not_called()
        self.core.assert_not_called()
        self.assertIn("Изоляция Bubblewrap · недоступно", self.output.getvalue())

    def test_prepare_and_check_never_start_chat(self):
        self.host()
        for install in (True, False):
            self.assertEqual(forge.launch(install=install, chat=False), 0)
            start.prepare.assert_called_with(install=install)
        self.exec.assert_not_called()
        self.assertIn("пока не перенесены", self.output.getvalue())

    def test_redirected_terminal_cannot_approve(self):
        self.host()
        self.assertEqual(forge.launch(install=True, chat=True), 2)
        self.exec.assert_not_called()

    def test_interactive_launch_isolated_from_current_project(self):
        self.host()
        with patch("sys.stdin.isatty", return_value=True), patch("sys.stderr.isatty", return_value=True):
            forge.launch(install=True, chat=True)
        self.exec.assert_called_once()
        executable, argv, env = self.exec.call_args.args
        self.assertEqual(argv[:5], [executable, "-I", "-B", "-S", "-c"])
        self.assertEqual(argv[-3:], [str(self.root / forge.DESKTOP), str(start.ROOT), str(self.state / "core")])
        self.assertEqual(env, self.env)

    def test_core_missing_diagnosed_before_optional_consent(self):
        self.host()
        self.core.side_effect = RuntimeError("Причина сбоя")
        self.assertEqual(forge.launch(install=False, chat=False), 2)
        self.exec.assert_not_called()
        with patch("sys.stdin.isatty", return_value=True), patch("sys.stderr.isatty", return_value=True):
            forge.launch(install=True, chat=True)
        self.assertIn("Причина сбоя", self.output.getvalue())
        self.assertEqual(self.exec.call_args.args[1][-1], "")

    def test_hot_device_does_not_build_or_download(self):
        self.host()
        self.temperature.return_value = "CRITICAL"
        self.assertEqual(forge.launch(install=True, chat=True), 2)
        start.prepare.assert_not_called()
        self.core.assert_not_called()
        self.exec.assert_not_called()
