import base64
from importlib.util import find_spec
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from uuid import uuid4

from communication.txt_receipt import TxtReader, phone_status
from phone_bridge import Jobs


class TestSmsReceipt(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "journal.sqlite3"
        self.key = uuid4()

    def test_only_phone_jobs_and_no_creation(self):
        self.assertEqual(phone_status(self.path, self.key), 0)
        self.assertFalse(self.path.exists())
        jobs = Jobs(self.path, None, 0)
        self.assertEqual(phone_status(self.path, self.key), 7)
        with jobs.journal.transaction() as db:
            db.execute("INSERT INTO journal VALUES (?, 'forge', 'test', 'done', 'private')", (str(self.key),))
        self.assertEqual(phone_status(self.path, self.key), 7)
        with jobs.journal.transaction() as db:
            db.execute("UPDATE journal SET origin='phone',status='running'")
        self.assertEqual(phone_status(self.path, self.key), 0)
        jobs.journal.finish(str(self.key), "failed", None)
        self.assertEqual(phone_status(self.path, self.key), 2)
        jobs.journal.finish(str(self.key), "done", "private")
        self.assertEqual(phone_status(self.path, self.key), 1)

    @unittest.skipUnless(os.getenv("RECEIPT_PROBE_JAR") and find_spec("cryptography"),
                         "Optional Kotlin/Python check requires a probe JAR and cryptography")
    def test_phone_round_trip_after_lost_reply(self):
        calls = []

        def ask(*_):
            calls.append(1)
            return b'{"content":"private summary"}'

        jobs = Jobs(self.path, ask, 1)
        jobs.submit({"id": str(self.key), "text": "private text"})  # original response discarded
        before = self.path.read_bytes()
        secret = os.urandom(32)
        reader = TxtReader(self.path, self.key, secret)
        now = 1_800_000_000
        with subprocess.Popen(["java", "-jar", os.environ["RECEIPT_PROBE_JAR"]],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as phone:
            try:
                print(base64.b64encode(secret).decode("ascii"), self.key, sep="\n", file=phone.stdin, flush=True)
                packet = phone.stdout.readline().strip()
                self.assertRegex(packet, r"^T1Q[A-Za-z0-9_-]{70}$")
                for _ in range(4):
                    self.assertIsNone(reader.reply(phone.stdout.readline().strip(), now))
                changed = packet[:6] + ("A" if packet[6] != "A" else "B") + packet[7:]
                for invalid in [changed, packet[:-1], packet + "=", "T1Q" + "!" * 70]:
                    self.assertIsNone(reader.reply(invalid, now))
                self.assertIsNone(TxtReader(self.path, self.key, os.urandom(32)).reply(packet, now))
                reply = reader.reply(packet, now)
                self.assertRegex(reply, r"^T1R[A-Za-z0-9_-]{39}$")
                self.assertIsNone(reader.reply(packet, now))
                output, _ = phone.communicate(reply + "\n", timeout=10)
                self.assertEqual((phone.returncode, output.strip()), (0, "OK"))
            finally:
                if phone.poll() is None:
                    phone.kill()
        self.assertEqual(calls, [1])
        self.assertEqual(before, self.path.read_bytes())
