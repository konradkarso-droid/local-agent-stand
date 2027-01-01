"""Проверка установленного Часового, прерываний и сохранности местных правок."""
import io
import json
import os
from importlib.util import find_spec
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import start


class WatchSession(unittest.TestCase):
    def current_sandbox(self):
        if not start.CHECKOUT.exists():
            self.skipTest("нужна подготовленная Песочница")
        source = start.prepare(install=False)
        if start.git(start.CHECKOUT, "rev-parse", "HEAD", capture=True).strip() != start.REVISION:
            self.skipTest("установлена прежняя Песочница")
        return source

    @unittest.skipUnless(shutil.which("node"), "для проверки экрана нужен Node.js")
    def test_watch_display_with_stand_patches(self):
        source = self.current_sandbox()
        subprocess.run(["node", source / "tests" / "watch_display.js"], check=True, timeout=15)

    def test_missed_release_with_stand_patches(self):
        source = self.current_sandbox()
        # Установленная проверка не требует Wasmtime, сети и модели.
        subprocess.run([sys.executable, "-B", "-S", "-m", "unittest",
                        "tests.test_portable.WatchPortableTest.test_missed_release_is_local_to_one_verified_request",
                        "tests.test_portable.WatchPortableTest.test_only_this_attempt_can_set_the_observed_outcome",
                        "tests.test_portable.WatchPortableTest.test_only_verified_observations_replace_forecast_history"],
                       cwd=source, check=True, timeout=15)

    def test_forecast_targets_with_stand_patches(self):
        source = self.current_sandbox()
        subprocess.run([sys.executable, "-B", "-S", "-m", "unittest",
                        "tests.test_portable.WatchPortableTest.test_forecast_follows_target_sets_in_mixed_streams",
                        "tests.test_portable.WatchPortableTest.test_target_history_survives_renumbering_but_not_eviction",
                        "tests.test_portable.WatchPortableTest.test_interrupted_contour_keeps_verified_request_but_never_trains"],
                       cwd=source, check=True, timeout=15)

    def test_interrupted_runs_preserve_two_warm_windows(self):
        source = self.current_sandbox()
        probe = Path(__file__).resolve().with_name("watch_completed.py")
        report = json.loads(subprocess.check_output([sys.executable, "-B", "-S", probe], timeout=60,
                                                    env={**os.environ, "PYTHONPATH": str(source)}))
        self.assertEqual(report, dict(traces=32768, steps=163840, gained=2810, lost=0,
                                      old_match=37024, old_miss=37024, old_abstain=7872,
                                      new_match=39834, new_miss=39834, new_abstain=2252))

    def test_cost_of_waiting_after_an_interruption(self):
        source = self.current_sandbox()
        probe = Path(__file__).resolve().with_name("watch_delay.py")
        report = json.loads(subprocess.check_output([sys.executable, "-B", "-S", probe], timeout=60,
                                                    env={**os.environ, "PYTHONPATH": str(source)}))
        # По парам совпадают все сведения, доступные до первого завершения.
        cases = {"control": (24, 0, 0, 0, 0, 0),
                 "steady": (60, 156, 60, 0, 0, 0), "sudden": (60, 156, 0, 60, 0, 0),
                 "return": (60, 156, 60, 0, 60, 0), "change": (60, 156, 0, 60, 0, 60),
                 "all": (16384, 0, 1196, 1196, 268, 268)}
        self.assertEqual(set(report), set(cases))
        for case, expected in cases.items():
            with self.subTest(case=case):
                stats = report[case]
                keys = ("rows", "neighbor", "wait_match", "wait_miss", "cautious_match", "cautious_miss")
                self.assertEqual(tuple(stats.get(k, 0) for k in keys), expected)
                self.assertEqual(sum(stats.get(k, 0) for k in ("match", "miss", "abstain")),
                                 expected[0] * (1 if case == "all" else 4))
        self.assertEqual(report["all"]["wait_delta"], [1196, 0, -2392])
        self.assertEqual(report["all"]["cautious_delta"], [268, 0, -536])

    def test_pause_groups_before_the_next_observation(self):
        source = self.current_sandbox()
        probe = Path(__file__).resolve().with_name("watch_pause_groups.py")
        report = json.loads(subprocess.check_output([sys.executable, "-B", "-S", probe], timeout=90,
                                                    env={**os.environ, "PYTHONPATH": str(source)}))
        warm = report["warm"]
        counts = {"extra/none": 978, "extra/agree": 922, "extra/dissent": 910,
                  "same/none": 26448, "same/agree": 9906, "same/dissent": 670}
        self.assertEqual(warm["cells"], {"silent/none": {"ABSTAIN": 2252},
                                         **{k: dict(MATCH=n, MISS=n) for k, n in counts.items()}})
        self.assertEqual(warm["extra_lengths"], {"3": 1452, "4": 3376, "5": 744, "6": 48})
        self.assertEqual(report["windows"], {"silent": 3498, "12/0": 2, "11/0": 22, "11/1": 2,
                                             "10/0": 110, "10/1": 20, "10/2": 2,
                                             "9/0": 330, "9/1": 90, "9/2": 18, "9/3": 2})
        # Все новые ряды оценены по тем же группам, включая неудачный перенос.
        cases = {"prior_groups": (3962, 1218, 74, 193), "prior_return": (900, 180, 0, 72),
                 "prior_edges": (462, 150, 0, 36), "prior_random": (3008, 2552, 4, 8),
                 "persistent": (11520, 2998, 69, 572), "shuffled": (11520, 8275, 60, 45),
                 "isolated": (11520, 573, 103, 14), "project": (504, 106, 2, 4)}
        results = dict(report["transfer"], project=report["project"])
        self.assertEqual(set(results), set(cases))
        for name, (steps, abstain, x, y) in cases.items():
            with self.subTest(name=name):
                stats = results[name]
                self.assertEqual((stats["steps"], stats["abstain"]), (steps, abstain))
                self.assertEqual(stats["all"]["match"] + stats["all"]["miss"], steps - abstain)
                self.assertEqual(stats["repeated"], dict(match=x, miss=y, delta2=x - y, delta4=x - 3 * y))
        self.assertEqual(results["persistent"]["example"], dict(MATCH=14, MISS=117))
        self.assertEqual(results["shuffled"]["example"], dict(MATCH=6, MISS=6))
        self.assertEqual(results["isolated"]["example"], dict(MATCH=22, MISS=2))
        # Один и тот же проверочный ряд подан после двух разных предысторий.
        prior = report["recurrence"]
        for kind, right, wrong in (("persistent", 144, 1404), ("isolated", 234, 33)):
            for source_kind in ("persistent", "isolated"):
                groups = prior[source_kind + "/" + kind]
                self.assertEqual(sum(row["MATCH"] for row in groups.values()), right)
                self.assertEqual(sum(row["MISS"] for row in groups.values()), wrong)
        self.assertEqual(prior["persistent/persistent"]["MISS"], dict(MATCH=135, MISS=1295))
        self.assertEqual(prior["persistent/isolated"]["MISS"], dict(MATCH=223, MISS=29))
        self.assertEqual(prior["isolated/persistent"]["MISS"], dict(MATCH=8, MISS=68))
        self.assertEqual(prior["isolated/isolated"]["MISS"], dict(MATCH=26, MISS=2))

    def test_shared_forecast_during_warmup(self):
        source = self.current_sandbox()
        probe = Path(__file__).resolve().with_name("watch_warmup.py")
        report = json.loads(subprocess.check_output([sys.executable, "-B", "-S", probe], timeout=30,
                                                    env={**os.environ, "PYTHONPATH": str(source)}))
        self.assertEqual(report["mixed"], dict(sessions=672, match=546, abstain=126,
                                               common_match=1, common_miss=5))
        self.assertEqual(report["uniform"], dict(sessions=672, match=546, abstain=126,
                                                 common_match=108, cautious_match=42))
        self.assertEqual(report["exhaustive"], dict(sessions=49152, match=3776, miss=3776, abstain=41600,
                                                    common_match=2496, common_miss=2496,
                                                    cautious_match=320, cautious_miss=320))

    @unittest.skipUnless(sys.platform == "linux" and find_spec("wasmtime"), "нужны Linux и Wasmtime")
    def test_paired_watch_attempts_with_stand_patches(self):
        source = self.current_sandbox()
        subprocess.run([sys.executable, "-B", "-m", "unittest", "tests.test_watch_attempts"],
                       cwd=source, check=True, timeout=90)

    @unittest.skipUnless(sys.platform == "linux" and find_spec("wasmtime"), "нужны Linux и Wasmtime")
    def test_watch_cycle_with_stand_patches(self):
        source = self.current_sandbox()
        subprocess.run([sys.executable, "-B", "-m", "unittest", "tests.test_watch_cycle", "tests.test_watch_completion"],
                       cwd=source, check=True, timeout=90)

    @unittest.skipUnless(sys.platform == "linux" and find_spec("wasmtime"), "нужны Linux и Wasmtime")
    def test_delayed_observation_preserves_the_receivers_decision(self):
        from concurrent.futures import ThreadPoolExecutor
        from itertools import product
        from threading import Event

        source = self.current_sandbox()
        from experiments import watch_attempts as lab
        self.assertEqual(Path(lab.__file__).resolve(), source / "experiments" / "watch_attempts.py")

        for index, stage, mode in product(range(2), ("APPROVED", "CHECKED", "CHANGED"),
                                          ("before", "after", "silent", "interrupted")):
            with self.subTest(index=index, stage=stage, mode=mode), tempfile.TemporaryDirectory() as work:
                control, _, _ = lab.sample(Path(work))
                job, proposals, begin = lab.sample(Path(work))
                job.watch = begin(True)
                proposal = proposals[index]
                number = proposal.request
                if stage != "APPROVED":
                    for case in (control, job):
                        name = case.approve(number)["name"]
                        if stage == "CHANGED":
                            (case.root / "outbox" / name).write_bytes(lab.PAYLOADS[1 - index])

                def act(case):
                    if stage == "APPROVED":
                        return case.approve(number)
                    try:
                        return case.download(number)
                    except ValueError as exc:
                        return str(exc)

                expected = act(control)
                if stage == "CHANGED":
                    self.assertEqual(expected, "выданный файл изменился")
                elif stage == "CHECKED":
                    self.assertEqual(expected, ("result.txt", lab.PAYLOADS[index]))
                reached, resume = Event(), Event()
                record = job.watch.release

                def delayed(*args):
                    if mode in ("after", "interrupted"):
                        record(*args)
                    reached.set()
                    resume.wait(10)
                    if mode == "before":
                        record(*args)
                    if mode == "interrupted":
                        raise RuntimeError("прерванная запись наблюдения")

                with patch.object(job.watch, "release", delayed), ThreadPoolExecutor(max_workers=1) as pool:
                    response = pool.submit(act, job)
                    try:
                        self.assertTrue(reached.wait(10))
                        self.assertFalse(response.done())
                        report = job.watch.release_report(job.id, number, proposal.journal, True)
                        self.assertEqual(report["stage"], "UNKNOWN")
                    finally:
                        resume.set()
                    self.assertEqual(response.result(timeout=10), expected)
                item = job.info()["requests"][index]
                self.assertTrue(item["published"])
                self.assertEqual(item["watch"]["stage"], stage if mode in ("before", "after") else "UNKNOWN")
                if stage == "APPROVED":
                    self.assertEqual(job.download(number), control.download(number))

    def test_prepare_preserves_patches_and_local_edits(self):
        self.current_sandbox()
        # Временная установка из локального Git. Рабочую папку пользователя не меняем.
        with tempfile.TemporaryDirectory() as work:
            checkout = Path(work) / "Sandbox"
            self.enterContext(patch.multiple(start, UPSTREAM=str(start.CHECKOUT),
                                             STATE=Path(work), CHECKOUT=checkout))
            source = start.prepare()
            self.assertEqual(start.git(checkout, "rev-parse", "HEAD", capture=True).strip(), start.REVISION)
            for change in (start.PATCH, start.CHAT_PATCH):
                start.git(checkout, "apply", "--reverse", "--check", "--index", str(change), capture=True)
            report = source / "runs" / "fixture" / "itog.json"
            report.parent.mkdir(parents=True)
            report.write_bytes(b"{}")
            self.assertEqual(start.prepare(), source)
            self.assertEqual(start.prepare(install=False), source)
            edited = source / "app" / "forge_watch.py"
            data = edited.read_bytes() + b"\n# local edit\n"
            edited.write_bytes(data)
            for staged in (False, True):
                if staged:
                    start.git(checkout, "add", str(edited))
                with self.subTest(staged=staged), self.assertRaises(RuntimeError):
                    start.prepare()
                self.assertEqual(edited.read_bytes(), data)
            self.assertEqual(report.read_bytes(), b"{}")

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
        for revision in (start.TARGET_REVISION, start.CYCLE_REVISION, start.ATTEMPT_REVISION,
                         start.ORDER_REVISION, start.MISSED_REVISION,
                         start.DISPLAY_REVISION, start.SESSION_REVISION, start.INBOUND_REVISION, start.LEGACY_REVISION):
            with (
                self.subTest(revision=revision), tempfile.TemporaryDirectory() as work,
                patch.object(start, "CHECKOUT", Path(work)), patch("sys.stderr", io.StringIO()) as err,
                patch.object(start, "git", return_value="") as git,
            ):
                git.side_effect = lambda _, cmd, *args, **kw: revision if cmd == "rev-parse" else ""
                self.assertEqual(start.prepare(install=False), Path(work) / "prostranstvo")
                self.assertIn("отдельной папке", err.getvalue())
                if revision == start.TARGET_REVISION:
                    self.assertIn("прерванные запуски", err.getvalue())
                if revision == start.CYCLE_REVISION:
                    self.assertIn("другие файлы", err.getvalue())
                if revision == start.ATTEMPT_REVISION:
                    self.assertIn("другие задачи", err.getvalue())
                if revision == start.ORDER_REVISION:
                    self.assertIn("прошлой попытки", err.getvalue())
                if revision == start.MISSED_REVISION:
                    self.assertIn("запоздалый ответ", err.getvalue())
                if revision == start.DISPLAY_REVISION:
                    self.assertIn("предыдущей сверки", err.getvalue())
                self.assertFalse(any("fetch" in call.args or "checkout" in call.args for call in git.call_args_list))

    def test_unknown_revision_is_still_refused(self):
        with tempfile.TemporaryDirectory() as work, patch.object(start, "CHECKOUT", Path(work)), patch.object(
                start, "git", return_value="0" * 40):
            with self.assertRaises(RuntimeError):
                start.prepare(install=False)
