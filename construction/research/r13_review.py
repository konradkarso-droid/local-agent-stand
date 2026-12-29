"""Разбор после решения R13. По форме найдите файл, функцию и линии одиночных сравнений."""
import argparse
import ast
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys
import sysconfig

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from construction.research import r06, r07, r08, r11, r12, r13


def locations(raw, path):
    entries = []
    for top in ast.parse(raw).body:
        for fn in top.body if isinstance(top, ast.ClassDef) else (top,):
            if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                gaps = [n for n in ast.walk(fn) if isinstance(n, ast.Compare) and len(n.ops) == 1]
                if gaps:
                    entries.append(dict(path=path, function=fn.name, start=fn.lineno,
                                        lines=[n.lineno for n in gaps]))
    for info, unit in zip(entries, r06.units(raw), strict=True):
        yield unit.shape[:12], info


def locate(forge, stdlib, shapes):
    import forge_setup
    forge_setup.verify_sources(forge)
    selected = set(shapes)
    results = defaultdict(list)
    for names, files in ((r12.MODULES, r12.read_sources(stdlib)), (r13.MODULES, r13.read_sources(stdlib))):
        for name, raw in zip(names, files, strict=True):
            for shape, item in locations(raw, name + ".py"):
                if shape in selected:
                    results[shape].append(item)
    for path in sorted((forge / forge_setup.DESKTOP).glob("*.py")):
        for shape, item in locations(path.read_bytes(), path.relative_to(forge).as_posix()):
            if shape in selected:
                results[shape].append(item)
    return dict(results)


def support(root):
    groups = r07.training(root)
    table, _ = r11.calibrate(groups)
    details = defaultdict(list)
    for held in range(r07.FOLDS):
        boards = r07.learn(groups, held)
        for stage, (_, paths) in zip(groups, r06.stages(root), strict=True):
            for (fold, batch), path in zip(stage, paths, strict=True):
                if fold != held:
                    continue
                for unit in batch:
                    plan = r08.forecast(boards.positive, unit.sites, Counter())
                    for pos, sign, vote in zip(plan.positions[plan.job.blanks:], plan.signs,
                                               plan.job.support, strict=True):
                        key = r11.feature(boards, unit.sites[pos], sign, vote, Counter())
                        details[key].append((unit.shape, path.relative_to(root).as_posix()))
    # При отсутствии узкой группы R11 возвращает оценку её родителя.
    for prefix in [k for k in table if len(k) == 2]:
        for warned in (False, True):
            for familiar in (False, True):
                details.setdefault((*prefix, warned, familiar), [])
    return [dict(tag=key, probability=float(r11.reliability(key, table)),
                 levels=[dict(table.get(key[:n], dict(hits=0, total=0))) for n in range(1, 5)],
                 forms=len({shape for shape, _ in data}),
                 by_file=Counter(path for _, path in data))
            for key, data in sorted(details.items()) if r11.reliability(key, table) >= r12.guard.RELIABLE]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT)
    parser.add_argument("--forge", type=Path)
    parser.add_argument("--stdlib", type=Path, default=Path(sysconfig.get_path("stdlib")))
    parser.add_argument("--find", nargs="+")
    args = parser.parse_args()
    if args.find and not args.forge:
        parser.error("Для поиска нужен --forge")
    result = locate(args.forge, args.stdlib, args.find) if args.find else support(args.source)
    print(json.dumps(result, sort_keys=True))
