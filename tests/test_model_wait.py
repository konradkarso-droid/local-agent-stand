"""Два канала на одном настоящем переходнике. Процесс отвечает без GGUF."""

import sys
import unittest
from unittest.mock import patch

from model_bridge import channels
from reply_profile import DESKTOP
from sandbox import model9


WORKER = """
import sys
print('ready', flush=True)
for line in sys.stdin:
    print('{"a":"b2s="}', flush=True)
"""


class ModelWaitTest(unittest.TestCase):
    def link(self, worker=WORKER):
        link = model9.ModelLink([sys.executable, "-c", worker], timeout=DESKTOP.transport_timeout,
                                isolated=True, sandboxed=True)
        self.addCleanup(link.close, force=True)
        return link

    def test_long_local_answer_does_not_change_next_phone_deadline(self):
        link = self.link()
        local, phone = channels(link)
        self.assertEqual(link.timeout, 300)
        # 0 при входе и записи. К моменту чтения прошло больше пяти минут.
        with patch.object(model9, "time") as clock:
            clock.monotonic.side_effect = [0, 0, 301]
            self.assertEqual(local(b"local", 100), b"ok")
            self.assertFalse(link.dead)
            clock.monotonic.side_effect = [0, 0, 0, 301]
            self.assertIsNone(phone(b"phone", 100))
            self.assertTrue(link.dead)

    def test_expired_queue_does_not_kill_another_request(self):
        link = self.link()
        local, phone = channels(link)
        link.timeout = 0.01
        with link._lock:
            self.assertIsNone(phone(b"busy", 100))
        self.assertFalse(link.dead)
        link.timeout = DESKTOP.transport_timeout
        self.assertEqual(local(b"local", 1), b"o")
        self.assertEqual(phone(b"phone", 100), b"ok")

    def test_local_write_still_has_deadline(self):
        link = self.link()
        local, _ = channels(link)
        with patch.object(model9, "time") as clock:
            clock.monotonic.side_effect = [0, 301]
            self.assertIsNone(local(b"local", 100))
        self.assertTrue(link.dead)

    def test_dead_or_malformed_worker_still_stops_the_link(self):
        for response in ("", "print('not JSON')", "print('x' * 17000)"):
            link = self.link("print('ready', flush=True)\ninput()\n" + response)
            local, _ = channels(link)
            self.assertIsNone(local(b"local", 100))
            self.assertTrue(link.dead)
