from http.server import HTTPServer
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import helene_bridge
from model_bridge import MODEL_ID, make_handler, normalize, sandbox_command
from journal import Journal
from app import model_sandbox


class BridgeTest(unittest.TestCase):
    def setUp(self):
        self.seen = []

        def ask(wire, _limit):
            self.seen.append(json.loads(wire))
            return json.dumps({
                "content": "Готово", "finish_reason": "stop",
                "usage": {"prompt_tokens": 5, "completion_tokens": 1, "total_tokens": 6},
            }).encode()

        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.journal = Journal(Path(directory.name) / "journal.sqlite3")
        server = HTTPServer(("127.0.0.1", 0), make_handler("test-key", ask, 1, self.journal))
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_port}/v1"
        self.payload = {
            "model": MODEL_ID,
            "messages": [{"role": "system", "content": "Ответьте кратко"},
                         {"role": "user", "content": "Скажите «готово»"}],
            "max_tokens": 1500,
            "tools": [{"type": "function", "function": {"name": "example"}}],
        }

    def request(self, route, payload=None, authorized=True):
        headers = {"Authorization": "Bearer test-key"} if authorized else {}
        raw = json.dumps(payload).encode() if payload is not None else None
        with urlopen(Request(self.url + route, raw, headers), timeout=3) as reply:
            return reply.read()

    def test_models_and_stream_as_requested_by_helene(self):
        self.assertEqual(json.loads(self.request("/models"))["data"][0]["id"], MODEL_ID)
        payload = {**self.payload, "stream": True, "stream_options": {"include_usage": True}}
        raw = self.request("/chat/completions", payload).decode().split("\n\n")
        chunks = [json.loads(row[6:]) for row in raw if row and row != "data: [DONE]"]
        self.assertIn("data: [DONE]", raw)
        self.assertEqual(chunks[0]["choices"][0]["delta"]["content"], "Готово")
        self.assertEqual(chunks[1]["choices"][0]["finish_reason"], "stop")
        self.assertEqual(chunks[2]["usage"]["total_tokens"], 6)
        self.assertEqual(self.seen, [{"messages": self.payload["messages"], "max_tokens": 512}])

    def test_journal_receipt_matches_answer(self):
        result = json.loads(self.request("/chat/completions", self.payload))
        self.assertEqual(self.journal.receipt(result["id"]), {"state": "done", "text": "Готово"})
        self.assertIsNone(self.journal.receipt("chatcmpl-absent"))

    def test_failed_authorization_and_forced_tools_do_not_spend_budget(self):
        with self.assertRaises(HTTPError) as error:
            self.request("/chat/completions", self.payload, authorized=False)
        self.assertEqual(error.exception.code, 401)
        forced = {**self.payload, "tool_choice": "required"}
        with self.assertRaises(HTTPError) as error:
            self.request("/chat/completions", forced)
        self.assertEqual(error.exception.code, 400)
        result = json.loads(self.request("/chat/completions", self.payload))
        self.assertEqual(result["choices"][0]["message"]["content"], "Готово")
        with self.assertRaises(HTTPError) as error:
            self.request("/chat/completions", self.payload)
        self.assertEqual(error.exception.code, 429)
        self.assertEqual(len(self.seen), 1)

    def test_local_client_cannot_relabel_origin_or_hide_old_receipts(self):
        with self.journal.transaction() as db:
            db.execute("INSERT INTO journal VALUES ('old', 'helene', 'test', 'done', 'раньше')")
        result = json.loads(self.request("/chat/completions", {**self.payload, "origin": "phone"}))
        with self.journal.transaction() as db:
            row = db.execute("SELECT origin FROM journal WHERE id=?", (result["id"],)).fetchone()
        self.assertEqual(row, ("local-chat",))
        self.assertEqual(self.journal.receipt("old"), {"state": "done", "text": "раньше"})
        self.assertIs(helene_bridge.normalize, normalize)
        with self.assertRaises(ValueError):
            make_handler("test", None, 1, self.journal, origin="phone")

    def test_namespace_command_has_identical_boundary(self):
        with TemporaryDirectory() as base:
            weights = Path(base) / "test.gguf"
            weights.write_bytes(b"GGUF")
            worker = Path(base) / "worker.py"
            worker.touch()
            original = model_sandbox.command(weights)
            adapted = sandbox_command(model_sandbox, weights, worker)
            index = original.index(str(model_sandbox.SERVE))
            self.assertEqual(adapted[index], str(worker))
            self.assertEqual(adapted[:index], original[:index])
            self.assertEqual(adapted[index + 1:], original[index + 1:])


if __name__ == "__main__":
    unittest.main()
