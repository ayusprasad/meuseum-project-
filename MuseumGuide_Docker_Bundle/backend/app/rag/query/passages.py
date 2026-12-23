"""Select answer-bearing fields and passages from a single verified catalogue."""
import re
from pathlib import PurePosixPath

from ..integrity import chunk_reference
from ...store import scoped


def without_title(question, title):
    if title:
        question = re.sub(r'(?<!\w)' + re.escape(title) + r'(?!\w)', 'this object', question, flags=re.I)
    return ' '.join(question.casefold().split()).strip(' .?!')


def profile_lookup(question, scope, facets, chunks):
    """Use labeled specimen data without treating a discovery as a place of manufacture."""
    if len(facets) != 1:
        return None
    q = without_title(question, scope.title).removeprefix('please ')
    subject = r'(?:it|this|(?:the|this) (?:object|artifact|artefact|specimen|fossil|species))'
    facet = facets[0]['id']

    def match(row, text):
        # Keep the whole parent for bind_rows, including its original artifact and page.
        return [(dict(row, _facet_id=facet), text)]

    field = None
    if re.fullmatch(r'where (?:was|is) ' + subject + r' (?:first |originally )?(?:discovered|found|recovered)', q):
        field = ('metadata.discovery_location',)
    elif re.fullmatch(r'(?:what|which) (?:geological |geologic )?(?:period|age) (?:did ' +
                      subject + r' (?:belong to|live in)|(?:is|was) ' + subject + r' from)', q):
        field = ('metadata.geological_period', 'metadata.geological_age')
    elif re.fullmatch(r'what (?:is|was) (?:its|the) geologic(?:al)? (?:age|period)(?: of ' + subject + r')?', q):
        field = ('metadata.geological_age', 'metadata.geological_period')
    if field:
        metadata = {row['section']: row for row in scoped.metadata_passages(scope.title, scope.details)}
        for key in field:
            if key in metadata:
                row = dict(metadata[key], artifact_id=scope.artifact_id)
                return match(row, row['text'])
        return None

    definition = re.fullmatch(r'what (?:is|was) ' + subject, q)
    physical = re.fullmatch(r'(?:what are|describe) (?:its|the) physical (?:characteristics|features|traits)'
                            r'(?: of ' + subject + r')?|what (?:does|did) ' + subject + r' look like', q)
    significance = re.fullmatch(r'why (?:is|was) ' + subject + r' scientifically (?:significant|important)|'
                                r'what (?:is|was) (?:its|the) scientific significance(?: of ' + subject + r')?', q)
    if not (definition or physical or significance):
        return None
    section = 'scientific_significance' if significance else 'physical_characteristics'
    if not definition:
        for row in chunks:
            if row['section'] == section:
                heading = section.replace('_', ' ')
                text = re.sub(r'^' + heading + r'\b[\s:–—-]*', '', row['text'], flags=re.I)
                if text:
                    return match(row, text)
    if significance:
        return None
    for row in chunks:
        if row['section'] != 'about_work':
            continue
        sentences = re.split(r'(?<=[.!?])\s+(?=[A-Z“])', row['text'])
        if definition and scope.title:
            for sentence in sentences:
                if re.match(re.escape(scope.title) + r' (?:is|was)\b', sentence, re.I):
                    return match(row, sentence)
        if physical:
            description = r'\b(?:shape|surface|pattern|colou?r|texture|form|size|measures|length|width|' \
                          r'height|diameter|distinctive|anatomy|bones?|shell|teeth|limbs?|skull)\b'
            event = r'\b(?:recovered|acquired|discovered|collected|excavated|sold|exhibited)\b'
            excerpts = [sentence for sentence in sentences if re.search(description, sentence, re.I)
                        and not re.search(event, sentence, re.I)]
            if excerpts:
                return [(dict(row, _facet_id=facet), text) for text in excerpts[:3]]
    return None


def field_lookup(question, scope, facets):
    """Explicit field requests can use the same atomic rows as the vector index."""
    q = without_title(question, scope.title)
    if not facets or re.search(r'\b(?:why|explain|compare|meaning|price|value|history|significance|or)\b', q):
        return []
    fields = {
        'title': 'title', 'accession': 'accession_number', 'dated_to': 'date', 'created_in': 'culture_or_place',
        'made_of': 'materials_and_technique', 'kind': 'object_type', 'created_by': 'maker',
        'part_of': 'collection', 'credit_line': 'credit_line', 'dimension': 'dimensions',
        'image_dimensions': 'dimensions.image', 'overall_dimensions': 'dimensions.overall',
    }
    if any(f.get('section') or f['id'] not in fields for f in facets):
        return []
    # Do not turn "when was the restoration" or a question about a depicted
    # object into a lookup of the work's own date or materials.
    allowed = set(('what which when where who how big tall large wide is was were are did does do the a an '
                   'this that it its object artifact artwork work painting sculpture created make made create '
                   'painted carved used to of from and for by in on belong art collection artist original maker '
                   'creator painter accession number catalogue catalog date year period origin culture place '
                   'material materials medium technique techniques dimensions dimension height width size '
                   'measurements image overall type kind credit line funded fund acquisition donor recorded '
                   'listed give tell me please title record say about s can you describe here').split())
    if not set(re.findall(r'\w+', q)) <= allowed:
        return []
    metadata = scoped.metadata_passages(scope.title, scope.details)
    rows = []
    for facet in facets:
        prefix = 'metadata.' + fields[facet['id']]
        overview = (facet['id'] == 'kind' and len(facets) == 1 and
                    re.fullmatch(r'what is (?:it|this(?: object| artwork| work| artifact)?)', q))
        for item in metadata:
            key = item['section']
            if (key == prefix or key.startswith(prefix + '.') or
                    (overview and key in {'metadata.title', 'metadata.date', 'metadata.culture_or_place'})):
                rows.append(dict(item, artifact_id=scope.artifact_id, _facet_id=facet['id']))
    return rows


def missing_detail(question, title, details, chunks):
    """A title, a transaction, or a generic noun cannot supply a missing attribute."""
    q = without_title(question, title)
    if re.search(r'\band (?:what|where|when|how|who|which)\b', q):
        return False
    text = '\n'.join(c['text'] for c in chunks)
    if re.search(r'\b(?:who (?:was (?:the )?(?:original )?artist|painted|created|made)|(?:artist|maker|creator)(?: of this object)?$)\b', q):
        if not details.get('Maker') and not re.search(r'\b(?:painted|created|made) by |(?:artist|maker):', text, re.I):
            return True
    checks = (
        (r'\b(?:price|paid|cost|how much)\b', r'[$£€₹]\s*\d|\d[\d,.]*\s*(?:dollars?|rupees?|USD|INR|pounds?)\b'),
        (r'\b(?:commissioned|commissioner|commissioning)\b', r'\bcommission\w*\b'),
        (r'\b(?:hours?|minutes?|days?)\b', r'\b(?:hours?|minutes?|days?)\b'),
        (r'\b(?:musical notes?|pitches|notation)\b', r'\b(?:musical notes?|pitches|notation|scale|solfège)\b'),
    )
    for request, required in checks:
        if re.search(request, q) and not re.search(required, text, re.I):
            return True
    roles = r'(princess|monarch|queen|prince|woman|man|companion|heroine|figure)'
    role = (re.search(r'\b(?:name (?:of|is given to)|who (?:is|was)|identity of) (?:the |a )?' + roles + r'\b', q)
            or re.search(r'\b' + roles + r"(?:['’]s (?:full )?name| (?:called|named))\b", q))
    if role:
        person = role.group(1)
        # Identifying the role requires a name tied to it in the same sentence.
        named = r'\b(?i:' + person + r')\b(?:,| (?i:named|called|is|was|identified as))?\s+[A-Z][a-z]+'
        if not re.search(named, text):
            return True
    if re.search(r'\b(?:(?:what|which) (?:(?:type|kind|name) of )?|name of (?:the )?)(?:musical )?instrument\b', q):
        mentions = [s for s in re.split(r'(?<=[.!?])\s+|\n', text) if re.search(r'\binstrument\b', s, re.I)]
        if mentions and all(re.search(r'\b(?:an?|the) (?:musical )?instrument(?:[.,]|$)', s, re.I)
                            and not re.search(r'\b(?:called|named|such as|identified as)\b', s, re.I) for s in mentions):
            return True
    return False


def bind_rows(scope, rows):
    """Verify complete parents before returning exact excerpts from them."""
    selected = []
    for row in rows:
        source = scope.verify(row)
        ref = chunk_reference(scope.artifact_id, row)
        selected.append(dict(ref, file=source['path'], citation_page=source['page'],
                             index_version=scope.index_version, _facet_id=row['_facet_id'],
                             kind='metadata' if row['section'].startswith('metadata.') else 'parent'))
    return selected


def cite(item, excerpt):
    if not excerpt or excerpt not in item['text']:
        raise scoped.ScopeError('excerpt outside selected record')
    filename = PurePosixPath(item['file']).name
    return f"{excerpt} [{filename} p. {item['citation_page']}]"


# Words which identify a catalogue section do not establish that an individual
# entry answers the question. Match the remaining subject and constraints.
_COMMON = set(('a an the this that these those it its of on to as in or and at from for by before after during '
               'about which what who when where how why are was were is has have had would did does do might '
               'with according can could tell me please say state describe name list give showed show find '
               'artwork work art record page object artifact painting paintings painted artist museum '
               'exhibition exhibitions held organized organised organizer included appeared displayed featured shown '
               'exhibited history gallery rotation place ownership owner owned previously currently now current sold '
               'acquired acquire purchase purchased houses housed collection created made purpose primarily '
               'note curator series depicted depicts doing kind used two significant significance design '
               'verse inscription associated position positioned').split())


def _words(text, *, literal=False):
    def stem(word):
        if word.startswith('music'): return 'music'
        if word.startswith(('think','daydream','thought')) or word=='mind':return 'thought'
        if word in ('woman', 'women'): return 'woman'
        if not literal and word.endswith('ing') and len(word)>5: return word[:-3]
        if word.endswith('s') and not word.endswith('ss') and len(word)>3: return word[:-1]
        return word
    return {stem(w) for w in re.findall(r'\w+', text.casefold()) if w not in _COMMON and len(w)>1}


def literal_terms(question, title):
    """Keep the subject of a general question, without a synthetic field label."""
    q = without_title(question, title)
    if not re.match(r'^(?:(?:please )?(?:what|which|describe|tell me about))\b', q):
        return set()
    if re.search(r'\b(?:why|meaning|significance|purpose|name|identity|quote|verbatim|compare|first|last|not|never)\b', q):
        return set()
    required = _words(q, literal=True)
    if len(required) < 2 and not re.search(r'\b(?:about|describe|say|state)\b', q):
        return set()
    return required


def literal_excerpts(required, rows):
    """Use only sentences that contain every requested term in this record."""
    if not required:
        return None
    matches = []
    for row in rows:
        if row['section'] not in ('about_work', 'curator_note', 'inscription', 'note'):
            continue
        for sentence in re.split(r'(?<=[.!?])\s+(?=[A-Z“])', row['text']):
            if required <= _words(sentence, literal=True):
                matches.append((row, sentence))
    # A large number of matching sentences calls for synthesis.
    return matches if 0 < len(matches) <= 3 else None


def _events(q, rows):
    subject = _words(q)
    gallery = re.search(r'\bgallery\s+(\d+)\b', q)
    years = set(re.findall(r'\b\d{4}\b', q))
    matches = []
    for row in rows:
        entry = row['text'].removeprefix('Exhibition History: ').strip()
        if gallery and not re.search(r'\bgallery\s+'+gallery[1]+r'\b', entry, re.I):continue
        if not years.issubset(re.findall(r'\b\d{4}\b', entry)):continue
        if subject and not subject.issubset(_words(entry)):continue
        if re.search(r'\borgani[sz]ed\b',q) and not re.search(r'\borgani[sz]er\b',entry,re.I):continue
        if re.search(r'\bwhen\b',q) and not re.search(r'\b\d{4}\b',entry):continue
        matches.append((row,entry))
    if not subject and not gallery and not years and not re.search(r'\b(?:exhibitions|list|history|all|where|when)\b', q):
        return None
    return matches


def _owners(q, rows):
    matches=[]
    for row in rows:
        entry=row['text'].removeprefix('Ownership History: ').strip()
        if re.search(r'\b(?:currently|houses|current|now|housed)\b',q):
            if not re.search(r'\b\d{4}\s*[-–]\s*\|', entry):continue
        elif re.search(r'\bsold\b',q):
            if not re.search(r'\bsold\b',entry,re.I):continue
        elif re.search(r'\b(?:acquire|acquired|purchased)\b',q):
            if not re.search(r'\b(?:sold to|acquired|purchased|donated to|gifted to)\b',entry,re.I):continue
            if 'when' in q and not re.search(r'\b\d{4}\b', entry):continue
        elif 'before' in q:
            if '|' not in entry or not re.search(r'\d{4}\s*\|',entry):continue
        if not _words(q).issubset(_words(entry)):continue
        dates,separator,owner=entry.partition('|')
        if separator and 'when' in q and re.search(r'\bacquir\w*|\bpurchased\b',q):
            end=re.search(r'[-–]\s*(\d{4})\s*$',dates)
            if end and re.search(r'\bsold to\b',owner,re.I):
                matches.append((row,end[1]))
                continue
        if separator and not re.search(r'\b(?:when|history|provenance|date)\b',q):
            entry=owner.strip()
            if entry.startswith('(') and entry.endswith(')'):entry=entry[1:-1]
        matches.append((row,entry))
    return matches


def _prose(q, rows, section):
    candidates=[]
    words=_words(q)
    if section == 'about_work' and words <= {'we', 'know', 'scene', 'visual', 'description'}:
        return [(row, row['text']) for row in rows] if len(rows) == 1 else None
    # A shared subject alone does not answer an attribute question. Require
    # the item being described as well, even when a person is also mentioned.
    targets = set()
    if section == 'about_work' and re.search(r'\b(?:colou?rs?|patterns?|wearing|shape)\b', q):
        targets = words - {'color', 'colour', 'pattern', 'wear', 'shape', 'princess', 'woman', 'man', 'figure'}
        if targets and not any(targets & _words(row['text']) for row in rows):
            return []
    for row in rows:
        for sentence in re.split(r'(?<=[.!?])\s+(?=[A-Z“])',row['text']):
            tokens=_words(sentence)
            overlap=words & tokens
            if section=='curator_note':
                if re.search(r'\b(?:purpose|made for|created for|painted for|intended for)\b',q):
                    if not re.search(r'\b(?:for|purpose|intended|designed to|made to)\b',sentence,re.I):continue
                elif words and not overlap:continue
            elif section=='inscription':
                if words and not overlap:continue
            elif section=='about_work':
                if not overlap:continue
                if targets and not targets & tokens:
                    continue
                if 'wear' in words and not re.search(r'\b(?:wear\w*|worn|clad|dressed|garments?|clothing|attire)\b',sentence,re.I):
                    continue
                if re.search(r'\b(?:hold|holds|holding)\b',q) and 'hold' not in tokens:continue
                if re.search(r'\b(?:thinking|daydreaming|mind)\b',q) and not re.search(r'\b(?:think\w*|daydream\w*|mind|thought\w*)\b',sentence,re.I):continue
            else:return None
            candidates.append((len(overlap),row,sentence))
    if not candidates:return None
    best=max(candidates,key=lambda x:x[0])
    parts=[(best[1],best[2])]
    if section=='about_work' and re.search(r'\bdoing\b',q):
        tail=best[1]['text'].partition(best[2])[2]
        pronoun='she' if re.search(r'\b(?:princess|woman|girl|queen)\b',q) else 'he' if re.search(r'\b(?:prince|man|boy|monarch)\b',q) else None
        if pronoun:
            for sentence in re.split(r'(?<=[.!?])\s+',tail.strip())[:2]:
                if re.search(r'\b'+pronoun+r'\b',sentence,re.I):
                    parts.append((best[1],sentence))
                    break
    return parts


def limitation(question, title, chunks):
    """Distinguish a documented association from an explanation."""
    from ..claims import LIMITS
    q=without_title(question,title)
    source=' '.join(c['text'] for c in chunks if c['section'] in ('curator_note','about_work','inscription'))
    if re.search(r'^what is (?:an? )?.*\bseries\b',q) and not re.search(r'\bseries (?:is|of|consists|depicts|includes)\b',source,re.I):
        return LIMITS['definition']
    if q.startswith('why ') and 'associated with' in q and not re.search(r'\b(?:because|due to|since|reason|owing to|reflects)\b',source,re.I):
        return LIMITS['reason']
    if q.startswith('who ') and q.endswith('made for') and 'made for sale' in source.casefold() and not re.search(r'\b(?:buyers|purchasers|patrons|customers)\b',source,re.I):
        return LIMITS['audience']
    return ''


def select(question, scope, facets, ranked):
    """Return ordered parent/excerpt pairs, [] for unmatched constraints, or None for generation."""
    if len(facets)!=1:return None
    if facets[0]['id'] == 'record_details':
        rows = [dict(c, _facet_id=facets[0]['id']) for _, c in ranked]
        return literal_excerpts(literal_terms(question, scope.title), rows)
    if not facets[0].get('section'):return None
    section=facets[0]['section']
    q=without_title(question,scope.title)
    if re.search(r'\b(?:quote|verbatim|first|opening|compare|difference)\b',q):return None
    rows=[dict(c,_facet_id=facets[0]['id']) for _,c in ranked if c['section']==section]
    if not rows:return None
    if section in ('exhibition_history','ownership_history'):
        rows.sort(key=lambda c:c['_source_order'])
        return _events(q,rows) if section=='exhibition_history' else _owners(q,rows)
    return _prose(q,rows,section)
