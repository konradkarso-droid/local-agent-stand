import hashlib
import http.client
import json
from contextlib import ExitStack, redirect_stdout
from http.server import HTTPServer
from io import StringIO
from pathlib import Path
import ssl
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from urllib.request import Request, urlopen
import uuid

from model_bridge import MODEL_ID, make_handler
from journal import Journal
from phone_bridge import Jobs, start_phone


class PhonePilotTest(unittest.TestCase):
    def test_verified_tls_request_and_duplicate_after_restart(self):
        calls = []
        tokens = []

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
                    tokens.append(token)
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

                    def receipt(key, auth):
                        connection = http.client.HTTPSConnection("127.0.0.1", port, timeout=3, context=context)
                        try:
                            connection.request("GET", f"/phone/v1/txt/{key}",
                                               headers={"Authorization": f"Bearer {auth}"})
                            response = connection.getresponse()
                            return response.status, json.loads(response.read())
                        finally:
                            connection.close()

                    self.assertEqual(submit(packet, "wrong")[0], 401)
                    self.assertEqual(submit(packet, token), (200, {"state": "done", "text": "summary"}))
                    self.assertEqual(submit({**packet, "text": "different"}, token)[0], 409)
                    self.assertEqual(receipt(packet["id"], token), (200, {"state": "done", "text": "summary"}))
                    if attempt == 0:
                        self.assertEqual(submit({**packet, "id": str(uuid.uuid4())}, token)[0], 429)
            self.assertEqual(len(set(tokens)), 1)
            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0]["messages"][-1]["content"], packet["text"])

    def test_receipt_reconciles_after_disconnect_without_second_call(self):
        calls = []

        def ask(wire, _):
            calls.append(json.loads(wire))
            return b'{"content":"summary","finish_reason":"stop"}'

        packet = {"id": str(uuid.uuid4()), "text": "selected TXT"}
        with TemporaryDirectory() as directory, ExitStack() as resources:
            root = Path(directory)
            out = StringIO()
            with redirect_stdout(out):
                start_phone(resources, "127.0.0.1", 0, root, ask, 2)
            addr, _pin, token = [line.split(": ", 1)[1] for line in out.getvalue().splitlines()]
            port = int(addr.rsplit(":", 1)[1])
            context = ssl.create_default_context(cafile=root / "phone" / "cert.pem")
            context.check_hostname = False

            # The reply is never read: the connection is dropped after sending.
            dropped = http.client.HTTPSConnection("127.0.0.1", port, timeout=3, context=context)
            dropped.connect()
            dropped.request("POST", "/phone/v1/txt", json.dumps(packet),
                            {"Authorization": f"Bearer {token}"})
            connection = http.client.HTTPSConnection("127.0.0.1", port, timeout=3, context=context)
            try:
                connection.request("GET", f"/phone/v1/txt/{packet['id']}",
                                   headers={"Authorization": f"Bearer {token}"})
                response = connection.getresponse()
                self.assertEqual((response.status, json.loads(response.read())),
                                 (200, {"state": "done", "text": "summary"}))
                self.assertEqual(len(calls), 1)
                connection.request("GET", f"/phone/v1/txt/{uuid.uuid4()}",
                                   headers={"Authorization": f"Bearer {token}"})
                response = connection.getresponse()
                self.assertEqual((response.status, json.loads(response.read())), (404, {"state": "absent"}))
                connection.request("GET", f"/phone/v1/txt/{packet['id']}",
                                   headers={"Authorization": "Bearer wrong"})
                response = connection.getresponse()
                self.assertEqual((response.status, json.loads(response.read())), (401, {"state": "pair"}))
            finally:
                connection.close()
                dropped.close()
            # Receipts are free: the remaining budget call still serves a new TXT.
            fresh = http.client.HTTPSConnection("127.0.0.1", port, timeout=3, context=context)
            try:
                fresh.request("POST", "/phone/v1/txt", json.dumps({**packet, "id": str(uuid.uuid4())}),
                              {"Authorization": f"Bearer {token}"})
                response = fresh.getresponse()
                self.assertEqual((response.status, json.loads(response.read())),
                                 (200, {"state": "done", "text": "summary"}))
            finally:
                fresh.close()
            self.assertEqual(len(calls), 2)

    def test_failed_engine_receipt_has_no_text(self):
        job = {"id": str(uuid.uuid4()), "text": "TXT"}
        with TemporaryDirectory() as tmp:
            jobs = Jobs(Path(tmp) / "journal.sqlite3", lambda *_: b'{"error":"no text"}', 1)
            self.assertEqual(jobs.submit(job), (200, {"state": "failed", "text": None}))
            self.assertEqual(jobs.journal.receipt(job["id"]), {"state": "failed", "text": None})

    def test_phone_receipt_reads_bridge_entry_from_shared_journal(self):
        def ask(wire, _):
            return b'{"content":"summary","finish_reason":"stop"}'

        with TemporaryDirectory() as directory, ExitStack() as resources:
            root = Path(directory)
            bridge = resources.enter_context(HTTPServer(
                ("127.0.0.1", 0), make_handler("key", ask, 1, Journal(root / "journal.sqlite3"))))
            thread = Thread(target=bridge.serve_forever, daemon=True)
            thread.start()
            resources.callback(thread.join)
            resources.callback(bridge.shutdown)
            out = StringIO()
            with redirect_stdout(out):
                start_phone(resources, "127.0.0.1", 0, root, ask, 1)
            addr, _pin, token = [line.split(": ", 1)[1] for line in out.getvalue().splitlines()]
            port = int(addr.rsplit(":", 1)[1])
            payload = {"model": MODEL_ID, "messages": [{"role": "user", "content": "Поручение"}]}
            request = Request(f"http://127.0.0.1:{bridge.server_port}/v1/chat/completions",
                              json.dumps(payload).encode(), {"Authorization": "Bearer key"})
            with urlopen(request, timeout=3) as reply:
                chat = json.loads(reply.read())
            with Journal(root / "journal.sqlite3").transaction() as db:
                row = db.execute("SELECT origin FROM journal WHERE id=?", (chat["id"],)).fetchone()
            self.assertEqual(row, ("local-chat",))
            context = ssl.create_default_context(cafile=root / "phone" / "cert.pem")
            context.check_hostname = False
            connection = http.client.HTTPSConnection("127.0.0.1", port, timeout=3, context=context)
            try:
                connection.request("GET", f"/phone/v1/txt/{chat['id']}",
                                   headers={"Authorization": f"Bearer {token}"})
                response = connection.getresponse()
                self.assertEqual((response.status, json.loads(response.read())),
                                 (200, {"state": "done", "text": "summary"}))
            finally:
                connection.close()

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
