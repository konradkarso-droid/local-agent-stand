"""Цена первого ответа после прерывания. Теневой расчёт на двух синтетических целях."""
from collections import Counter
from itertools import product
import json

from app import forge_watch as fw
from env.exchange import digest, input_manifest, pack_json
from experiments.watch_targets import FILES, inputs

A, B = FILES[:2]
BITS = (False, True)
VIEWS = {}
for name in (A, B):
    old, files = inputs("changed", (name,), (A, B))
    snapshot = input_manifest(files)
    VIEWS[name] = fw.versions(input_manifest(old)), fw.versions(snapshot), digest(pack_json(snapshot))


def episode(counts, prefix, stops, tail, *, neighbor=True):
    watch, pending, last = fw.Watch(), set(), {}
    counts["rows"] += 1
    session = 0

    def step(name, actual, *, completed=True, score=False):
        nonlocal session
        session += 1
        old, current, marker = VIEWS[name]
        key = watch.preview(str(session), old)
        trial = watch.begin(str(session), key, current, marker, cloud=False, custom=True)
        guess = trial.forecast.expected
        # До сообщения факта и исхода. После новой остановки ждём дальше.
        wait = name in pending and guess is not None
        cautious = wait and last.get(name) is not guess
        events = [("инструмент", "files.read", 1 if name == A else 2)] if actual else []
        trial.observe((marker,), events)
        trial.commit(completed=completed)
        if trial.report()["actual"] is not actual:
            raise AssertionError("нарушена привязка показания")
        if not completed:
            pending.add(name)
            return
        pending.discard(name)
        last[name] = actual
        if score and name == B:
            if wait or guess is not actual:
                raise AssertionError("отложен или изменён ответ соседней цели")
            counts["neighbor"] += 1
        elif score:
            outcome = "abstain" if guess is None else "match" if guess is actual else "miss"
            counts[outcome] += 1
            if wait:
                counts["wait_" + outcome] += 1
            if cautious:
                counts["cautious_" + outcome] += 1

    for value in prefix:
        step(A, value)
    if neighbor:
        for _ in range(3):
            step(B, not prefix[0])
    for value in stops:
        step(A, value, completed=False)
        if neighbor:
            step(B, not prefix[0], score=True)
    for value in tail:
        step(A, value, score=True)


def report(counts):
    # Изменение цены относительно действующего прогноза. Минус означает экономию.
    result = dict(counts)
    for rule in ("wait", "cautious"):
        correct, wrong = (counts[rule + "_" + outcome] for outcome in ("match", "miss"))
        result[rule + "_delta"] = [correct + wrong - price * wrong for price in (1, 2, 4)]
    return result


def run():
    totals = {}
    groups = {(False, False): "steady", (False, True): "sudden",
              (True, False): "return", (True, True): "change"}
    for size, base, warning, change in product((3, 8, 12), BITS, BITS, BITS):
        prefix = (base,) * size + ((not base,) if warning else ())
        tail = (base != change,) * 4
        episode(totals.setdefault("control", Counter()), prefix, (), tail)
        counts = totals.setdefault(groups[warning, change], Counter())
        for size_stops in (1, 3):
            for stops in product(BITS, repeat=size_stops):
                episode(counts, prefix, stops, tail)

    full = totals["all"] = Counter()
    for prefix in product(BITS, repeat=12):
        for stop, actual in product(BITS, repeat=2):
            episode(full, prefix, (stop,), (actual,), neighbor=False)
    return {name: report(counts) for name, counts in totals.items()}


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
