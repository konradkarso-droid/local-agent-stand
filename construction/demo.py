"""Получить 16 учебных программ в новой папке. Компиляция и запуск сюда не входят."""
import argparse
from collections import Counter
import csv
from itertools import permutations
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from construction import engine, examples, study

POSITIVE_HELD = ((7, 11, 13, 17), (91, 37, 83, 12), (100, 1, 100, 1))


def attempt(workshop, target, first, *, adaptive=False):
    answers = []

    def ask(x):
        y = target(*x)
        answers.append((x, y))
        return y

    def control():
        checks = POSITIVE_HELD if workshop.positive_examples else study.HELD
        return [(x[:len(first)], target(*x[:len(first)])) for x in checks]

    opening = (first, target(*first))
    result = workshop.build([opening], ask, control, adaptive=adaptive)
    return result, [opening, *answers]


def old_questions(forge, target, first):
    rows = [(first, target(*first))]
    for count in range(3):
        choice = forge.infer(len(first), rows)
        if not isinstance(choice, dict):
            return count if all(forge.value(choice, x[:len(first)]) == target(*x[:len(first)])
                                for x in study.HELD) else "veto"
        if choice["reason"] != "needs_example":
            return choice["reason"]
        x = tuple(choice["question"]["inputs"])
        rows.append((x, target(*x)))
    return "limit"


def demo(forge, out):
    if out.exists() or out.is_symlink():
        raise FileExistsError(out)
    workshops = {size: engine.Constructor(forge, size) for size in (3, 4)}
    positive = {size: engine.Constructor(forge, size, positive_examples=True) for size in (3, 4)}
    constrained = {}
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        folder = Path(tmp) / "programs"
        folder.mkdir()
        counts = {name: Counter() for name in ("before", "pair", "adaptive", "restricted",
                                              "new_before", "new", "new_adaptive", "new_restricted",
                                              "positive", "new_positive")}
        with (folder / "trials.tsv").open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream, delimiter="\t")
            writer.writerow(["Задача", "Первый пример", "Ранее", "Пара, вопросов",
                             "Выбор порядка, вопросов", "Разрешён повтор", "С условием, вопросов",
                             "Наблюдения с выбором порядка", "Формула", "Только положительные, вопросов",
                             "Наблюдения с положительными входами"])
            for index, (size, target) in enumerate(examples.TASKS, 1):
                old = index <= len(examples.ORIGINAL)
                hint = examples.REUSABLE[index - 1]
                if (size, hint) not in constrained:
                    constrained[size, hint] = engine.Constructor(forge, size, reusable=hint)
                reference = None
                for first in permutations((11, 13, 17, 19)[:size]):
                    before = old_questions(forge, target, first)
                    fixed, _ = attempt(workshops[size], target, first)
                    result, history = attempt(workshops[size], target, first, adaptive=True)
                    limited, _ = attempt(constrained[size, hint], target, first, adaptive=True)
                    pos, pos_history = attempt(positive[size], target, first, adaptive=True)
                    if pos["status"] != "candidate" or pos["files"] != result.get("files"):
                        raise ValueError("Разные результаты при ограничении знака входов")
                    counts["positive" if old else "new_positive"][len(pos["questions"])] += 1
                    if limited["status"] != "candidate" or limited["files"] != result.get("files"):
                        raise ValueError("Разные результаты с условием и без него")
                    if result["status"] != "candidate" or result.get("files") != fixed.get("files"):
                        raise ValueError((index, first, result["status"], fixed["status"]))
                    if reference is None:
                        reference = result["files"]
                    if reference != result["files"]:
                        raise ValueError("Исходники зависят от первого примера")
                    q, r = len(fixed["questions"]), len(result["questions"])
                    counts["before" if old else "new_before"][before] += 1
                    counts["pair" if old else "new"][q] += 1
                    counts["adaptive" if old else "new_adaptive"][r] += 1
                    count = len(limited["questions"])
                    counts["restricted" if old else "new_restricted"][count] += 1
                    writer.writerow([index, str(first), before, q, r, "abcd"[hint[0]] if hint else "нет",
                                     count, json.dumps(history), result["formula"],
                                     len(pos["questions"]), json.dumps(pos_history)])
                for name, source in reference.items():
                    path = folder / f"{index:02d}" / name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(source, encoding="utf-8", newline="\n")
        if out.exists() or out.is_symlink():
            raise FileExistsError(out)
        folder.rename(out)
    print(json.dumps(counts))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--forge", type=Path, required=True)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    demo(study.load_forge(args.forge), args.out)
