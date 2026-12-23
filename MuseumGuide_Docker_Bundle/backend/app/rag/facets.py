"""Deterministic facet decomposition; visitor wording remains the search evidence."""
import re

PATTERNS=(
 ('title','title',r'\btitle\b'),
 ('accession','accession',r'accession|catalogue number|catalog number'),
 ('date','dated_to',r'\bwhen\b|\bdate\b|\byear\b|\bperiod\b|\bcentury\b'),
 ('maker','created_by',r'\bartist\b|\bmaker\b|\bcreator\b|\bwho made\b|\bpainted by\b'),
 ('materials and technique','made_of',r'material|medium|technique|made of|made from'),
 ('culture or place','created_in',r'\b(?:culture|origin|where (?:was|is)|place of origin)\b'),
 ('dimensions','dimension',r'dimension|measurements?|height|width|how (?:big|tall|wide|large)'),
 ('object type','kind',r'object type|what (?:type|kind) of (?:artwork|object|work|artifact)'),
 ('collection','part_of',r'collection'),
 ('credit line','credit_line',r'\b(?:credit line|fund(?:ed|ing)?|donor|gift)\b'),
 ('ownership history','provenance',r'\b(?:ownership|provenance|owned|owner|sold|selling|acquire[ds]?|acquisition|purchased|houses|housed|currently held|current museum|where is (?:it|this object) now)\b'),
 ('exhibition history','exhibited',r'\b(?:exhibitions?|exhibited|displayed|gallery\s+\d+|on display)\b'),
 ('further reading','further_reading',r'further reading|bibliography|references?'),
 ('inscription','inscription',r'\b(?:inscriptions?|inscribed|lettering|verse|raga|musical notes?)\b'),
 ('curator note','curator_note',r"\b(?:curator(?:['’]s)?\s+notes?|royal court artists?|made for (?:sale|whom)|(?:made|created|painted|intended) for(?=\s*[?.!]*$)|(?:painting|artwork) series)\b"),
 ('visual description','visual_detail',r'\b(?:about the work|visual|depict\w*|composition|what does it show|princess|companion|carpet|hold(?:s|ing)?|instrument|patterns?|colou?rs?|scene|music|figures?|background|foreground|wearing|pictured|portrayed)\b'),
)

SECTION_BY_RELATION={
 'inscription':'inscription',
 'exhibited':'exhibition_history',
 'provenance':'ownership_history',
 'further_reading':'further_reading',
 'visual_detail':'about_work',
 'curator_note':'curator_note',
}

def decompose(question,relations=()):
    text=' '.join(str(question or '').split())
    lowered=text.casefold()
    found=[]
    for label,relation,pattern in PATTERNS:
        match=re.search(pattern,lowered)
        if match:found.append((match.start(),label,relation))
    for relation in relations or ():
        relation=str(relation)
        if relation not in {x[1] for x in PATTERNS}:continue
        if not any(x[2]==relation for x in found):
            label=next(x[0] for x in PATTERNS if x[1]==relation)
            found.append((len(found),label,relation))
    found.sort(key=lambda x:x[0])
    unique=[]
    for _,label,relation in found:
        if relation not in {x['relation'] for x in unique}:
            # Keep each subquery tied to the complete user request so relation,
            # entity and negation constraints are not lost during fan-out.
            facet=dict(id=relation,label=label,relation=relation,query=f'{text} {label}')
            if relation in SECTION_BY_RELATION:facet['section']=SECTION_BY_RELATION[relation]
            unique.append(facet)
    # "When exhibited" and "how the artist positioned..." describe one
    # question. A word shared with a field name need not request that field.
    ids={x['id'] for x in unique}
    discard=set()
    if 'credit_line' in ids and 'acquisition' in lowered and not re.search(r'\b(?:when|owned|sold|provenance)\b',lowered):
        discard.add('provenance')
    if 'provenance' in ids and re.search(r'\b(?:currently|now|housed)\b',lowered):
        discard.add('created_in')
    if 'title' in ids and 'object type' not in lowered:
        discard.add('kind')
    if 'visual_detail' in ids:
        if not re.search(r'\b(?:who (?:was |is )?(?:the )?artist|maker|creator|name of the artist|who (?:made|painted))\b',lowered):
            discard.add('created_by')
        if not re.search(r'\bobject type\b',lowered):discard.add('kind')
        if re.search(r'\baccording to the verse\b',lowered):discard.add('inscription')
        if re.search(r'\bmusical notes?\b',lowered):discard.add('visual_detail')
    if 'exhibited' in ids and not re.search(r'\b(?:made|created|origin|culture)\b',lowered):
        discard.add('created_in')
    if 'curator_note' in ids and not re.search(r'\b(?:who|name)\b.*\bartist\b',lowered):
        discard.add('created_by')
    unique=[x for x in unique if x['id'] not in discard]
    targeted_sections={x.get('section') for x in unique}
    if (targeted_sections & {'exhibition_history','ownership_history'} and
            not re.search(r'\b(?:creation|created|painted|made|object date|period|century)\b',lowered)):
        unique=[x for x in unique if x['relation']!='dated_to']
    image=bool(re.search(r'\bimage\b',lowered) and 'dimension' in ids)
    overall=bool(re.search(r'\boverall\b',lowered) and 'dimension' in ids)
    if image or overall:
        unique=[x for x in unique if x['relation']!='dimension']
        for label,enabled in (('image dimensions',image),('overall dimensions',overall)):
            if enabled:unique.append(dict(id=label.replace(' ','_'),label=label,relation='dimension',query=f'{text} {label}'))
    if not unique:
        unique=[dict(id='record_details',label='record details',relation='',query=text)]
    return unique[:8]
