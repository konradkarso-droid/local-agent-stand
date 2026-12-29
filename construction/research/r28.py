"""R28. Те же и независимые источники правильных, ошибочных и неполных ответов."""
from collections import Counter
from dataclasses import replace
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from construction.research import acceptance_probes as ap, catalogue_dialogue as cd, r21


def candidate(case, hypothesis):
    pair, code = hypothesis
    return ap.Candidate(1, code, pair, case.axes, case.amount, tuple(x for x, _ in case.rows))


def evidence(plan, truth):
    return tuple((x, cd.control(truth.code, truth.pair, truth.axes, truth.amount, x))
                 for x, _ in plan.probes)


def alternatives(chosen):
    for i in range(2):
        for step in (1, -1):
            values = list(chosen.pair)
            values[i] += step
            if -99 <= values[i] <= 100:
                yield replace(chosen, pair=tuple(values))
    for code in cd.BASE:
        if code != chosen.code:
            yield replace(chosen, code=code)


def trial(chosen):
    # Обе стратегии фиксируют вопросы и предсказания до генерации контрольных ответов.
    baseline = ap.propose(chosen, window=True)
    plan = ap.propose(chosen)
    totals = Counter(tasks=1, window_unresolved=int(bool(baseline.unresolved)),
                     unresolved=int(bool(plan.unresolved)), questions=len(plan.probes),
                     predictions=plan.predictions, window_predictions=baseline.predictions,
                     fourth=int(len(plan.probes) == 4))
    if plan.unresolved:
        return totals
    rows = evidence(plan, chosen)
    result = ap.verdict(plan, chosen, rows, answer_revision=chosen.revision, independent=True)
    r21.check(result == "confirmed", "Верный контроль не принят")
    totals["correct"] += 1
    for rival in alternatives(chosen):
        # Если выбранная программа ошибочна вместе с источником, повторяемые
        # ответы этого источника неотличимы от полностью правильной серии.
        wrong = evidence(plan, rival)
        totals["rivals"] += 1
        totals["naive_shared_miss"] += int(plan.probes == rows)
        totals["window_miss"] += int(baseline.probes == evidence(baseline, rival))
        shared = ap.verdict(plan, chosen, rows, answer_revision=chosen.revision, independent=False)
        independent = ap.verdict(plan, chosen, wrong, answer_revision=chosen.revision, independent=True)
        r21.check(shared == "shared" and independent == "refuted", "Пропущена общая ошибка")
        totals["independent_refutations"] += 1
    for i in range(len(rows)):
        x, y = rows[i]
        for incorrect, expected in ((None, "invalid"), (True, "invalid"), (y+1, "refuted")):
            altered = rows[:i]+((x, incorrect),)+rows[i+1:]
            r21.check(ap.verdict(plan, chosen, altered, answer_revision=chosen.revision, independent=True) == expected,
                      "Неверная обработка ответа")
            totals[expected] += 1
    r21.check(ap.verdict(plan, chosen, rows[:-1], answer_revision=chosen.revision, independent=True) == "missing", "Пропуск")
    changed = replace(chosen, revision=chosen.revision+1)
    r21.check(ap.verdict(plan, changed, rows, answer_revision=chosen.revision, independent=True) == "stale", "Старая версия")
    return totals


def run():
    return sum((trial(candidate(case, goal)) for case, goal in cd.corpus()), Counter())


if __name__ == "__main__":
    print(json.dumps(run(), sort_keys=True))
