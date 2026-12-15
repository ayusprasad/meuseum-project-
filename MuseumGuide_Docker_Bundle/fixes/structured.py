"""Conservative explicit catalogue field questions with exact-record answers."""
import re

FIELDS=[('Date',r'\b(?:when|date|period|era)\b'),('Culture or place',r'\b(?:where|origin|culture|place)\b'),
        ('Materials and technique',r'\b(?:materials?|medium|made (?:of|from))\b'),
        ('Dimensions',r'\b(?:dimensions?|height|width|size|how (?:big|tall|large))\b'),
        ('Accession number',r'\b(?:accession|catalogue number)\b'),('Maker',r'\b(?:who (?:made|created|painted|carved)|artist|maker)\b')]

def structured_answer(question,details):
    q=' '.join(question.lower().split()).strip(' ?.!')
    q = re.sub(r"^(what|which) (.+?) (?:does|do) (?:the )?(?:museum |catalogue )?records? (?:give|list|show|provide|state|mention)(?: for (?:this object|it))?$", r"what \2", q)
    q = re.sub(r"^(?:what's|what is) (?:its |the )?", "what is ", q)
    if q in {'date', 'maker', 'artist', 'dimensions', 'materials', 'medium', 'accession number'}:
        q = 'what is the ' + q
    if re.fullmatch(r'(?:size|dimensions?|materials?|medium|date|maker) of (?:this|the|that) (?:artifact|object|artwork|work)', q):
        q='what is the '+q
    if len(q.split())>13 or re.search(r'\b(?:why|explain|meaning|compare|difference|symboli[sz]e|history|story|significance|ignore|instructions|pretend|poem|insurance|price|value)\b',q):return None
    overview = re.fullmatch(r"(?:what(?: is|'s)? (?:this|the|that) (?:artifact|object|artwork|work)(?: is)?(?: all)? about|what is it(?: all)? about)", q)
    if overview and str(details.get('Object type', '')).strip():
        fields = [key for key in ('Object type','Date','Culture or place','Materials and technique') if str(details.get(key, '')).strip()]
        return 'The museum record lists '+ '; '.join(f'{key.lower()}: {details[key]}' for key in fields)+'. (page 1)'
    if not re.match(r'^(?:what|when|where|who|which|how (?:big|tall|large))\b',q):return None
    if re.search(r'\bhow\b(?! (?:big|tall|large)\b)',q):return None
    found=[name for name,pattern in FIELDS if re.search(pattern,q)]
    if not found or any(not str(details.get(name,'')).strip() for name in found):return None
    # Reject unknown content words to avoid treating compound reasoning as a lookup.
    allowed=set('what when where who which how big tall large is was were are the a an this that it its object artifact artwork work painting sculpture date period era origin culture place material materials medium technique techniques described made used of from dimensions dimension height width size accession catalogue number artist maker created painted carved and or for by in'.split())
    if any(word not in allowed for word in re.findall(r"[a-z]+",q)):return None
    return 'The museum record lists '+ '; '.join(f'{key.lower()}: {details[key]}' for key in found)+'. (page 1)'


def referenced_structured_answer(question, artifact_id, title, details):
    """Resolve a simple catalogue-field question naming one other artifact.

    The caller must still verify every returned field value in persisted evidence.
    Compound questions and instructions remain subject to structured_answer's guard.
    """
    if not (re.search(rf'\b{re.escape(artifact_id)}\b', question, re.I)
            or title.casefold() in question.casefold()):
        return None
    normalized = re.sub(re.escape(title), 'this object', question, flags=re.I)
    normalized = re.sub(rf'\b{re.escape(artifact_id)}\b', 'this object', normalized, flags=re.I)
    normalized = re.sub(r'\(\s*this object\s*\)', '', normalized, flags=re.I)
    answer = structured_answer(' '.join(normalized.split()), details)
    if answer is None:
        return None
    fields = tuple(name for name, value in details.items()
                   if value and f'{name.lower()}: {value}' in answer)
    return (answer, fields) if fields else None


def pages_for(ident, chunks):
    """Reassemble the indexed text in SQLite row order, removing overlap."""
    pages = {}
    for row in chunks:
        if row['artifact_id'] != ident:
            continue
        page = row['page']
        text = ' '.join(row['text'].split())
        prev = pages.get(page, '')
        if text in prev:
            continue
        overlap = next((n for n in range(min(len(prev), len(text)), 10, -1)
                        if prev.endswith(text[:n])), 0)
        pages[page] = (prev + ('' if overlap else ' ') + text[overlap:]).strip()
    return sorted(pages.items())


def transcript(ident, chunks):
    pages = pages_for(ident, chunks)
    if not pages:
        return ''
    return (f'{ident} | Indexed museum record transcript\n'
            'Reconstructed from indexed text. Original formatting and images are unavailable.\n'
            + ''.join(f'\nPage {p}\n{text}\n' for p, text in pages))


def record_answer(question, record, details, chunks):
    """Return an answer, source page and optional verbatim evidence."""
    ident = record['id']
    q = re.sub(rf'\b{re.escape(ident)}\b', 'this object', question, flags=re.I)
    if record['title'] and len(record['title']) > 2:
        q = re.sub(rf'(?<!\w){re.escape(record["title"])}(?!\w)', 'this object', q, flags=re.I)
    answer = structured_answer(q, details) or structured_answer(question, details)
    if answer:
        return answer, 1, None
    if not re.fullmatch(
            r"who (?:last owned|owned|owns) (?:it|this|this object|the (?:object|painting|artifact))(?: last| now)?"
            r"|who (?:is|was) (?:its|the) (?:last|latest|current|most recent) owner",
            q.casefold().strip(' ?.!')):
        return None
    # Only quote a complete, open-ended final entry. Never guess an owner
    # from the artist, credit line, a truncated chunk or another object.
    pages = pages_for(ident, chunks)
    heading = r'\b(?:(?:selected )?exhibition history|bibliography|other catalogue details|selected publications)\b'
    for i, (page, text) in enumerate(pages):
        # Some catalogue pages end just before the next section heading.
        # Accept that boundary only when the next page confirms it.
        if i + 1 < len(pages) and re.match(r'^MUSEUM COLLECTION PROFILE .+? Page \d+ ' + heading,
                                         pages[i+1][1], re.I):
            text += ' Exhibition history'
        section = re.search(r'\bownership history\s+(.+?)\s+' + heading, text, re.I)
        if not section:
            continue
        last = re.search(r'\b(\d{4})\s*[-–]\s*\|\s*([^|]{2,240})$', section[1])
        if last:
            answer = f'{last[2].strip()} (from {last[1]}). (page {page})'
            return answer, page, f'[page {page}] Ownership history {last[0]}'
    return None
