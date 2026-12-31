"""Приёмка получателя дополнена проверкой экрана установленной стендом Песочницы."""
import io
from importlib.util import find_spec
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import start


class WatchSession(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "для проверки экрана нужен Node.js")
    def test_watch_display_with_stand_patches(self):
        if not start.CHECKOUT.exists():
            self.skipTest("нужна подготовленная Песочница")
        source = start.prepare(install=False)
        if start.git(start.CHECKOUT, "rev-parse", "HEAD", capture=True).strip() != start.REVISION:
            self.skipTest("установлена прежняя Песочница")
        subprocess.run(["node", source / "tests" / "watch_display.js"], check=True, timeout=15)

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
        for revision in (start.SESSION_REVISION, start.INBOUND_REVISION, start.LEGACY_REVISION):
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
