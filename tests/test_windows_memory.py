"""Synthetic phone exports only. The Windows build also runs the shipped interpreter."""
import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

PYTHON = sys.executable
SCRIPT = Path(__file__).resolve().parents[1] / "windows_memory.py"


class MobileBackup(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.file = Path(temp.name).resolve() / "Тест памяти #1.db"
        db = sqlite3.connect(self.file)
        try:
            db.executescript("""
                PRAGMA user_version=36;
                CREATE TABLE stickers(id INTEGER PRIMARY KEY, content TEXT, createdAt INTEGER,
                    lastAccessedAt INTEGER, accessCount INTEGER, tag TEXT, layer TEXT, expiryTime INTEGER,
                    importance TEXT, reviewPending INTEGER, source TEXT, confidence TEXT, userMatchCount INTEGER,
                    userMatchUnpromptedCount INTEGER, rejectedAt INTEGER, rejectedVia TEXT, agentRecallCount INTEGER,
                    lastAgentRecallAt INTEGER, basedOnId INTEGER, contentFolded TEXT, speaker TEXT, place TEXT,
                    chat TEXT, addressRing TEXT);
                CREATE TABLE judge_verdicts(firstId INTEGER, secondId INTEGER, loadFingerprint TEXT,
                    forward TEXT, backward TEXT, verdict TEXT, judgedAt INTEGER, spentMs INTEGER,
                    humanVerdict TEXT, reviewedAt INTEGER);
                INSERT INTO stickers(id, content, source, speaker, rejectedAt, expiryTime) VALUES
                    (1, 'Тест контроль', 'USER_STATED', 'tg:user:17', NULL, NULL),
                    (2, 'Тест старый', 'USER_STATED', NULL, NULL, 1),
                    (3, 'Тест отозван', 'USER_STATED', NULL, 1, NULL);
                INSERT INTO judge_verdicts(firstId,secondId) VALUES (1,2),(1,4);
            """)
        finally:
            db.close()

    def read(self, sha=None, query="", reject=False):
        result = subprocess.run([PYTHON, "-I", "-B", "-S", "-X", "utf8", SCRIPT],
                                input=json.dumps([str(self.file), sha, query]).encode(),
                                capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 2 if reject else 0, result.stderr)
        if reject:
            self.assertEqual(result.stdout, b"")
        else:
            return json.loads(result.stdout)

    def test_preview_link_and_disconnect_on_change(self):
        before = self.file.read_bytes()
        sha = hashlib.sha256(before).hexdigest()
        self.assertEqual(self.read(), dict(sha=sha, entries=3, verdicts=2, missing=1, rows=[]))
        self.assertEqual(self.read(sha, "тЕсТ")["rows"], [[1, "USER_STATED", "tg:user:17", "Тест контроль"]])
        self.assertEqual(self.read(sha, "' OR 1=1")["rows"], [])
        self.assertEqual(self.file.read_bytes(), before)
        self.assertEqual(list(self.file.parent.iterdir()), [self.file])
        self.read(None, "Тест", reject=True)
        self.read("0" * 64, "Тест", reject=True)
        db = sqlite3.connect(self.file)
        db.execute("DELETE FROM stickers WHERE id=1")
        db.commit()
        db.close()
        self.read(sha, "Тест", reject=True)

    def test_not_a_snapshot(self):
        wal = Path(str(self.file) + "-wal")
        wal.touch()
        self.read(reject=True)
        wal.unlink()
        self.file.write_bytes(b"not sqlite" * 100)
        self.read(reject=True)

    def test_other_version_or_table(self):
        for sql in ("PRAGMA user_version=35", "PRAGMA user_version=36; DROP TABLE judge_verdicts"):
            db = sqlite3.connect(self.file)
            db.executescript(sql)
            db.close()
            self.read(reject=True)


if __name__ == "__main__":
    if len(sys.argv) == 3:
        PYTHON, SCRIPT = sys.argv[1:]
        del sys.argv[1:]
    unittest.main()
