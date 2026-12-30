"""Synthetic development panel, distinct from R48."""
from random import Random
from collections import Counter
import json
from r44 import read, MODES

FORMS={
'S':[
'на склад поступили {y} кг, в наличии {x} кг, списали {z} кг, итог @ кг',
'было {x}, затем привезли {y}, со склада выдали {z}, осталось @',
'{x} было, {y} пришло, {z} списано, остаток @',
'изначально {x} поступило {y} списали {z}, итог @',
'было {x}, завезли двадцать три, выдали {z}, итог @',
'было {x}, поступило {y}, {z} списали, итог @'],
'B':[
'купили {x} шт по {y} руб, сумма @ руб',
'{x} штук, {y} рублей, всего @ рублей',
'цена за штуку {y}, количество {x}, сумма @',
'взяли {x} шт, за единицу {y} руб, итог @ руб',
'купили {x} штук, цена двадцать три рубля, стоимость @',
'{y} руб цена, {x} шт количество, итог @'],
'T':[
'ехали {x} ч со скоростью {y} км/ч, путь @ км',
'{y} км/ч, {x} ч, пройдено @ км',
'в пути {x} часов, скорость {y} км/ч, итог @ км',
'скорость {y} км/ч время {x} ч, расстояние @ км',
'длительность {x} ч, скорость двадцать три км/ч, путь @',
'{x} ч время, {y} км/ч скорость, проехали @ км']}
BAD={
'S':['не пришло 7','отмена прихода 7','вывезли 7','приход 7 шт','приход 7 и 8','приход 7 кг песка'],
'B':['по 7','по 7 шт','цена 7 кг','цена 7 руб или 9','цена 7 руб и яблоки 1','не цена 7'],
'T':['скорость 7 ч','скорость 7 м/с','скорость 7 км/ч 2','скорость 7 км/ч отмена','около 7 км/ч','скорость 7 км']}


def panel():
    rng=Random(4401)
    for d,forms in FORMS.items():
        for j,f in enumerate(forms):
            for _ in range(4):
                x=rng.randrange(9,32)
                y=23 if j==4 else rng.randrange(33,79)
                z=rng.randrange(1,9)
                n=len(([1]*x+[1]*y)[:-z]) if d=='S' else sum([y]*x)
                yield d,f.format(x=x,y=y,z=z),n,n+rng.choice([-1,1,2*z])
    for d,parts in BAD.items():
        for part in parts:
            for x in (4,8):
                t={'S':f'было {x} кг, {part}, списали 2 кг, итог {x+5} кг',
                   'B':f'взяли {x} шт, {part}, стоимость {x*7} руб',
                   'T':f'время {x} ч, {part}, путь {x*7} км'}[d]
                yield d,t,None,None


def score(rows,mode):
    c=Counter()
    examples={}
    for d,t,n,w in rows:
        if n is None:
            a=read(d,t,mode)
            c['controls']+=1
            if a:
                c['bad_control']+=1
                c['false']+=a.verdict=='accept'
                examples.setdefault('control',t)
            continue
        a,b=[read(d,t.replace('@',str(v)),mode) for v in (n,w)]
        c['pairs']+=1
        c['false']+=int(bool(b and b.verdict=='accept'))
        c['changed']+=getattr(a,'inputs',None)!=getattr(b,'inputs',None)
        c['lost']+=not a or a.verdict!='accept'
        c['wrong']+=any(r and r.value!=n for r in (a,b))
        if a and b and (a.verdict,b.verdict,b.value)==('accept','conflict',n):
            c['success']+=1
            c[d]+=1
        else:
            examples.setdefault(d,t.replace('@',str(n)))
    return dict(counts=c,examples=examples)


if __name__=='__main__':
    print(json.dumps({m:score(panel(),m) for m in MODES},ensure_ascii=False,indent=2))
