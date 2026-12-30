"""Finite role questions. Freeze reply branches before scoring profiles."""
from collections import Counter, defaultdict
from itertools import combinations
import json

# Initial stock, arrival, issue. Rewriting may preserve the original ambiguity.
BOARDS=(
    ((4,3,2),(4,5,2),(4,7,2),(6,3,2)),
    ((9,3,2),(7,3,2),(9,2,3),(7,2,3)),
    ((6,4,3),(8,2,3),(6,2,4),(8,4,2),(8,4,3)),
    ((5,2,4),(5,4,2)),
    ((4,1,1),),
)


def balance(profile):
    b,i,o=profile
    return b+i-o if o<=b+i else b+i


def build(rows,mode,budget,used=()):
    if len(rows)==1 or not budget:
        return (None,rows),0
    work=0
    choices=[]
    for q in ([-1] if mode=='rewrite' else range(3)):
        if q in used:
            continue
        groups=defaultdict(list)
        for p in rows:
            groups[p if q==-1 else p[q]].append(p)
            work+=1
        if len(groups)>1:
            separated=sum(len(a)*len(b) for a,b in combinations(groups.values(),2))
            choices.append((separated,q,groups))
            if mode!='split':
                break
    if not choices:
        return (None,rows),work
    _,q,groups=max(choices,key=lambda item:item[0])
    children={}
    for reply,subset in groups.items():
        children[reply],cost=build(tuple(subset),mode,budget-1,used+(q,))
        work+=cost
    return (q,children),work


def solve(tree,reply):
    seen=[]
    while tree[0] is not None:
        q,children=tree
        if q in seen:
            return None,seen,'cycle'
        seen.append(q)
        answer=reply(q)
        if answer not in children:
            return None,seen,'missing'
        tree=children[answer]
    return (tree[1][0] if len(tree[1])==1 else None),seen,'end'


def adjudicate(choice,claim):
    if choice is None:
        return 'clarify',None
    n=balance(choice)
    return ('accept' if claim==n else 'conflict'),n


def protected(rows, budget):
    """Повтор на планировщике R39. До открытия ответа сохраняем сроки R46."""
    from construction.research import protected_questions as pq, number_questions as nq

    def convert(tree, group):
        q, children = tree
        if q is None:
            return nq.Node(group)
        return nq.Node(group, q, tuple(
            (v, convert(child, tuple(p for p in group if p[q] == v)))
            for v, child in children.items()))

    def unpack(node):
        if node.point is None:
            return None, node.models
        return node.point, {v: unpack(child) for v, child in node.branches}

    initial, cost = build(rows, 'first', budget)
    if initial[0] is None:
        return initial, cost
    work = Counter()
    due = pq.deadlines(convert(initial, rows))

    def split(group, q):
        groups = defaultdict(list)
        for p in group:
            work['forecasts'] += 1
            groups[p[q]].append(p)
        return tuple((v, tuple(chunk)) for v, chunk in groups.items())

    candidate = pq.search(rows, range(3), split, budget, due, work, None)
    cost += work['forecasts']
    if candidate is not None:
        dates = pq.deadlines(candidate)
        if all(dates.get(p, budget+1) <= date for p, date in due.items()):
            return unpack(candidate), cost
    return initial, cost


def run(modes=('rewrite','first','split')):
    totals={}
    for budget in range(3):
        for mode in modes:
            c=Counter()
            for j,rows in enumerate(BOARDS):
                tree,cost=protected(rows,budget) if mode=='protected' else build(rows,mode,budget)
                c['forecasts']+=cost
                for p in rows:
                    for situation in ('clear','partial','silent'):
                        def reply(q):
                            if situation=='silent' or (situation=='partial' and q==-1):
                                return None
                            return p if q==-1 else p[q]
                        choice,path,status=solve(tree,reply)
                        assert len(path)<=budget
                        c['cycles']+=status=='cycle'
                        c['questions']+=len(path)
                        c['no_reply']+=status=='missing'
                        c['early']+=choice is None and len(path)<budget and status=='end'
                        c['pairs']+=1
                        b,i,o=p
                        expected=len(([1]*b+[1]*i)[:-o])
                        assert expected==balance(p)
                        good=adjudicate(choice,expected)
                        bad=adjudicate(choice,expected+1)
                        c['lost']+=good[0]!='accept'
                        c['false']+=bad[0]=='accept'
                        c['wrong_role']+=choice is not None and choice!=p
                        passed=choice==p and good==('accept',expected) and bad==('conflict',expected)
                        c['ok']+=passed
                        c[situation]+=passed
                        c['extra']+=max(0,len(path)-min(
                            (len(cols) for k in range(4) for cols in combinations(range(3),k)
                             if all(p==r or any(r[t]!=p[t] for t in cols) for r in rows)),default=3))
                        if mode in ('split','protected'):
                            ref,refpath,_=solve(build(rows,'first',budget)[0],reply)
                            if ref==p and (choice!=p or len(path)>len(refpath)):
                                c['deadline']+=1
                                c.setdefault('example',str((j,p,refpath,path)))
            totals[f'{budget}-{mode}']=c
    return totals


if __name__=='__main__':
    print(json.dumps(run(),indent=2))
