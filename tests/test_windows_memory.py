"""Synthetic phone exports only. The Windows build also runs the shipped interpreter."""
import hashlib
import json
import os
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
            return json.loads(result.stderr)
        else:
            return json.loads(result.stdout)

    def test_preview_link_and_disconnect_on_change(self):
        before = self.file.read_bytes()
        sha = hashlib.sha256(before).hexdigest()
        self.assertEqual(self.read(), dict(version=36, sha=sha, entries=3, verdicts=2, missing=1, rows=[]))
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
        self.assertEqual(self.read(sha, "Тест", reject=True)["reason"], "changed")

    # Изменено для сверки с прогнозом Кузницы при одинаковых размере и времени.
    def test_equal_file_metadata_cannot_override_the_digest(self):
        sha = self.read()["sha"]
        old = self.file.stat()
        self.execute("UPDATE stickers SET content='Тест проверка' WHERE id=1")
        os.utime(self.file, ns=(old.st_atime_ns, old.st_mtime_ns))
        now = self.file.stat()
        self.assertEqual((now.st_size, now.st_mtime_ns), (old.st_size, old.st_mtime_ns))
        self.assertEqual(self.read(sha, "Тест", reject=True)["reason"], "changed")

    def execute(self, sql):
        db = sqlite3.connect(self.file)
        try:
            db.executescript(sql)
        finally:
            db.close()

    def migrate37(self):
        self.execute("""
            ALTER TABLE stickers ADD COLUMN replyTo TEXT;
            ALTER TABLE stickers ADD COLUMN messageId INTEGER;
            ALTER TABLE stickers ADD COLUMN confirmationMessageId INTEGER;
            PRAGMA user_version=37;
        """)

    def test_migrations_and_search_leave_export_unchanged(self):
        self.migrate37()
        for version in (37, 38):
            if version == 38:
                self.execute("""
                    ALTER TABLE stickers ADD COLUMN speakerIsBot INTEGER;
                    PRAGMA user_version=38;
                    INSERT INTO stickers(id,content,source,speaker,replyTo,messageId,confirmationMessageId,speakerIsBot)
                        VALUES (5,'Тест бота','USER_STATED','tg:user:20','tg:user:17',12,13,1);
                """)
            before = self.file.read_bytes()
            info = self.read()
            self.assertEqual((info["version"], info["missing"], info["rows"]), (version, 1, []))
            self.assertEqual(info["sha"], hashlib.sha256(before).hexdigest())
            rows = self.read(info["sha"], "тЕсТ")["rows"]
            expected = [[1, "USER_STATED", "tg:user:17", "Тест контроль"]]
            if version == 38:
                expected.insert(0, [5, "USER_STATED", "tg:user:20", "Тест бота"])
            self.assertEqual(rows, expected)
            self.assertEqual(self.file.read_bytes(), before)
            self.assertEqual(list(self.file.parent.iterdir()), [self.file])
        self.execute("UPDATE stickers SET speakerIsBot=0 WHERE id=5")
        self.assertEqual(self.read(info["sha"], "Тест", reject=True)["reason"], "changed")

    def test_withdrawn_expired_doubtful_and_broken_chains_stay_hidden(self):
        self.execute("""
            INSERT INTO stickers(id,content,source,basedOnId) VALUES
                (5,'Тест отозванного','AGENT',3), (6,'Тест цепи','AGENT',5),
                (7,'Тест просроченного','AGENT',2), (8,'Тест оборванного','AGENT',4),
                (9,'Тест доступного','AGENT',1), (10,'Тест цикла','AGENT',11),
                (11,'Тест цикла','AGENT',10), (12,'Тест группы','USER_STATED',NULL),
                (13,'Тест следствия','AGENT',12);
            UPDATE stickers SET place='GROUP',addressRing='DOUBTFUL' WHERE id=12;
        """)
        for version in (36, 37, 38):
            if version == 37:
                self.migrate37()
            if version == 38:
                self.execute("ALTER TABLE stickers ADD COLUMN speakerIsBot INTEGER; PRAGMA user_version=38;")
            info = self.read()
            self.assertEqual(info["missing"], 1)
            rows = self.read(info["sha"], "Тест")["rows"]
            self.assertEqual([row[0] for row in rows], [9, 1])
            self.assertIsNone(rows[0][2])

    def test_version_cannot_substitute_for_columns(self):
        self.execute("PRAGMA user_version=38")
        self.assertEqual(self.read(reject=True), {"reason": "schema", "version": 38})
        self.migrate37()
        self.execute("PRAGMA user_version=36")
        self.assertEqual(self.read(reject=True)["reason"], "schema")
        for column in ("TEXT", "INTEGER DEFAULT 0", "INTEGER GENERATED ALWAYS AS (0) VIRTUAL"):
            self.execute(f"PRAGMA user_version=38; ALTER TABLE stickers ADD COLUMN speakerIsBot {column}")
            self.assertEqual(self.read(reject=True)["reason"], "schema")
            self.execute("ALTER TABLE stickers DROP COLUMN speakerIsBot")
        self.execute("ALTER TABLE stickers ADD COLUMN speakerIsBot INTEGER; PRAGMA user_version=39")
        self.assertEqual(self.read(reject=True), {"reason": "version", "version": 39})
        self.execute("PRAGMA user_version=38; ALTER TABLE judge_verdicts ADD COLUMN another TEXT")
        self.assertEqual(self.read(reject=True)["reason"], "schema")

    def test_not_a_snapshot(self):
        for suffix in ("-wal", "-shm", "-journal"):
            journal = Path(str(self.file) + suffix)
            journal.touch()
            self.assertEqual(self.read(reject=True)["reason"], "journal")
            journal.unlink()
        self.file.write_bytes(b"not sqlite" * 100)
        self.assertEqual(self.read(reject=True)["reason"], "integrity")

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
