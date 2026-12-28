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

    def read(x, channel):
        value = base(*x)
        entered = False
        if swapped:
            if x[axis] >= m:
                entered = True
                if combine(x[a], x[b]) >= k:
                    value -= 4
        elif combine(x[a], x[b]) >= k:
            entered = True
            value += -4 if x[axis] >= m else low
        return (None if channel == "entered" else value,
                None if channel == "result" else entered)

    return read
