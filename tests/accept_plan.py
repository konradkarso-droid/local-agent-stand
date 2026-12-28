"""Сборочная проба Windows. В приложение и в выдаваемый калькулятор не входит."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from construction import catalogue_probe as catalogue, checked_plan, engine, nested_study
from construction import process, process_study as lab, study


# Независимая запись учебных требований. Нет обращения к SHAPES,
# журналу поиска или функции скидки из плана. Ответы видит только Суд.
REQUIREMENTS = (
    lambda a, b, c, d: (a*c + b*c - a*d - b*d, a >= 42-b and c > 29),
    lambda a, b, c, d: (b - d*c + a, a >= 42-b and d > 29),
    lambda a, b, c, d: (a*c + a*d - b*c - b*d, a >= 42+b and c > 29),
    lambda a, b, c, d: (d*c - b + a, a >= 42+b and d > 29),
    lambda a, b, c, d: (b*a - c - d, d >= 42-c and a > 29),
    lambda a, b, c, d: (b*a - d + c, c >= 42+d and b > 29),
    lambda a, b, c: (c + b*a**2, abs(a) >= 7 and b > 29),
    lambda a, b, c: (a**2 + a*b - a*c - b*c, a >= 42-b and c > 29),
    lambda a, b, c: (b*(1+a) - c, b >= 42+c and a > 29),
    lambda a, b, c: (a*b + (a-1)*c, b >= 42-c and a > 29),
    lambda a, b, c: (a*c - a*b - c*b + b**2, c >= 42+b and a > 29),
    lambda a, b, c, d: (c - d + b*a**2, abs(a) >= 7 and d > 29),
    lambda a, b, c, d: (a**2 + a*b - a*c - b*c + d, a >= 42+c and b > 29),
    lambda a, b, c, d: (b*(a+1) - a*c*d, d*c > 41 and a > 29),
    lambda a, b, c, d: (a*b*d + a*b**2 - c*d - c*b, b*a > 41 and c > 29),
    lambda a, b, c, d: (a*b + a*c + d*(b+c-1), b >= 42-c and a > 29),
)


def construct(workshop, index, outer=42, inner=30):
    # Обе доски получают числа из одного образца. Даже их полное согласие
    # не отменяет независимую проверку после фиксации плана.
    sample = lab.samples.reader(index, outer, inner, 0)
    controls = []

    def control(x):
        controls.append(x)
        return sample(x, "result")[0]

    result = process.solve(workshop, sample, control, mode="result")
    if result["status"] != "candidate":
        raise ValueError(f"Заказ {index} остановлен до проверки: {result['status']}")
    used = {row for row, *_ in result["history"]}.union(controls)
    return result["plan"], used


class Disagreement(ValueError):
    """Независимая запись требования опровергает предложенную программу."""


def review(forge, plan, rows, requirement):
    expected = []
    for x in rows:
        base, active = requirement(*x)
        total = base - 4 if active else base
        if (forge.value(plan.root, x) != base or not forge.fits(plan.root, x, base)
                or base + plan.adjustment(x) != total):
            raise Disagreement(f"План расходится с независимым условием на {x}")
        expected.append((base, total))
    return expected


def check_shared_error(workshop, index, requirement):
    # Для квадратов 41 и 43 не меняют условие площади 42 на целых входах.
    # Сдвигаем границу до соседней достижимой ступени в обе стороны.
    lower, upper = (36, 50) if index in (7, 12) else (41, 43)
    for outer, inner in ((lower, 30), (upper, 30), (42, 29), (42, 31)):
        plan, used = construct(workshop, index, outer, inner)
        rows = checked_plan.boundaries(plan, workshop.n, used)
        try:
            review(workshop.forge, plan, rows, requirement)
        except Disagreement:
            continue
        raise RuntimeError(f"Пропущена общая ошибка в заказе {index}")


def run(src, command, send):
    forge = study.load_forge(src)
    workshops = nested_study.workshop_set(forge)
    bindings = {n: catalogue.index(forge, n) for n in workshops}
    total = calls = 0

    def request(order):
        nonlocal calls
        calls += 1
        return send(order)

    for i, ((n, _), requirement) in enumerate(zip(lab.samples.TASKS, REQUIREMENTS, strict=True), 1):
        check_shared_error(workshops[n], i, requirement)
        plan, used = construct(workshops[n], i)
        rows = checked_plan.boundaries(plan, n, used)
        expected = review(forge, plan, rows, requirement)
        binding = bindings[n].get(engine.signature(plan.root)) or catalogue.split_once(forge, plan.root, n)
        if binding is None:
            raise ValueError(f"Не удалось представить заказ {i}")
        if checked_plan.execute(request, binding, plan, rows) != expected:
            raise ValueError(f"Расхождение исполнителя в заказе {i}")
        answers = dict(zip(rows, expected, strict=True))
        total += catalogue.check(command, binding, plan, n, lambda *x: answers[x][0],
                                 lambda *x: answers[x][1], rows=rows)
    return len(REQUIREMENTS), total, calls


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("forge", type=Path)
    parser.add_argument("classpath")
    parser.add_argument("image", type=Path)
    args = parser.parse_args()
    command = ["java", "-Xmx128m", "-cp", args.classpath, "probe.CatalogueProbeKt"]
    print("Windows isolated plans, rows, calls:",
          *run(args.forge, command, lambda order: checked_plan.broker(args.image, order)), flush=True)
