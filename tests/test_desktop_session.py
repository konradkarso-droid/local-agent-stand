from contextlib import redirect_stdout
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import desktop_session as desktop
import journal
import receipt
import start


KEY = "alexander-" + "0" * 32


class SessionTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.show = Mock()
        self.session = Mock(return_value=dict(status="passed"))

    def test_device_limits_and_alarm(self):
        self.assertEqual(desktop.temperature(self.root), "WARNING")
        zone = self.root / "thermal/thermal_zone1"
        zone.mkdir(parents=True)
        (zone / "temp").write_text("83000")
        (zone / "trip_point_0_temp").write_text("83000")
        (zone / "trip_point_0_type").write_text("passive")
        self.assertEqual(desktop.temperature(self.root), "WARNING")
        (zone / "trip_point_0_type").write_text("hot")
        self.assertEqual(desktop.temperature(self.root), "CRITICAL")
        (zone / "temp").write_text("53000")
        self.assertEqual(desktop.temperature(self.root), "COMFORT")
        device = self.root / "hwmon/hwmon0"
        device.mkdir(parents=True)
        (device / "temp1_input").write_text("86000")
        (device / "temp1_max").write_text("85000")
        self.assertEqual(desktop.temperature(self.root), "CRITICAL")
        (device / "temp1_input").write_text("unavailable")
        (device / "temp1_crit_alarm").write_text("1")
        self.assertEqual(desktop.temperature(self.root), "CRITICAL")

    @patch("desktop_session.temperature", return_value="WARNING")
    def test_standalone_requires_a_separate_yes(self, temperature):
        for answer in (None, "", "Отмена", "Подтверждаю", "Да но потом"):
            result = desktop.converse("", lambda: True, lambda _: answer, self.show, self.session)
            self.assertEqual(result["status"], "cancelled")
        self.session.assert_not_called()
        read = Mock(return_value="Да")
        desktop.converse("", lambda: True, read, self.show, self.session)
        read.assert_called_once()
        self.session.assert_called_once()
        self.assertIsNone(self.session.call_args.kwargs["coordinator"])
        self.assertIn("без модели", self.show.call_args_list[0].args[0])

    @patch("desktop_session.temperature", return_value="COMFORT")
    def test_terminal_lost_after_consent(self, temperature):
        permitted = Mock(side_effect=[True, True, False])
        desktop.converse("", permitted, lambda _: "Да", self.show, self.session)
        self.session.assert_not_called()

    @patch("desktop_session.temperature", side_effect=["COMFORT", "WARNING", "CRITICAL"])
    def test_overheating_vetoes_even_after_consent(self, temperature):
        desktop.converse("", lambda: True, lambda _: "Да", self.show, self.session)
        self.session.assert_not_called()
        self.assertIn("перегрев", self.show.call_args.args[0])

    @patch("desktop_session.temperature", return_value="CRITICAL")
    def test_no_prompt_or_start_for_known_heat(self, temperature):
        read = Mock()
        with patch("desktop_session.Coordinator") as core:
            desktop.converse("core", lambda: True, read, self.show, self.session)
            core.assert_not_called()
        read.assert_not_called()
        self.session.assert_not_called()

    @patch("desktop_session.temperature", return_value="WARNING")
    def test_core_unavailable_at_start_only(self, temperature):
        read = Mock(return_value="Да")
        with patch("desktop_session.Coordinator") as core:
            core.return_value.exchange.side_effect = EOFError()
            desktop.converse("core", lambda: True, read, self.show, self.session)
            core.return_value.close.assert_called_once()
        self.assertIsNone(self.session.call_args.kwargs["coordinator"])
        read.assert_called_once()

    @patch("desktop_session.temperature", return_value="WARNING")
    def test_disconnect_after_ready_never_offers_fallback(self, temperature):
        read = Mock()
        with patch("desktop_session.Coordinator") as core, self.assertRaises(EOFError):
            core.return_value.exchange.return_value = {"op": "ready"}
            core.return_value.discuss.side_effect = EOFError()
            desktop.converse("core", lambda: True, read, self.show, self.session)
        read.assert_not_called()
        self.session.assert_not_called()

    def test_denial_wrong_turn_and_write_veto_do_not_fall_through(self):
        db = journal.Journal(self.root / "journal.sqlite3")
        with db.transaction() as cx:
            cx.execute("INSERT INTO journal VALUES (?, 'alexander','hash','running',NULL)", (KEY,))
        guard = Mock(return_value=True, zone="WARNING")
        with patch("core_setup.command", return_value=["java"]), patch("subprocess.Popen"):
            core = desktop.Coordinator(self.root, guard)
        core.exchange = Mock(side_effect=[
            dict(op="denied", turn="a", risk=8),
            dict(op="admit", turn="wrong", risk=8, grant="grant"),
            dict(op="admit", turn="c", risk=8, grant="grant"),
            dict(op="verified", turn="c", passed=True, accepted=True, write="ASK")])
        self.assertFalse(core.admit(db, KEY, "a", 0, 3, 1))
        self.assertFalse(core.admit(db, KEY, "b", 1, 3, 1))
        self.assertTrue(core.admit(db, KEY, "c", 2, 3, 1))
        self.assertFalse(core.verify("passed", {}, {"answer": "secret", "total": 1}))
        self.assertNotIn("secret", str(core.exchange.call_args))
        self.assertFalse(core.verify("passed", {}, {}))

    def test_receipt_is_read_only_scoped_and_offline(self):
        with patch.object(start, "STATE", self.root), patch.object(start, "prepare") as prepare, \
                patch("sys.argv", ["start.py", "--receipt", KEY]), redirect_stdout(io.StringIO()) as out:
            self.assertEqual(start.main(), 2)
            self.assertEqual(list(self.root.iterdir()), [])
            self.assertEqual(receipt.show(self.root, "../" + KEY), 2)
            db = journal.Journal(self.root / "journal.sqlite3")
            with db.transaction() as cx:
                cx.execute("INSERT INTO journal VALUES (?, 'txt','hash','running','private')", (KEY,))
            self.assertEqual(start.main(), 2)
            with db.transaction() as cx:
                cx.execute("UPDATE journal SET origin='alexander'")
            self.assertEqual(start.main(), 0)
            self.assertIn("unknown", out.getvalue())
            self.assertNotIn("private", out.getvalue())
            with db.transaction() as cx:
                self.assertEqual(cx.execute("SELECT status FROM journal").fetchone()[0], "running")
            db.finish(KEY, "passed", "private")
            self.assertEqual(start.main(), 2)
            prepare.assert_not_called()
