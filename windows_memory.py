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
FIELDS = {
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


def require(condition):
    if not condition:
        raise ValueError("invalid snapshot")


def fingerprint(path):
    require(path.is_absolute() and path.suffix.lower() == ".db" and not path.drive.startswith("\\\\"))
    require(path.resolve(strict=True) == path and path.is_file() and not path.is_symlink())
    require(512 <= path.stat().st_size <= 1024**3)
    for suffix in ("-wal", "-shm", "-journal"):
        require(not os.path.lexists(str(path) + suffix))
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def inspect(path, expected, query):
    require(isinstance(query, str) and len(query) <= 120)
    require((expected is None and not query) or (expected and query.strip()))
    digest = fingerprint(path)
    require(expected is None or expected == digest)
    deadline = time.monotonic() + 40
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        db.set_progress_handler(lambda: int(time.monotonic() >= deadline), 5000)
        db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 16 * 1024 * 1024)
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA query_only=ON")
        db.execute("PRAGMA temp_store=MEMORY")
        require(db.execute("PRAGMA user_version").fetchone() == (36,))
        require(db.execute("PRAGMA quick_check(1)").fetchone() == ("ok",))
        tables = {r[1] for r in db.execute("PRAGMA table_list") if r[0] == "main" and r[2] == "table"}
        for name, (ints, strings) in FIELDS.items():
            require(name in tables)
            schema = {col: "INTEGER" for col in ints.split()}
            schema.update({col: "TEXT" for col in strings.split()})
            columns = list(db.execute("SELECT name,type,hidden FROM pragma_table_xinfo(?)", (name,)))
            require(all(hidden == 0 for _, _, hidden in columns))
            require({col: kind.upper() for col, kind, _ in columns} == schema)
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
                SELECT id,substr(source,1,50),substr(speaker,1,50),substr(content,1,320)
                FROM stickers WHERE rejectedAt IS NULL AND (expiryTime IS NULL OR expiryTime>?)
                AND instr(fold(content),?)>0 ORDER BY id DESC LIMIT 10
            """, (int(time.time() * 1000), query.strip().casefold())))
    require(fingerprint(path) == digest)
    return dict(sha=digest, entries=entries, verdicts=verdicts, missing=missing, rows=results)


if __name__ == "__main__":
    try:
        file, known, text = json.load(sys.stdin)
        print(json.dumps(inspect(Path(file), known, text), ensure_ascii=True))
    except Exception:
        sys.exit(2)
