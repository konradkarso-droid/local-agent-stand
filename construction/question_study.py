"""Вопросы к условию после обнаружения цикла. Отдельно считаем прогнозы."""
import argparse
from collections import Counter
from functools import partial
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import question_examples as examples
import scale_examples
import transfer_examples
from construction import cycle_bounds, cycle_questions, cycle_scale, repair_demo, repair_study
from construction import scale_study, study, transfer_study


def trials(seed):
    for n in range(4, 16):
        for i in range(8):
            case = transfer_examples.ring(n, seed+200*n+i, shift=1, tail=True)
            variants = tuple(examples.variants(scale_examples.incoming(case)))
            yield variants[(n+i) % len(variants)]


def compare(selection, seed, mode, *, allow_rounds=False):
    counts = Counter()
    for case in trials(seed):
        spec, known = case
        arcs = transfer_study.rules(spec)
        report = cycle_questions.inquire(selection(), len(spec[1]), arcs,
                                          partial(examples.goal, arcs), partial(examples.answer, case),
                                          mode=mode, allow_rounds=allow_rounds)
        counts[report.status] += 1
        counts.update(report.costs)
        counts["asked"] += len(report.steps)
        counts["rounds"] += sum(step.question.rounds for step in report.steps)
        if report.status == "candidate":
            # Точный контроль только после остановки. Любое несовпадение останавливает опыт.
            if {arcs[e][:2] for e in report.decision.patch} != set(known):
                raise AssertionError("Выбрано другое правило")
    return dict(seed=seed, mode=mode, allow_rounds=allow_rounds, **counts)


def missing(selection):
    label, arcs, boards = next(case for case in repair_study.trials() if case[0] == "range-16-6")
    size = len(boards[0])
    for checks in (0, 1, 2, 4, 8, 16):
        auto = selection()
        report = cycle_questions.inquire(auto, size, arcs, lambda _: None, lambda _: None, checks=checks)
        item = dict(task=label, checks=checks, status=report.status, left=report.left,
                    question=report.pending, costs=report.costs, forecast=report.predicted)
        if report.steps:
            first = report.steps[0]
            item.update(forecasts=first.predictions)
        yield item

    # Независимый контроль гипотезы после конца поиска. Снимок для проверки
    # не открывает выдачу программы и не пополняет эталоны.
    patch = report.decision.plan.patch
    anchor = report.decision.probe
    seen = {anchor, *auto.other_probes, *boards, *(c.base for c in report.decision.isolated)}
    near = {x for base in (anchor, *auto.other_probes) for x in cycle_questions.nearby(base)}
    test = sorted(near-seen)
    totals = Counter()
    for x in test:
        first, second = scale_study.audit(arcs, patch, x, None)
        if second is not None:
            totals["settled" if second == 1 else "failed"] += 1
        else:
            totals["stable" if first == 1 else "limit"] += 1
    yield dict(task=label, control=len(test), bounds=dict(cycle_bounds.check(
        arcs, patch, cycle_scale.LEVELS)), **totals)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--forge", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--rounds", action="store_true", help="При сборке разрешить вопрос про число раундов")
    args = parser.parse_args()
    if args.rounds and not args.out:
        parser.error("--rounds применяется с --out")
    forge = study.load_forge(args.forge)
    import level_choice
    pattern = transfer_study.archive()
    evidence = cycle_scale.calibrate(scale_study.graphs(1800))
    selection = partial(cycle_scale.Selection, level_choice, evidence, pattern)
    if args.out:
        def build(ws, index):
            return transfer_study.build(ws, index, suite=examples, pattern=pattern,
                                        auto=selection(), clarify=True, allow_rounds=args.rounds)
        repair_demo.demo(forge, args.out, builder=build, count=len(examples.DEMO))
    else:
        for record in missing(selection):
            print(json.dumps(record, ensure_ascii=False))
        for seed in (32000, 54000, 76000):
            for mode in ("queue", "coverage", "curious", "adaptive", "focused"):
                print(json.dumps(compare(selection, seed, mode)), flush=True)
            print(json.dumps(compare(selection, seed, "focused", allow_rounds=True)), flush=True)


if __name__ == "__main__":
    main()
