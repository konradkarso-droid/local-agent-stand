"""Любопытство различает минимальные правки по новым циклическим входам."""
from collections import Counter
from dataclasses import dataclass, replace
from itertools import combinations, product

from construction import branches, cycle_repair as repair, cycle_transfer as transfer
from construction.feedback_runtime import LIMIT, retry, run


@dataclass(frozen=True)
class Question:
    base: tuple
    module: int | None = None
    rounds: bool = False

    def value(self, state, steps=None):
        if self.rounds:
            return steps
        return sum(state) if self.module is None else state[self.module]

    def text(self):
        if self.rounds:
            return f"За сколько раундов должен завершиться повтор на входе {self.base}, включая последнюю сверку?"
        if self.module is None:
            return f"Какой должна быть сумма после повтора на входе {self.base}?"
        return f"Что должен выдать модуль №{self.module+1} после повтора на входе {self.base}?"


@dataclass(frozen=True)
class Step:
    question: Question
    predictions: tuple
    answer: int | None
    left: int


@dataclass(frozen=True)
class Inquiry:
    status: str
    decision: transfer.Decision
    steps: tuple
    costs: dict
    left: int
    predicted: tuple | None = None

    @property
    def pending(self):
        if self.status == "unanswered":
            return self.steps[-1].question.text()
        if self.status == "need_goal":
            return f"Какие итоговые значения должны получить модули для входа {self.decision.probe}?"
        return None


def nearby(base, radius=1):
    """Сначала меняем один модуль, затем два. На каждой ширине увеличиваем шаг."""
    yield base
    for width, step in product((1, 2), range(1, radius+1)):
        for slots in combinations(range(len(base)), width):
            for changes in product((step, -step), repeat=width):
                row = list(base)
                for i, delta in zip(slots, changes):
                    row[i] += delta
                yield tuple(row)


def focused(arcs, base, radius):
    """Сначала меняем получателя включённого вычитания. Затем ту же
    величину возвращаем в другой модуль. Начальная сумма сохраняется.
    """
    yield base
    used = {base}
    for i, j, k, m, d, t in arcs:
        if d >= 0 or base[i] < k or base[j] < m:
            continue
        for shift in range(1, radius+1):
            for other in (None, *range(len(base))):
                if other == t:
                    continue
                row = list(base)
                row[t] -= shift
                if other is not None:
                    row[other] += shift
                row = tuple(row)
                if row not in used:
                    used.add(row)
                    yield row
    for row in nearby(base, radius):
        if row not in used:
            yield row


def forecasts(arcs, rows, patches, costs, budget, allow_rounds):
    """Считаем только прогнозы. Нужен цикл на всей карте и ответ каждого варианта."""
    for row in rows:
        if costs["runs"] >= budget:
            costs["limited"] = 1
            return
        first = run(row, arcs)
        costs.update(rows=1, runs=1, rules=first.evaluations)
        if first.status != "cycle":
            continue
        if costs["runs"] + len(patches) > budget:
            costs["limited"] = 1
            return
        results = []
        for patch in patches:
            result = run(row, arcs, snapshot=patch)
            costs.update(runs=1, rules=result.evaluations)
            if result.status != "stable":
                break
            results.append(result)
        if len(results) != len(patches):
            continue
        if allow_rounds:
            times = tuple(r.steps for r in results)
            if len(set(times)) > 1:
                yield Question(row, rounds=True), times
        for module in (None, *range(len(row))):
            question = Question(row, module)
            values = tuple(question.value(r.states[-1]) for r in results)
            if len(set(values)) > 1:
                yield question, values


def choose(options, live, mode, remaining, costs):
    """Один числовой ответ может разделить больше двух групп.
    В окно Кузницы входят до шести различных двоичных разбиений.
    """
    cuts = {}
    best = None
    for question, column in options.items():
        values = tuple(column[i] for i in live)
        groups = Counter(values)
        if len(groups) < 2:
            continue
        if len(groups) == len(live):
            return question
        cost = max(groups.values()), sum(n*n for n in groups.values())
        if best is None or cost < best[0]:
            best = cost, question
        if mode == "curious" and len(cuts) < 6:
            for v in groups:
                bits = tuple(x == v for x in values)
                # Признак и его отрицание дают одно разделение.
                if not bits[0]:
                    bits = tuple(not b for b in bits)
                cuts.setdefault(bits, question)
                if len(cuts) == 6:
                    break
    if mode != "curious" or len(cuts) < 2:
        return best[1] if best else None
    costs["trees"] += 1
    profiles = [tuple(row) + (False,)*(6-len(cuts)) for row in zip(*cuts)]
    return tuple(cuts.values())[branches.curious(profiles, remaining)]


def inquire(selection, size, arcs, goal, read, *, mode="focused", questions=2,
            forecasts_limit=8192, checks=16, budget=4096, allow_rounds=False):
    """goal задаёт полный вектор на исходном цикле. read видит лишь вопрос.
    При отсутствии goal ответы могут сузить версии, но не разрешить выпуск.
    Число раундов доступно только по явному условию задачи.
    """
    if (mode not in ("queue", "coverage", "curious", "adaptive", "focused") or type(questions) is not int
            or type(allow_rounds) is not bool or type(checks) is not int or not 0 <= checks <= 16
            or not 0 <= questions <= 6 or type(forecasts_limit) is not int
            or not 0 <= forecasts_limit <= 8192):
        raise ValueError("Неверный режим или предел вопросов")
    arcs = tuple(arcs)
    decision = selection.diagnose(size, arcs, lambda _: None, budget=budget)
    if decision.status != "need_goal":
        return Inquiry(decision.status, decision, (), {}, 0)

    costs = Counter()
    cases = list(decision.isolated)
    # Прежде чем просить число, проверяем другие участки той же карты.
    # Известно только требование остановиться. Вычисленные числа не метки.
    for row in selection.other_probes[:checks]:
        if costs["runs"] + 2 > forecasts_limit:
            costs["limited"] = 1
            break
        first, second = retry(row, arcs, decision.plan.patch)
        costs.update(checks=1, runs=1, rules=first.evaluations)
        if second is not None:
            costs.update(runs=1, rules=second.evaluations)
            if second.status == "cycle":
                costs["new_cycles"] += 1
                cases.append(repair.Requirement(row, None))
    expected = goal(decision.probe)
    if expected is not None:
        expected = tuple(expected)
        if len(expected) != size or any(type(x) is not int for x in expected):
            raise ValueError("Требуются целые значения всех модулей")
    cases.insert(len(decision.isolated), repair.Requirement(decision.probe, expected))
    plan = repair.search(arcs, cases, depth=len(arcs), mode="guided", budget=budget)
    costs["plans"] = plan.costs.get("plans", 0)
    costs["search_rules"] = plan.costs.get("rules", 0) + plan.costs.get("diagnostic_rules", 0)
    decision = replace(decision, plan=plan, expected=expected,
                       status="need_goal" if expected is None else "pending")
    if plan.status not in ("candidate", "ambiguous"):
        return Inquiry(plan.status, replace(decision, status=plan.status), (), dict(costs), 0)

    live = tuple(range(len(plan.alternatives)))
    steps = []

    def done(status):
        return Inquiry(status, replace(decision, status=status), tuple(steps), dict(costs), len(live))

    rows = nearby(decision.probe)
    if mode in ("adaptive", "focused"):
        radius = min(branches.MAX_CHANGE, max(abs(edge[4]) for edge in arcs))
        rows = (focused(arcs, decision.probe, radius) if mode == "focused"
                else nearby(decision.probe, radius))
        mode = "curious"
    pool = forecasts(arcs, rows, plan.alternatives, costs, forecasts_limit, allow_rounds)
    options = {}
    if mode != "queue" and len(live) > 1 and questions:
        for query, values in pool:
            options[query] = values
            if len(set(values)) == len(live):
                break
    while len(live) > 1:
        if len(steps) == questions:
            return done("question_limit")
        if mode == "queue":
            query, column = next(((q, c) for q, c in pool
                                  if len({c[i] for i in live}) > 1), (None, None))
        else:
            query = choose(options, live, mode, questions-len(steps), costs)
            if query is not None:
                column = options.pop(query)
        if query is None:
            return done("forecast_limit" if costs["limited"] else "indistinguishable")
        predicted = tuple(column[i] for i in live)
        answer = read(query)
        if answer is not None and (type(answer) is not int or query.rounds and not 1 <= answer <= LIMIT):
            return done("invalid")
        if answer is not None:
            live = tuple(i for i in live if column[i] == answer)
        steps.append(Step(query, predicted, answer, len(live)))
        if answer is None:
            return done("unanswered")
        if not live:
            return done("conflict")

    # Фильтрация полностью просмотренного уровня сохраняет минимальность.
    winner = plan.alternatives[live[0]]
    if decision.expected is None:
        # Не подставляем прогноз вместо ответа даже при единственной версии.
        result = run(decision.probe, arcs, snapshot=winner)
        costs.update(predictions=1, prediction_rules=result.evaluations, changed=len(winner))
        return replace(done("need_goal"), predicted=result.states[-1])
    bound = transfer.certificate(size, arcs, winner, selection.order)
    if bound is None or bound > LIMIT:
        return done("unproven")
    selected = replace(plan, status="candidate", alternatives=(winner,))
    decision = replace(decision, status="candidate", plan=selected, bound=bound)
    return done("candidate")
