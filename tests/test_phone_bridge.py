import hashlib
import http.client
import json
from contextlib import ExitStack, redirect_stdout
from io import StringIO
from pathlib import Path
import ssl
from tempfile import TemporaryDirectory
import unittest
import uuid

from phone_bridge import Jobs, start_phone


class PhonePilotTest(unittest.TestCase):
    def test_verified_tls_request_and_duplicate_after_restart(self):
        calls = []

        def ask(wire, _):
            calls.append(json.loads(wire))
            return b'{"content":"summary","finish_reason":"stop"}'

        packet = {"id": str(uuid.uuid4()), "text": "selected TXT"}
        with TemporaryDirectory() as directory:
            root = Path(directory)
            for attempt in range(2):
                out = StringIO()
                with ExitStack() as resources:
                    with redirect_stdout(out):
                        start_phone(resources, "127.0.0.1", 0, root, ask, 1)
                    addr, pin, token = [line.split(": ", 1)[1] for line in out.getvalue().splitlines()]
                    port = int(addr.rsplit(":", 1)[1])
                    context = ssl.create_default_context(cafile=root / "phone" / "cert.pem")
                    context.check_hostname = False

                    def submit(item, key):
                        connection = http.client.HTTPSConnection("127.0.0.1", port, timeout=3, context=context)
                        try:
                            connection.connect()
                            self.assertEqual(hashlib.sha256(connection.sock.getpeercert(True)).hexdigest(), pin)
                            connection.request("POST", "/phone/v1/txt", json.dumps(item),
                                               {"Authorization": f"Bearer {key}"})
                            response = connection.getresponse()
                            return response.status, json.loads(response.read())
                        finally:
                            connection.close()

                    self.assertEqual(submit(packet, "wrong")[0], 401)
                    self.assertEqual(submit(packet, token), (200, {"state": "done", "text": "summary"}))
                    self.assertEqual(submit({**packet, "text": "different"}, token)[0], 409)
                    if attempt == 0:
                        self.assertEqual(submit({**packet, "id": str(uuid.uuid4())}, token)[0], 429)
            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0]["messages"][-1]["content"], packet["text"])

    def test_interrupted_inference_stays_unknown(self):
        def stopped(*_):
            raise KeyboardInterrupt

        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "jobs.sqlite3"
            job = {"id": str(uuid.uuid4()), "text": "TXT"}
            with self.assertRaises(KeyboardInterrupt):
                Jobs(path, stopped, 1).submit(job)
            self.assertEqual(Jobs(path, stopped, 1).submit(job),
                             (200, {"state": "unknown", "text": None}))
