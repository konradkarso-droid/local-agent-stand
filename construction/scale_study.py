"""Автовыбор масштаба P06 при переносе пробы. Без доступа к телефону и сети."""
import argparse
from collections import Counter
from functools import partial
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import feedback_examples
import scale_examples
import transfer_examples
from construction import cycle_bounds, cycle_repair, cycle_scale, cycle_transfer
from construction import repair_demo, repair_study, study, transfer_study
from construction.feedback_runtime import LIMIT, retry


def graphs(seed):
    for close in (False, True):
        for n in (8, 16):
            for spec in feedback_examples.cases(n, seed+n, 64, close=close):
                yield len(spec[1]), transfer_study.rules(spec)


def compare_order(selection):
    counts = Counter()
    for size, arcs in graphs(4200):
        frozen = tuple(i for i, a in enumerate(arcs) if a[4] < 0)
        bound = cycle_repair.convergence_bound(size, arcs, frozen)
        if not frozen or bound is not None and bound <= LIMIT:
            continue
        order = tuple(selection().order(arcs))
        scores = dict(cycle_bounds.check(arcs, frozen, cycle_scale.LEVELS))
        for mode, first in (("auto", order[0]), ("rules", "rules"), ("rises", "rises")):
            counts[mode] += 1 + int(scores[first] is None or scores[first] > LIMIT)
        counts["cases"] += 1
    return counts


def audit(arcs, patch, base, bound):
    first, second = retry(base, arcs, patch)
    if first.states != repair_study.replay(base, arcs, ()):
        raise AssertionError("Расхождение на исходной карте")
    if second is not None:
        if second.states != repair_study.replay(base, arcs, patch):
            raise AssertionError("Расхождение на повторе")
        if bound is not None and bound <= LIMIT and (
                second.status != "stable" or second.steps > bound):
            raise AssertionError("Нарушена заявленная граница")
    return first.period, second.period if second else None


def previous(selection):
    counts = Counter()
    for index, (label, arcs, boards) in enumerate(repair_study.trials()):
        auto = selection()
        result = auto.diagnose(len(boards[0]), arcs, lambda _: None)
        counts[result.status] += 1
        if not auto.checked:
            continue
        # Это прежняя правка на изолированных парах. Выдача закрыта без доказательства.
        patch = result.plan.patch
        if result.probe is not None:
            if audit(arcs, patch, result.probe, result.bound) != result.periods:
                raise AssertionError("Не воспроизвёлся цикл")
        for base in [*boards, *repair_study.control(boards, 7129+index)]:
            audit(arcs, patch, base, result.bound)
            counts["checked"] += 1
        yield dict(task=label, levels=auto.checked, bound=result.bound, status=result.status,
                   views=auto.views, probe=result.probe, periods=result.periods)
    yield dict(series="previous", **counts)


def rings(selection):
    for shift, tail, reverse in ((0, False, False), (1, False, False), (1, True, False),
                                 (6, False, False), (1, True, True)):
        counts = Counter()
        for length in range(4, 16):
            for index in range(8):
                seed = 200*length+index+(9000 if reverse else 0)
                case = transfer_examples.ring(length, seed, shift=shift, tail=tail)
                spec, known = scale_examples.incoming(case) if reverse else case
                size, arcs = len(spec[1]), transfer_study.rules(spec)
                ask = partial(transfer_examples.goal, arcs)
                auto = selection()
                old = cycle_transfer.diagnose(
                    size, arcs, partial(cycle_transfer.propose, auto.pattern), ask)
                result = auto.diagnose(size, arcs, ask)
                for name, decision in (("old", old), ("auto", result)):
                    if decision.status == "candidate":
                        if {arcs[e][:2] for e in decision.patch} != set(known):
                            raise AssertionError("Неверная правка")
                        counts[name] += 1
                if old.status == "candidate" and (
                        result.status != "candidate" or result.patch != old.patch):
                    raise AssertionError("Утеряна прежняя правка")
                counts[result.status] += 1
                counts["rules_on_probe"] += result.evaluations
        yield dict(shift=shift, tail=tail, reverse=reverse, **counts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--forge", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    forge = study.load_forge(args.forge)
    # Импорт только после проверки состава и контрольной суммы Кузницы.
    import level_choice
    evidence = cycle_scale.calibrate(graphs(1800))
    pattern = transfer_study.archive()
    selection = partial(cycle_scale.Selection, level_choice, evidence, pattern)
    if args.out:
        def build(ws, index):
            return transfer_study.build(ws, index, suite=scale_examples, pattern=pattern, auto=selection())
        repair_demo.demo(forge, args.out, builder=build, count=len(scale_examples.DEMO))
    else:
        print(json.dumps(dict(series="order", lessons=sum(map(len, evidence.values())),
                              **compare_order(selection))))
        for item in (*previous(selection), *rings(selection)):
            print(json.dumps(item))


if __name__ == "__main__":
    main()
