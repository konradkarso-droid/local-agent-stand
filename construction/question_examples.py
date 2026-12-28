"""Задания, где даже все значения на первом входе допускают несколько правок."""
import scale_examples
from repair_examples import reference


def variants(case):
    """На первом входе импульс гаснет. Точное место разрыва определяет задание."""
    spec, (first, minus) = case
    receivers = {t for _, _, _, t in spec[2]}
    for i, j, (_, _, d), t in spec[2]:
        # У внешнего источника нет входящих связей.
        if d > 0 and (i, j) != first and i+j-t in receivers:
            yield spec, ((i, j), minus)


def goal(arcs, base):
    """Сохраняется только вычитание."""
    target = list(base)
    for i, j, k, m, d, t in arcs:
        if d < 0 and base[i] >= k and base[j] >= m:
            target[t] += d
    return tuple(target)


def answer(case, question):
    """Открытая часть задания сообщает ровно одно число на выбранной доске."""
    from construction import repair_study
    spec, known = case
    arcs = tuple((i, j, *rule, t) for i, j, rule, t in spec[2])
    snapshot = tuple(e for e, edge in enumerate(arcs) if edge[:2] in known)
    states = repair_study.replay(question.base, arcs, snapshot)
    if states[-1] != states[-2]:
        return None
    return question.value(states[-1], len(states)-1)


DEMO = tuple(next(variants(case)) for case in scale_examples.DEMO)
TASKS = [reference(spec, known) for spec, known in DEMO]
rows = scale_examples.rows
