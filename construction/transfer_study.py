"""Проверка переноса на графах и сборка по ответам новых заданий."""
import argparse
from collections import Counter
from functools import partial
import json
from pathlib import Path
from random import Random
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import repair_examples as old
import transfer_examples as examples
from construction import cycle_transfer as transfer, feedback_demo, feedback_study
from construction import repair_demo, repair_study, study


def rules(spec):
    return tuple((i, j, *rule, t) for i, j, rule, t in spec[2])


def archive(scale="upstream"):
    return transfer.learn("#43/04", 4, rules(old.RING), old.START[3], old.GOAL[3], scale=scale)


def build(ws, index, *, pattern, suite=examples, auto=None, clarify=False, allow_rounds=False):
    spec, known = suite.DEMO[index]
    static = feedback_study.prepare(ws, spec)
    result, _ = feedback_study.attempt(ws, spec, static)
    data = feedback_demo.graph(result)
    order = feedback_study.check_graph(result, spec)

    def ordered(base):
        original = [0]*len(order)
        for i, value in zip(order, base):
            original[i] = value
        return tuple(original)

    def ask(base):
        # Требование вычисляет сторона задания, в её порядке модулей.
        goal = (suite if clarify else examples).goal(rules(spec), ordered(base))
        return tuple(goal[i] for i in order)

    if clarify:
        from construction import cycle_questions

        def read(query):
            module = order[query.module] if query.module is not None else None
            original = cycle_questions.Question(ordered(query.base), module, query.rounds)
            return suite.answer(suite.DEMO[index], original)

        report = cycle_questions.inquire(auto, len(order), data["feedback"], ask, read,
                                         allow_rounds=allow_rounds)
        decision = report.decision
    elif auto is None:
        decision = transfer.diagnose(len(order), data["feedback"],
                                     partial(transfer.propose, pattern), ask)
    else:
        decision = auto.diagnose(len(order), data["feedback"], ask)
    data["snapshot"] = decision.patch
    if decision.expected is None:
        raise ValueError("Не воспроизведён цикл задания")
    selected = set()
    for e in decision.patch:
        i, j = data["feedback"][e][:2]
        selected.add(tuple(sorted((order[i], order[j]))))
    if selected != set(known):
        raise ValueError("Контроль отклонил выбор правил")
    data["repair"] = dict(source=pattern.source, scale=pattern.scale, initial=decision.probe,
                          expected=decision.expected, periods=decision.periods,
                          bound=decision.bound, probe_evaluations=decision.evaluations)
    if auto is not None:
        data["repair"].update(scale=auto.projection, checked=auto.checked, views=auto.views)
    if clarify:
        data["repair"].update(questions=[dict(base=s.question.base, module=s.question.module,
                                             rounds=s.question.rounds, answer=s.answer,
                                             left=s.left) for s in report.steps],
                              costs=report.costs)
    raw = next(suite.rows(len(data["inputs"]), index+1))
    if tuple(node.value(ws[3].forge, raw) for node in result["root"].roots) != decision.probe:
        raise ValueError("Проба не воспроизвелась на первичных входах")
    repair_demo.validate(ws, result, data, suite, index)
    return data


def simple(size, arcs, mode, seed):
    if mode == "local_step":
        arcs = transfer.upstream(size, arcs)
        mode = "step"
    low, high, losses = [None]*size, [0]*size, [0]*size
    outgoing = [0]*size
    for i, j, k, m, d, t in arcs:
        for index, threshold in ((i, k), (j, m)):
            low[index] = min(low[index] or threshold, threshold)
            high[index] = max(high[index], threshold)
            if d > 0 and index != t:
                outgoing[index] = max(outgoing[index], threshold)
        losses[t] += max(-d, 0)
    if mode == "lower":
        return tuple(k+loss for k, loss in zip(low, losses))
    if mode == "trigger":
        return tuple(h if loss else k for k, h, loss in zip(low, high, losses))
    if mode == "step":
        # Ручная гипотеза без архива. Передающие модули на шаг ниже порога.
        return tuple((edge-1 if edge else hi) + loss
                     for edge, hi, loss in zip(outgoing, high, losses))
    rng = Random(seed)
    return tuple(rng.randint(k-1, h+loss) for k, h, loss in zip(low, high, losses))


def experiment():
    patterns = {scale: archive(scale) for scale in ("upper", "outgoing", "upstream")}
    for shift, tail in ((0, False), (1, False), (1, True), (6, False)):
        for mode in ("random", "lower", "trigger", "step", "local_step", *patterns):
            counts = Counter()
            for length in range(4, 16):
                for index in range(8):
                    seed = length*200+index
                    spec, known = examples.ring(length, seed, shift=shift, tail=tail)
                    arcs = rules(spec)
                    choose = (partial(transfer.propose, patterns[mode]) if mode in patterns
                              else partial(simple, mode=mode, seed=5000+seed))
                    result = transfer.diagnose(len(spec[0]), arcs, choose, partial(examples.goal, arcs))
                    counts[result.status] += 1
                    counts["probe_rules"] += result.evaluations
                    if result.expected is not None:
                        counts["questions"] += 1
                        counts["diagnostic_rules"] += result.plan.costs.get("diagnostic_rules", 0)
                        counts["search_rules"] += result.plan.costs.get("rules", 0)
                    if result.status == "candidate":
                        # Точный контроль всех выбранных связей после конца поиска.
                        matches = {arcs[i][:2] for i in result.patch} == set(known)
                        counts["verified" if matches else "veto"] += 1
            yield dict(shift=shift, tail=tail, mode=mode, **counts)

    # Старая выборка без добавленных колец. Подсказка не даёт права придумать ответ.
    counts = Counter()
    for _, arcs, boards in repair_study.trials():
        result = transfer.diagnose(len(boards[0]), arcs, partial(transfer.propose, patterns["upstream"]),
                                   lambda _: None)
        counts[result.status] += 1
        counts["probes"] += int(result.probe is not None)
    yield dict(mode="previous", **counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--forge", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.forge and args.out:
        repair_demo.demo(study.load_forge(args.forge), args.out,
                         builder=partial(build, pattern=archive()), count=len(examples.DEMO))
    elif args.forge or args.out:
        parser.error("Для сборки укажите вместе --forge и --out")
    else:
        for row in experiment():
            print(json.dumps(row))
