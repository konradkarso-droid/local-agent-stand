"""R14. Сравнение оценок доноров на независимых от подбора файлах."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys
import sysconfig

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from construction.research import donor_guard, module_confidence as mc, r06, r07, r08, r11, r12, r13, r13_review


SAMPLES = {
    "formats": (("bz2", "chunk", "gzip", "lzma", "mailbox", "mimetypes", "pickle", "pickletools",
                 "plistlib", "quopri", "uu", "xdrlib"),
                "aa9fdffbc38fe6f08b7cff3601a0438c91c3a74f36437e801afe740f62856d70"),
    "tools": (("cmd", "code", "doctest", "filecmp", "fileinput", "getopt", "glob", "modulefinder",
               "optparse", "shlex", "timeit", "trace"),
              "e0f5114f1ff36a724e5594ecb98c6ff12b386235c403b5444e4ad1c6a2c50a1b"),
}


def read(folder, names, expected):
    digest = sha256()
    sources = {}
    for name in names:
        path = folder / (name + ".py")
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Нет обычного файла {path.name}")
        raw = path.read_bytes()
        digest.update(path.name.encode() + b"\0" + sha256(raw).digest())
        sources[path.name] = raw
    if digest.hexdigest() != expected:
        raise ValueError("Нужен снимок модулей CPython 3.12.16")
    return sources


def split(rows, previous, training):
    counts = Counter(unit.shape for sample in rows.values() for unit in sample)
    sets, audit = {}, {}
    for name, units in rows.items():
        stats = Counter(raw=len(units), previous=0, training=0, repeated=0)
        clean = []
        for u in units:
            if u.shape in training:
                stats["training"] += 1
            elif u.shape in previous:
                stats["previous"] += 1
            elif counts[u.shape] > 1:
                stats["repeated"] += 1
            else:
                clean.append(u)
        sets[name], audit[name] = tuple(clean), dict(stats, unique=len(clean))
    return sets, audit


def holdout(controls, library, external, stdlib):
    # В прежних проверках исключаем и те формы, которые были полностью убраны как повторы.
    seen = {u.shape for _, novel, plan in controls if not novel for u, _ in plan[0]}
    external_paths = sorted([*external.glob("construction/research/*.py"), *external.glob("tests/test_research_*.py")])
    seen.update(u.shape for u in r06.corpus(external_paths))
    for reader in (r12.read_sources, r13.read_sources):
        seen.update(u.shape for raw in reader(stdlib) for u in r06.units(raw))
    raw = {name: read(stdlib, *sample) for name, sample in SAMPLES.items()}
    rows = {name: tuple(u for source in files.values() for u in r06.units(source))
            for name, files in raw.items()}
    sets, audit = split(rows, seen, library.shapes)
    for name, units in sets.items():
        for novel in (False, True):
            controls.append((name, novel, r08.freeze(library, units, novel=novel)))
    return raw, dict(sets=audit, previous_shapes=len(seen), training_shapes=len(library.shapes))


def schedule(prepared, boards, table, cells, errors):
    decisions, profiles, price = r13.schedule(prepared, boards, table)
    weights, extra = mc.weights(prepared, profiles, cells, errors)
    for queues in decisions.values():
        for queue, (jobs, old) in queues.items():
            modes = {mode: old[mode] for mode in ("base", "r12")}
            for mode in mc.MODES:
                modes[mode] = mc.plan(jobs, profiles, weights[mode])
            if modes["audit"] != old["audit"]:
                raise RuntimeError("Нарушена совместимость с R13")
            queues[queue] = jobs, modes
    return (decisions, profiles, price), weights, extra


def verify_candidates(prepared, plans, row, locations):
    """Только после всех решений. Отдельно проверяем все места, прошедшие порог."""
    (decisions, profiles, _), weights, extra = plans
    row["confidence_cost"] = extra
    batch, _, forecasts, _, _ = prepared
    for cap, queues in decisions.items():
        for queue, (jobs, modes) in queues.items():
            stats = row["budgets"][cap]["queues"][queue]["modes"]
            for mode in mc.MODES:
                eligible, failed, expected = 0, 0, 0
                removed = []
                first_error = None
                for i, job in enumerate(jobs):
                    if job.unfinished:
                        continue
                    unit, chosen = batch[i]
                    plan = forecasts[i]
                    for j in range(max(job.floor, job.blanks), job.start):
                        p = weights[mode][i][j]
                        if p < donor_guard.RELIABLE:
                            continue
                        position = chosen[plan.positions[j]]
                        sign = plan.signs[j-job.blanks]
                        actual = unit.answers[position]
                        eligible += 1
                        failed += sign != actual
                        expected += 1 - p
                        selected = (i, j) in modes[mode].removed
                        if selected or (sign != actual and first_error is None):
                            info = dict(ordinal=i+1, shape=unit.shape[:12], index=position,
                                        estimate=round(float(p), 6), predicted=sign, actual=actual,
                                        tag=profiles[i][2][j-job.blanks])
                            if unit.shape[:12] in locations:
                                place = locations[unit.shape[:12]]
                                info.update(path=place["path"], function=place["function"],
                                            line=place["lines"][position])
                            if selected:
                                removed.append(info)
                            if sign != actual and first_error is None:
                                first_error = dict(info, selected=selected)
                result = stats[mode]
                if (len(removed) != result["moved"] or
                        sum(d["predicted"] != d["actual"] for d in removed) != result["minus"]):
                    raise RuntimeError("Расхождение при проверке снятых чтений")
                result["eligible_slots"] = dict(slots=eligible, errors=failed,
                                                estimated_errors=round(float(expected), 5))
                if first_error:
                    result["eligible_slots"]["first_error"] = first_error
                result["removed"] = removed


def verdict(rows):
    results = {}
    for name in SAMPLES:
        row = next(r for r in rows if r["control"] == name and not r["novel"])
        modes = row["budgets"][2]["queues"]["pooled"]["modes"]
        after = modes["stable"]
        if not after["moved"]:
            results[name] = "abstain"
        elif (after["gained"] and not after["lost"] and not after["new_false"]
              and after["matched"] >= modes["base"]["matched"]):
            results[name] = "passed"
        else:
            results[name] = "failed"
    return results


def calibration(root, groups):
    table, audit = r11.calibrate(groups)
    rates, negatives, costs = mc.train(root, groups)
    cells = mc.estimates(table, rates)
    high = []
    for key, cell in sorted(cells.items()):
        if max(cell.original, cell.distinct) >= donor_guard.RELIABLE:
            files = rates.get(key, {})
            high.append(dict(tag=key, files=len(files), original=float(cell.original),
                             distinct=float(cell.distinct),
                             worst=None if cell.worst is None else float(cell.worst),
                             stable=float(cell.confidence("stable", False))))
    return table, cells, negatives, dict(r11=audit, extra=costs, high=high)


def run(root, forge, sandbox, external, stdlib):
    groups = r07.training(root)
    table, cells, negatives, audit = calibration(root, groups)
    boards = r07.learn(groups)
    controls, _ = r13.controls(root, forge, sandbox, external, stdlib, boards.positive)
    sources, new = holdout(controls, boards.positive, external, stdlib)
    plans = [schedule(p, boards, table, cells, negatives) for _, _, p in controls]
    rows = []
    for (name, novel, prepared), plan in zip(controls, plans, strict=True):
        row = dict(control=name, novel=novel, **r13.evaluate(prepared, plan[0]))
        locations = {shape: where for file, raw in sources.get(name, {}).items()
                     for shape, where in r13_review.locations(raw, file)}
        verify_candidates(prepared, plan, row, locations)
        rows.append(row)
    return dict(criteria=verdict(rows), calibration=audit, new=new, rows=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT)
    parser.add_argument("--calibrate", action="store_true")
    parser.add_argument("--forge", type=Path)
    parser.add_argument("--sandbox", type=Path)
    parser.add_argument("--external", type=Path)
    parser.add_argument("--stdlib", type=Path, default=Path(sysconfig.get_path("stdlib")))
    args = parser.parse_args()
    if args.calibrate:
        report = calibration(args.source, r07.training(args.source))[-1]
    else:
        if not (args.forge and args.sandbox and args.external):
            parser.error("Нужны --forge, --sandbox и --external")
        report = run(args.source, args.forge, args.sandbox, args.external, args.stdlib)
    print(json.dumps(report, sort_keys=True))
