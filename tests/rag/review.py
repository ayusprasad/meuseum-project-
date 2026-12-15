"""Static, self-contained evidence viewer generated solely from the saved paired rows."""
from analysis import *
from html import escape as esc

def render(dest):
    rng=random.Random(73193)
    src=index('test')
    pool=defaultdict(list)
    for x in src.values():
        if x['gold']:pool[x['category']].append(x)
    identifiers=pool.pop('identifier')
    chosen=rng.sample(identifiers,5)
    keys=sorted(pool)
    rng.shuffle(keys)
    for k in keys:
        rng.shuffle(pool[k])
        chosen.append(pool[k].pop())
        if len(chosen)==20:break
    if len(chosen)<20:
        chosen+=rng.sample(sum(pool.values(),[]),20-len(chosen))
    assert len(chosen)==20
    parents=json.loads((OUT/'parents.json').read_text())
    versions={v:(index(v+'-test'),index(v+'-rank-test')) for v in ('base','v2')}
    parts=['''<!doctype html><html lang=en><meta charset=utf-8><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Museum Guide · Evidence review</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f6f4ed;color:#142f2b;font:16px/1.55 system-ui;overflow-wrap:anywhere}
main{max-width:1220px;margin:auto;padding:4vw}h1,h2,h3{font-family:Georgia,serif;font-weight:normal;line-height:1.2}h1{font-size:clamp(36px,6vw,72px);margin:.3em 0}
h2{font-size:29px;margin:.45em 0}h3{font-size:23px;margin:0 0 16px}nav{display:flex;gap:6px;flex-wrap:wrap}a{color:#285c52}nav a{padding:6px 12px;border:1px solid #ccc9bb;border-radius:4px;text-decoration:none}a:hover,summary:hover{color:#98340b}
article{margin-top:48px;border-top:2px solid #234f46;padding-top:25px}section{display:grid;grid-template-columns:1fr 1fr;gap:16px}aside{background:white;padding:22px;border-radius:6px;min-width:0}
small,b{font:600 12px/1.6 system-ui;letter-spacing:.07em;text-transform:uppercase}small{color:#845128}summary{cursor:pointer;padding:12px 0}details{border-top:1px solid #d8ded7}blockquote{margin:10px 0 20px;border-left:3px solid #bf7446;padding:4px 16px}
footer{margin:12px 0;text-align:right}@media(max-width:740px){section{display:block}aside{margin:12px 0}}@media print{article{break-before:page}nav,footer{display:none}}
</style><main id="top"><small>Museum Guide &nbsp; / &nbsp; Retrieval audit</small><h1>Evidence behind the answers</h1>
<p>20 held-out questions, including five identifier lookups. The answers are from the application. Expand a rank to read the full offline parent. A fast answer can use a verified field or excerpt without calling the ranker. The trace shows what the app used.</p><nav>''']
    parts.extend(f'<a href="#q{i}">{i:02d}</a>' for i in range(1,21))
    parts.append('</nav>')
    for n,x in enumerate(chosen,1):
        i=x['id'];a=x['artifact']
        parts.append(f'<article id="q{n}"><small>{n:02d} &nbsp; / &nbsp; {esc(a)} · {esc(i)} · {esc(x["category"])}</small><h2>{esc(x["question"])}</h2><b>Gold evidence</b>')
        for s in x['spans']:
            parts.append(f'<blockquote>{esc(s["section"])} · p. {s["page"]} · chars {s["start"]}–{s["end"]}<br>{esc(s["text"])}</blockquote>')
        parts.append('<section>')
        for v,(answers,ranks) in versions.items():
            entry=answers[i];r=ranks[i]
            status='Matched' if entry['ok'] else 'Refused' if entry['refused'] else 'Missed'
            if entry['unsupported']:status+=' · flagged'
            parts.append(f'<aside><h3>{"Baseline" if v=="base" else "RAG v2"} · {status}</h3><small>{esc(entry["path"])} · {entry["calls"]} model calls</small><p>{esc(entry["answer"])}</p><details><summary>Application evidence</summary>{esc(entry["context"] or "No evidence recorded")}</details>')
            for pos,idx in enumerate(r['order'],1):
                c=parents[a][idx]
                hit=' · overlaps gold' if r['labels'][idx] else ''
                parts.append(f'<details {"open" if pos==1 else ""}><summary>Rank {pos} · {esc(c["section"])} · p. {c["page"]}{hit}</summary>{esc(c["text"])}</details>')
            parts.append('</aside>')
        parts.append('</section><footer><a href="#top">Back to questions ↑</a></footer></article>')
    dest.write_text(''.join(parts)+'</main></html>',encoding='utf8')
