"""R32. Повторы, отмены и последовательные замены с измерением всех прогнозов."""
from collections import Counter
from dataclasses import replace
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from construction.research import acceptance_probes as ap, catalogue_dialogue as cd, r21, r28, r31
from construction.research.edited_probes import explain, step
from construction.research.threshold_witness import Search


def mixed(case, goal):
    point = next(ap.selected_points(r28.candidate(case, goal)))
    occupied = (point, cd.control(goal[1], goal[0], case.axes, case.amount, point))
    yield case
    for _ in range(2):
        for i, (x, y) in enumerate(case.rows):
            left, right = case.rows[:i], case.rows[i+1:]
            withdrawn = replace(case, rows=left+right)
            yield withdrawn
            yield withdrawn
            yield replace(case, rows=left+(occupied,)+right)
            yield replace(case, rows=left+((x, y+1),)+right)
            yield case


def shifting(case, goal, count=64):
    """Меняем одну открытую строку за раз без возврата к готовым снимкам."""
    free = 3-sum(case.axes)
    current = list(case.rows)
    yield case
    for k in range(count):
        i = k % len(current)
        x, _ = current[i]
        changed = list(x)
        changed[free] = -100+k
        if changed[free] == x[free]:
            changed[free] = 100
        x = tuple(changed)
        current[i] = x, cd.control(goal[1], goal[0], case.axes, case.amount, x)
        yield replace(case, rows=tuple(current))


def axis_edits(case, goal, count=64):
    """Переносим сами границы допустимой области и поочерёдно освобождаем углы."""
    i, j = case.axes
    free = 3-i-j
    (a, b), code = goal
    current = list(case.rows)
    yield case
    for k in range(count):
        x, y = ((a, b), (a-1, 100), (100, b-1), (a-2, b), (a, b-2),
                (100, 100), (a+2, b+5), (a, b+5), (a+3, b))[k % 9]
        values = [0]*3
        values[i], values[j] = max(-100, min(x, 100)), max(-100, min(y, 100))
        values[free] = k-32
        while tuple(values) in {row[0] for row in current}:
            values[free] += 1
        point = tuple(values)
        current[k % len(current)] = point, cd.control(code, (a, b), case.axes, case.amount, point)
        yield replace(case, rows=tuple(current))


def histories():
    for case, goal in cd.corpus():
        yield goal, dict(single=(case,), repeated=(case,)*32,
                         mixed=tuple(mixed(case, goal)), shifting=tuple(shifting(case, goal)),
                         axes=tuple(axis_edits(case, goal)))


def play(jobs, reuse):
    cost = Counter()
    outputs = []
    for goal, history in jobs:
        previous = None
        last = None
        for case in history:
            cost["editions"] += 1
            if reuse:
                previous, reason = step(case, goal, cost, previous)
                value = previous.result
            else:
                current = Search(case, goal, cost)
                value = current.run()
                reason = explain(last, value, current)
            outputs.append((value, reason))
            cost[reason.kind] += 1
            cost["questions"] += len(value.retained)
            last = value
    cost["forecasts"] = sum(cost[k] for k in ("open", "probe", "proposal"))
    return outputs, cost


def compare(jobs, repeats):
    fresh, cold = play(jobs, False)
    cached, cost = play(jobs, True)
    r21.check(fresh == cached, "Не совпали вопросы, причины или соперник")
    index = 0
    for goal, history in jobs:
        for case in history:
            _, reason = fresh[index]
            if reason.witness is not None:
                r31.check_witness(case, goal, fresh[index-1][0].retained, reason.witness)
            index += 1
    sample = jobs[:32]
    times = {}

    def checked(key, value):
        r21.check(value[0] == fresh[:len(value[0])], "Изменился план в замере")

    if repeats:
        times = r21.summarize([r21.measure(dict(cold=lambda: play(sample, False),
                                                    reuse=lambda: play(sample, True)),
                                              repeats, checked)])
    return dict(cold=cold, reuse=cost, timed_editions=sum(len(j) for _, j in sample), times=times)


def run(repeats):
    plans = list(histories())
    return {key: compare([(g, entries[key]) for g, entries in plans], repeats)
            for key in plans[0][1]}


if __name__ == "__main__":
    r21.cli(run)
