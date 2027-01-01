"""Дополнительные контрольные панели R103–104."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path

from construction.research.frames104 import products, repeat, transfer
from construction.research.recovery97 import archive, exact, varying
from construction.research.reserve103 import detect, reserve
from construction.research.score101 import load
from construction.research.transfer101 import SEEDS


def main():
    from task_scale import pack

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", nargs=5, type=Path)
    args = parser.parse_args()
    reports = defaultdict(lambda: defaultdict(Counter))
    for seed, path, count in zip(SEEDS, args.logs, (98, 54, 111, 126, 163), strict=True):
        stats = reports[str(seed)]
        for _, _, rows in load(path, count, True):
            targets = varying(rows)
            stats["total"].update(tasks=1, active=int(bool(targets)), gaps=len(targets),
                                  worlds=len(rows) * len(targets))
            stats["product"].update(products(rows))
            if not targets:
                continue
            for pos in targets:
                stats["exact"].update(exact(rows, pos))
            for kind in ("any", "link"):
                stats[kind].update(repeat(rows, kind))
                stats["rank." + kind].update(transfer(rows, kind))
            stats["two"].update(archive(rows, targets, "cut", pack))
            stats["select"].update(reserve(rows))
            stats["check"].update(detect(rows))
        for name, result in stats.items():
            reports["first" if seed <= 103 else "control"][name].update(result)
            reports["all"][name].update(result)
    for group, stats in reports.items():
        for name, result in stats.items():
            print(group, name, dict(result))


if __name__ == "__main__":
    main()
