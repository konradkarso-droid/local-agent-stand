import ast
import json
from pathlib import Path
import unittest

from helene_bridge import MODEL_ID, normalize
from reply_profile import DESKTOP


class ProfileTest(unittest.TestCase):
    def test_limit_is_independent_of_observation(self):
        for value in (1, 128, 512, 1024, 100000):
            payload = dict(model=MODEL_ID, messages=[dict(role="user", content="привет")], max_tokens=value)
            self.assertEqual(json.loads(normalize(payload))["max_tokens"], min(value, 512))
        for bad in (0, -1, True, 1.0, "512", None):
            with self.assertRaises(ValueError):
                DESKTOP.limit(bad)

    def test_actual_room_and_tight_window(self):
        for prompt, expected in ((7000, 512), (7900, 291), (8191, 0)):
            usage = dict(prompt_tokens=prompt, completion_tokens=1)
            line = DESKTOP.report(usage, "length", 512, 30, True)
            self.assertIn(f"пробный резерв {expected}", line)
            self.assertIn("только текст", line)
        self.assertIn("резерв 60", DESKTOP.report(dict(prompt_tokens=20, completion_tokens=2), "stop", 60, 10))

    def test_invalid_counts_and_unknown_reasons_do_not_leak_text(self):
        for usage in (None, {}, [], dict(prompt_tokens=True, completion_tokens=4),
                      dict(prompt_tokens=8191, completion_tokens=10),
                      dict(prompt_tokens=5, completion_tokens=513)):
            line = DESKTOP.report(usage, "приватный текст", 512, 100)
            self.assertIn("нет замера", line)
            self.assertNotIn("приватный", line)

    def test_isolated_worker_context_has_not_drifted(self):
        # В изоляцию по-прежнему монтируется только файл исполнителя.
        module = ast.parse((Path(__file__).resolve().parents[1] / "helene_worker.py").read_text())
        contexts = [ast.literal_eval(node.value) for node in ast.walk(module)
                    if isinstance(node, ast.keyword) and node.arg == "n_ctx"]
        self.assertEqual(contexts, [DESKTOP.context])
