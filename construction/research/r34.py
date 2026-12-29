"""R34. Новый диапазон порогов, крайние значения и независимый перебор R28b."""
from collections import Counter
from dataclasses import replace
from itertools import permutations, product
from pathlib import Path
from random import Random
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from construction.research import acceptance_probes as ap, catalogue_dialogue as cd
from construction.research import r21, r28, r31, r32, r33
from construction.research.edited_probes import step


def make_case(axes, amount, code, pair, points):
    rows = []
    for a, b, z in points:
        x = [z]*3
        x[axes[0]], x[axes[1]] = a, b
        x = tuple(x)
        rows.append((x, cd.control(code, pair, axes, amount, x)))
    return cd.Case(axes, amount, tuple(rows)), (pair, code)


def fresh():
    """В R25 и R30 обе координаты одной области были одного знака."""
    rng = Random(3407)
    used = set()
    for k in range(520):
        while True:
            a, b = rng.randint(-99, -10), rng.randint(5, 94)
            if (a, b) not in used:
                used.add((a, b))
                break
        upper = a+rng.randint(2, 6), b+rng.randint(2, 6)
        pair = upper if k % 2 else (a, upper[1])
        bounds = [(a-1, 100), (100, b-1), upper]
        if k % 3:
            bounds.append((rng.randrange(a, upper[0]), rng.randrange(b, upper[1])))
        points = [(x, y, 0 if k % 4 == 0 else rng.randint(-100, 100)) for x, y in bounds]
        yield make_case(tuple(rng.sample(range(3), 2)), rng.randint(1, 100), cd.BASE[k % 26],
                        pair, points)


def edges():
    extremes = ((-99, -99), (100, 100), (-99, 100), (100, -99), (0, 0), (1, -1))
    axes = tuple(permutations(range(3), 2))
    for k, (code, (a, b), amount) in enumerate(product(cd.BASE, extremes, (1, 100))):
        points = ((a-1, 100, 0), (100, b-1, 1), (a, b, 2))
        yield make_case(axes[(k//12+k) % len(axes)], amount, code, (a, b), points)


def editions(case, goal, index):
    # Начальный вход, снятие строки, замена точки, возврат, опровержение и отмена.
    i = index % len(case.rows)
    x, y = case.rows[i]
    prefix, suffix = case.rows[:i], case.rows[i+1:]
    dropped = replace(case, rows=prefix+suffix)
    q = next(ap.selected_points(r28.candidate(case, goal)))
    occupied = replace(case, rows=prefix+((q, cd.control(goal[1], goal[0], case.axes,
                                                        case.amount, q)),)+suffix)
    denied = replace(case, rows=prefix+((x, y+1),)+suffix)
    return case, dropped, occupied, case, denied, case


def explicit(case, goal, index):
    steps = editions(case, goal, index)
    cost = Counter()
    seen = {}
    counts = Counter(jobs=1)
    previous = None
    for new in steps:
        if new not in seen:
            seen[new] = r31.reference(new, goal)
            counts["reference_runs"] += 1
        expected, rivals = seen[new]
        previous, reason = step(new, goal, cost, previous)
        r21.check(expected == previous.result, "Не совпали поднаборы R28b и обновления")
        counts["editions"] += 1
        counts["rivals"] += rivals
        counts[reason.kind] += 1
        counts["questions"] += len(expected.retained)
        counts["four"] += int(len(expected.probes) == 4)
        counts["three"] += int(len(expected.probes) == 3)
    return counts


def wrong_goals(case, correct):
    """Каждый соперник предлагается как кандидат. Настоящая программа остаётся в контроле."""
    result = Counter()
    review = r33.Review()
    for pair, codes in cd.possible(case).items():
        for code in codes:
            if (pair, code) == correct:
                continue
            request, reason = review.revise("A", case, (pair, code), r33.OPEN)
            result["trials"] += 1
            if request is None:
                r21.check(reason.kind == "unresolved", "Потерян совместимый соперник")
                result["stopped"] += 1
                continue
            answer = r33.observe(request, case, correct)
            status = review.judge(answer)
            r21.check(status == "refuted", "Принята неверная программа")
            result["refuted"] += 1
    return result


def no_witness():
    points = ((37, -67, 83), (-59, 71, 23), (79, 2, -11), *cd.QUESTIONS)
    used = tuple(x for x in points if x[0]*x[1] != 0)
    case, goal = make_case((0, 1), 17, "ab*c+", (0, 0), used)
    previous = None
    statuses = []
    for active in (case, replace(case, rows=case.rows[1:]), case):
        previous, reason = step(active, goal, Counter(), previous)
        expected, _ = r31.reference(active, goal)
        r21.check(previous.result == expected, "Ошибка при освобождении четвёртой пробы")
        statuses.append((reason.kind, len(previous.result.probes), len(previous.result.retained)))
    return statuses


def run(repeats):
    results = {}
    for key, cases in (("holdout", tuple(fresh())), ("edges", tuple(edges()))):
        counts, wrong = Counter(), Counter()
        jobs = []
        shapes = set()
        for i, (case, goal) in enumerate(cases):
            counts.update(explicit(case, goal, i))
            challengers = wrong_goals(case, goal)
            wrong.update(challengers)
            wrong["cases_with_rivals"] += int(bool(challengers["trials"]))
            wrong["largest"] = max(wrong["largest"], challengers["trials"])
            if key == "holdout":
                shape = tuple(cd.possible(case))
                r21.check(shape not in shapes, "Повтор набора порогов")
                shapes.add(shape)
            jobs.append((goal, tuple(r32.axis_edits(case, goal, 32))))
        results[key] = dict(explicit=counts, adversaries=wrong, long=r32.compare(jobs, repeats))
        print(key, counts, wrong, file=sys.stderr, flush=True)
    results["occupied"] = no_witness()
    return results


if __name__ == "__main__":
    r21.cli(run)
