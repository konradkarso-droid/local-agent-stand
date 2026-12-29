"""R28b. Достаточность проверок при фиксированных исходных примерах."""
from collections import Counter
from itertools import combinations
from types import MappingProxyType
import json
from pathlib import Path
import sys
from statistics import median
from time import process_time_ns

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from construction.research import acceptance_probes as ap, catalogue_dialogue as cd, r28
from construction.research.r21 import check


def shortest(masks, count):
    """Каждая маска указывает, какие пробы отличают одну оставшуюся версию."""
    masks = tuple(masks)
    for size in range(1, count+1):
        for indices in combinations(range(count), size):
            chosen = sum(1 << i for i in indices)
            if all(chosen & mask for mask in masks):
                return indices
    return None


def snapshot(case):
    """Фиксируем и выходы открытых примеров. Совпадения входов недостаточно."""
    return case, MappingProxyType(cd.possible(case))


def reduce_probes(case, proposal, saved):
    """Отбираем вопросы без ответов независимой проверки. Допуска нет."""
    previous, live = saved
    if previous != case:
        return None
    child = proposal.candidate
    child.validate()
    if child != r28.candidate(case, (child.pair, child.code)) or proposal.unresolved:
        return None
    if child.code not in live.get(child.pair, ()):
        return None
    # У одной формулы с разными порогами меняется лишь применение скидки.
    # Возвращаем цену до скидки для уже рассчитанных проб.
    i, j = case.axes

    def discount(x, pair):
        return case.amount if x[i] >= pair[0] and x[j] >= pair[1] else 0

    base = {child.code: tuple(y + discount(x, child.pair) for x, y in proposal.probes)}
    masks = set()
    for pair, codes in live.items():
        for code in codes:
            if (pair, code) == (child.pair, child.code):
                continue
            if code not in base:
                base[code] = tuple(cd.apply(code, x) for x, _ in proposal.probes)
            mask = 0
            for index, (x, y) in enumerate(proposal.probes):
                if base[code][index] - discount(x, pair) != y:
                    mask |= 1 << index
            masks.add(mask)
    indices = shortest(masks, len(proposal.probes))
    if indices is None:
        return None
    return tuple(proposal.probes[index] for index in indices), (len(base)-1) * len(proposal.probes)


def trial(case, hypothesis):
    chosen = r28.candidate(case, hypothesis)
    plan = ap.propose(chosen)
    base = ap.propose(chosen, window=True)
    saved = snapshot(case)
    live = saved[1]
    reduced = reduce_probes(case, plan, saved)
    result = Counter(tasks=1, initial=len(plan.probes), original_forecasts=plan.predictions)
    if reduced is None:
        result["unresolved"] = 1
        return result
    fewer, work = reduced
    result.update(retained=len(fewer), additional_forecasts=work)
    result[f"size_{len(fewer)}"] += 1

    # Здесь и ниже — отдельная сверка по раскрытым многочленам.
    def indistinguishable(rows, pair, code):
        return all(cd.control(code, pair, case.axes, case.amount, x) == y for x, y in rows)

    check(indistinguishable(fewer, *hypothesis), "Неверное ожидание выбранной версии")
    for pair, codes in live.items():
        for code in codes:
            if (pair, code) == hypothesis:
                continue
            result["live_rivals"] += 1
            result["discount_checks"] += len(plan.probes)
            result["window_live_misses"] += int(indistinguishable(base.probes, pair, code))
            result["full_live_misses"] += int(indistinguishable(plan.probes, pair, code))
            check(not indistinguishable(fewer, pair, code), "Осталась совместимая версия")

    # Отдельная серия соседей R28. Если право опираться на одну строку
    # утрачено, будет ли ещё достаточно старого сокращённого набора?
    for rival in r28.alternatives(chosen):
        result["rivals"] += 1
        diff = sum(cd.control(rival.code, rival.pair, case.axes, case.amount, x) != y
                   for x, y in case.rows)
        result["compatible"] += int(diff == 0)
        if indistinguishable(base.probes, rival.pair, rival.code):
            result["window_misses"] += 1
            result["window_compatible_misses"] += int(diff == 0)
        if diff == 1:
            result["one_row"] += 1
            result["lost_after_removal"] += int(indistinguishable(fewer, rival.pair, rival.code))
            result["full_after_removal"] += int(indistinguishable(plan.probes, rival.pair, rival.code))
    return result


def run(holdout=False):
    totals = Counter()
    for case, hypothesis in cd.corpus(holdout=holdout):
        totals.update(trial(case, hypothesis))
    return totals


def time_planning(repetitions=5):
    # Список совместимых программ уже получен в R25. Здесь сравниваем
    # только стоимость подготовки точек, без скрытых ответов и ввода.
    jobs = [(case, r28.candidate(case, goal), snapshot(case)) for case, goal in cd.corpus()]
    times = ([], [])
    for repeat in range(repetitions):
        for reduced in (repeat % 2, 1-repeat % 2):
            start = process_time_ns()
            for case, chosen, saved in jobs:
                plan = ap.propose(chosen)
                if reduced:
                    check(reduce_probes(case, plan, saved) is not None, "Не разделили версии")
            times[reduced].append((process_time_ns() - start) / 1e6)
    return dict(full_ms=median(times[0]), reduced_ms=median(times[1]), repeats=repetitions)


if __name__ == "__main__":
    print(json.dumps({"base": run(), "holdout": run(True), "cpu": time_planning()}, sort_keys=True))
