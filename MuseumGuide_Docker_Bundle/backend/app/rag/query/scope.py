"""Publication-time denial metadata. No foreign answer text is handed to the ranker."""
import re
from collections import defaultdict
from rapidfuzz import fuzz

ID=re.compile(r'(?<!\w)(?:CMA|WAM|UPL|KN|DOC)[- ‐‑–—][a-z0-9]+(?:-[a-z0-9]+)*\b',re.I)
ACCESSION=re.compile(r'(?<![\w.])\d{4}\.\d+(?:\.[a-z0-9]+)*\b',re.I)
def norm(s):return ' '.join(re.findall(r'\w+',s.casefold()))

def tokens(s):
    w=norm(s).split()
    for word in w:
        if len(word)>=6 or re.fullmatch(r'(?:1[0-9]|20)\d\d',word):yield word
    for i in range(len(w)-2):
        if all(len(t)>2 for t in w[i:i+3]):yield ' '.join(w[i:i+3])
    for value in ACCESSION.findall(s.casefold()):yield value

class Guard:
    def __init__(self,records,chunks,graphs):
        self.owners={};self.titles=defaultdict(list);self.selfnames={}
        for a,r in records.items():
            names={norm(r['title'])}
            g=graphs.get(a)
            if g is not None and a in g:
                names.update(norm(x) for x in g.nodes[a].get('aliases',[]) if len(x)>3)
            self.selfnames[a]=names
            for key in names:
                if key and len(key)>=4:self.titles[key[:2]].append((key,a))
            for tok in set(tokens(' '.join([r['title'],r['details']]+[c['text'] for c in chunks.get(a,[]) if c.get('artifact_id')==a and c.get('section')!='shared']))):
                if self.owners.setdefault(tok,a)!=a:self.owners[tok]=None

    def distinctive(self,text,a):
        return any(self.owners.get(t) not in (None,a) for t in tokens(text))

    def foreign(self,q,a):
        if any(re.sub(r'[- ‐‑–—]','-',s.upper())!=a.upper() for s in ID.findall(q)):return True
        if any(self.owners.get(v) not in (None,a) for v in ACCESSION.findall(q.casefold())):return True
        if re.search(r'\b(?:other|another|different|all|every|across)\s+(?:the\s+)?(?:artifacts?|objects?|documents?|records?|files?|exhibits?|pdfs?)\b',q,re.I):return True
        ws=norm(q).split()
        own=self.selfnames.get(a,())
        for i,w in enumerate(ws):
            for key,owner in self.titles.get(w[:2],()):
                if owner==a or any(' '+key+' ' in ' '+n+' ' for n in own):continue
                candidate=' '.join(ws[i:i+key.count(' ')+1])
                if key in {'painting','sculpture','portrait','vase','bowl','plate','figure','mask','object','study','landscape','drawing','dish','jar','head','relief','plaque','fragment','bottle','cup','panel'} and 'this '+key in norm(q):continue
                if key==candidate or (len(key)>=10 and fuzz.ratio(key,candidate)>=92):return True
        return False
