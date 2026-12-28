"""R01. Решение о доступе к биту порядка принимается один раз на задачу."""
from construction.observations import Observer


def profile(live):
    return len(live), len({group.piece[0] for group in live})


class Gate:
    """До первого вопроса видны только живые группы. Контроль остаётся в process."""

    def __init__(self, p06, permits):
        self.p06 = p06
        self.permits = permits
        self.shape = self.delegate = None
        self.allow_order = False

    def propose(self, live, n, costs):
        if self.delegate is None:
            self.shape = profile(live)
            self.allow_order = self.permits(self.shape)
            self.delegate = Observer(self.p06, allow_order=self.allow_order)
            costs["profile_groups"] = len(live)
        return self.delegate.propose(live, n, costs)
