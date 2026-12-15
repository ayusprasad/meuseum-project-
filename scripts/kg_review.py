import random,sqlite3,html,collections,json
from backend.app import kg
db=sqlite3.connect('file:/state/museum.db?mode=ro',uri=True)
graphs=kg.load(db)
rows=[];counts=collections.Counter();coverage=collections.defaultdict(set);passed=0
for a,g in graphs.items():
    for x in kg.facts(g):
        ok=kg.verify(db,a,g.graph['version'],[x])
        passed+=int(ok)
        counts[x['rel']]+=1
        coverage[x['rel']].add(a)
        for (t,) in db.execute('select text from chunks where artifact_id=? and page=?',(a,x['page'])):
            if kg.text_hash(t)!=x['sha']:continue
            evidence=t[max(0,x['start']-120):x['end']+120]
            rows.append((a,g.nodes[a]['name'],x['rel'],x['value'],x['page'],x['source'],evidence,ok))
print('<!doctype html><meta charset="utf-8"><title>Museum fact review</title><style>body{margin:4%;font:16px/1.5 system-ui;background:#faf8f2;color:#182e25}table{border-collapse:collapse}td,th{padding:.7em;border:1px solid #abc;vertical-align:top}th{position:sticky;top:0;background:#183c30;color:white}select{padding:7px}</style><h1>Collection evidence review</h1>')
print(f'<p>{sum(map(len,graphs.values()))} nodes &middot; {len(rows)} edges &middot; {passed} verified spans. Automatic containment does not establish semantic correctness. Sample seed 7321.</p>')
print('<p>Edges / distinct artifacts</p>',html.escape(str({k:(n,len(coverage[k])) for k,n in counts.items()})))
print('<p>Use Print to PDF to retain verdicts before closing.</p><button onclick="print()">Print review</button><table><thead><tr>')
for s in ['ID','Artifact','Relation','Value','Page','Method','Evidence excerpt','Verified','Verdict']:print('<th>'+s+'</th>')
print('</tr></thead><tbody>')
for row in random.Random(7321).sample(rows,min(100,len(rows))):
    print('<tr>'+''.join('<td>'+html.escape(str(x))+'</td>' for x in row)+'<td><select aria-label="Verdict"><option>Pending</option><option>Correct</option><option>Incorrect</option><option>Unsure</option></select></td></tr>')
print('</tbody></table>')

