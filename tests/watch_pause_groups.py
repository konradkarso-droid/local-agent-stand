"""Какие ответы снимает теневое ожидание. На входе только биты событий."""
import argparse
from collections import Counter, defaultdict
from itertools import product, takewhile
import json
from pathlib import Path
from random import Random
import subprocess

from app import forge_watch as fw
from watch_delay import A, B, BITS, VIEWS


def shape(history, guess):
    """Сколько фактов за ответ и сколько последних подряд против него."""
    if guess is None:
        return None
    tail = sum(1 for _ in takewhile(lambda bit: bit != guess, reversed(history)))
    return history.count(guess), tail


def two_targets():
    """Те же ряды, что в watch_completed. Отдельно считаем пересечения пауз."""
    counts = defaultdict(Counter)
    lengths = Counter()
    choices = tuple(product((A, B), BITS, BITS))
    for steps in product(choices, repeat=5):
        clean = {A: [True] * 3, B: [False] * 3}
        original = {key: values.copy() for key, values in clean.items()}
        pending = set()
        for name, actual, completed in steps:
            history = clean[name]
            guess = fw.predict(history)
            old = fw.predict(original[name])
            if guess is None:
                group, pause = "silent", "none"
            else:
                if old is not None and old is not guess:
                    raise AssertionError("на этих коротких рядах не ожидалась замена ответа")
                group = "extra" if old is None else "same"
                _, tail = shape(history, guess)
                pause = "none" if name not in pending else "dissent" if tail else "agree"
            # Старый расчёт — только для разбора. Пауза не знает факта срыва.
            original[name].append(actual)
            if completed:
                counts[group + "/" + pause][fw.compare(guess, actual)] += 1
                if group == "extra":
                    lengths[len(history)] += 1
                history.append(actual)
                pending.discard(name)
            else:
                pending.add(name)
    return dict(cells=dict(counts), extra_lengths=lengths)


def windows():
    """Каждой истории соответствуют два факта срыва и два следующих факта."""
    cells = Counter()
    for history in product(BITS, repeat=12):
        guess = fw.predict(history)
        key = shape(history, guess)
        if key is None:
            cells["silent"] += 1
        else:
            votes, tail = key
            cells[f"{votes}/{tail}"] += 1
    return cells


def begin(watch, session):
    old, current, marker = VIEWS[A]
    return watch.begin(session, watch.preview(session, old), current, marker, cloud=False, custom=True)


def finish(trial, actual, *, completed):
    events = [("инструмент", "files.read", 1)] if actual else []
    trial.observe((trial.forecast.manifest,), events)
    trial.commit(completed=completed)
    if trial.report()["actual"] is not actual:
        raise AssertionError("потерян проверенный факт")


def measure(rows):
    """Проверяем одни и те же решения со срывом перед каждым шагом и без него."""
    cells = defaultdict(Counter)
    histories = defaultdict(Counter)
    steps = issued = 0
    for row in rows:
        usual, interrupted = fw.Watch(), fw.Watch()
        past = ()
        for index in range(len(row)):
            session = str(index)
            control = begin(usual, session)
            stop = begin(interrupted, "stop" + session)
            finish(stop, False, completed=False)
            trial = begin(interrupted, session)
            before = trial.forecast
            if (before != control.forecast or before != stop.forecast or before.samples != len(past)
                    or before.expected is not fw.predict(past)):
                raise AssertionError("прерывание изменило окно или прогноз")
            features = shape(past, before.expected)
            actual = row[index]
            if len(past) == 12:
                steps += 1
                if features is not None:
                    issued += 1
                    status = fw.compare(before.expected, actual)
                    cells[features][status] += 1
                    histories[past][status] += 1
            for sample in (trial, control):
                finish(sample, actual, completed=True)
            past = (*past, actual)[-12:]

    def cost(test):
        group = sum((values for key, values in cells.items() if test(*key)), Counter())
        x, y = group["MATCH"], group["MISS"]
        return dict(match=x, miss=y, delta2=x - y, delta4=x - 3 * y)

    return dict(steps=steps, abstain=steps - issued,
                all=cost(lambda votes, tail: True),
                dissent=cost(lambda votes, tail: tail >= 1),
                repeated=cost(lambda votes, tail: tail >= 2),
                # При 11 или 12 голосах за прогноз двух последних против быть не может.
                single_same_votes=cost(lambda votes, tail: votes <= 10 and tail == 1),
                example=dict(histories[(True,) * 10 + (False,) * 2]),
                mixed=sum(bool(v["MATCH"] and v["MISS"]) for v in histories.values()),
                floor=sum(min(v["MATCH"], v["MISS"]) for v in histories.values()),
                cells={f"{v}/{t}": dict(values) for (v, t), values in sorted(cells.items())})


def project_rows():
    """Только признаки изменения групп путей, без содержимого и сведений о людях."""
    source = "0f039f8d5d39b0e484c859bc5fb0b50f120047ee"

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=Path(__file__).resolve().parents[1])

    commits = git("rev-list", "--first-parent", "--reverse", "-n", "97", source).decode().splitlines()
    if len(commits) != 97 or commits[0] != "43806296bac7fdbd135ebefe94c334edcd95f5e0":
        raise RuntimeError("для сверки нужны 96 переходов истории до 0f039f8")
    columns = []
    for left, right in zip(commits, commits[1:]):
        paths = git("diff", "--no-renames", "--name-only", "-z", left, right).split(b"\0")
        dirs = [any(path.startswith(d) for path in paths) for d in (b"tests/", b"construction/", b"communication/")]
        types = [any(path.endswith(ext) for path in paths) for ext in (b".py", b".kt", b".md")]
        columns.append(dirs + types)
    return tuple(zip(*columns))


def generated(rng, base, size, moving):
    if not moving:
        return tuple(base != (rng.randrange(8) == 0) for _ in range(size))
    state, row = base, []
    for _ in range(size):
        if rng.randrange(16) == 0:
            state = not state
        row.append(state != (rng.randrange(32) == 0))
    return tuple(row)


def transfer():
    from experiments.watch_pauses import held_out

    cases = defaultdict(list)
    for group, row, _ in held_out():
        label = "edges" if group.startswith("edge") else group
        cases["prior_" + label].append(row)
    switch, shuffle, noise = (Random(i) for i in (89001, 89002, 89003))
    for i in range(64):
        base = bool(i % 2)
        row = generated(switch, base, 192, True)
        cases["persistent"].append(row)
        shuffled = list(row)
        shuffle.shuffle(shuffled)
        cases["shuffled"].append(tuple(shuffled))
        cases["isolated"].append(generated(noise, base, 192, False))
    return {name: measure(rows) for name, rows in cases.items()}


def recurrence():
    """Два точных окна. Запоминаем только последнее продолжение каждого в первой части."""
    patterns = {(bit,) * 10 + (not bit,) * 2 for bit in BITS}
    kinds = ("persistent", "isolated")
    rng = [Random(i) for i in range(89101, 89105)]
    groups = defaultdict(lambda: defaultdict(Counter))
    for i in range(128):
        base = bool(i % 2)
        prior = {}
        for kind, source in zip(kinds, rng[:2]):
            row = generated(source, base, 512, kind == "persistent")
            prior[kind] = {}
            for j in range(12, len(row)):
                window = row[j - 12:j]
                if window in patterns:
                    prior[kind][window] = fw.compare(fw.predict(window), row[j])
        for kind, source in zip(kinds, rng[2:]):
            row = generated(source, base, 512, kind == "persistent")
            for j in range(12, len(row)):
                window = row[j - 12:j]
                if window in patterns:
                    for past in kinds:
                        previous = prior[past].get(window, "UNKNOWN")
                        verdict = fw.compare(fw.predict(window), row[j])
                        groups[past + "/" + kind][previous][verdict] += 1
    return groups


def saved_rows():
    lines = Path(__file__).with_name("watch_change_series.txt").read_text(encoding="ascii").splitlines()
    if len(lines) != 6 or any(len(row) != 96 or set(row) - {"0", "1"} for row in lines):
        raise ValueError("ожидались шесть последовательностей по 96 признаков")
    return tuple(tuple(ch == "1" for ch in row) for row in lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-git", action="store_true", help="сверить обезличенные ряды с историей стенда")
    args = parser.parse_args()
    if args.check_git and project_rows() != saved_rows():
        raise AssertionError("ряды разошлись с историей проекта")
    print(json.dumps(dict(warm=two_targets(), windows=windows(), transfer=transfer(),
                          project=measure(saved_rows()), recurrence=recurrence()), indent=2))
