"""Одна условная поправка к результату. Лабораторный контур, без выдачи в приложение."""
from dataclasses import dataclass
from functools import lru_cache
from itertools import combinations, permutations
import re

from construction import engine

STEP = 9
MAX_CHANGE = STEP // 2


def mentions(text):
    """До восьми целых чисел из открытого условия. Это только порядок проб."""
    numbers = {}
    for token in re.finditer(r"(?<![\w+−-])(?<!\d[.,])[+−-]?[0-9]{1,3}(?!\w|[.,]\d)", text):
        k = int(token.group().replace("−", "-"))
        if abs(k) <= 100:
            numbers[k] = None
            if len(numbers) == 8:
                break
    return tuple(numbers)


@dataclass(frozen=True)
class Archive:
    """Метка должна обозначать и задачу, и редакцию спецификации."""
    revision: str
    rows: dict


@dataclass(frozen=True)
class Guard:
    kind: str
    i: int
    other: int

    def applies(self, x):
        a, b = x[self.i], self.other
        if self.kind == "value":
            return a == b
        if self.kind == "threshold":
            return a >= b
        if self.kind == "equal":
            return a == x[b]
        if self.kind == "order":
            return a > x[b]
        raise ValueError("Неизвестный вид условия")

    def expression(self):
        names = "abcd"
        op = {"value": "==", "threshold": ">=", "equal": "==", "order": ">"}[self.kind]
        right = names[self.other] if self.kind in ("equal", "order") else str(self.other)
        return f"{names[self.i]} {op} {right}"


def conditions(n, limit):
    # None означает отсутствие поправки. На этом отрезке >= limit совпадает
    # с == limit, а >= -limit не имеет отрицательной ветви.
    yield None
    for i in range(n):
        for k in range(-limit, limit + 1):
            yield Guard("value", i, k)
        for k in range(-limit + 1, limit):
            yield Guard("threshold", i, k)
    for i, j in combinations(range(n), 2):
        yield Guard("equal", i, j)
    for i, j in permutations(range(n), 2):
        yield Guard("order", i, j)


def offers(n, limit, hints, live):
    """Проверяем общие границы, затем работаем с остатком версий."""
    yield (limit,) * n
    yield (0,) * n
    yield tuple(range(1, n + 1))
    yield tuple(range(n, 0, -1))
    if None in live:
        # Пока обычная формула ещё возможна, исследуем числа из условия.
        # Одно чтение может проверить одно и то же число на всех входах.
        for k in hints:
            yield (k,) * n
        return

    # Оба края различают входы порога и порядок двух величин.
    for bit in range((n - 1).bit_length()):
        yield tuple(limit if (i >> bit) & 1 else -limit for i in range(n))
    # Сужаем коридор каждого возможного порога одновременно.
    cuts = [[] for _ in range(n)]
    for guard in live:
        if guard.kind == "threshold":
            cuts[guard.i].append(guard.other)
    yield tuple(sorted(c)[(len(c) - 1) // 2] if c else 0 for c in cuts)
    for i in range(n):
        for k in (limit, -limit):
            yield tuple(k if i == j else -k for j in range(n))
    # После ненулевого отклонения на каждом входе осталось не более
    # одного точного значения. Меняем только один аргумент.
    for i, k in sorted((g.i, g.other) for g in live if g.kind == "value"):
        for v in (-limit, limit):
            yield tuple(k if j == i else v for j in range(n))


@lru_cache(maxsize=256)
def profiles(rows):
    # Верифицированный снимок загружен через study.load_forge.
    from task_scale import Scale
    return Scale(rows, "profile")


def curious(rows, remaining):
    """Планировщик Кузницы работает с шестью двоичными прогнозами.
    Совпадение на этом окне не склеивает исходные условия."""
    from task_review import next_question
    model = profiles(frozenset(rows))
    return next_question(model, model.root, (False,) * 6, remaining)


def emit(forge, tree, n, guard, change):
    """В шаблон попадают только условие из каталога, малое целое и штатная формула."""
    files = forge.launchers(n)
    names = "abcd"[:n]
    params = ", ".join(names)
    condition = guard.expression()
    adjust = f"{'+' if change > 0 else '-'} {abs(change)}"
    for lang in forge.LANGUAGES:
        group = forge.sources(tree, n, lang)
        if lang == "python":
            name = "calculation.py"
            args = ", ".join(f"{v}: int" for v in names)
            group[name] = group[name].replace("def calculate(", "def base_value(", 1) + (
                f"\ndef calculate({args}) -> int:\n"
                f"    base = base_value({params})\n"
                f"    return base {adjust} if {condition} else base\n")
        else:
            name = "Calculation.kt"
            args = ", ".join(f"{v}: Int" for v in names)
            group[name] = group[name].replace("fun calculate(", "private fun baseValue(", 1) + (
                f"\nfun calculate({args}): Int {{\n"
                f"    val base = baseValue({params})\n"
                f"    return if ({condition}) base {adjust} else base\n}}\n")
        for path, code in group.items():
            files[lang + "/" + path] = code
    return files


class Workshop:
    def __init__(self, forge, n):
        self.forge, self.n = forge, n
        self.trees = engine.catalogue(forge, n)
        if any(engine.bound(t, forge.LIMIT) + MAX_CHANGE > 2**31 - 1 for t in self.trees):
            raise ValueError("Возможное переполнение")
        self.pair = engine.prepare_pair(forge, n, self.trees, magnitudes=range(STEP, forge.LIMIT + 1, STEP))
        self.domain = frozenset(conditions(n, forge.LIMIT))
        self.forecasts = 0

        @lru_cache(maxsize=512)
        def hits(x):
            self.forecasts += len(self.domain) - 1
            return frozenset(g for g in self.domain if g and g.applies(x))
        self.hits = hits
        self.formula_forecasts = 0

        @lru_cache(maxsize=32)
        def nearby(x):
            # Полный столбец для повторяющихся первых примеров.
            if x in self.pair.predicted:
                return self.pair.predicted[x]
            self.formula_forecasts += len(self.trees)
            return {t: forge.value(t, x) for t in self.trees}
        self.nearby = nearby

    def propose(self, live, used, hints, remaining, policy):
        rows, columns = [], []
        for x in offers(self.n, self.forge.LIMIT, hints, live):
            if x in used or x in rows:
                continue
            on = self.hits(x) & live
            if on and len(on) < len(live) and on not in columns:
                if policy == "queue":
                    return x
                rows.append(x)
                columns.append(on)
                if len(rows) == 6:
                    break
        if len(rows) < 2:
            return rows[0] if rows else None
        sizes = [max(len(c), len(live) - len(c)) for c in columns]
        # После исключения сравнений двух входов число оставшихся
        # порогов важнее числа разных профилей на коротком окне.
        scalar = all(g is None or g.kind in ("threshold", "value") for g in live)
        if policy == "coverage" or (policy == "hybrid" and scalar):
            i = sizes.index(min(sizes))
        else:
            signatures = {tuple(g in c for c in columns) + (False,) * (6 - len(rows)) for g in live}
            i = curious(signatures, remaining)
        return rows[i]

    def recover_base(self, observations, obtain):
        # На кратных STEP любая базовая формула кратна STEP. Соседние
        # результаты не могут перекрываться при поправке от -4 до +4.
        opening, = observations
        actual = observations[opening]
        initial = self.nearby(opening)
        trees = tuple(t for t in self.trees if abs(actual - initial[t]) <= MAX_CHANGE)
        for x in self.pair.inputs:
            if len(trees) <= 1:
                break
            if x not in observations:
                stop = obtain(x)
                if stop:
                    return stop
            y = observations[x]
            expected = self.pair.predicted[x]
            trees = tuple(t for t in trees if abs(y - expected[t]) <= MAX_CHANGE)
            if len(trees) <= 1:
                break
        if len(trees) != 1:
            return "conflict"
        return trees[0]

    def build(self, first, ask, control, *, budget=12, hints=(), exact_values=None,
              policy="hybrid", archive=None, revision=None):
        """Первый пример, до 12 новых запросов и три отдельных проверки.
        Необязательный архив уже посчитанных (k,...,k) учитывается отдельно.
        Контроль не участвует в выборе вопроса и не подсказывает ответ."""
        f = self.forge
        if (type(budget) is not int or not 0 <= budget <= 12 or
                policy not in ("queue", "curious", "coverage", "hybrid") or hints is None or
                any(len(values) > 8 or any(type(k) is not int or abs(k) > f.LIMIT for k in values)
                    for values in (hints, exact_values) if values is not None)):
            raise ValueError("Неверные настройки опыта")
        previous = {}
        if archive is not None:
            if not isinstance(archive, Archive):
                raise ValueError("Архиву нужна метка задачи и редакции")
            if type(revision) is str and revision.strip() and archive.revision == revision:
                previous = archive.rows
                if type(previous) is not dict or any(type(k) is not int or abs(k) > f.LIMIT
                                                     or not f.int32(v) for k, v in previous.items()):
                    raise ValueError("Неверные записи прошлых расчётов")
                previous = previous.copy()
        observations, questions, reused = {}, [], []
        overlap = 0
        live = self.domain
        if exact_values is not None:
            # Только явный контракт ограничивает одиночные исключения.
            # Отсутствие цифр в тексте задачи этого права не даёт.
            live = frozenset(g for g in live if g is None or g.kind != "value" or g.other in exact_values)
            hints = exact_values
        base = None
        change = 0

        def finish(status, **extra):
            return dict(status=status, questions=questions, remaining=len(live), reused=reused,
                        overlap=overlap, **extra)

        def record(x, y):
            if not f.valid_args(list(x), self.n) or not f.int32(y) or tuple(x) in observations:
                raise ValueError("Неверный или повторный пример")
            observations[tuple(x)] = y

        def request(x):
            questions.append(x)
            y = ask(x)
            if y is None:
                return False
            record(x, y)
            return True

        def narrow(x, y, *, diagonal=False):
            nonlocal live, change
            predicted = f.value(base, x)
            if not f.fits(base, x, predicted):
                raise ValueError("Разошлись доски")
            diff = y - predicted
            if abs(diff) > MAX_CHANGE or (diff and change and diff != change):
                return False
            # В архиве здесь возможны только одиночные равенства. Для
            # (k,...,k) сразу знаем их индексы без прогноза всего каталога.
            on = ({Guard("value", i, x[0]) for i in range(self.n)}
                  if diagonal else self.hits(x))
            if diff:
                change = diff
                live = live & on
            else:
                live = live - on
            return bool(live)

        def obtain(x):
            if len(questions) == budget:
                return "limit"
            if not request(x):
                return "unanswered"
            return None

        record(*first)
        base = self.recover_base(observations, obtain)
        if isinstance(base, str):
            return finish(base)
        if not all(narrow(x, y) for x, y in observations.items()):
            return finish("conflict")

        while len(live) > 1:
            left = budget - len(questions)
            x = self.propose(live, observations, hints, left, policy) if left else None
            if x is None and previous and None in live and all(
                    g is None or g.kind == "value" for g in live):
                # Остались только одиночные исключения. На диагонали
                # один старый ответ проверяет значение сразу во всех позициях.
                for row, y in observations.items():
                    if len(set(row)) == 1 and row[0] in previous:
                        overlap += 1
                        if previous[row[0]] != y:
                            return finish("conflict")
                for k in sorted({g.other for g in live if g and g.other in previous}):
                    row = (k,) * self.n
                    reused.append(k)
                    record(row, previous[k])
                    if not narrow(row, previous[k], diagonal=True):
                        return finish("conflict")
                    if change:
                        break
                if len(live) == 1:
                    break
                if change:
                    continue
            if x is None:
                return finish("gap" if left else "limit")
            if not request(x):
                return finish("unanswered")
            if not narrow(x, observations[x]):
                return finish("conflict")

        guard, = live
        rows = control(guard, tuple(observations))
        if len(rows) != 3:
            raise ValueError("Нужны три отдельные проверки")
        sides = set()
        for x, y in rows:
            record(x, y)
            active = guard is not None and guard.applies(x)
            sides.add(active)
            expected = y - (change if active else 0)
            if not f.fits(base, x, expected) or f.value(base, x) != expected:
                return finish("veto")
        if guard and len(sides) != 2:
            raise ValueError("Для контроля нужны обе ветви")
        if guard is None:
            files = f.launchers(self.n)
            for lang in f.LANGUAGES:
                for path, code in f.sources(base, self.n, lang).items():
                    files[lang + "/" + path] = code
        else:
            files = emit(f, base, self.n, guard, change)
        return finish("candidate", tree=base, guard=guard, change=change, files=files)
