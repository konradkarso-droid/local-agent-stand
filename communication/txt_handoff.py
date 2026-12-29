"""Local TXT rehearsal only. No listener, transport, new job IDs or automatic retries."""
from contextlib import closing
import hashlib
import sqlite3
from uuid import UUID, uuid4

from journal import Journal
from phone_bridge import LIMIT


def _digest(text):
    if not isinstance(text, str) or not text.strip() or len(text.encode()) > LIMIT:
        raise ValueError("Нужен непустой TXT до 12 КиБ.")
    return hashlib.sha256(text.encode()).hexdigest()


def _open(path, mode):
    if path.is_symlink() or not path.is_file():
        raise ValueError("Недоступен журнал передачи.")
    return sqlite3.connect(path.as_uri() + "?mode=" + mode, uri=True, timeout=2)


class TxtHandoff:
    """One selected TXT, two separate journals in a private rehearsal directory."""

    def __init__(self, directory, selected: UUID):
        if not isinstance(selected, UUID):
            raise TypeError("Нужен номер поручения.")
        root = directory.resolve(strict=True)
        self.key = str(selected)
        self.intent = root / f"{selected}.sqlite3"
        self.destination = root / "recipient.sqlite3"

    def prepare(self, text):
        """For a new selection only. Recovery never creates either journal."""
        digest = _digest(text)
        pairing = uuid4().hex
        self.intent.touch(mode=0o600, exist_ok=False)
        if self.destination.is_symlink():
            raise ValueError("Нужен локальный журнал.")
        with Journal(self.destination).transaction() as db:
            if db.execute("SELECT 1 FROM journal WHERE id=?", (self.key,)).fetchone():
                raise ValueError("Номер уже занят.")
            db.execute("CREATE TABLE IF NOT EXISTS handoff (id TEXT PRIMARY KEY, digest TEXT, pairing TEXT)")
            db.execute("INSERT INTO handoff VALUES (?, ?, ?)", (self.key, digest, pairing))
        with closing(_open(self.intent, "rw")) as db, db:
            db.execute("CREATE TABLE transfer (id TEXT PRIMARY KEY, digest TEXT, pairing TEXT, issued INTEGER)")
            db.execute("INSERT INTO transfer VALUES (?, ?, ?, 0)", (self.key, digest, pairing))

    def _selection(self):
        with closing(_open(self.intent, "ro")) as db:
            row = db.execute("SELECT digest, pairing, issued FROM transfer WHERE id=?", (self.key,)).fetchone()
        if row is None or row[2] not in (0, 1):
            raise ValueError("Недоступна запись передачи.")
        return row

    def _check(self, db, digest, pairing):
        if not db.execute("SELECT 1 FROM handoff WHERE id=? AND digest=? AND pairing=?",
                          (self.key, digest, pairing)).fetchone():
            raise ValueError("Другая запись получателя.")

    def issue(self, jobs, text):
        """Commit the one-way transition before crossing into Jobs.submit."""
        digest = _digest(text)
        if jobs.journal.path.resolve(strict=True) != self.destination:
            raise ValueError("Другой журнал получателя.")
        saved, pairing, issued = self._selection()
        if issued or saved != digest:
            raise ValueError("Передача уже начата или изменилось поручение.")
        with closing(_open(self.destination, "ro")) as db:
            self._check(db, digest, pairing)
        with closing(_open(self.intent, "rw")) as db, db:
            changed = db.execute(
                "UPDATE transfer SET issued=1 WHERE id=? AND digest=? AND pairing=? AND issued=0",
                (self.key, digest, pairing),
            ).rowcount
            if changed != 1:
                raise ValueError("Передача уже начата.")
        # A crash here is indistinguishable from a lost reply. Never resubmit.
        jobs.submit({"id": self.key, "text": text})
        return self.status()

    def status(self):
        """Read both ends without Jobs, access to the TXT or a launch capability."""
        try:
            digest, pairing, issued = self._selection()
            with closing(_open(self.destination, "ro")) as db:
                self._check(db, digest, pairing)
                if not issued:
                    return "ready"
                row = db.execute(
                    """SELECT status FROM journal WHERE id=? AND origin='phone' AND digest=?
                       AND (status!='done' OR (typeof(result)='text' AND length(trim(result))>0))""",
                    (self.key, digest),
                ).fetchone()
            if row and row[0] in ("done", "failed", "cancelled"):
                return row[0]
        except (ValueError, OSError, sqlite3.Error):
            pass
        return "unknown"

    def close_if_unstarted(self):
        """Explicit receiver decision, never part of a status query or a restart."""
        digest, pairing, issued = self._selection()
        if not issued:
            raise ValueError("Передача ещё не начата.")
        with closing(_open(self.destination, "rw")) as db, db:
            # Jobs.submit takes the same write lock before creating its running row.
            db.execute("BEGIN IMMEDIATE")
            self._check(db, digest, pairing)
            db.execute("""INSERT INTO journal (id, origin, digest, status, result)
                          VALUES (?, 'phone', ?, 'cancelled', NULL) ON CONFLICT(id) DO NOTHING""",
                       (self.key, digest))
        return self.status()
