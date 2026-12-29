"""R33. Сохранять расчёты и отзывать право принимать устаревшие свидетельства."""
from collections import Counter
from dataclasses import dataclass

from construction.research import catalogue_dialogue as cd
from construction.research.edited_probes import step


@dataclass(frozen=True)
class Request:
    task: str
    catalogue: int
    edition: int
    points: tuple


@dataclass(frozen=True)
class Response:
    request: Request
    origins: frozenset
    rows: tuple


def known(roots):
    return (type(roots) is frozenset and bool(roots)
            and all(type(root) is str and root.strip() for root in roots))


class Review:
    """Один процесс. Не заменяет аутентификацию и проверку происхождения данных."""

    def __init__(self):
        self._scope = None
        self._state = None
        self._pending = None
        self.edition = 0
        self.catalogue = 0
        self.cost = Counter()

    def cancel(self):
        self._pending = self._scope = self._state = None
        self.edition += 1

    def revise(self, task, case, goal, origins, *, catalogue=1, codes=cd.BASE):
        """Выданные раньше запросы теряют силу даже при отказе новой редакции."""
        self.edition += 1
        self._pending = None
        previous = self._state
        self._state = None
        if (type(task) is not str or not task.strip() or type(catalogue) is not int
                or catalogue < 1 or catalogue < self.catalogue):
            raise ValueError("Неверная задача или редакция каталога")
        self.catalogue = catalogue
        if codes != cd.BASE or type(codes) is not tuple:
            raise ValueError("Для другого набора формул нужно отдельное подтверждение")
        if not known(origins):
            raise ValueError("Неизвестны источники исходных данных")
        if (type(case) is not cd.Case or type(case.axes) is not tuple or type(case.rows) is not tuple
                or any(type(r) is not tuple or len(r) != 2 or type(r[0]) is not tuple for r in case.rows)
                or type(goal) is not tuple or len(goal) != 2 or type(goal[0]) is not tuple):
            raise ValueError("Нужен неизменяемый снимок")
        scope = task, catalogue, codes, origins
        if scope != self._scope:
            previous = None
            self.cost["resets"] += 1
        self._scope = scope
        self._state, reason = step(case, goal, self.cost, previous)
        proposal = self._state.result
        if proposal.status != "planned":
            return None, reason
        ticket = Request(task, catalogue, self.edition, tuple(x for x, _ in proposal.retained))
        self._pending = ticket
        return ticket, reason

    def judge(self, evidence):
        if self._pending is None:
            return "inactive"
        if type(evidence) is not Response:
            return "missing" if evidence is None else "invalid"
        # Одного равенства полей мало. В другом сеансе номера могут совпасть.
        if evidence.request is not self._pending:
            return "stale"
        # Одна попытка на запрос. Повтор требует новой редакции даже после ошибки.
        self._pending = None
        if not known(evidence.origins):
            return "unknown"
        if not evidence.origins.isdisjoint(self._scope[-1]):
            return "shared"
        rows = evidence.rows
        if rows is None:
            return "missing"
        if type(rows) is not tuple:
            return "invalid"
        expected = self._state.result.retained
        if len(rows) != len(expected):
            return "missing" if len(rows) < len(expected) else "invalid"
        for row, (x, y) in zip(rows, expected, strict=True):
            if type(row) is not tuple or len(row) != 2:
                return "invalid"
            point, value = row
            if (type(point) is not tuple or len(point) != 3 or any(type(v) is not int for v in point)
                    or point != x or type(value) is not int or not -(2**31) <= value < 2**31):
                return "invalid"
            if value != y:
                return "refuted"
        return "confirmed"
