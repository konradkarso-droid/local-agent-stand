"""R04. Автономное восстановление одного блока, без прежних исходников."""
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import sys

FILES = ("Feedback.kt", "feedback_runtime.py")
PINS = {
    "exact": ("1de8d81b921db66d6f78a98f73023e5f26e259598001a8e789e4c11ef765d46c",
              "eb02596ab6790df0ed341aed11b27f0d1456a6b4232a2a8c1224c8d00cf2130b"),
    "behavior": ("d4928ba3bd13e18503a9cf7564eddd168a0ae6eee14d5a7843186f1811d874a3",
                 "573bbbed52f1b68f1ff287d07e59f3104bd8859917a90e363966bd35a9d3a3b4"),
}


def fits(bits, facts):
    left, right, both, replace, stable_one, total, retry_cycle, take_stable = bits
    for i, j, k, m, d, previous, expected in facts["change"]:
        enabled = (all if both else any)((i >= k if left else i > k, j >= m if right else j > m))
        if (d if enabled else 0) - (previous if replace else 0) != expected:
            return False
    for period, state, status, value in facts["report"]:
        stable = period == (1 if stable_one else 2)
        if ("stable" if stable else "cycle") != status:
            return False
        if ((sum(state) if total else state[0]) if stable else None) != value:
            return False
    for first, second, accepted in facts["retry"]:
        retry = first == ("cycle" if retry_cycle else "limit")
        if (retry and second == ("stable" if take_stable else "cycle")) is not accepted:
            return False
    return True


def infer(facts):
    matches = [bits for bits in product((False, True), repeat=8) if fits(bits, facts)]
    if len(matches) != 1:
        raise ValueError(f"Допустимых решений: {len(matches)}")
    return matches[0]


def fragments(bits, alternate):
    left, right, both, replace, stable_one, total, retry_cycle, take_stable = bits
    period = 1 if stable_one else 2
    first = "cycle" if retry_cycle else "limit"
    second = "stable" if take_stable else "cycle"

    def test(a, b, inclusive):
        eq = "=" if inclusive else ""
        return f"{b} <{eq} {a}" if alternate else f"{a} >{eq} {b}"

    def update(slot, now, old):
        if not replace:
            return f"{slot} += {now}"
        if alternate:
            return f"{slot} = {slot} - {old} + {now}"
        return f"{slot} += {now} - {old}"

    a, b = test("current[r.i]", "r.k", left), test("current[r.j]", "r.m", right)
    c, d = test("source[i]", "k", left), test("source[j]", "m", right)
    ksum = "current.sum()" if total else "current[0]"
    psum = "sum(self.states[-1])" if total else "self.states[-1][0]"
    check = f"period != {period}" if alternate else f"period == {period}"
    yes, no = ('"cycle"', '"stable"') if alternate else ('"stable"', '"cycle"')
    kotlin = (
        f'val amount = if ({a} {"&&" if both else "||"} {b}) r.delta else 0\n'
        f'            {update("next[r.target]", "amount", "applied[index]")}\n'
        '            applied[index] = amount',
        f'status = if ({check}) {yes} else {no}',
        f'val value = if (status == "stable") {ksum}.toString() else "-"',
        f'if (first.status != "{first}" || snapshot.isEmpty()) return report',
        f'if (next.status != "{second}") return report',
    )
    python = (
        f'return {psum} if self.status == "stable" else None',
        f'new = d if {c} {"and" if both else "or"} {d} else 0\n'
        f'            {update("next_values[t]", "new", "previous[e]")}\n'
        '            previous[e] = new',
        f'return Run({yes} if {check} else {no}, tuple(states), period, evaluations, visits, lookups)',
        f'if first.status == "{first}" and snapshot:',
        f'if second is not None and second.status == "{second}":',
    )
    return kotlin, python


def restore(root, profile):
    facts = json.loads((root / "feedback_cases.json").read_bytes())
    pieces = fragments(infer(facts), profile == "behavior")
    result = []
    for name, blocks, expected in zip(FILES, pieces, PINS[profile], strict=True):
        body = (root / (name + ".part")).read_bytes()
        for i, text in enumerate(blocks):
            marker = f"@{i}@".encode()
            if body.count(marker) != 1:
                raise ValueError("Повреждён шаблон")
            body = body.replace(marker, text.encode())
        if sha256(body).hexdigest() != expected:
            raise ValueError("Не подтверждена редакция")
        result.append(body)
    return result


if __name__ == "__main__":
    bodies = restore(Path.cwd(), sys.argv[1])
    for name, body in zip(FILES, bodies, strict=True):
        with open(name, "xb") as target:
            target.write(body)
