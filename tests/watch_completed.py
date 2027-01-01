"""Два раздельных окна. Все пять следующих шагов с остановками и без них."""
from collections import Counter
from itertools import product
import json

from app import forge_watch as fw
from env.exchange import digest, input_manifest, pack_json
from experiments.watch_targets import FILES, inputs


def run():
    # Один и тот же снимок, после просмотра меняется только A или только B.
    names = FILES[:2]
    targets = {}
    for name in names:
        old, files = inputs("changed", (name,), names)
        snapshot = input_manifest(files)
        targets[name] = fw.versions(input_manifest(old)), fw.versions(snapshot), digest(pack_json(snapshot))

    def begin(watch, name, session):
        old, current, marker = targets[name]
        return watch.begin(session, watch.preview(session, old), current, marker, cloud=False, custom=True)

    def visit(trial, name, actual, completed):
        events = [("инструмент", "files.read", names.index(name) + 1)] if actual else []
        trial.observe((trial.forecast.manifest,), events)
        trial.commit(completed=completed)
        trial.commit()  # Поздний повтор не должен давать дополнительного урока.
        if trial.report()["actual"] is not actual:
            raise AssertionError("потерян проверенный факт")

    def check(trial, rows):
        # Начальный прогрев даёт три примера, весь ряд короче окна.
        expected = None
        for answer in (True, False):
            if rows.count(answer) / len(rows) >= 0.75:
                expected = answer
        before = trial.report()
        if before["samples"] != len(rows) or before["expected"] is not expected or before["verified"]:
            raise AssertionError("окно отличается от контроля по завершённым обращениям")
        return before["expected"]

    counts = Counter()
    choices = tuple(product(names, (False, True), (False, True)))
    for steps in product(choices, repeat=5):
        counts["traces"] += 1
        watch = fw.Watch()
        clean = {name: [name == names[0]] * 3 for name in names}
        all_rows = {name: rows.copy() for name, rows in clean.items()}
        for name, rows in clean.items():
            for i, actual in enumerate(rows):
                visit(begin(watch, name, name + str(i)), name, actual, True)
        for i, (name, actual, completed) in enumerate(steps):
            trial = begin(watch, name, str(i))
            guess = check(trial, clean[name])
            old = fw.predict(all_rows[name])
            visit(trial, name, actual, completed)
            all_rows[name].append(actual)
            counts["steps"] += 1
            if completed:
                clean[name].append(actual)
                for label, answer in (("old", old), ("new", guess)):
                    key = "match" if answer is actual else "abstain" if answer is None else "miss"
                    counts[label + "_" + key] += 1
                counts["gained"] += guess is actual and old is not actual
                counts["lost"] += old is actual and guess is not actual
        # В том числе последняя остановка и оба окна после неё.
        for name in names:
            check(begin(watch, name, "final"), clean[name])
    return counts


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
