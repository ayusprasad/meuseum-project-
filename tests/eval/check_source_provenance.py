"""Check emitted citation metadata against the frozen passages and PDF pages.

This does not decide whether a source entails an answer; that is reviewed separately.
"""
import json
import re
import unicodedata
from pathlib import Path

from pypdf import PdfReader

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
snapshot = ROOT / 'datasets' / 'museum_qr_guide_dataset' / 'rag_passages.jsonl'
profiles = ROOT / 'datasets' / 'museum_exhibit_pdf_profiles'

def norm(text):
    return re.sub(r'\s+', ' ', unicodedata.normalize('NFKC', text or '')).strip().casefold()

rows = {r['passage_id']: r for r in map(json.loads, snapshot.read_text(encoding='utf-8').splitlines())}
results = map(json.loads, (OUT / 'baseline_results.jsonl').read_text(encoding='utf-8').splitlines())
pdfs = {}
checks = []
for result in results:
    for source in result.get('sources', []):
        row = rows.get(source.get('chunk_id'))
        check = {'case_id': result['case_id'], 'chunk_id': source.get('chunk_id')}
        check['snapshot_match'] = bool(row and row['exhibit_id'] == result['exhibit_id'] and row['page'] == source.get('page') and row['text'] == source.get('text'))
        if row:
            name = row['profile_filename']
            if name not in pdfs:
                pdfs[name] = PdfReader(str(profiles / name))
            page = pdfs[name].pages[row['page'] - 1].extract_text()
            check['passage_text_on_pdf_page'] = norm(row['text']) in norm(page)
            # Fact records normalize PDF table headers to "Label: value";
            # the PDF can have a vertical bar instead. Check the value too.
            if ':fact-' in row['passage_id'] and ':' in row['text']:
                check['fact_value_on_pdf_page'] = norm(row['text'].split(':', 1)[1]) in norm(page)
        else:
            check['passage_text_on_pdf_page'] = False
        checks.append(check)
(OUT / 'source_provenance.json').write_text(json.dumps(checks, indent=2) + '\n', encoding='utf-8')
print('Sources:', len(checks))
print('Snapshot metadata or text mismatches:', sum(not c['snapshot_match'] for c in checks))
print('Passage full-text PDF extraction mismatches (review individually):', sum(not c['passage_text_on_pdf_page'] for c in checks))
