"""R31. Сверка точного отбора с явным перебором R28b после каждой правки."""
from collections import Counter
from dataclasses import replace
import json
from pathlib import Path
import sys
from time import process_time_ns

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from construction.research import acceptance_probes as ap, catalogue_dialogue as cd, r21, r28, r28b
from construction.research.threshold_witness import Decision, Search


def reference(case, goal):
    snapshot = r28b.snapshot(case)
    if goal[1] not in snapshot[1].get(goal[0], ()):
        return Decision("refuted"), 0
    proposal = ap.propose(r28.candidate(case, goal))
    result = r28b.reduce_probes(case, proposal, snapshot)
    if result is None:
        return Decision("unresolved"), 0
    return Decision("planned", proposal.probes, result[0]), sum(map(len, snapshot[1].values()))-1


def check_witness(case, goal, probes, rival):
    r21.check(rival != goal and all(
        cd.control(rival[1], rival[0], case.axes, case.amount, x) == y for x, y in case.rows+probes),
        "Неверная причина пересмотра")


def changes(case):
    yield "original", case
    for index, (x, y) in enumerate(case.rows):
        prefix, suffix = case.rows[:index], case.rows[index+1:]
        yield "remove", replace(case, rows=prefix+suffix)
        yield "change", replace(case, rows=prefix+((x, y+1),)+suffix)


def run():
    totals = {key: Counter() for key in ("original", "remove", "change")}
    for case, goal in cd.corpus():
        for key, current in changes(case):
            counts = totals[key]
            start = process_time_ns()
            expected, n = reference(current, goal)
            counts["reference_ns"] += process_time_ns()-start
            start = process_time_ns()
            search = Search(current, goal)
            result = search.run()
            counts["compact_ns"] += process_time_ns()-start
            r21.check(result == expected, "Не совпал расчёт R28b")
            counts.update(search.cost)
            counts.update(cases=1, rivals=n, retained=len(result.retained))
            counts[result.status] += 1
            if key == "original":
                before = result
            elif key == "remove":
                rival = search.witness(before.retained)
                if rival is not None:
                    check_witness(current, goal, before.retained, rival)
                    counts["unsafe"] += 1
                counts["changed"] += int(before.retained != result.retained)
                counts["longer"] += int(len(before.retained) < len(result.retained))
    return totals


if __name__ == "__main__":
    print(json.dumps(run(), sort_keys=True))
