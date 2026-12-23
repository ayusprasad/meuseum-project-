"""Claim-level cited-span validation and safe partial-answer construction."""
import re
from pathlib import PurePosixPath

CITATION=re.compile(r'\[([^\]\n]+?)\s+p\.\s*(\d+)\]',re.I)
NOT_FOUND='Not found in artifact record.'
LIMITS={
    'definition':'The record does not define the series.',
    'reason':'The record does not explain the reason for this association.',
    'audience':'The record does not identify a particular group of buyers.',
}

def _sentences(answer):
    out=[]
    for line in str(answer or '').splitlines():
        line=line.strip().lstrip('-•* ').strip()
        if not line:continue
        base=[];markers=[];cursor=0
        for match in CITATION.finditer(line):
            base.append(line[cursor:match.start()]);markers.append((sum(map(len,base)),match.group(0)));cursor=match.end()
        base.append(line[cursor:]);text=''.join(base)
        bounds=[0]
        bounds.extend(m.end() for m in re.finditer(r"(?<!\b[A-Z]\.)(?<!\bMrs\.)(?<!\bMr\.)(?<!\bDr\.)(?<=[.!?])\s+(?=[A-Z“\"'])",text))
        bounds.append(len(text))
        spans=[]
        for start,end in zip(bounds,bounds[1:]):
            while start<end and text[start].isspace():start+=1
            while end>start and text[end-1].isspace():end-=1
            if start<end:spans.append((start,end,text[start:end]))
        for start,end,sentence in spans:
            attached=[value for pos,value in markers if start<=pos<=end or (pos>end and pos<=end+2)]
            out.append((sentence+' '+' '.join(attached)).strip())
    return out

def _explicitly_unavailable(sentence):
    text=str(sentence or '').strip()
    if text in LIMITS.values():return True
    if re.fullmatch(r'(?:[\w ]{1,40}: )?Not found in artifact record\.',text,re.I):return True
    patterns=(
        r"(?:I do not know|I don['’]t know)(?:; the museum records available for this object don't cover that question)?\.?",
        r'(?:the )?museum records? available for this object (?:don.t|do not) cover (?:that )?question\.?',
        r'that is not in this record\.?',
    )
    return any(re.fullmatch(pattern,text,re.I) for pattern in patterns)

def ensure_citations(answer,source_by_page):
    """Add the verified filename/page marker to each factual sentence when absent."""
    text=str(answer or '')
    out=[]
    for sentence in _sentences(text):
        if _explicitly_unavailable(sentence) or CITATION.search(sentence):out.append(sentence);continue
        page_match=re.search(r'\(\s*page\s+(\d+)\s*\)',sentence,re.I)
        page=int(page_match.group(1)) if page_match else next(iter(source_by_page),0)
        source=source_by_page.get(page)
        if source:
            if isinstance(source,dict):
                filename=source.get('path') or source.get('file') or ''
                display_page=int(source.get('page') or page)
            else:
                filename=source;display_page=page
            sentence=re.sub(r'\(\s*page\s+\d+\s*\)', '', sentence, flags=re.I).strip()
            sentence=sentence.rstrip()+f' [{PurePosixPath(filename).name} p. {display_page}]'
        out.append(sentence)
    return ' '.join(out) if out else text

def validate(answer,evidence,facets=(),facet_results=(),embedder=None,cross_encoder=None,quote_requested=False):
    """Every factual sentence must cite a selected same-file page and pass support."""
    from ..scoring.scorer import support
    by_source={}
    for item in evidence or ():
        file=item.get('file') or item.get('filename') or ''
        name=PurePosixPath(str(file)).name.casefold()
        page=int(item.get('citation_page',item.get('page',0)));text=str(item.get('text',''))
        if name and page>0 and text:by_source.setdefault((name,page),[]).append(item)
    checks=[];valid_sentences=[];citations=[];facet_claims={}
    grade_by_id={x.get('id'):x.get('grade') for x in facet_results or ()}
    for sentence in _sentences(answer):
        if _explicitly_unavailable(sentence) or re.fullmatch(r'I can.t verify[^.]*\.?',sentence,re.I):
            checks.append(dict(claim=sentence,supported=True,reason='explicitly_unavailable',citations=[]));valid_sentences.append(sentence);continue
        matches=list(CITATION.finditer(sentence));claim=CITATION.sub('',sentence).strip(' ,;')
        cited=[];bad_citations=[]
        for match in matches:
            name=PurePosixPath(match.group(1).strip()).name.casefold();page=int(match.group(2))
            sources=by_source.get((name,page),[])
            if not sources:bad_citations.append(dict(filename=match.group(1).strip(),page=page))
            else:cited.extend(sources)
        if not matches or bad_citations or not claim:
            checks.append(dict(claim=claim,supported=False,reason='missing_or_unbound_citation',citations=[dict(filename=m.group(1),page=int(m.group(2))) for m in matches]));continue
        quote_ok=True
        if quote_requested:
            quoted=re.findall(r'[“"]([^”"]+)[”"]',claim)
            quote_ok=bool(quoted) and all(any(q in item.get('text','') for item in cited) for q in quoted)
        support_rows=[]
        for item in cited:
            try:support_rows.append((support(claim,item.get('text',''),threshold=.52,embedder=embedder,cross_encoder=cross_encoder),item))
            except Exception:support_rows.append((dict(supported=False,support_method='unavailable'),item))
        best,best_item=max(support_rows,key=lambda x:(bool(x[0].get('supported')),x[0].get('support_method')=='exact',x[0].get('lexical_overlap',0)),default=({},{}))
        if len(cited)>1:
            try:
                combined=support(claim,' '.join(x.get('text','') for x in cited),threshold=.52,
                                 embedder=embedder,cross_encoder=cross_encoder)
                if combined.get('supported') and not best.get('supported'):
                    best=combined
                    best_item=next((x for x in cited if x.get('_facet_id') or x.get('_facet_ids')),cited[0])
            except Exception:pass
        ok=bool(quote_ok and best.get('supported'))
        check=dict(claim=claim,supported=ok,reason='supported' if ok else 'verbatim_quote_mismatch' if not quote_ok else 'unsupported_by_cited_span',
                   citations=[dict(filename=m.group(1).strip(),page=int(m.group(2))) for m in matches],
                   support_method=best.get('support_method'),missing_entities=best.get('missing_entities',[]),
                   number_mismatch=best.get('number_mismatch',False),relation_mismatch=best.get('relation_mismatch',False))
        check['text']=sentence
        checks.append(check)
        if ok:
            valid_sentences.append(sentence)
            for match in matches:
                candidates=by_source.get((PurePosixPath(match.group(1)).name.casefold(),int(match.group(2))),[])
                item=best_item if best_item in candidates else next(iter(candidates),None)
                if item:
                    cite=dict(filename=PurePosixPath(str(item.get('file') or item.get('filename'))).name,
                              page=int(item.get('citation_page',item.get('page',0))),section=item.get('section',''))
                    if cite not in citations:citations.append(cite)
                    if best_item:
                        for facet in ([best_item['_facet_id']] if best_item.get('_facet_id') else best_item.get('_facet_ids',[])):
                            facet_claims.setdefault(facet,[]).append(sentence)
    supported=[];missing=[]
    for facet in facets or ():
        fid=facet.get('id');label=facet.get('label',fid)
        if grade_by_id.get(fid)=='Incorrect' or not facet_claims.get(fid):missing.append(label)
        else:supported.append(label)
    all_claims_passed=all(x['supported'] for x in checks)
    unavailable_only=bool(checks) and all(x.get('reason')=='explicitly_unavailable' for x in checks)
    if not facets and valid_sentences and all_claims_passed and not unavailable_only:supported=['record evidence']
    complete=bool(all_claims_passed and (supported or unavailable_only))
    return dict(claim_checks=checks,supported_facets=supported,not_found_facets=missing,
        citations=citations,hallucination_check='Passed' if complete else 'Failed',audio_ready=complete)

def safe_partial(validation,facets):
    sentences=[x.get('text',x['claim']) for x in validation.get('claim_checks',[]) if x.get('supported') and x.get('reason')!='explicitly_unavailable']
    missing=list(validation.get('not_found_facets',[]))
    if missing:
        sentences.extend(f'{label}: {NOT_FOUND}' for label in missing)
    if not sentences:return NOT_FOUND
    return ' '.join(sentences)

