"""Какие ответы снимает теневое ожидание. На входе только биты событий."""
from collections import Counter, defaultdict
from itertools import product, takewhile
import json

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
                mixed=sum(bool(v["MATCH"] and v["MISS"]) for v in histories.values()),
                floor=sum(min(v["MATCH"], v["MISS"]) for v in histories.values()),
                cells={f"{v}/{t}": dict(values) for (v, t), values in sorted(cells.items())})


if __name__ == "__main__":
    print(json.dumps(dict(warm=two_targets(), windows=windows()), indent=2))
