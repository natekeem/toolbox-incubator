"""Portable text rule evaluator. Offsets are Python Unicode code points, end exclusive."""
import regex
from app.models.image_masking import Rule

BUILTINS=[Rule(id='builtin.email',type='regex',category='email',pattern=r'(?i)[\w.+-]+@[\w.-]+\.[a-z]{2,}'),Rule(id='builtin.phone',type='regex',category='phone',pattern=r'(?<!\d)(?:\+82[- ]?|0)1[016789][- ]?\d{3,4}[- ]?\d{4}(?!\d)'),Rule(id='builtin.ip',type='regex',category='ip_address',pattern=r'(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])'),Rule(id='builtin.identity',type='regex',category='identity_number',pattern=r'(?<!\d)\d{6}[- ]?[1-8]\d{6}(?!\d)'),Rule(id='builtin.credential',type='regex',category='credential',pattern=r'(?i)(?:password|api[_ -]?key|token|secret)\s*[:=]\s*[^\s,;]+'),Rule(id='builtin.person',type='semantic',category='person_name',instruction='Select personal names, not field labels.'),Rule(id='builtin.employee',type='semantic',category='employee_id',instruction='Select employee identifiers, not field labels.')]

def spans(text,rules):
    if len(text)>200000: raise ValueError('text limit')
    hits=[]
    for r in rules:
        if r.type=='semantic': continue
        if r.type=='regex': pattern=r.pattern
        else: pattern='|'.join(regex.escape(v) for v in sorted(r.values,key=len,reverse=True))
        for m in regex.finditer(pattern,text,flags=regex.IGNORECASE,timeout=.05):
            if m.start()==m.end(): continue
            start,end=m.span()
            if r.type=='context':
                start=text.rfind('\n',0,start)+1
                end=text.find('\n',end)
                if end<0: end=len(text)
            hits.append((start,end,r.id,r.category))
            if len(hits)>10000: raise ValueError('hit limit')
    return hits
