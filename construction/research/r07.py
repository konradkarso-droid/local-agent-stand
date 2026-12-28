"""R07. Калибровка только на обучающем дереве. Оценка после фиксации очередей."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from construction.research import first_board as fb, r06
from construction.research.comparison_boards import Boards

TRAINING = "4d244aa9ff7fc7bf9c35e2700e6ec5140dd2fe7ad4bc6ee45435724f76271744"
FOLDS = 5
LIMITS = (1, 2, 3)


def training(root):
    digest = sha256()
    groups = []
    position = 0
    for _, paths in r06.stages(root):
        group = []
        for path in paths:
            raw = path.read_bytes()
            digest.update(path.relative_to(root).as_posix().encode() + b"\0" + sha256(raw).digest())
            group.append((position % FOLDS, tuple(r06.units(raw))))
            position += 1
        groups.append(group)
    if digest.hexdigest() != TRAINING:
        raise ValueError("Для R07 нужен исходный обучающий набор cad7610")
    return groups


def learn(groups, held=None):
    boards = Boards()
    for group in groups:
        boards.extend(u for fold, batch in group if fold != held for u in batch)
    return boards


def wrong(plan, answers):
    return {h.index for h in plan.hints if h.prediction != answers[plan.chosen[h.index]]}


def review(plan, errors, start, limit):
    """Два отдельных опыта. В первом проверяются подсказки, во втором сначала пропуски."""
    blanks = len(plan.chosen) - len(plan.hints)
    queue = plan.queues[start]
    caught = errors.intersection(queue[:limit])
    exact = blanks <= limit and errors.issubset(queue[:limit - blanks])
    return caught, exact


def calibrate(groups):
    scores = {rule: Counter() for rule in fb.CANDIDATES}
    costs = Counter()
    seen = set()
    for fold in range(FOLDS):
        boards = learn(groups, fold)
        held = [u for group in groups for i, batch in group if i == fold for u in batch]
        if {u.shape for u in held} & (boards.positive.shapes | seen):
            raise ValueError("Одна форма попала в разные части калибровки")
        seen.update(u.shape for u in held)
        plans = [fb.prepare(boards, u.sites) for u in held]
        for plan, unit in zip(plans, held, strict=True):
            costs.update(plan.costs)
            costs.update(functions=1, different=int(plan.level is not None),
                         gaps=len(plan.chosen), hints=len(plan.hints))
            errors = wrong(plan, unit.answers)
            for rule, score in scores.items():
                policy = plan.first(rule)
                found, exact = review(plan, errors, policy, 2)
                score.update(exact=int(exact), caught=len(found), risk_start=int(policy == fb.RISKS))
    # При равенстве двух показателей выигрывает первое правило списка.
    # Оба постоянных старта стоят перед всеми порогами.
    best = max(scores, key=lambda rule: (scores[rule]["exact"], scores[rule]["caught"]))
    return best, scores, costs


# Основной выбор калибровки и отдельная проверка действующего переключателя.
WINNER = fb.Rule(0, fb.EXAMPLES)
SWITCH = fb.Rule(5, fb.EXAMPLES)
AUTO = "auto"


def challenger(scores, costs):
    """Второй опыт. Обе очереди должны использоваться хотя бы в 10% разных случаев."""
    n = costs["different"]
    active = [r for r, s in scores.items() if r.half_steps
              and 10 * min(s["risk_start"], n - s["risk_start"]) >= n]
    return max(active, key=lambda rule: (scores[rule]["exact"], scores[rule]["caught"]))


def freeze(boards, units, novel=False):
    """Решения для всего набора фиксируются раньше отбора точных копий по ответам."""
    result = []
    for unit in units:
        plan = fb.prepare(boards, unit.sites, novel=novel)
        result.append((unit, plan, plan.first(SWITCH)))
    return result


def compare(prepared):
    costs = Counter(choice_lookups=0, filter_lookups=0, switched=0, different=0, exact0=0)
    rows = {k: dict(checks=0, reads=0, caught=Counter(), exact=Counter(),
                    changes={p: Counter() for p in fb.FIXED}) for k in LIMITS}
    seen = set()
    examples = {}
    raw = Counter()
    for unit, plan, auto in prepared:
        raw.update(plan.costs)
        identity = unit.shape, unit.answers
        if identity in seen:
            continue
        seen.add(identity)
        costs.update(plan.costs)
        if not plan.chosen:
            continue
        errors = wrong(plan, unit.answers)
        blanks = len(plan.chosen) - len(plan.hints)
        costs.update(functions=1, gaps=len(plan.chosen), hints=len(plan.hints), errors=len(errors),
                     blanks=blanks, exact0=int(not errors and not blanks),
                     different=int(plan.level is not None), switched=int(auto == fb.RISKS))
        for limit, row in rows.items():
            row["checks"] += min(limit, len(plan.hints))
            row["reads"] += min(limit, len(plan.chosen))
            results = {p: review(plan, errors, p, limit) for p in fb.FIXED}
            results[AUTO] = results[auto]
            for label, (found, exact) in results.items():
                row["caught"][label] += len(found)
                row["exact"][label] += exact
            new, ready = results[AUTO]
            for policy, delta in row["changes"].items():
                old, done = results[policy]
                delta.update(gained_signs=len(new - old), lost_signs=len(old - new),
                             gained_functions=int(ready and not done),
                             lost_functions=int(done and not ready))
            old, done = results[fb.EXAMPLES]
            if limit == 2 and done != ready:
                key = "gain" if ready else "loss"
                examples.setdefault(key, dict(
                    ordinal=costs["functions"], shape=unit.shape[:12], familiarity=str(plan.level),
                    blanks=blanks, errors=sorted(errors), before=plan.queues[fb.EXAMPLES][:2],
                    after=plan.queues[auto][:2]))
    return dict(costs=costs, raw_lookups=raw, budgets=rows, examples=examples)


def controls(root, forge, sandbox, boards):
    import forge_setup
    import windows_package
    forge_setup.verify_sources(forge)
    forge_setup.verify_sources(sandbox, windows_package.BOUNDARY_FILES)
    project = sorted((forge / forge_setup.DESKTOP).glob("*.py"))
    ordinary = [p for p in project if not p.name.startswith(("test_", "accept_"))]
    local = sorted(p for p in (root / "tests").glob("*.py")
                   if p.name.startswith(("test_", "accept_")) and not p.name.startswith("test_research_"))
    sources = {
        "forge": ordinary,
        "sandbox": sorted((sandbox / "prostranstvo" / "portable").glob("*.py")),
        "reserved": [p for p in project if p not in ordinary],
        "local_tests": local,
    }
    seen = set(boards.positive.shapes)
    plans = []
    for name, files in sources.items():
        # Как в R06, первые два набора исключают обучение. Последующие исключают
        # также формы всех предыдущих проверок. Ответы для этого не нужны.
        excluded = boards.positive.shapes if name in ("forge", "sandbox") else seen
        batch = tuple(u for u in r06.corpus(files) if u.shape not in excluded)
        if not batch:
            raise ValueError(f"Нет контроля {name}")
        seen.update(u.shape for u in batch)
        for novel in (False, True):
            plans.append((name, len(files), novel, freeze(boards, batch, novel)))
    return plans


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT)
    parser.add_argument("--calibrate", action="store_true", help="Только пять обучающих разбиений")
    parser.add_argument("--forge", type=Path)
    parser.add_argument("--sandbox", type=Path)
    args = parser.parse_args()
    groups = training(args.source)
    if args.calibrate:
        winner, scores, costs = calibrate(groups)
        other = challenger(scores, costs)
        if (winner, other) != (WINNER, SWITCH):
            raise RuntimeError("Правила изменились")
        print(json.dumps(dict(calibration=costs)))
        for rule, score in scores.items():
            print(json.dumps(dict(**vars(rule), **score, selected=rule == winner, switch=rule == other)))
    else:
        if not args.forge or not args.sandbox:
            parser.error("Нужны --forge и --sandbox")
        boards = learn(groups)
        frozen = controls(args.source, args.forge, args.sandbox, boards)
        for name, files, novel, prepared in frozen:
            print(json.dumps(dict(control=name, files=files, novel=novel, **compare(prepared))))
