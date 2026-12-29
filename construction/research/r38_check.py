"""R38. Диагностика на симметричных входах и отдельная проверка происхождения."""
from collections import Counter
from collections.abc import Callable
from ctypes import c_int32, c_int64
from dataclasses import dataclass
from fractions import Fraction
from math import floor
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from construction.research import number_context as nc, number_questions as nq, r21, r35, r37, r38
from construction.research.review_edits import known


@dataclass(frozen=True)
class Source:
    read: Callable
    origins: frozenset


@dataclass(frozen=True)
class Observation:
    source: Source
    rows: tuple


def rational(model, point):
    """Отдельный расчёт на допустимых входах. Источник параметров тот же."""
    cast = {0: int, 32: c_int32, 64: c_int64}[model.width]

    def signed(value):
        return cast(value).value if model.width else value

    a, b, c, d = point
    if not d or not model.contains(point):
        return None
    total = signed(a*b+c)
    ratio = Fraction(total, d)
    quotient = floor(ratio) if model.floor else int(ratio)
    # Остаток вычисляем до свёртки частного, в том числе для MIN / -1.
    value = total-quotient*d if model.remainder else signed(quotient)
    first = model.threshold + int(not model.inclusive)
    return signed(value-model.amount) if value >= first else value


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


def trace(tree, source, altered=None):
    rows = []
    while tree.point is not None:
        x = tree.point
        answer = source.read(x) if altered is None or altered[0] != x else altered[1]
        rows.append((x, answer))
        tree = nq.respond(tree, answer)
        if tree is None:
            return None, Observation(source, tuple(rows))
    return (tree.models[0] if len(tree.models) == 1 else None), Observation(source, tuple(rows))


def diagnose(observation, alternatives, other):
    """Одинаковое число на другом входе ещё не даёт второго свидетельства."""
    used = 0
    taken = {x for x, _ in observation.rows}
    for x, expected in observation.rows:
        if type(expected) is not int:
            return "invalid", used
        if x not in alternatives or alternatives[x] in taken:
            return "unavailable", used
        taken.add(alternatives[x])
        actual = other.read(alternatives[x])
        used += 1
        if type(actual) is not int:
            return "invalid", used
        if actual != expected:
            return "refuted", used
    return ("agrees" if used else "unavailable"), used


def review(observation, alternatives, other):
    """Как в R33, проверяем известность и непересечение всех заявленных корней."""
    first = observation.source
    if not known(first.origins) or not known(other.origins):
        return "unknown", 0
    if (first.read is other.read or first.read == other.read
            or not first.origins.isdisjoint(other.origins)):
        return "shared", 0
    status, used = diagnose(observation, alternatives, other)
    return ("confirmed" if status == "agrees" else status), used


def probe(counts, kind, observation, alternatives, second):
    for name, source in (("repeat", observation.source), ("rational", second)):
        status, used = diagnose(observation, alternatives, source)
        counts[f"{name}_{kind}_{status}"] += 1
        counts[f"{name}_{kind}_questions"] += used
        if kind == "bad":
            r21.check(status != "agrees", "Разовую ошибку не заметили")
        r21.check(review(observation, alternatives, source) == ("shared", 0),
                  "Допущен источник с общим предком")
        counts[f"{name}_shared"] += 1
    masked = Source(second.read, frozenset())
    r21.check(review(observation, alternatives, masked) == ("unknown", 0),
              "Допущен неизвестный источник")
    counts["unknown"] += 1


def trial(tree, model, alternatives, source, second):
    counts = Counter()
    chosen, original = trace(tree, source)
    if chosen is not None:
        r21.check(chosen == model, "Неверно выбран профиль без искажения")
        probe(counts, "clean", original, alternatives, second)
    # Меняем ровно один ответ на соответствующий другой допустимой ветви.
    node = tree
    for index, (point, right) in enumerate(original.rows):
        for wrong, _ in node.branches:
            if right == wrong:
                continue
            counts["injected"] += 1
            proposed, changed = trace(tree, source, (point, wrong))
            if proposed is None:
                counts["stopped"] += 1
                continue
            r21.check(proposed != model, "Подмена не извлекла другую версию")
            counts["first_wrong" if not index else "later_wrong"] += 1
            probe(counts, "bad", changed, alternatives, second)
            # Версия выбрана по искажённым строкам, поэтому наследует их корни.
            same = Source(lambda x, m=proposed: nc.evaluate(m, x).answer,
                          source.origins | {"chosen"})
            replay, _ = diagnose(changed, alternatives, same)
            counts["shared_would_pass"] += int(replay == "agrees")
            r21.check(review(changed, alternatives, same) == ("shared", 0),
                      "Допущена версия, повторяющая общую ошибку")
            counts["shared_blocked"] += 1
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
    other = {(m, row): rational(m, row) for m, row in keys}
    r21.check(answers == other, "Расхождение на исходных или симметричных входах")
    total = Counter(python=len(keys)-len(kotlin), jvm=len(kotlin), rational=len(other))
    for task, tree, checks in trees:
        for model in task.models():
            runtime = "jvm" if model.width else "python"
            native = Source(lambda x, m=model: answers[m, x], frozenset({"profile", runtime}))
            second = Source(lambda x, m=model: other[m, x], frozenset({"profile", "python", "fraction"}))
            total.update(trial(tree, model, checks, native, second))
    return total


if __name__ == "__main__":
    r35.cli(run)
