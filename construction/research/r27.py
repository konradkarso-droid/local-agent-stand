"""R27. Изменение целей, возврат к шагу, противоречие, смена редакции и отмена."""
from collections import Counter
from dataclasses import replace
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from construction.research import catalogue_dialogue as cd, one_front as of, r21
from construction.research.replay_session import Session, Snapshot, restrict


def audit(snapshot, tree, selected):
    live = restrict(snapshot)
    r21.check(tuple(live.items()) == selected, "Устаревшие версии")
    for pair in live:
        node = tree
        while len(node) == 3:
            (x, y), no, yes = node
            node = yes if pair[0] <= x and pair[1] <= y else no
        r21.check(node == pair, "Устаревшая ветвь")


def trace(case):
    start = Snapshot(1, case)
    first, goals, _ = Session().choose(start)
    # Генератор последовательности может видеть прежний вопрос, но не ответ заказчика.
    q = first[0]
    yes = replace(start, answers=((q, True),))
    no = replace(start, answers=((q, False),))
    contradiction = replace(start, answers=((q, True), (q, False)))
    version = replace(start, revision=2)
    return ((start, None), (start, min(goals)), (start, min(goals)),
            (start, max(goals)+1), (yes, None), (yes, None), (no, None),
            (contradiction, None), (contradiction, None), (start, None),
            (replace(start, delay=0), None), (replace(start, delay=None), None),
            (version, None), (start, None), (version, None), (None, None), (version, None))


def replay(case):
    manager = Session()
    cold = Counter()
    counts = Counter()

    def outcome(obj, snapshot, target):
        try:
            return obj.choose(snapshot, target)
        except of.Unreachable:
            return "impossible"

    for snapshot, target in trace(case):
        if snapshot is None:
            manager.cancel()
            continue
        if snapshot.revision < manager.version:
            try:
                manager.choose(snapshot, target)
            except ValueError as exc:
                r21.check(not isinstance(exc, of.Unreachable), "Редакция выдана за невозможность")
                counts["stale_rejected"] += 1
                continue
            raise RuntimeError("Устаревшая версия принята")
        current = outcome(manager, snapshot, target)
        other = Session()
        expected = outcome(other, snapshot, target)
        cold.update(other.cost)
        r21.check(expected == current, "Изменился ответ после восстановления")
        if current == "impossible":
            counts["impossible"] += 1
        else:
            counts["accepted"] += 1
            audit(snapshot, current[0], current[2])
    return dict(cold=cold, cached=manager.cost, outcomes=counts)


def run():
    totals = {k: Counter() for k in ("cold", "cached", "outcomes")}
    for case, _ in cd.corpus():
        for key, counts in replay(case).items():
            totals[key].update(counts)
    return totals


if __name__ == "__main__":
    print(json.dumps(run(), sort_keys=True))
