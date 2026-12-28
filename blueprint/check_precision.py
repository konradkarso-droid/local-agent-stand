"""Повторить сравнение по настоящему комплекту v4 без установки приложения."""
import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent


def check(data, tools):
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for name in ("rebuild.py", "rules.json", "limits.lem", "Rebuild.kt", "Traversal.kt",
                     "Synthesize.kt", "FormulaBlock.kt", "Precision.kt", "profile_rules.py", "BlockCheck.java"):
            shutil.copyfile(HERE / name, folder / name)
        original = (HERE / "formula.txt").read_text(encoding="ascii")
        stripped = original.replace("!a +a", "? ?")
        # A * ((B + C) * D). Descending right would now read A first.
        extra = original.rstrip() + "\nprobe abc+d** 11 13 17 19 1 6270 !a +a (A * ((B + C) * D))\n"
        if stripped == original:
            raise ValueError("Нужна исходная таблица версии 4")

        def run(name, observations, mode, budget=None, error=None, profile=None):
            (folder / "formula.txt").write_text(observations, encoding="ascii")
            target = folder / name
            command = [sys.executable, "-IB", "-X", "utf8", folder / "rebuild.py", target,
                       "--data", data, "--tools", tools, "--precision", mode]
            if budget is not None:
                command.extend(["--max-changes", str(budget)])
            if profile:
                command.extend(["--profile", profile])
            job = subprocess.run(command, env=dict(os.environ, PYTHONUTF8="1"), capture_output=True,
                                 encoding="utf-8", errors="replace", timeout=600)
            if error is not None:
                if job.returncode == 0 or target.exists() or error not in job.stderr:
                    raise RuntimeError(name + "\n" + job.stdout + job.stderr)
                print(name, "остановка до выдачи", flush=True)
                return
            if job.returncode != 0:
                raise RuntimeError(name + "\n" + job.stdout + job.stderr)
            stats = dict(re.findall(r"(\w+)=(\d+)", job.stdout))
            print(name, {k: stats[k] for k in ("policies", "forecasts", "mask", "accesses") if k in stats},
                  flush=True)
            return (target / "WindowsRules.kt").read_bytes(), stats

        exact, _ = run("exact", original, "exact")
        for limit, mask, count in ((0, 0, 1), (1, 64, 10), (2, 72, 46), (9, 73, 512)):
            source, stats = run(f"limit{limit}", stripped, "behavior", limit)
            if (int(stats["mask"]) != mask or int(stats["policies"]) != count
                    or (source == exact) != (limit == 0)):
                raise AssertionError(stats)
        traced, info = run("same", original, "trace")
        if traced != source or int(info["policies"]) != 256:
            raise AssertionError(info)
        constrained, info = run("constrained", extra, "trace")
        if constrained in (source, exact) or int(info["mask"]) != 9:
            raise AssertionError(info)
        narrow, info = run("narrow", original, "trace", 1, profile="catalogue")
        if narrow in (source, exact) or int(info["mask"]) != 8 or int(info["samples"]) != 2128:
            raise AssertionError(info)
        run("missing", stripped, "trace", error="Missing trace")
        run("ambiguous", stripped, "exact", error="AMBIGUOUS")
        run("wrong", original.replace("-48", "-47"), "behavior", error="EXHAUSTED")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=HERE / "data")
    parser.add_argument("--tools", type=Path, default=HERE / "inputs")
    args = parser.parse_args()
    check(args.data.resolve(), args.tools.resolve())
