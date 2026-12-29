"""R22. Повторный выбор, опровержение сроков, изменение вопросов и заказов."""
from collections import Counter
from itertools import product
from pathlib import Path
from random import Random
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from construction.research import cheap_forks, one_front as of, r21, requirements as req
from construction.research.revised_front import Revisions


def history(args, mark, cap):
    rules, questions, due, old = args
    a, b = rules[0], rules[-1]
    # Индивидуальная поправка, отмена, невозможный срок, частичная отмена
    # и сопоставление прежней и новой нумерации.
    first = {**old, a: 0}
    bad = {**due, b: 0}

    def step(tag, r=rules, q=questions, d=due, o=old, m=mark, c=cap, target=None):
        return tag, (r, q, d, o), dict(mark=m, cap=c, target=target)

    yield step("start")
    yield step("repeat")
    yield step("too_many", target=len(rules)+1)
    yield step("reference", o=first)
    yield step("tighten", d={**due, b: max(1, due[b]-1)}, o=first)
    yield step("contradiction", d=bad, o=first)
    yield step("repeat_conflict", d=bad, o=first)
    yield step("undo", o=first)
    yield step("original")
    yield step("mark", m=mark-1)
    yield step("cap", c=cap-1)
    yield step("identical_questions", q=questions+questions[:2])
    yield step("isolated", q=())
    yield step("order", q=questions[::-1])
    yield step("rules_order", r=rules[::-1])
    yield step("new_fact", r=rules[:-1], d={r: due[r] for r in rules[:-1]},
               o={r: old[r] for r in rules[:-1]})
    yield step("retracted")


def replay(steps, reuse):
    manager = Revisions()
    total = Counter()
    outputs = []
    for _, args, kw in steps:
        try:
            if reuse:
                outputs.append(manager.choose(*args, **kw))
            else:
                f = of.Frontier(*args, mark=kw["mark"], cap=kw["cap"])
                try:
                    outputs.append(f.select(kw["target"]))
                finally:
                    total.update(f.cost)
                    total["peak_states"] = max(total["peak_states"], len(f._cache))
        except of.Unreachable:
            outputs.append(None)
    return outputs, manager.cost if reuse else total


def trial(steps, repeats):
    answers = []
    checks = failed = 0
    for _, args, kw in steps:
        try:
            value = cheap_forks.plan(*args, **kw)[:3]
        except ValueError:
            failed += 1
            value = None
        else:
            checks += r21.verify(value, args[0], args[2], args[3], kw["mark"], kw["target"])[1]
        answers.append(value)

    work = {}

    def checked(name, result):
        values, cost = result
        r21.check(values == answers, "Устаревший ответ после изменения условий")
        work[name] = cost

    times = r21.measure(dict(cold=lambda: replay(steps, False), reuse=lambda: replay(steps, True)),
                        repeats, checked)
    return dict(requests=len(steps), failed=failed, checks=checks, work=work, time=times,
                accepted=[tag for (tag, _, _), v in zip(steps, answers, strict=True) if v])


def small_series():
    rng = Random(2202)
    pool = list(product(range(5, 15), repeat=2))
    for i in range(64):
        rules = tuple(rng.sample(pool, 11+i % 5))
        old = {r: rng.randint(2, 5) for r in rules}
        yield rules, r21.WIDE, dict.fromkeys(rules, 4), old


def run(repeats):
    small = [trial(tuple(history(args, 3, 4)), repeats) for args in small_series()]
    args = r21.control((16, 2, 11, 18))
    series = list(history(args, 8, 9))
    large = trial(series, repeats)
    # Запрашиваем все цели в известном диапазоне, в том числе пропуски.
    goals = []
    for target in [None, 235, 235, *range(231, 242)]:
        goals.append(("goal", args, dict(mark=8, cap=9, target=target)))
    retarget = trial(goals, repeats)
    summaries = {}
    for key, rows in (("goals", [retarget]), ("large", [large]), ("small", small)):
        summaries[key] = dict(time=r21.summarize([r["time"] for r in rows]),
                              requests=sum(r["requests"] for r in rows),
                              failed=sum(r["failed"] for r in rows),
                              checks=sum(r["checks"] for r in rows))
        for mode in ("cold", "reuse"):
            totals = sum((r["work"][mode] for r in rows), Counter())
            totals["peak_states"] = max(r["work"][mode]["peak_states"] for r in rows)
            summaries[key][mode] = totals
    return dict(summary=summaries, small=small, large=large, retarget=retarget)


if __name__ == "__main__":
    r21.cli(run)
