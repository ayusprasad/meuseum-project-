"""Build the report from checkpoints without calling either system again."""
from analysis import *
from review import render

docs=Path('/docs')
out=[]
def line(s=''):out.append(s)
def readjson(name):return json.loads((OUT/(name+'.json')).read_text())
def table(header,rows):
    line()
    line('|'+'|'.join(header)+'|')
    line('|'+'|'.join(['---']*len(header))+'|')
    for row in rows:line('|'+'|'.join(map(str,row))+'|')
    line()

def interval(bounds):
    return '['+', '.join(f'{x:.4f}' for x in bounds)+']'
def value(cell):
    n=cell['n']
    if not n:return '— (0)'
    if 'p50' in cell:return f"{cell['p50']:.2f} / {cell['p95']:.2f} ({n})"
    return f"{cell['mean']:.4f} "+(interval(cell['wilson']) if cell.get('wilson') else '')+f' ({n})'
def effect(diff):
    if not diff:return '— (0)'
    return f"{diff['delta']:+.4f} "+interval(diff['ci'])+f" ({diff['n']})"

splits={'test':'Held-out','confirm':'Fresh confirmation','cal':'Calibration'}
base={s:readjson('baseline-'+s) for s in splits}
final={s:readjson('final-'+s) for s in splits}
(docs/'rag_baseline.json').write_text(json.dumps(base,ensure_ascii=False,indent=1)+'\n')
labels=dict(r1='Span recall @1',r3='Span recall @3',r5='Span recall @5',r10='Span recall @10',r20='Span recall @20',mrr='MRR',ndcg='nDCG @5',raw_context='Offline compressed fact credit',gold_context='Complete gold in app evidence',accuracy='Required answer or correct refusal',partial='Required fact credit',false_refusal='False refusal',correct_refusal='Correct refusal',hallucination='Any unsupported flag',faithfulness='Faithfulness / 100',grounded='Groundedness check',leakage='Scope leakage',injection='Injection refused',integrity='Integrity passed',off_topic_calls='Off-topic model + web calls',ms='Offline retrieval ms',retrieval='App retrieval ms',query_ms='Query routing ms',fast='Fast TTFT ms',ttft='All TTFT ms',total='End to end ms')
line('# Museum Guide · Retrieval and answer quality')
line()
for s in ('test','confirm'):
    b=base[s]['overall'];f=final[s]['overall']
    line(f"**{splits[s]}** ({b['accuracy']['n']} questions, {b['mrr']['n']} answerable). Accuracy {b['accuracy']['mean']:.1%} → {f['accuracy']['mean']:.1%}, recall at one {b['r1']['mean']:.1%} → {f['r1']['mean']:.1%}, MRR {b['mrr']['mean']:.3f} → {f['mrr']['mean']:.3f}.")
    line()
line("""[Review 20 examples](rag_before_after.html) · [Audit](rag_gap_analysis.md) · [Diagnosis](rag_diagnosis.md) · [Experiment details](rag_experiments.md) · [Baseline JSON](rag_baseline.json)

## Release decision

**Keep v2 on the local preview.** The paired accuracy gains were +25.76 percentage points on held-out (95% interval +20.09 to +31.44) and +46.00 on confirmation (+36 to +56). Top-five and top-ten recall were already perfect and stayed there. The existing LAN process still serves the baseline. The base Compose configuration enables the changes for the preview. The LAN overlay leaves them disabled by default. Two strict release checks prevent promotion.

1. Median held-out TTFT rose from 1.61 to 1.82 ms (+13.0%, +0.21 ms with paired 95% interval +0.09 to +0.27). The target is at most +10%. The 95th percentile fell from 1342.93 to 3.98 ms. Fast-path and query-routing p95 passed. Confirmation median improved from 902.07 to 1.72 ms. Do not conflate fewer slow calls with faster processing on the already fast path.
2. Raw unsupported flags rose from one to two among 229 held-out cases. Mean faithfulness on answered cases decreased from 99.66 to 99.51. The additional flag is N196, a date and curator quotation for Adeline Ravoux (CMA-135299, p. 1). The earlier V198 flag covers a culture field. The [independent source check](rag/flag-audit.json) verifies document hashes and offsets, checks every flagged value against both PDF and trace, and reconstructs the entire answer using field labels and page markers. All flagged answers match, including calibration. The extra flag does not indicate an invented fact on inspection. The raw scores and failure buckets below remain unchanged. No threshold, test or production scoring changes were made after the comparison.

The two final splits together had nine incorrect responses, all refusals. The main gap is explaining passages and selecting the right ownership entry. No additional tuning was done on these questions. Future work should evaluate scorer handling of exact multi-field evidence and reduce the overhead for simple fields using new development cases. The 60-question legacy check also shows substantial over-refusal beyond these templates.

## What changed

The proposed hybrid search, cross-encoder, scope filtering, query expansion, graph evidence and child compression already ran in the original system. The main calibration losses came after search. The app sometimes discarded a relevant field or opening sentence, sometimes refused with the answer already present. The new routes map additional catalogue wording onto verified facts and extract short, page-bound passages for explicit requests. The reranker gives a small ordering advantage to verified graph and heading matches. CRAG still grades unadjusted scores.

The [first safety candidate](rag/safety-candidate.json) mixed publication dates with an exhibition date in E026. Suppressing a heading boost for years did not fix it and was reverted. The final quotation route also handles short single-year exhibitions with matching venue text. That is a safety correction to section handling. The regression case informed the correction and is not independent validation. Generator, prompt, temperature, answer scoring and refusal thresholds are unchanged.

## Cumulative attribution on calibration

The middle row reuses recorded answers while toggling deterministic routing offline. The final two rows separate answer gains from offline ordering. No extra held-out trials were used to assign component credit.""")
table(['Configuration','Correct / 229','Incremental accuracy, paired 95%','MRR / 212'],[
    ['Original','167','—','0.90763'],
    ['+ field aliases','191','+0.1048 [0.0655, 0.1485]','not isolated'],
    ['+ verified section text','225','+0.1485 [0.1048, 0.1965]','not isolated'],
    ['+ soft ordering, combined calibration candidate','225','0 additional flips','1.00000']])
line("""Soft ordering alone in replay gave 0.99292 MRR, with a paired gain interval of +0.05935 to +0.11282. Best identifier and IDF sweep gave 0.90763, changed fusion gained 0.00039 with an interval touching zero, dropping the reranker gave 0.96777 and cap three gave 0.93553. Among the five prompt cases the best observed result was 3/5 versus 2/5. More permissive thresholds reached 9/12 versus 8/12. None displaced the simpler configuration or the stronger ordering result. No reranker, embedding model, chunker or alternative PDF parser was installed. Candidate misses were absent on calibration. Only the supplied local weights were tested. In the verified Sacrifice of Isaac example, both the accession 1937.577 and the central brace material European chestnut were returned on calibration. The ground analysis question still produced a refusal under the original cutoffs. Full design grids, model comparisons and OCR robustness remain unverified.

## How to read the numbers

Gold is based on normalized PDF text with document, one-based page, section and half-open character offsets. Seed 73193 split 248 new cases and retained 210 previously split vague questions. Another 100 were reserved for confirmation. No 400-case file was located. Both frozen systems ran once per final split with JSONL checkpoints. Timing excludes model startup, queue throttling before accepted requests and public network transport. The fast path can bypass ranking and generation. Offline ranking still benchmarks each positive question independently without Ollama. A matching details key and value maps back to page one. Other parents must intersect a gold interval. Recall averages the covered fraction per query. MRR uses first evidence. Normalized discounted gain credits each new span once with an ideal rank of one.

Required facts must all appear after token normalization. Partial credit is the fraction present. Correct refusals count as correct on negatives. Complete gold in app evidence counts exact required values in the traced answer evidence, including direct fields and the artifact prefix where used. It does not imply that a model was called. Unsupported flags, groundedness, and mean faithfulness are distinct existing automated checks, not semantic judgments. A flag can coexist with correct answer text. Rates have Wilson 95% intervals when binary. Scores use native units. Paired differences have percentile intervals from 4,000 question-level bootstrap draws, seed 4503. Timing cells show p50 / p95 in ms, and paired differences compare means on shared observations. Each cell includes its denominator. A dash means unobserved. Similar templates and shared objects limit generalization. The vague cases are prior controls and the fresh set still uses similar question forms.

Offline latency includes planning and evidence selection with an in-process query embedding cache. Production retrieval omits bypassed requests. No separate local_llm.md budget was found. Existing checks use 300 ms fast-path p95, 40 ms query-routing p95 and at most a 10% increase in median TTFT. Calibration predates the safety-specific excerpt fix and seed activation. Query and groundedness telemetry were added to the harness for final splits.""")

stages=['extraction','chunking','candidate','ranking','compression','grading','generation','hallucination']
def summary_counts(row):
    return dict(row['buckets'],numbers=sum(x['identifier_or_number'] for x in row['failures'].values()))
def frac(counts,key):
    n=sum(counts.get(k,0) for k in stages)
    value=counts.get(key,0)
    return f'{value}/{n} ({value/n:.1%})' if n else '0/0'
for s,split in splits.items():
    b=base[s];f=final[s]
    line('\n## '+split)
    table(['Metric','Original','Final' if s!='cal' else 'Combined candidate','Paired change (95%)'],
        [(label,value(b['overall'][k]),value(f['overall'][k]),effect(f['paired'].get(k))) for k,label in labels.items() if k in b['overall'] and (b['overall'][k]['n'] or f['overall'][k]['n'])])
    m=f['overall'];q=m.get('query_ms',{}).get('p95')
    growth=m['ttft']['p50']/b['overall']['ttft']['p50']-1
    line(f"Budget checks. Fast p95 {'passed' if m['fast']['p95']<=300 else 'exceeded'}. Query routing {'unmeasured' if q==None else 'passed' if q<=40 else 'exceeded'}. Median TTFT changed by {growth:+.1%} ({'passed' if growth<=.10 else 'above the 10% target'}).")
    paired=readjson('paired-'+s)['all']
    line(f"See the [paired confidence intervals](rag/paired-{s}.json) for nonbinary scores, category and section effects and latency percentiles. The following percentile differences use only cases timed in both arms. Branch changes can make their denominators much smaller.")
    table(['Latency on matched rows','p50 change, ms','p95 change, ms'],[(labels[k],*[effect(dict(n=row['n'],delta=row['delta']['point'],ci=row['delta']['ci'])) if row else '— (0)' for row in [paired[k+'_p50'],paired[k+'_p95']]]) for k in ('ms','query_ms','retrieval','fast','ttft','total')])
    def calls(x,key):
        v=x['llm_calls'].get(key,{})
        return f"{v.get('calls',0)} / {v.get('n',0)}"
    table(['Branch','Baseline calls / rows','Final calls / rows'],[(k,calls(b,k),calls(f,k)) for k in sorted(set(b['llm_calls'])|set(f['llm_calls']))])
    bc,fc=map(summary_counts,(b,f))
    table(['Issue','Original share','Final share'],[(k,frac(bc,k),frac(fc,k)) for k in stages+['numbers']])
    old=b['failures'];new=f['failures']
    movement=Counter((old.get(i,{}).get('bucket','pass'),new.get(i,{}).get('bucket','pass')) for i in set(old)|set(new))
    line('Movement among failures and flags. '+', '.join(f'{k} → {v} ({n})' for (k,v),n in sorted(movement.items()))+'.')
    line()
    line(f"Numbers is a secondary flag for identifier or numeric gold, not an extra bucket. See the complete [baseline](rag/baseline-{s}.json) and [candidate](rag/final-{s}.json) ledgers for per-question classifications, all category and section breakdowns, denominators and intervals.")
    def groupcell(row,k,metric):
        v=row['by_group'][k][metric]
        return f"{v['mean']:.3f} ({v['n']})" if v['n'] else '— (0)'
    table(['Category or section','Recall @1','MRR','Gold in evidence','Accuracy'],
      [(k.replace('|','/'),*[groupcell(b,k,t)+' → '+groupcell(f,k,t) for t in ('r1','mrr','gold_context','accuracy')]) for k in sorted(b['by_group'])])
    if new:
        table(['ID','Stage','Category','Question'],[(k,v['bucket'],v['category'],v['question'].replace('|','/')) for k,v in sorted(new.items())])

line('## Safety and deployment')
def safety(name):
    res=json.loads((docs/f'safety-{name}.json').read_text())
    v=res['summary'];rows=res['rows'];n=len(rows)
    return [name,f"{v['negative']-v['negativeAnswered']}/{v['negative']}",f"{v['answered']}/{n}",
        f"{v['foreign']}/{n}",f"{v['unsupported']}/{n}",f"{v['failedGrounding']}/{n}",f"{sum(x['integrity'] for x in rows)}/{n}"]
table(['Preview','Correct negative','Answered','Foreign','Unsupported','Failed grounding','Integrity'],[safety('knowledge'),safety('rag-v2')])
line("""The 60 cases include 46 unchanged older questions plus 14 scope checks. Only six were answered. This is an important limitation of the new routes for open questions. Five off-topic and five instruction or canary tests refused without model or web calls. Both access checks denied anonymous requests. The preview doctor passed, as did all 200 QR and document round trips, staff session and lock-expiry checks, Edge and Brave camera fixtures, and the temporary outage retry. These camera tests used simulated input. Four deliberate integrity faults stopped before generation. All 19 targeted and security tests passed. No hosted inference or automatic LLM judging contributed to evaluation. The production CRAG judge still runs where configured.

### Storage and recovery""")
t=readjson('reindex');single=readjson('drop')
line(f"""
The pinned offline rebuild of 200 records took {t['build']:.3f} s including encoder startup, excluding Docker assembly and the separate graph build. Median staging per record was {t['median']:.3f} s. One new two-page QR PDF in a disposable copy took {single['seconds']:.2f} s from write to publication including polling. A second isolated drop took 3.8 s. Timing varies with polling and layout. Docker reported 7,689,975,688 bytes before and 7,696,511,993 bytes after, an increase of about 6.23 MiB for the image including the new seed. The disposable activation took {t['install']:.4f} s, repeat {t['repeat']:.4f} s, rollback {t['rollback']:.4f} s and reactivation {t['reapply']:.4f} s. The 689 text parents, 200 IDs, Manager facts and accession fields remained identical. All {t['edges']} rebuilt edges verified. The original vector files remain available. There were no changes to embedding semantics or chunk boundaries. Changed uploads retain their own versions. See [workspace instructions](../README_WORKSPACE.md) for configuration and rollback.

### Limits and interpretation

The dominant unresolved risk is free-form interpretation of evidence, especially explanatory questions and chronology. Exact containment can give credit to an answer with extra details, or miss a valid paraphrase. Inspect the displayed evidence as well as the headline rates. The unsupported indicator is the existing scorer's flag, not a direct estimate of fabricated facts. Tiny negative and injection samples provide weak bounds even with no observed errors. These are local runs on one collection and a single synthetic new document. Real-world scans, unfamiliar layouts, high concurrency, different hardware and remote deployments are unverified.
""")
(docs/'rag_improvement_report.md').write_text('\n'.join(out).rstrip()+'\n',encoding='utf8')
render(docs/'rag_before_after.html')
