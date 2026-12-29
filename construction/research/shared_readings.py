"""R08. Общий бюджет. Вход планировщика — число пропусков и доли голосов."""
from dataclasses import dataclass
from fractions import Fraction


@dataclass(frozen=True)
class Job:
    blanks: int
    support: tuple  # От самой слабой подсказки к наиболее сильной.

    @property
    def size(self):
        return self.blanks + len(self.support)


def bucket(vote):
    if vote <= Fraction(1, 2):
        return 0
    if vote <= Fraction(2, 3):
        return 1
    if vote <= Fraction(4, 5):
        return 2
    return 3 if vote < 1 else 4


def utilities(job, rates):
    """Пока есть пропуск, совпадение невозможно. Затем оцениваем оставшиеся знаки."""
    cumulative = Fraction(1)
    scale = 10 ** 9
    scores = [0] * job.size + [scale]
    for i in reversed(range(len(job.support))):
        cumulative *= rates[bucket(job.support[i])]
        scores[job.blanks + i] = round(cumulative * scale)
    return tuple(scores)


def shortest(jobs, budget):
    """Контроль без оценок вероятности. Завершаем короткие функции по очереди."""
    counts = [0] * len(jobs)
    for i in sorted(range(len(jobs)), key=lambda i: jobs[i].size):
        counts[i] = min(jobs[i].size, budget)
        budget -= counts[i]
    if budget:
        raise ValueError("Недостаточно мест")
    return tuple(counts)


def optimize(values, initial, floors):
    """Один вариант числа чтений на функцию. При равенстве меньше отклонений от базы."""
    if len(initial) != len(values) or len(floors) != len(values):
        raise ValueError("Размеры не совпали")
    budget = sum(initial)
    free = budget - sum(floors)
    weight = 2 * budget + 1
    best, trace, work = [0], [], 0
    for scores, keep, floor in zip(values, initial, floors, strict=True):
        if not 0 <= floor <= keep < len(scores):
            raise ValueError("Недопустимый нижний предел")
        width = min(len(scores) - 1 - floor, free)
        size = min(len(best) + width, free + 1)
        now = [None] * size
        moves = [0] * size
        for extra in range(width + 1):
            count = floor + extra
            gain = scores[count] * weight - abs(count - keep)
            stop = min(len(best), size - extra)
            work += stop
            for prev in range(stop):
                pos = prev + extra
                score = best[prev] + gain
                if now[pos] is None or score > now[pos]:
                    now[pos] = score
                    moves[pos] = extra
        trace.append(moves)
        best = now
    counts = list(floors)
    for i in reversed(range(len(counts))):
        used = trace[i][free]
        counts[i] += used
        free -= used
    if free or sum(counts) != budget:
        raise RuntimeError("Нарушен бюджет")
    return tuple(counts), work


def allocate(jobs, rates, limits=(1, 2, 3)):
    values = tuple(utilities(job, rates) for job in jobs)
    plans = {}
    for limit in limits:
        initial = tuple(min(limit, job.size) for job in jobs)
        # При избытке пропусков исходный лимит заведомо не даёт целую функцию.
        floors = tuple(0 if job.blanks > limit else k for job, k in zip(jobs, initial, strict=True))
        plans[limit] = {
            "weak": (initial, 0),
            "short": (shortest(jobs, sum(initial)), 0),
            "pooled": optimize(values, initial, (0,) * len(jobs)),
            "protected": optimize(values, initial, floors),
        }
    return plans
