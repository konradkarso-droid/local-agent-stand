"""Negative control: both boards get the same damaged fact."""
from r47 import FACTS, synthesize, tokens, oracle, execute
from itertools import product
from collections import Counter
import json


def run():
    report={}
    for d,facts in FACTS.items():
        plan=synthesize(facts)
        c=Counter()
        for row in product(range(1,7),repeat=len(facts[0])):
            damaged=(row[1],row[0],*row[2:])
            a=execute(plan,damaged)
            b=tokens(d,damaged)
            if a!=oracle(d,row):
                c['bad']+=1
                c['miss']+=a==b
                c.setdefault('example',[row,damaged,a,oracle(d,row)])
        report[d]=dict(c)
    return report


if __name__=='__main__':
    print(json.dumps(run()))
