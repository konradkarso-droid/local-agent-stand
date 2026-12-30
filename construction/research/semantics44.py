"""Diagnostic ablations. Shared vetoes, no changing the frozen candidate."""
from collections import Counter
import json
import re
from r44 import fields, DIM
from bench44 import panel

# Explicit binary context attributes: commerce, count already present,
# per-unit modifier, currency, travel, duration, distance/time dimension, time unit.
ANCHORS={'p':{0,1,2,3}, 'v':{4,6}, 't':{4,5,7}}


def near(domain,label,unit,seen):
    features={i for i,f in enumerate((domain=='B','q' in seen,
        label in ('по','за штуку','за единицу'),unit=='руб',
        domain=='T',label=='в пути',unit=='км/ч',unit=='ч')) if f}
    scores={k:len(features & row)/len(features | row) for k,row in ANCHORS.items()}
    key=max(scores,key=scores.get)
    return key if scores[key]>=0.75 and DIM.get(unit)==key else None


def study():
    result={}
    for use in (False,True):
        counts=Counter()
        for d,t,n,w in panel():
            # Only ambiguous local modifiers. All other roles stay outside this probe.
            *parts,_=re.split(r', *',t)
            seen=set()
            for chunk in parts:
                try:
                    fs=list(fields(chunk,'joint'))
                except ValueError:
                    continue
                for label,_,unit in fs:
                    if label in ('купили','взяли','количество'):
                        seen.add('q')
                    if label not in ('по','за единицу','в пути'):
                        continue
                    proposed=near(d,label,unit,seen) if use else None
                    counts['probes']+=1
                    if n is None:
                        counts['unsafe']+=proposed is not None
                    else:
                        counts['correct']+=proposed=={'B':'p','T':'t'}[d]
                        counts['missing']+=proposed is None
        result[str(use)]=counts
    return result


if __name__=='__main__':
    print(json.dumps(study()))
