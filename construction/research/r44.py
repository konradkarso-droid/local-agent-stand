"""Small closed grammar. No examples, answers or scoring in the reader."""
import re
from dataclasses import dataclass

ROLES = {'S':'bio', 'B':'pq', 'T':'vt'}
NAMES = {
    'b':'было|изначально|начальный остаток|в начале',
    'i':'поступило|пришло|завезли|привезли|получили|приход|поступили|доставили',
    'o':'списали|списано|списание|отпустили|выдали|израсходовали|попытались списать',
    'p':'цена|цена за единицу|цена за штуку',
    'q':'количество|купили|взяли|количество штук',
    'v':'скорость|со скоростью|с постоянной скоростью',
    't':'время|ехали|время в пути|длительность',
}
END = {'S':'осталось|остаток|итог', 'B':'стоимость|итог|всего|получилось|сумма',
       'T':'путь|расстояние|проехали|итог|пройдено'}
UNIT = {'шт':'шт штуки штук штука единиц','кг':'кг килограмм килограммов',
        'руб':'руб рубль рублей рубля','ч':'ч часов час часа','км/ч':'км/ч','км':'км'}
DIM = {'шт':'q','руб':'p','ч':'t','км/ч':'v'}
WORDS = dict(zip('ноль один два три четыре пять шесть семь восемь девять десять одиннадцать двенадцать тринадцать четырнадцать пятнадцать шестнадцать семнадцать восемнадцать девятнадцать'.split(),range(20)))
WORDS.update(одна=1,две=2,двадцать=20,тридцать=30,сорок=40,пятьдесят=50,шестьдесят=60,
             семьдесят=70,восемьдесят=80,девяносто=90)
MODES = ('nearest','fragment','joint','no_dim','no_dict','no_context')
CONTEXT = {'в наличии':'b','за единицу':'p','за штуку':'p','в пути':'t','за час':'v'}


@dataclass(frozen=True)
class Reading:
    inputs: tuple
    value: int
    verdict: str


def tokens(text):
    words = text.split()
    out = []
    for word in words:
        if word in WORDS:
            if out and out[-1] in WORDS and WORDS[out[-1]]>=20 and 1<=WORDS[word]<=9:
                out[-1] = str(WORDS[out[-1]]+WORDS[word])
                continue
        out.append(word)
    return [str(WORDS.get(w,w)) for w in out]


def fields(chunk, mode):
    words = tokens(chunk)
    nums = [i for i,w in enumerate(words) if re.fullmatch('[0-9]{1,6}',w)]
    if not nums or (mode=='fragment' and len(nums)!=1):
        raise ValueError
    start = 0
    for j,i in enumerate(nums):
        end = i+1
        unit = next((u for u,names in UNIT.items() if end<len(words) and words[end] in names.split()),None)
        end += int(unit is not None)
        label = ' '.join(words[start:i])
        if j==len(nums)-1 and end<len(words):
            if label:
                raise ValueError
            label = ' '.join(words[end:])
        yield label,int(words[i]),unit
        start = end


def bind(domain, chunks, mode):
    data = {}
    units = set()
    for chunk in chunks:
        for label,n,u in fields(chunk,mode):
            if mode=='nearest':
                label = label.split()[-1] if label else ''
            if mode not in ('nearest','fragment','no_context'):
                label = re.sub('^(на склад |со склада |затем |сначала |всего )','',label)
                label = re.sub(' (на склад|со склада|затем|сначала)$','',label)
            role = next((r for r in ROLES[domain] if label in NAMES[r].split('|')),None)
            if role and mode=='no_dict':
                if domain=='S' or not u:
                    raise ValueError
                role = DIM.get(u)
            if mode not in ('nearest','fragment','no_context'):
                if label=='по' and domain=='B' and u=='руб' and 'q' in data:
                    role='p'
                if label in CONTEXT and u and DIM.get(u)==CONTEXT[label]:
                    role=CONTEXT[label]
                if label=='в наличии' and domain=='S':
                    role='b'
            if not label and mode in ('joint','no_dict','no_context') and domain!='S':
                role=DIM.get(u)
            if not role or role not in ROLES[domain] or role in data:
                raise ValueError
            if u and mode!='no_dim':
                if domain=='S':
                    if u not in ('шт','кг'):
                        raise ValueError
                    units.add(u)
                elif DIM.get(u)!=role:
                    raise ValueError
            data[role]=n
    if len(units)>1 or set(data)!=set(ROLES[domain]):
        raise ValueError
    return tuple(data[k] for k in ROLES[domain]),units


def compute(domain,values):
    if domain=='S':
        b,i,o=values
        return b+i-o if o<=b+i else b+i
    return values[0]*values[1]


def read(domain,text,mode='joint'):
    assert mode in MODES
    text=text.lower().removeprefix('например, ').strip().rstrip('.')
    if domain=='S' and re.fullmatch(r'[0-9]{1,6} *\+ *[0-9]{1,6} *[−-] *[0-9]{1,6} *= *[0-9]{1,6}',text):
        a,b,c,z=re.findall('[0-9]+',text)
        text=f'было {a}, пришло {b}, списали {c}, итог {z}'
    *chunks,last=re.split(r'\s*(?:[,;]|→|\bи\b)\s*',text)
    try:
        # Only source chunks are accessible to the role resolver.
        values,units=bind(domain,chunks,mode)
        result=compute(domain,values)
        (label,claim,u),=fields(last,mode)
        if label not in END[domain].split('|'):
            return None
        if mode!='no_dim' and u and u not in {'S':units or {'шт','кг'},'B':{'руб'},'T':{'км'}}[domain]:
            return None
        return Reading(values,result,'accept' if claim==result else 'conflict')
    except ValueError:
        return None
