"""R22. При исправлении сроков сохраняем только состояния, не затронутые правкой."""
from collections import Counter

from construction.research.one_front import Frontier, validate


class Revisions:
    """Один набор входных данных за раз. Каждый запрос передаёт актуальный снимок."""

    def __init__(self):
        self._front = None
        self.cost = Counter()

    def choose(self, rules, questions, deadlines, reference, *, mark, cap, target=None):
        self.cost["requests"] += 1
        rules, questions = tuple(rules), tuple(questions)
        current = self._front
        if (current is None or rules != current.rules or questions != current.questions
                or mark != current.mark or cap != current.cap):
            # Иная нумерация, другие развилки или смысл оценок — полная замена.
            current = Frontier(rules, questions, deadlines, reference, mark=mark, cap=cap)
            self._front = current
            self.cost["rebuilds"] += 1
        else:
            validate(rules, questions, deadlines, reference, mark, cap)
            due = tuple(deadlines[r] for r in rules)
            old = tuple(reference[r] for r in rules)
            changed = 0
            for i, d in enumerate(due):
                if d != current._deadlines[i] or old[i] != current._reference[i]:
                    changed |= 1 << i
            if changed:
                self.cost["corrections"] += 1
                self.cost["inspected"] += len(current._cache)
                drop = [key for key in current._cache if key[0] & changed]
                self.cost["dropped"] += len(drop)
                for key in drop:
                    del current._cache[key]
                current._compute(due, old)
            else:
                self.cost["unchanged"] += 1
        self.cost["peak_states"] = max(self.cost["peak_states"], len(current._cache))
        try:
            return current.select(target)
        finally:
            # В итог входят и неудачные попытки. Внутренние счётчики обнуляем.
            self.cost.update(current.cost)
            current.cost.clear()
