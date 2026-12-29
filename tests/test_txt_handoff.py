from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
from threading import Barrier
import unittest
from uuid import uuid4

from communication.txt_handoff import TxtHandoff
from phone_bridge import Jobs


# Terminate a separate interpreter at the three sides of the two commits.
CRASH = """
import os
from pathlib import Path
import sys
from uuid import UUID
from communication.txt_handoff import TxtHandoff
from phone_bridge import Jobs

root, number, point = sys.argv[1:]
gate = TxtHandoff(Path(root), UUID(number))

def ask(*_):
    with (Path(root) / 'calls').open('ab') as log:
        log.write(b'1')
    if point == 'running':
        os._exit(17)
    return b'{"content":"result"}'

class CrashJobs(Jobs):
    def submit(self, item):
        if point == 'before':
            os._exit(17)
        super().submit(item)
        if point == 'after':
            os._exit(17)

gate.issue(CrashJobs(gate.destination, ask, 1), 'selected TXT')
"""


class TxtHandoffTest(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.number = uuid4()
        self.text = "selected TXT"
        self.gate = TxtHandoff(self.root, self.number)
        self.gate.prepare(self.text)

    def crash(self, point, expected, calls):
        result = subprocess.run([sys.executable, "-B", "-c", CRASH, self.root,
                                 str(self.number), point], timeout=15,
                                cwd=Path(__file__).resolve().parents[1])
        self.assertEqual(result.returncode, 17)
        restored = TxtHandoff(self.root, self.number)
        log = self.root / "calls"
        self.assertEqual(log.read_bytes() if log.exists() else b"", calls)
        before = [p.read_bytes() for p in (restored.intent, restored.destination)]
        self.assertNotIn(self.text.encode(), before[0])
        self.assertEqual([restored.status() for _ in range(3)], [expected] * 3)
        self.assertEqual(before, [p.read_bytes() for p in (restored.intent, restored.destination)])
        with self.assertRaises(FileExistsError):
            restored.prepare(self.text)
        with self.assertRaises(ValueError):
            restored.issue(Jobs(restored.destination, self.fail, 1), self.text)

    def test_interrupted_before_submission(self):
        self.crash("before", "unknown", b"")
        # A late copy of the original request is already in transit.
        self.assertEqual(self.gate.close_if_unstarted(), "cancelled")
        self.assertEqual(self.gate.close_if_unstarted(), "cancelled")
        jobs = Jobs(self.gate.destination, self.fail, 1)
        packet = {"id": str(self.number), "text": self.text}
        self.assertEqual(jobs.submit(packet), (200, {"state": "cancelled", "text": None}))
        self.assertEqual(jobs.budget, 1)

    def test_interrupted_during_work(self):
        self.crash("running", "unknown", b"1")
        self.assertEqual(self.gate.close_if_unstarted(), "unknown")
        # A late response can still finish the original row.
        Jobs(self.gate.destination, self.fail, 0).journal.finish(str(self.number), "done", "late")
        self.assertEqual(self.gate.status(), "done")

    def test_lost_reply_after_commit(self):
        self.crash("after", "done", b"1")
        self.assertEqual(self.gate.close_if_unstarted(), "done")
        self.gate.destination.unlink()
        self.assertEqual(self.gate.status(), "unknown")
        with self.assertRaises(ValueError):
            self.gate.close_if_unstarted()
        self.assertFalse(self.gate.destination.exists())
        # A newly initialised journal at the same path proves nothing.
        jobs = Jobs(self.gate.destination, self.fail, 0)
        with self.assertRaises(sqlite3.OperationalError):
            self.gate.close_if_unstarted()
        self.assertEqual(self.gate.status(), "unknown")
        self.assertIsNone(jobs.journal.receipt(str(self.number)))

    def test_wrong_document_destination_or_missing_record(self):
        target = Jobs(self.gate.destination, self.fail, 1)
        with self.assertRaises(ValueError):
            self.gate.issue(target, self.text + "!")
        with self.assertRaises(ValueError):
            self.gate.issue(Jobs(self.root / "other", self.fail, 1), self.text)
        self.assertEqual(self.gate.status(), "ready")
        with self.assertRaises(ValueError):
            self.gate.close_if_unstarted()
        self.gate.intent.write_bytes(b"broken")
        self.assertEqual(self.gate.status(), "unknown")
        with self.assertRaises(sqlite3.DatabaseError):
            self.gate.issue(target, self.text)
        self.gate.intent.unlink()
        self.assertEqual(self.gate.status(), "unknown")
        with self.assertRaises(ValueError):
            self.gate.issue(target, self.text)
        self.assertFalse(self.gate.intent.exists())

    def test_receipt_requires_same_origin_content_and_existing_result(self):
        jobs = Jobs(self.gate.destination, lambda *_: b'{"content":"ok"}', 1)
        self.assertEqual(self.gate.issue(jobs, self.text), "done")
        with jobs.journal.transaction() as db:
            db.execute("UPDATE journal SET origin='local-chat'")
        self.assertEqual(self.gate.status(), "unknown")
        with jobs.journal.transaction() as db:
            db.execute("UPDATE journal SET origin='phone', result=NULL")
        self.assertEqual(self.gate.status(), "unknown")
        with jobs.journal.transaction() as db:
            db.execute("UPDATE journal SET digest='other', result='other text'")
        self.assertEqual(self.gate.status(), "unknown")

    def test_two_windows_issue_once_even_on_failure(self):
        entries = []

        class CountingJobs(Jobs):
            def submit(self, item):
                entries.append(item["id"])
                return super().submit(item)

        jobs = CountingJobs(self.gate.destination, lambda *_: b"{}", 2)

        def issue(_):
            try:
                return TxtHandoff(self.root, self.number).issue(jobs, self.text)
            except ValueError:
                return "blocked"

        with ThreadPoolExecutor(2) as pool:
            self.assertCountEqual(pool.map(issue, range(2)), ["failed", "blocked"])
        self.assertEqual(entries, [str(self.number)])
        self.assertEqual(self.gate.status(), "failed")

    def test_closure_races_late_packet(self):
        class Delay(Jobs):
            def submit(self, item):
                self.packet = item
                raise ConnectionError

        calls = []
        delayed = Delay(self.gate.destination, self.fail, 1)
        with self.assertRaises(ConnectionError):
            self.gate.issue(delayed, self.text)

        def ask(*_):
            calls.append(1)
            return b'{"content":"ok"}'

        jobs = Jobs(self.gate.destination, ask, 1)
        barrier = Barrier(2, timeout=5)

        def deliver():
            barrier.wait()
            return jobs.submit(delayed.packet)

        with ThreadPoolExecutor(1) as pool:
            response = pool.submit(deliver)
            barrier.wait()
            decision = self.gate.close_if_unstarted()
            code, reply = response.result(timeout=5)
        final = self.gate.status()
        self.assertEqual((code, reply["state"]), (200, final))
        self.assertIn((final, len(calls)), [("cancelled", 0), ("done", 1)])
        self.assertIn(decision, ("unknown", final))
        self.assertEqual(self.gate.close_if_unstarted(), final)
