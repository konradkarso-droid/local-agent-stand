"""R06. Закрытое сравнение на другом дереве исходников после каждого пополнения."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import forge_setup
from construction.research import comparison_boards
from construction.research.comparison_library import Library, units

MODES = ("frequent", "exact", "cascade", "checked")


def stages(root):
    folder = root / "construction"
    first = {folder / (name + ".py") for name in ("engine", "parts", "branches", "nested")}
    yield "seed", sorted(first)
    yield "construction", sorted(set(folder.glob("*.py")) - first)
    yield "stand", sorted([*root.glob("*.py"), *(root / "blueprint").glob("*.py")])


def corpus(paths):
    for path in paths:
        yield from units(path.read_bytes())


def holdout(paths, known):
    seen = set()
    for unit in corpus(paths):
        key = unit.shape, unit.answers
        if unit.shape not in known and key not in seen:
            seen.add(key)
            yield unit


def score(lib, control, mode):
    stats = Counter(right=0, wrong=0, missing=0, lookups=0, votes=0)
    predictions = [lib.predict(site, mode, stats) for unit in control for site in unit.sites]
    truth = [label for unit in control for label in unit.answers]
    outcomes = []
    for guess, target in zip(predictions, truth, strict=True):
        result = "missing" if guess is None else "right" if guess == target else "wrong"
        stats[result] += 1
        outcomes.append(result)
    return stats, outcomes


def compare(previous, current):
    transitions = Counter(zip(previous, current, strict=True))
    return dict(gained=sum(transitions[s, "right"] for s in ("wrong", "missing")),
                lost=sum(transitions["right", s] for s in ("wrong", "missing")),
                new_errors=transitions["right", "wrong"] + transitions["missing", "wrong"])


def paired(before, after):
    """Сравнение на общих ответах. Отказы не улучшают число попаданий."""
    pairs = [(a, b) for a, b in zip(before, after, strict=True) if "missing" not in (a, b)]
    return dict(common=len(pairs), before=sum(a == "right" for a, _ in pairs),
                after=sum(b == "right" for _, b in pairs))


def experiment(groups, target):
    # Все три прогона получают одну выборку. Даже на первом шаге исключаем
    # пересечения с будущими пополнениями. Знаки контроля при этом не нужны.
    known = {unit.shape for _, _, group in groups for unit in group}
    control = tuple(holdout(target, known))
    if not control:
        raise ValueError("Нет независимых функций для контроля")
    print(json.dumps(dict(files=len(target), functions=len(control),
                          sites=sum(len(u.sites) for u in control))))
    lib, last, first = Library(), {}, {}
    for label, paths, group in groups:
        for unit in group:
            lib.learn(unit)
        print(json.dumps(dict(stage=label, added_files=len(paths), shapes=len(lib.shapes),
                              contexts=len(lib.examples), sites=lib.frequency.total())))
        for mode in MODES:
            stats, outcomes = score(lib, control, mode)
            delta = compare(last[mode], outcomes) if mode in last else {}
            print(json.dumps(dict(mode=mode, **stats, **delta)))
            first.setdefault(mode, outcomes)
            last[mode] = outcomes
    for mode in MODES[1:]:
        print(json.dumps(dict(mode=mode, seed_to_stand=paired(first[mode], last[mode]),
                              vs_frequent=paired(last["frequent"], last[mode]))))
    # Отдельная проверка там, где ни одна точная форма условия не встречалась.
    fresh = [site.keys()[0] not in lib.examples for u in control for site in u.sites]
    subset = {mode: [result for result, unseen in zip(results, fresh, strict=True) if unseen]
              for mode, results in last.items()}
    for mode in ("cascade", "checked"):
        print(json.dumps(dict(unseen=mode, **Counter(subset[mode]),
                              vs_frequent=paired(subset["frequent"], subset[mode]))))


def run(forge, root, sandbox=None):
    forge_setup.verify_sources(forge)
    if not (root / "construction" / "engine.py").is_file() or not (root / "blueprint").is_dir():
        raise ValueError("Нужен снимок стенда")
    groups = [(label, paths, tuple(corpus(paths))) for label, paths in stages(root)]
    print("Forge", forge_setup.REVISION)
    project = sorted((forge / forge_setup.DESKTOP).glob("*.py"))
    target = [p for p in project if not p.name.startswith(("test_", "accept_"))]
    experiment(groups, target)
    sets = {"forge": target}
    if sandbox:
        import windows_package
        forge_setup.verify_sources(sandbox, windows_package.BOUNDARY_FILES)
        print("Sandbox", windows_package.BOUNDARY)
        sets["sandbox"] = sorted((sandbox / "prostranstvo" / "portable").glob("*.py"))
        experiment(groups, sets["sandbox"])

    boards = comparison_boards.Boards()
    for _, _, group in groups:
        boards.extend(group)
    # Дополнительный контроль на ранее не использованных файлах. Не добавляем
    # новые знаки из предыдущих проверок. Исключаем пересечения по форме.
    seen = set(boards.positive.shapes)
    sets["reserved"] = [p for p in project if p not in target]
    for name, paths in sets.items():
        excluded = seen if name == "reserved" else boards.positive.shapes
        control = tuple(holdout(paths, excluded))
        seen.update(u.shape for u in control)
        for novel in (False, True):
            print(json.dumps(dict(boards=name, files=len(paths), novel=novel,
                                  **comparison_boards.trial(boards, control, novel=novel))))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--forge", type=Path, required=True)
    parser.add_argument("--source", type=Path, default=ROOT, help="Снимок обучающего дерева")
    parser.add_argument("--sandbox", type=Path, help="Вторая независимая копия для проверки")
    args = parser.parse_args()
    run(args.forge, args.source, args.sandbox)
