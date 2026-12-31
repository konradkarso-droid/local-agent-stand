"""Одна и та же складская фраза для проектировщика, R44 и последовательной проверки."""
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import json
import subprocess
import sys

if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from construction.research import r41, r42


@dataclass(frozen=True)
class Pair:
    group: str
    phrase: str
    initial: int
    # В корпусе операция и число известны измерителю до составления фразы.
    actions: tuple

    def states(self):
        items = [1] * self.initial
        for role, n in self.actions:
            refused = False
            if role == 'IN':
                items.extend([1] * n)
            elif n > len(items):
                refused = True
            else:
                for _ in range(n):
                    items.pop()
            if role == 'REFUSAL' and not refused or role == 'OUT' and refused:
                raise ValueError('Противоречивое условие в положительной паре')
            yield len(items), 'refused' if refused else 'ok'

    def texts(self):
        right = list(self.states())[-1][0]
        # При раннем отказе вторая половина проверяет именно перестановку.
        if self.group == 'early':
            wrong = self.initial + self.actions[1][1] - self.actions[0][1]
        else:
            wrong = right + 1
        assert right != wrong
        return [self.phrase.replace('@', str(v)) for v in (right, wrong)]


def panel():
    for k in range(8):
        b, i = 101 + 7*k, 47 + 3*k
        q = b + k + 1
        add = ('IN', i)
        request = ('REQUEST', q)
        issue = ('OUT', b)
        yield Pair('early', f'в начале {b} шт, попытались списать {q} шт, поступило {i} шт, итог @ шт',
                   b, (request, add))
        yield Pair('late', f'в начале {b} шт, поступило {i} шт, попытались списать {q} шт, итог @ шт',
                   b, (add, request))
        yield Pair('refusal', f'было {b}, отказ в списании {q}, затем привезли {i}, осталось @',
                   b, (('REFUSAL', q), add))
        yield Pair('equal', f'начальный остаток {b}, выдали {b}, получили {i}, остаток @',
                   b, (issue, add))
        yield Pair('equal', f'пришло {i} кг, было {b} кг, списали {b+i} кг, осталось @ кг',
                   b, (add, ('OUT', b+i)))
        yield Pair('zero', f'изначально 0, попытка списать {q}, поступило {i}, итог @',
                   0, (request, add))
        yield Pair('zero', f'было {b}, списали 0, поступило {i}, остаток @',
                   b, (('OUT', 0), add))
        yield Pair('word', f'было {b}, отпустили двадцать три, на склад поступило {i}, итог @',
                   b, (('OUT', 23), add))
        yield Pair('chain', f'было {b}, выдали {b}, затем привезли {i}, затем списали {k}, итог @',
                   b, (issue, add, ('OUT', k)))
        yield Pair('chain', f'было {b}, попытались списать {q}, пришло {i}, затем списали {k}, остаток @', b, (request, add, ('OUT', k)))
        yield Pair('chain', f'было {b}, пришло {i}, потом пришло {i}, списали {b}, осталось @',
                   b, (add, add, issue))
        yield Pair('chain', f'было {b}, списали {b}, потом попытались списать 1, поступило {i}, затем выдали {i}, итог @',
                   b, (issue, ('REQUEST', 1), add, ('OUT', i)))


def controls():
    for b in (12, 39, 78, 162):
        yield f'было {b}, списали {b+1}, пришло 7, осталось 6'
        yield f'было {b}, списали {b+1}, пришло 7, осталось {b+7}'
        yield f'было {b}, отказ в списании {b}, поступило 7, итог {b+7}'
        yield f'было {b}, пришло 7, потом отказ в списании 3, итог {b+7}'
        yield f'было {b}, пришло 7, пришло 7, списали 3, итог {b+11}'
        yield f'было {b} шт, списали 3 кг, поступило 7 шт, итог {b+4} шт'
        yield f'было {b}, выдали 3, поступило 7, остаток {b+4} или {b+5}'
        yield f'было {b}, не выдали 3, поступило 7, итог {b+4}'
        yield f'было {b}, пришло 7, раньше списали 3, итог {b+4}'
        yield f'было {b}, списали 3 4, поступило 7, итог {b+4}'
        yield f'было {b}, выдали 3, потом поступило 7, осталось {b+4} руб'
        yield f'было {b}, затем поступило 7, затем отмена списания 3, итог {b+4}'


def legacy():
    for cases in (r41.cases(), r41.edges(), r42.cases(), r42.transfer()):
        for c in cases.values():
            if len(c.turns) != 2 or c.turns[0] not in (r41.GOAL, r42.STOCK):
                continue
            if c.expected in ('accept', 'conflict', 'missing', 'incomplete', 'clarify'):
                yield c.turns[1], c.expected if c.expected in ('accept', 'conflict') else 'clarify'


def score(pair, answers, counts):
    first, second = answers
    right = list(pair.states())[-1][0]
    counts['pairs'] += 1
    counts['lost'] += first[0] != 'accept'
    counts['false'] += second[0] == 'accept'
    counts['ok'] += first[0] == 'accept' and second[:2] == ['conflict', str(right)]
    counts['questions'] += sum(a[0] == 'clarify' for a in answers)


def check_trace(pair, answers, ledger):
    log = ledger()
    log.begin(pair.initial)
    expected = [f'START:{pair.initial}']
    for k, ((role, n), (value, status)) in enumerate(zip(pair.actions, pair.states(), strict=True)):
        log.change(log.task, k, '+' if role == 'IN' else '-', n)
        if log.nodes[-1][:2] != (value, status):
            raise ValueError((pair, log.nodes[-1]))
        expected.append(f'{role}:{n}:{value}:{status}')
    if answers[0][2:] != answers[1][2:]:
        return 'changed'
    if answers[0][2:] != ['/'.join(expected)]:
        return 'absent' if answers[0][0] == 'clarify' else 'mismatch'
    return 'same'


def run(cp, old, ledger):
    pairs, negative, history = list(panel()), list(controls()), list(legacy())
    texts = [s for p in pairs for s in p.texts()] + negative + [s for s, _ in history]
    proc = subprocess.run(['java', '-cp', cp, 'com.uroboros.will.forge.Stock49Kt'],
                          input='\n'.join(texts)+'\n', text=True, capture_output=True,
                          check=True, timeout=90)
    scores = {k: Counter() for k in ('core', 'r44', 'ordered')}
    columns = {k: [] for k in scores}
    for t, line in zip(texts, proc.stdout.splitlines(), strict=True):
        base, candidate = line.split('\t')
        a = old('S', t)
        columns['r44'].append([a.verdict, str(a.value)] if a else ['clarify'])
        columns['core'].append(base.split())
        columns['ordered'].append(candidate.split())
    result = {}
    for name, rows in columns.items():
        c = scores[name]
        groups, traces, errors = {}, Counter(), []
        for j, p in enumerate(pairs):
            answers = rows[2*j:2*j+2]
            score(p, answers, c)
            score(p, answers, groups.setdefault(p.group, Counter()))
            if name == 'ordered':
                traces[check_trace(p, answers, ledger)] += 1
            if answers[0][0] != 'accept' or answers[1][:2] != ['conflict', str(list(p.states())[-1][0])]:
                errors.append(p.phrase)
        for t, a in zip(negative, rows[len(pairs)*2:][:len(negative)], strict=True):
            c['controls'] += 1
            c['open'] += a[0] == 'clarify'
            c['false_controls'] += a[0] == 'accept'
            if a[0] != 'clarify':
                errors.append(t)
        for (t, wanted), a in zip(history, rows[-len(history):], strict=True):
            c['legacy'] += 1
            c['legacy_ok'] += a[0] == wanted
            c['legacy_lost'] += wanted == 'accept' and a[0] != wanted
            c['legacy_false'] += wanted != 'accept' and a[0] == 'accept'
            if a[0] != wanted:
                errors.append(t)
        result[name] = dict(counts=c, groups=groups, traces=traces, examples=errors[:4])
    return result


if __name__ == '__main__':
    cp, reader, journal = sys.argv[1:]
    for folder, filename, checksum in (
        (reader, 'r44.py', '1a3b29b6de24f2159467bf40f85149f715ba50ac4667d2edeaf8503342670745'),
        (journal, 'r45.py', '98314345ecd84b71ca5003d9b7b5867076944eeb5b6670a29aafc2b9b8ebbc34'),
    ):
        if sha256((Path(folder) / filename).read_bytes()).hexdigest() != checksum:
            raise ValueError(filename)
        sys.path.insert(0, folder)
    from r44 import read
    from r45 import Ledger
    print(json.dumps(run(cp, read, Ledger), ensure_ascii=False, indent=2))
