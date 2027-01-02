"""R100 и R102. Не путать отсутствие альтернатив с независимой проверкой."""
from collections import Counter

from construction.research.recovery97 import columns, plan, possible, questions, trace, useful


def missing(rows, pos):
    """Мир оставляем прежним, при проектировании перестаём знать его путь."""
    for i, world in enumerate(rows):
        short = rows[:i] + rows[i+1:]
        tree = plan(short, pos, ("any", "any"))
        history = list(trace(tree, world, pos))
        options = possible(short, history[-1], pos)
        guess = next(iter(options)) if len(options) == 1 else None
        yield guess, world[pos], len(history) - 1


def validate(key, guess, truth, mode):
    """Синтетический контроль. Источник контроля недоступен проектировщику."""
    from source_check import Scope, Receipt, Trace, audit, select

    scope = Scope("R100", "v1", key)
    original = Trace(scope, "board", "a")
    graph = {"board": ("book",), "book": (), "check": ()}
    candidate = Trace(scope, "check", "b")
    if mode == "copy":
        graph["check"] = ("book",)
    elif mode == "unknown":
        del graph["check"]
    elif mode == "stale":
        candidate = Trace(Scope("R100", "v0", key), "check", "b")
    elif mode == "missing":
        candidate = None
    elif mode not in ("control", "changed"):
        raise ValueError(mode)
    verified = select(scope, [original], [candidate] if candidate else [], graph, replay=True)
    if verified is None:
        return "blocked"
    if guess is None:
        return "open"
    reading = truth + 1 if mode == "changed" else truth
    if audit(verified, Receipt(verified, truth), reading) != "same":
        return "invalid"
    return "match" if guess == reading else "conflict"


def frontier(rows, policy):
    """Граница движется по шагам. Считаем разные истории, даже при равных выходах."""
    if policy not in ("none", "local", "cuts", "joint"):
        raise ValueError(policy)
    result = Counter()
    groups = [tuple(range(len(rows)))]
    histories = [[] for _ in rows]
    for step in range(3):
        prefix = [i for i in columns(rows) if i % 4 <= step]
        pool = questions(rows, prefix)
        if policy == "local":
            pool = [q for q in pool if q.kind == "cut" and q.left % 4 == step]
        elif policy == "cuts":
            pool = [q for q in pool if q.kind == "cut"]
        elif policy == "none":
            pool = ()
        following = []
        for ids in groups:
            pick = min(useful(rows, ids, pool), key=lambda x: max(map(len, x[1].values())),
                       default=None)
            if pick is None:
                following.append(ids)
            else:
                bit, children = pick
                result["reads"] += len(ids)
                result["links"] += len(ids) * (bit.kind == "link")
                following.extend(children.values())
        groups = following
        for ids in groups:
            variants = {tuple(rows[i][j] for j in prefix) for i in ids}
            for i in ids:
                histories[i].append(len(variants))
                result[f"ambiguous{step+1}"] += len(variants) > 1
                result[f"sum{step+1}"] += len(variants)
    for h in histories:
        result["resolved"] += max(h) > 1 and h[-1] == 1
        result["never"] += max(h) == 1
        result["end"] += h[-1] == 1
        result["fallen_but_open"] += max(h) > h[-1] > 1
    return result
