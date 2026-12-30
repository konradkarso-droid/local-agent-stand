"""Read a single owner-selected offline Room backup. No user-supplied SQL or plugins."""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
import time

# Only the two relations needed by the viewer. Reject an unknown schema.
BASE = {
    "stickers": (
        "id createdAt lastAccessedAt accessCount expiryTime reviewPending userMatchCount "
        "userMatchUnpromptedCount rejectedAt agentRecallCount lastAgentRecallAt basedOnId",
        "content tag layer importance source confidence rejectedVia contentFolded speaker place chat addressRing",
    ),
    "judge_verdicts": (
        "firstId secondId judgedAt spentMs reviewedAt",
        "loadFingerprint forward backward verdict humanVerdict",
    ),
}


# Additions are nullable, also on a newly created Room database. In particular,
# NULL speakerIsBot must not become "human" when looking at an older record.
REPLIES = {"replyTo": "TEXT", "messageId": "INTEGER", "confirmationMessageId": "INTEGER"}
ADDITIONS = {36: {}, 37: REPLIES, 38: {**REPLIES, "speakerIsBot": "INTEGER"}}


class Refusal(ValueError):
    def __init__(self, reason, version=None):
        super().__init__(reason)
        self.version = version


def require(condition, reason="snapshot", version=None):
    if not condition:
        raise Refusal(reason, version)


def fingerprint(path):
    require(path.is_absolute() and path.suffix.lower() == ".db" and not path.drive.startswith("\\\\"))
    require(path.resolve(strict=True) == path and path.is_file() and not path.is_symlink())
    require(512 <= path.stat().st_size <= 1024**3)
    for suffix in ("-wal", "-shm", "-journal"):
        require(not os.path.lexists(str(path) + suffix), "journal")
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def inspect(path, expected, query):
    require(isinstance(query, str) and len(query) <= 120)
    require((expected is None and not query) or (expected and query.strip()))
    digest = fingerprint(path)
    require(expected is None or expected == digest, "changed")
    deadline = time.monotonic() + 40
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        db.set_progress_handler(lambda: int(time.monotonic() >= deadline), 5000)
        db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 16 * 1024 * 1024)
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA query_only=ON")
        db.execute("PRAGMA temp_store=MEMORY")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        require(version in ADDITIONS, "version", version)
        require(db.execute("PRAGMA quick_check(1)").fetchone() == ("ok",), "integrity", version)
        tables = {r[1] for r in db.execute("PRAGMA table_list") if r[0] == "main" and r[2] == "table"}
        for name, (ints, strings) in BASE.items():
            require(name in tables, "schema", version)
            schema = {col: "INTEGER" for col in ints.split()}
            schema.update({col: "TEXT" for col in strings.split()})
            extra = ADDITIONS[version] if name == "stickers" else {}
            schema.update(extra)
            columns = list(db.execute(f"PRAGMA main.table_xinfo({name})"))
            require(all(hidden == 0 and (col not in extra or (not required and default is None))
                        for _, col, _, required, default, _, hidden in columns), "schema", version)
            require({r[1]: r[2].upper() for r in columns} == schema, "schema", version)
        entries = db.execute("SELECT count(*) FROM stickers").fetchone()[0]
        verdicts = db.execute("SELECT count(*) FROM judge_verdicts").fetchone()[0]
        missing = db.execute("""
            SELECT count(*) FROM judge_verdicts j
            WHERE NOT EXISTS (SELECT 1 FROM stickers s WHERE s.id=j.firstId)
               OR NOT EXISTS (SELECT 1 FROM stickers s WHERE s.id=j.secondId)
        """).fetchone()[0]
        results = []
        if query:
            # Search only inside the viewer. Keep speaker/source as recorded, never infer an owner.
            db.create_function("fold", 1, str.casefold)
            results = list(db.execute("""
                WITH RECURSIVE active AS (
                    SELECT id,basedOnId FROM stickers
                    WHERE rejectedAt IS NULL AND (expiryTime IS NULL OR expiryTime>?)
                    AND NOT (place IS 'GROUP' AND addressRing IS 'DOUBTFUL')
                ), visible(id) AS (
                    SELECT id FROM active WHERE basedOnId IS NULL
                    UNION
                    SELECT a.id FROM active a JOIN visible v ON a.basedOnId=v.id
                )
                SELECT id,substr(source,1,50),substr(speaker,1,50),substr(content,1,320)
                FROM stickers WHERE id IN visible AND instr(fold(content),?)>0
                ORDER BY id DESC LIMIT 10
            """, (int(time.time() * 1000), query.strip().casefold())))
    require(fingerprint(path) == digest, "changed")
    return dict(version=version, sha=digest, entries=entries, verdicts=verdicts, missing=missing, rows=results)


if __name__ == "__main__":
    try:
        file, known, text = json.load(sys.stdin)
        print(json.dumps(inspect(Path(file), known, text), ensure_ascii=True))
    except Refusal as error:
        print(json.dumps(dict(reason=str(error), version=error.version)), file=sys.stderr)
        sys.exit(2)
    except sqlite3.DatabaseError:
        print('{"reason":"integrity"}', file=sys.stderr)
        sys.exit(2)
    except Exception:
        sys.exit(2)
