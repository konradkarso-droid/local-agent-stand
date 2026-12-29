"""R33. Срок жизни контрольных ответов при правке, смене каталога и возврате."""
from collections import Counter
from dataclasses import replace
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from construction.research import catalogue_dialogue as cd, r21, r32
from construction.research.review_edits import Response, Review


OPEN = frozenset(("specification", "example"))
SEPARATE = frozenset(("second_source",))


def observe(request, case, goal, roots=SEPARATE):
    pair, code = goal
    return Response(request, roots, tuple(
        (x, cd.control(code, pair, case.axes, case.amount, x)) for x in request.points))


def trial(case, goal):
    result = Counter(tasks=1)
    review = Review()

    def refresh(data=case, task="A", catalogue=1):
        ticket, _ = review.revise(task, data, goal, OPEN, catalogue=catalogue)
        r21.check(ticket is not None, "Неожиданный отказ планировщика")
        return ticket

    def require(answer, expected):
        status = review.judge(answer)
        r21.check(status == expected, f"Неверный статус {status} вместо {expected}")
        result[status] += 1

    previous = None
    for data in r32.axis_edits(case, goal, 12):
        ticket = refresh(data)
        if previous is not None:
            require(previous, "stale")
            result["same_points"] += int(previous.request.points == ticket.points)
        previous = observe(ticket, data, goal)
        require(previous, "confirmed")
        require(previous, "inactive")

    for roots, expected in ((OPEN, "shared"), (frozenset(("copy", "example")), "shared"),
                            (frozenset(), "unknown")):
        same = observe(refresh(), case, goal, roots)
        require(same, expected)
    for transform, status in (
        (lambda rows: rows[:-1], "missing"),
        (lambda rows: ((rows[0][0], rows[0][1]+1), *rows[1:]), "refuted"),
        (lambda rows: (None, *rows[1:]), "invalid"),
        (lambda rows: ((rows[0][0], False), *rows[1:]), "invalid"),
    ):
        reply = observe(refresh(), case, goal)
        require(replace(reply, rows=transform(reply.rows)), status)
        require(reply, "inactive")

    old = observe(refresh(), case, goal)
    current = refresh(task="B")
    require(old, "stale")
    other = observe(current, case, goal)
    after = refresh(task="B", catalogue=2)
    require(other, "stale")
    require(observe(after, case, goal), "confirmed")
    result["resets"] += review.cost["resets"]
    for version, ids in ((1, cd.BASE), (3, cd.BASE[:-1])):
        try:
            review.revise("B", case, goal, OPEN, catalogue=version, codes=ids)
        except ValueError:
            result["catalogue_rejected"] += 1
        else:
            raise RuntimeError("Неверный каталог принят")
        require(other, "inactive")
    revived = observe(refresh(catalogue=3), case, goal)
    review.cancel()
    require(revived, "inactive")
    return result


def run():
    return sum((trial(case, goal) for case, goal in cd.corpus()), Counter())


if __name__ == "__main__":
    print(json.dumps(run(), sort_keys=True))
