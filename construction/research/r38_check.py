"""R38. Один неверный ответ среди правдоподобных. Эквивалентные контрольные входы."""
from collections import Counter
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from construction.research import number_context as nc, number_questions as nq, r21, r35, r37, r38


def echoes(task):
    """Фиксируем новые точки по симметрии произведения до поступления ответов."""
    taken = set(task.probes().values())
    models = task.models()
    other = {}
    for point in task.probes().values():
        a, b, c, d = point
        for pair in ((b, a), (-a, -b), (-b, -a)):
            trial = (*pair, c, d)
            if trial not in taken and all(m.contains(trial) for m in models):
                other[point] = trial
                taken.add(trial)
                break
    return other


def trace(tree, observer, altered=None):
    rows = []
    while tree.point is not None:
        x = tree.point
        answer = observer(x) if altered is None or altered[0] != x else altered[1]
        rows.append((x, answer))
        tree = nq.respond(tree, answer)
        if tree is None:
            return None, rows
    return (tree.models[0] if len(tree.models) == 1 else None), rows


def review(rows, alternatives, independent_answer, *, independent):
    if independent is not True:
        return "shared", 0
    used = 0
    for x, expected in rows:
        if x not in alternatives:
            return "unavailable", used
        actual = independent_answer(alternatives[x])
        used += 1
        if type(actual) is not int:
            return "invalid", used
        if actual != expected:
            return "refuted", used
    return ("agrees" if rows else "unavailable"), used


def trial(tree, model, alternatives, observer):
    counts = Counter()
    chosen, rows = trace(tree, observer)
    if chosen is not None:
        r21.check(chosen == model, "Неверно выбран профиль без искажения")
        status, additional = review(rows, alternatives, observer, independent=True)
        counts["clean_"+status] += 1
        counts["extra_valid"] += additional
    # Меняем ровно один ответ на соответствующий другой допустимой ветви.
    node = tree
    for index, (point, right) in enumerate(rows):
        for wrong, _ in node.branches:
            if right == wrong:
                continue
            counts["injected"] += 1
            proposed, changed = trace(tree, observer, (point, wrong))
            if proposed is None:
                counts["stopped"] += 1
                continue
            r21.check(proposed != model, "Подмена не извлекла другую версию")
            status, used = review(changed, alternatives, observer, independent=True)
            r21.check(status != "agrees", "Неверное свидетельство принято")
            counts["first_wrong" if not index else "later_wrong"] += 1
            counts["bad_"+status] += 1
            counts["extra_bad"] += used
            # Модель общей ошибки согласована с неверной версией целиком.
            same = lambda x: nc.evaluate(proposed, x).answer
            replay, _ = review(changed, alternatives, same, independent=True)
            counts["shared_would_pass"] += int(replay == "agrees")
            r21.check(review(changed, alternatives, same, independent=False)[0] == "shared",
                      "У общего источника отозвана проверка независимости")
        node = nq.respond(node, right)
    return counts


def run(machine):
    tasks = tuple(r37.boards(r38.HOLDOUT, amount=17))
    trees = [(t, nq.build(t, "best", 3)[0], echoes(t)) for t in tasks]
    # После фиксации всех планов проверяем выбранные входы отдельно в обеих средах.
    keys = tuple(dict.fromkeys((m, point) for task, _, checks in trees
                               for point in (*task.probes().values(), *checks.values())
                               for m in task.models()))
    kotlin = [(m, row) for m, row in keys if m.width]
    answers = {(m, row): nc.python_native(m, row).answer for m, row in keys if not m.width}
    answers.update((key, result.answer) for key, result in zip(kotlin, machine(kotlin), strict=True))
    total = Counter(python=len(keys)-len(kotlin), jvm=len(kotlin))
    for task, tree, checks in trees:
        for model in task.models():
            total.update(trial(tree, model, checks, lambda x: answers[model, x]))
    return total


if __name__ == "__main__":
    r35.cli(run)
