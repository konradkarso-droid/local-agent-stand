"""Read-only side of the optional T1 experiment. No listener or sending."""
import base64
from contextlib import closing
import os
import sqlite3
import struct
from uuid import UUID


def _encode(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def phone_status(path, selected: UUID):
    try:
        uri = path.resolve(strict=True).as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True, timeout=1)) as db:
            row = db.execute("SELECT status FROM journal WHERE id=? AND origin='phone'",
                             (str(selected),)).fetchone()
    except (OSError, sqlite3.Error):
        return 0
    if row is None:
        return 7
    return {"done": 1, "failed": 2}.get(row[0], 0)


class TxtReader:
    """One local selection and one ephemeral key per experiment. Serial input only."""

    def __init__(self, path, selected: UUID, secret: bytes):
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        if len(secret) != 32:
            raise ValueError("Expected 32 bytes")
        self.cipher = AESGCM(secret)
        self.path = path
        self.selected = selected
        self.seen = set()

    def reply(self, packet: str, now: int):
        from cryptography.exceptions import InvalidTag

        if (len(packet) != 73 or not packet.startswith("T1Q") or not packet.isascii()
                or len(self.seen) >= 16 or packet in self.seen):
            return None
        try:
            data = base64.b64decode(packet[3:] + "==", altchars=b"-_", validate=True)
            if _encode(data) != packet[3:]:
                return None
            body = self.cipher.decrypt(data[:12], data[12:], b"T1Q")
        except (ValueError, InvalidTag):
            return None
        key, stamp = struct.unpack(">16sq", body)
        if key != self.selected.bytes or stamp < 0 or not 0 <= now - stamp <= 300:
            return None
        self.seen.add(packet)
        state = phone_status(self.path, self.selected)
        iv = os.urandom(12)
        sealed = self.cipher.encrypt(iv, bytes([state]), b"T1R" + packet.encode("ascii"))
        return "T1R" + _encode(iv + sealed)
