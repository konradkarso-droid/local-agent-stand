"""Задания проверяющего. Вход во вторую проверку наблюдаем только по условию опыта."""
import operator
import nested_examples as tasks

TASKS = [tasks.task(i, 42, 30, 0, -4) for i in range(1, 17)]
GRID = tasks.GRID


def reader(index, k, m, low, *, swapped=False):
    """Перестановка двух проверок сохраняет итог только при нулевой первой поправке."""
    if swapped and low:
        raise ValueError("Перестановка меняет результат")
    _, base = tasks.examples.TASKS[index - 1]
    (op, a, b), axis = tasks.SHAPES[index - 1]
    combine = {"+": operator.add, "-": operator.sub, "*": operator.mul}[op]

    def by_formula(x, trace):
        trace.append("formula")
        return combine(x[a], x[b]) >= k

    def by_input(x, trace):
        trace.append("input")
        return x[axis] >= m

    first, second = (by_input, by_formula) if swapped else (by_formula, by_input)

    def read(x, channel):
        value = base(*x)
        trace = []
        if first(x, trace):
            value += -4 if second(x, trace) else low
        if channel == "order":
            return value, trace[0] == "input"
        return (None if channel == "entered" else value,
                None if channel == "result" else len(trace) == 2)

    return read
