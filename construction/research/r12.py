"""R12. Защита доноров чтений на прежних наборах и свежем срезе стандартной библиотеки."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
import sysconfig

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from construction.research import donor_guard as guard, r06, r07, r08, r10, r11

MODULES = ("calendar", "configparser", "csv", "difflib", "pprint", "statistics", "tarfile", "zipapp")
DIGEST = "0adb4bc2b42e67b43963b74f34a3994b9b480aac131f051f8316f03edce635cd"


def read_sources(folder):
    digest = sha256()
    sources = []
    for name in MODULES:
        path = folder / (name + ".py")
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Нет обычного файла {path.name}")
        raw = path.read_bytes()
        digest.update(path.name.encode() + b"\0" + sha256(raw).digest())
        sources.append(raw)
    if digest.hexdigest() != DIGEST:
        raise ValueError("Нужен снимок восьми модулей CPython 3.12.16")
    return sources


def holdout(folder, old, training):
    previous = {u.shape for _, novel, plan in old if not novel for u, _ in plan[0]}
    units = tuple(u for source in read_sources(folder) for u in r06.units(source))
    clean, audit = r10.fresh_units(units, training, previous)
    audit.update(files=len(MODULES), previous_shapes=len(previous), training_shapes=len(training))
    return clean, audit


def schedule(prepared, boards, table):
    """Режимы R11 используются для сравнения. Все решения предшествуют оценке."""
    decisions, profiles, price = r11.schedule(prepared, boards, table)
    for queues in decisions.values():
        for queue, (jobs, old) in queues.items():
            variants = {key: old[key] for key in ("base", "exchange")}
            for name, rule in guard.RULES.items():
                variants[name] = guard.plan(jobs, profiles, rule)
            supports = [f.job.support for f in prepared[2]]
            variants["votes"] = guard.same_volume(jobs, supports, variants["cautious"])
            queues[queue] = jobs, variants
    return decisions, profiles, price


def verify(row):
    """При полном закрытии получателя новые ложные заполнения возможны только у доноров."""
    for budget in row["budgets"].values():
        for queue in budget["queues"].values():
            modes = queue["modes"]
            if modes["votes"]["moved"] != modes["cautious"]["moved"]:
                raise RuntimeError("Разные объёмы переноса")
            for key, rule in {**guard.RULES, "votes": guard.Guard(single=True)}.items():
                result = modes[key]
                if (result["lost"] != result["new_false"] or result["blanks_returned"]
                        or result["filled_wrong"] != modes["base"]["filled_wrong"] + result["lost"]
                        or result["minus"] != result["errors_returned"]
                        or result["gained"] > result["plus"]):
                    raise RuntimeError("Нарушена защита получателя")
                if rule.cap is not None and result["costs"]["risk_millionths"] > rule.cap * 10**6:
                    raise RuntimeError("Превышен предел риска")


def verdict(rows):
    checks = {}
    for name in ("forge", "stdlib"):
        target = next((r for r in rows if r["control"] == name and not r["novel"]), None)
        if target is None:
            checks[name] = "unavailable"
            continue
        s = target["budgets"][2]["queues"]["pooled"]["modes"]["cautious"]
        if not s["moved"]:
            checks[name] = "abstain"
        elif s["gained"] and not s["lost"] and not s["new_false"]:
            checks[name] = "passed"
        else:
            checks[name] = "failed"
    return checks


def run(groups, root, forge, sandbox, external, stdlib):
    table, audit = r11.calibrate(groups)
    boards = r07.learn(groups)
    controls = r08.controls(root, forge, sandbox, boards.positive)
    fresh, metadata = r10.holdout(external, boards.positive, controls)
    for novel in (False, True):
        controls.append(("external", novel, r08.freeze(boards.positive, fresh, novel=novel)))
    extra = None
    if stdlib is not None:
        clean, extra = holdout(stdlib, controls, boards.positive.shapes)
        for novel in (False, True):
            controls.append(("stdlib", novel, r08.freeze(boards.positive, clean, novel=novel)))
    plans = [schedule(plan, boards, table) for _, _, plan in controls]
    rows = []
    for (name, novel, prepared), frozen in zip(controls, plans, strict=True):
        row = dict(control=name, novel=novel, **r11.assess(prepared, frozen))
        verify(row)
        rows.append(row)
    return dict(criteria=verdict(rows), calibration=audit, external=metadata, fresh=extra, rows=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT)
    parser.add_argument("--forge", type=Path, required=True)
    parser.add_argument("--sandbox", type=Path, required=True)
    parser.add_argument("--external", type=Path, required=True)
    new = parser.add_mutually_exclusive_group()
    new.add_argument("--stdlib", type=Path, default=Path(sysconfig.get_path("stdlib")))
    new.add_argument("--old-only", action="store_true")
    args = parser.parse_args()
    report = run(r07.training(args.source), args.source, args.forge, args.sandbox, args.external,
                 None if args.old_only else args.stdlib)
    print(json.dumps(report, sort_keys=True))
