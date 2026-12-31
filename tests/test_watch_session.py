"""Приёмка получателя именно из установленной стендом Песочницы."""
import io
from importlib.util import find_spec
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import start


class WatchSession(unittest.TestCase):
    @unittest.skipUnless(find_spec("wasmtime"), "нужна среда Песочницы с Wasmtime")
    def test_receipt_is_bound_to_the_approving_session(self):
        from app.exchange import ExchangeJob
        from env.exchange import ExchangeStore, digest
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            data = b"hello"
            request = dict(seq=1, name="result.txt", sha256=digest(data),
                           bytes=len(data), charge=1, hash="1" * 64)
            # Эталон готовой оплаченной заявки. Получатель и обе папки настоящие.
            with patch.object(ExchangeJob, "_paid_requests", return_value=[request]):
                first, second = [ExchangeJob.create(folder / "jobs", folder / "runs") for _ in range(2)]
                for job in (first, second):
                    store = ExchangeStore(job.workdir / "exchange-state")
                    store.put_blob(request["sha256"], data)
                receipt = first.approve(1)
                self.assertEqual(first.download(1), ("result.txt", data))
                for area, name in (("outbox", receipt["name"]), ("receipts", "1.json")):
                    (second.root / area / name).write_bytes((first.root / area / name).read_bytes())
                with self.assertRaises((OSError, ValueError)):
                    second.download(1)
                second.approve(1)
                self.assertEqual(second.download(1), ("result.txt", data))
                (second.root / "outbox" / receipt["name"]).write_bytes(b"other")
                with self.assertRaises(ValueError):
                    second.download(1)
                self.assertEqual(first.download(1), ("result.txt", data))

    def test_known_prior_installations_are_not_replaced(self):
        for revision in (start.INBOUND_REVISION, start.LEGACY_REVISION):
            with (
                self.subTest(revision=revision), tempfile.TemporaryDirectory() as work,
                patch.object(start, "CHECKOUT", Path(work)), patch("sys.stderr", io.StringIO()) as err,
                patch.object(start, "git", return_value="") as git,
            ):
                git.side_effect = lambda _, cmd, *args, **kw: revision if cmd == "rev-parse" else ""
                self.assertEqual(start.prepare(install=False), Path(work) / "prostranstvo")
                self.assertIn("отдельной папке", err.getvalue())
                self.assertFalse(any("fetch" in call.args or "checkout" in call.args for call in git.call_args_list))

    def test_unknown_revision_is_still_refused(self):
        with tempfile.TemporaryDirectory() as work, patch.object(start, "CHECKOUT", Path(work)), patch.object(
                start, "git", return_value="0" * 40):
            with self.assertRaises(RuntimeError):
                start.prepare(install=False)
