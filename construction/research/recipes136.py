"""Восстановление схемы R134 из уже зарегистрированных условий до чтения значений."""
from dataclasses import dataclass, replace
from io import StringIO
import json
from subprocess import run

from construction.research.catalog119 import Report, forecasts, groups, report, request
from construction.research.loss124 import project
from construction.research.measure134 import rebuild_registry
from construction.research.paired117 import safe
from construction.research.pairs126 import policies, prior
from construction.research.rebuild109 import Case
from construction.research.record120 import external


@dataclass(frozen=True)
class Problem:
    seed: int
    case: Case
    paths: tuple
    labels: tuple
    packed: Case
    hard: tuple
    singles: tuple


def problems(data):
    """Только открытый реестр R134, без отчётов ядра и планов."""
    tasks, keys = rebuild_registry(data)
    entries = json.loads(data)
    rows = ((a, t, keys.get(a, ())) for a, t in tasks.items())
    return {a: p for a, p in prepared(entries, rows) if p is not None}


def prepared(entries, tasks):
    seen = set()
    for entry, (a, t, keys) in zip(entries, tasks, strict=True):
        n, key, pool, xs, ys, tests, _ = entry
        if (n, key) in seen:
            raise ValueError("Повтор задачи")
        seen.add((n, key))
        if not keys:
            yield a, None
            continue
        if len(set(tests)) < 2 or any(len(row) != 3 for row in t.labels):
            raise ValueError("Неполный реестр")
        case = Case(key, tuple(map(tuple, pool)), tuple(xs), tuple(ys), tuple(tests),
                    t.rows, forecasts(t.paths, tests))
        targets, hard = project(t.rows, t.masks)
        if hard != keys:
            raise ValueError("Неверные группы")
        packed = replace(case, key=key + "/double", rows=targets)
        yield a, Problem(n, case, t.paths, t.labels, packed, hard, tuple(groups(t.rows)))


def unresolved(case, pair, group):
    k, ids = group
    indices = tuple(case.tests.index(x) for x in pair)
    readings = tuple(tuple(row[j] for j in indices) for row in case.forecast)
    return len(safe(ids, case.rows, k, readings)) != len(ids)


def initial(problem):
    empty = Report(problem.labels, (), (), (), ())
    return external(problem.packed, problem.paths, problem.hard, dict.fromkeys(problem.hard, empty), "held")


def select(problem, mode):
    """Сначала выбираем объём уточнения. Оба канала должны различать все цели."""
    if mode == "full":
        return problem.singles, problem.hard
    if mode not in ("task", "group"):
        raise ValueError(mode)
    weak = tuple(g for g, pair in initial(problem).items() if unresolved(problem.packed, pair, g))
    if not weak:
        return (), ()
    if mode == "task":
        return problem.singles, problem.hard
    # Для прежнего плана R120 существенны позиции отдельных целей.
    # Для пар R126 из ответа берутся только regions. Очередь IntRegions
    # зависит от путей группы, но не от рангов цели или её номера.
    used = {ids for _, ids in problem.singles}
    needed = []
    for g in weak:
        if g[1] not in used:
            used.add(g[1])
            needed.append(g)
    return problem.singles, tuple(needed)


def refine(problem, singles, doubles):
    # Один и тот же набор путей может участвовать в разных потерях.
    by_ids = {g[1]: r.regions for g, r in (*singles.items(), *doubles.items())}
    info = {g: Report(problem.labels, (), (), by_ids.get(g[1], ()), ()) for g in problem.hard}
    base = prior(problem.case, problem.paths, singles)
    choices, _ = policies(problem.case, problem.paths, problem.packed, info, base, problem.labels)
    return choices["compact"]


def local(problem):
    """Доступны метки из реестра, но нет ни слотов, ни границ от ядра."""
    if not select(problem, "task")[1]:
        return initial(problem)
    singles = {g: Report(problem.labels, (), (), (), ()) for g in problem.singles}
    return refine(problem, singles, {})


def kernel(lines, cp):
    if not lines:
        return ""
    if not cp:
        raise ValueError("Нет ядра для уточнения")
    cmd = ["java", "-Xmx420m", "-cp", cp, "com.uroboros.will.forge.Probes119Kt"]
    return run(cmd, input=lines, capture_output=True, encoding="utf-8", check=True, timeout=180).stdout


def restore(items, mode, cp, stats):
    chosen = {a: select(p, mode) for a, p in items.items()}
    lines = "".join(request(p.seed, c, p.paths, *g) + "\n" for a, p in items.items()
                    for c, keys in zip((p.case, p.packed), chosen[a]) for g in keys)
    answer = kernel(lines, cp)
    stats.update({"tasks": sum(bool(s or d) for s, d in chosen.values()),
                  "questions": lines.count("\n"), "sent": len(lines.encode()),
                  "received": len(answer.encode())})
    stream = StringIO(answer)
    plans = {}
    for a, p in items.items():
        one, two = chosen[a]
        if not one and not two:
            plans[a] = initial(p)
            continue
        singles = {g: report(stream, p.seed, p.case, p.paths, *g) for g in one}
        doubles = {g: report(stream, p.seed, p.packed, p.paths, *g) for g in two}
        if any(r.labels != p.labels for r in (*singles.values(), *doubles.values())):
            raise ValueError("Другая нумерация помощников")
        if mode == "group":
            plans[a] = refine(p, singles, doubles)
        else:
            saved = prior(p.case, p.paths, singles)
            plans[a] = policies(p.case, p.paths, p.packed, doubles, saved, p.labels)[0]["compact"]
    if stream.read():
        raise ValueError("Лишний ответ")
    return plans
