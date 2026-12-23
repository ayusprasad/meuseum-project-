"""Layout-aware catalogue parser for museum collection profile documents."""

import re

PARSER_REVISION = 'layout-v4'

FIELD_LABELS = {
    'accession number': 'Accession number',
    'date': 'Date',
    'culture': 'Culture or place',
    'culture or place': 'Culture or place',
    'place': 'Culture or place',
    'origin': 'Culture or place',
    'materials and technique': 'Materials and technique',
    'material and technique': 'Materials and technique',
    'medium': 'Materials and technique',
    'materials': 'Materials and technique',
    'dimensions': 'Dimensions',
    'object type': 'Object type',
    'type': 'Object type',
    'collection': 'Collection',
    'credit line': 'Credit line',
    'credit': 'Credit line',
    'fund': 'Credit line',
    'title': 'Title',
    'artist': 'Maker',
    'maker': 'Maker',
}
HEADINGS = {
    'about the work': 'about_work',
    'curator’s note': 'curator_note',
    "curator's note": 'curator_note',
    'curators note': 'curator_note',
    'other catalogue details': 'other_catalogue_details',
    'ownership history': 'ownership_history',
    'selected ownership history': 'ownership_history',
    'exhibition history': 'exhibition_history',
    'selected exhibition history': 'exhibition_history',
    'further reading': 'further_reading',
    'selected reading': 'further_reading',
    'inscriptions': 'inscription',
    'inscription': 'inscription',
    'about the maker': 'about_maker',
    'sources and image credit': 'sources_and_image_credit',
    'conservation': 'conservation',
}
STOP_LABELS = set(FIELD_LABELS) | set(HEADINGS)
ID_LINE = re.compile(
    r'^(?:CMA[- ]\d{4,}|[A-Z]{2,8}[- ]?\d{3,}|(?:[A-Z]{1,6}|\d{1,4})\.\d+(?:\.[A-Z0-9]+)*)$', re.I
)
LIST_SECTIONS = {'ownership_history', 'exhibition_history', 'further_reading'}
CREDIT_SUFFIX = re.compile(
    r"(?:^|\s+)([A-Z][\w.&'-]*(?:\s+[A-Z][\w.&'-]*){0,2}\s+(?:Fund|Gift|Bequest))$", re.I
)
SPLIT_BEFORE = (
    'MUSEUM COLLECTION PROFILE',
    'ACCESSION NUMBER',
    'DATE',
    'MAKER',
    'CULTURE OR PLACE',
    'MATERIALS AND TECHNIQUE',
    'DIMENSIONS',
    'OBJECT TYPE',
    'COLLECTION',
    'About the work',
    'Curator’s note',
    "Curator's note",
    'Other catalogue details',
    'Ownership history',
    'Exhibition history',
    'Further reading',
    'Inscriptions',
    'About the maker',
    'Sources and image credit',
    'Conservation',
    'Selected reading',
    'Selected ownership history',
    'Selected exhibition history',
)
FIELD_LINES = (
    'ACCESSION NUMBER',
    'DATE',
    'MAKER',
    'CULTURE OR PLACE',
    'MATERIALS AND TECHNIQUE',
    'DIMENSIONS',
    'OBJECT TYPE',
    'COLLECTION',
    'CREDIT LINE',
)

# Separate upload-only scientific profile labels from the versioned seed parser.
# Keep the source terminology. A discovery location need not be the object's origin.
PROFILE_LABELS = {
    **FIELD_LABELS,
    'specimen number': 'Specimen number',
    'geological age': 'Geological age',
    'geological period': 'Geological period',
    'discovery location': 'Discovery location',
    'formation': 'Formation',
    'taxonomic family': 'Taxonomic family',
    'scientific name': 'Scientific name',
}
PROFILE_HEADINGS = {
    **HEADINGS,
    'about the specimen': 'about_work',
    'about the object': 'about_work',
    'scientific significance': 'scientific_significance',
    'name and meaning': 'name_and_meaning',
    'physical characteristics': 'physical_characteristics',
    'discovery and identification': 'discovery',
    'selected specimen measurements': 'measurements',
    'complete research paper': 'source_text',
}
PROFILE_ID = re.compile(r'^[A-Z]{2,10}[- ]?\d{3,}\s*/\s*(?:\d|original paper\b)', re.I)


def _normalize_page(text):
    text = str(text).replace('\r', '\n')
    text = re.sub(r'\bMUSEUM COLLECTION PROFILE\b\s*', '\n', text)
    for heading in sorted(SPLIT_BEFORE, key=len, reverse=True):
        text = re.sub(r'(?<=\s)(?=\b' + re.escape(heading) + r'\b)', '\n', text)
    for label in FIELD_LINES:
        text = re.sub(r'\b(' + re.escape(label) + r')\s+', r'\1\n', text)
    text = re.sub(r'\bPage\s+\d+\s*', '\n', text)
    text = re.sub(r'(?<=\s)(?=\bCMA[- ]?\d{4,}\b)', '\n', text)
    return text


def _lines(pages):
    for page_no, page in enumerate(pages, 1):
        for line in str(page).replace('\r', '\n').splitlines():
            line = ' '.join(line.replace('\u00a0', ' ').split()).strip(' \t|')
            if line:
                yield page_no, line


def _recover_pages(raw):
    if raw.get('pages'):
        return [_normalize_page(x) for x in raw['pages']]
    # The seed catalogue contains overlapping fixed-window chunks. Remove only
    # exact suffix/prefix overlap on a page before parsing headings and fields.
    grouped = {}
    for c in raw.get('chunks', []):
        grouped.setdefault(int(c.get('page', 1)), []).append(str(c.get('text', '')))
    pages = []
    for page in sorted(grouped):
        text = ''
        for part in grouped[page]:
            part = ' '.join(part.split())
            overlap = min(len(text), len(part), 1200)
            while overlap and text[-overlap:] != part[:overlap]:
                overlap -= 1
            text += (' ' if text and not overlap else '') + part[overlap:]
        pages.append(_normalize_page(text))
    return pages


def _split_list(text, section=''):
    # Preserve each source row. Wrapped exhibition and bibliography lines are
    # rejoined, while a history row keeps its date/owner separator intact.
    lines = [re.sub(r'\s+', ' ', x).strip(' ;') for x in re.split(r'\n+', text) if x.strip(' ;')]
    items = []
    for line in lines:
        if not items:
            items.append(line)
            continue
        previous = items[-1].rstrip()
        continuation = (
            line[:1] in '([0123456789' or line[:1].islower() or not previous.endswith(('.', '!', '?', ')'))
        )
        if section == 'ownership_history':
            continuation = False
        if section == 'further_reading' and re.match(
            r'^(?:[A-Z][A-Za-z’\'-]+,\s+[A-Z]|The Cleveland Museum of Art\.)', line
        ):
            continuation = False
        if continuation:
            items[-1] += ' ' + line
        else:
            items.append(line)
    # Seed records can be flattened to one line per page. Recover boundaries
    # only at the end of a dated event or the start of another dated owner.
    if section == 'exhibition_history':
        return [part for row in items for part in re.split(r'(?<=\d{4}\)\.)\s+(?=[A-Z0-9“"])', row)]
    if section == 'ownership_history':
        return [part for row in items for part in re.split(r'\s+(?=(?:\?|\d{4})[-–](?:\?|\d{4})?\s*\|)', row)]
    return items


def _record_text(section, lines):
    return '\n'.join(lines) if section in LIST_SECTIONS else ' '.join(lines)


def parse(raw, key):
    pages = _recover_pages(raw)
    approved = raw.get('approved', False)
    labels = PROFILE_LABELS if approved else FIELD_LABELS
    headings = PROFILE_HEADINGS if approved else HEADINGS
    stop_labels = set(labels) | set(headings)
    details = dict(raw.get('details') or {})
    title = str(raw.get('title') or '').strip()
    records = []
    current_section = 'catalogue'
    current_lines = []
    current_page = 1
    fields_seen = set()
    for page, line in _lines(pages):
        if page != current_page and current_lines:
            records.append((current_section, current_page, _record_text(current_section, current_lines)))
            current_lines = []
        current_page = page
        low = line.casefold().strip(': ')
        if approved and (PROFILE_ID.match(line) or low == '/ complete source'):
            continue
        heading = next(
            (
                h
                for h in sorted(headings, key=len, reverse=True)
                if low == h or (h in HEADINGS and low.startswith(h + ' '))
            ),
            None,
        )
        if heading:
            if current_lines:
                records.append((current_section, current_page, _record_text(current_section, current_lines)))
            current_section = headings[heading]
            current_lines = []
            remainder = line[len(heading) :].strip(' :-–—')
            if heading not in HEADINGS and current_section != 'about_work':
                current_lines.append(line)
            elif remainder:
                current_lines.append(remainder)
            continue
        # Explicit key/value lines have priority. Header IDs are not accession fields.
        match = re.match(r'^([^:]{2,48})\s*:\s*(.+)$', line)
        label = labels.get(match.group(1).casefold().strip()) if match else None
        if approved and (label or low in labels):
            # Retain verbatim fields as evidence even when also indexing metadata.
            # Only page one can supply metadata because metadata is cited to page one.
            current_lines.append(line)
            if page != 1 or current_section != 'catalogue' or not match:
                continue
        if label and match:
            value = match.group(2).strip()
            if label == 'Accession number' and ID_LINE.fullmatch(value):
                details[label] = value
                fields_seen.add(label)
            elif label == 'Title':
                title = value[:180]
                fields_seen.add(label)
            else:
                details[label] = value
                fields_seen.add(label)
            continue
        if low in FIELD_LABELS:
            label = FIELD_LABELS[low]
            # Consume following lines only until the next explicit heading/label.
            continue
        if current_section == 'catalogue' and re.fullmatch(r'[A-Z][A-Z /&()-]{2,48}', line):
            label = FIELD_LABELS.get(line.casefold().strip())
            if label:
                # The next non-heading line is the value; handled by a short lookahead below.
                continue
        if (
            line.casefold().startswith('museum collection profile')
            or line.casefold() == 'the cleveland museum of art'
            or ID_LINE.fullmatch(line)
            or re.match(r'^CMA[- ]?\d{4,}(?:\s|/|$)', line, re.I)
        ):
            continue
        if (
            not title
            and current_section == 'catalogue'
            and len(line) > 2
            and (approved or not re.fullmatch(r'[A-Z][A-Z /&()-]{2,48}', line))
        ):
            title = line[:180]
        current_lines.append(line)
    if current_lines:
        records.append((current_section, current_page, _record_text(current_section, current_lines)))

    # Parse label/value blocks across line breaks, without interpreting the profile
    # header or standalone catalogue IDs as fields.
    lines = list(_lines(pages))
    for i, (page, line) in enumerate(lines):
        if approved and page != 1:
            break
        label = labels.get(line.casefold().strip(': '))
        if not label or label in fields_seen:
            continue
        value = []
        for next_page, next_line in lines[i + 1 :]:
            if approved and next_page != page:
                break
            next_low = next_line.casefold().strip(': ')
            if (
                next_low in stop_labels
                or any(next_low.startswith(h + ' ') for h in HEADINGS)
                or any(next_low.startswith(label + ' ') for label in labels)
                or (approved and next_low.partition(':')[0] in labels)
            ):
                break
            if label == 'Collection':
                attribution = re.search(
                    r'\b(?:(?:Gift|Bequest|Purchase|Donation) of|Walters Art Museum, \d{4})\b', next_line
                )
                if attribution:
                    if next_line[: attribution.start()].strip():
                        value.append(next_line[: attribution.start()].strip())
                    details['Credit line'] = next_line[attribution.start() :]
                    fields_seen.add('Credit line')
                    break
                credit = CREDIT_SUFFIX.search(next_line)
                if credit:
                    collection_value = next_line[: credit.start()].strip()
                    if collection_value:
                        value.append(collection_value)
                    details['Credit line'] = credit.group(1).strip()
                    fields_seen.add('Credit line')
                    break
            if label == 'Accession number' and not value and ID_LINE.fullmatch(next_line):
                value.append(next_line)
                break
            if next_line.casefold() in (
                'museum collection profile',
                'the cleveland museum of art',
            ) or ID_LINE.fullmatch(next_line):
                continue
            value.append(next_line)
            if label == 'Accession number' or label in ('Date', 'Object type'):
                break
        joined = ' '.join(value).strip()
        if label == 'Collection':
            credit = CREDIT_SUFFIX.search(joined)
            if credit:
                details['Credit line'] = credit.group(1).strip()
                fields_seen.add('Credit line')
                joined = joined[: credit.start()].strip()
        if joined:
            if label != 'Accession number' or ID_LINE.fullmatch(joined):
                details[label] = joined[:500]
                fields_seen.add(label)
        if label == 'Title' and joined:
            title = joined[:180]
    if title:
        details.pop('Title', None)
    details.pop('Image', None)
    if 'Accession number' in details and 'Accession number' not in fields_seen:
        # Old parser snapshots may have mistaken a profile header/footer ID for
        # the accession field. Accept it only when the explicit label is present.
        details.pop('Accession number', None)
    passages = []
    for section, page, text in records:
        if not text:
            continue
        if section in ('exhibition_history', 'further_reading', 'ownership_history'):
            items = _split_list(text, section)
            for item in items:
                if item:
                    passages.append(
                        dict(
                            page=page,
                            section=section,
                            chunk_type='list_item',
                            parent_section_id=section,
                            text=f'{section.replace("_", " ").title()}: {item}',
                        )
                    )
        else:
            # Bound paragraph size without losing the section binding.
            words = text.split()
            for start in range(0, len(words), 180):
                part = ' '.join(words[start : start + 180])
                if part:
                    passages.append(
                        dict(
                            page=page,
                            section=section,
                            chunk_type='prose',
                            parent_section_id=section,
                            text=part,
                        )
                    )
    # Preserve source content when headings were absent or only metadata was found.
    if not passages:
        for page, text in enumerate(pages, 1):
            words = text.split()
            for start in range(0, len(words), 180):
                part = ' '.join(words[start : start + 180])
                if part:
                    passages.append(
                        dict(
                            page=page,
                            section='catalogue',
                            chunk_type='prose',
                            parent_section_id='catalogue',
                            text=part,
                        )
                    )
    if approved:
        # Identical repetitions on the same page have one evidence identifier.
        passages = list({(p['page'], p['section'], p['text']): p for p in passages}.values())
    return title or key, details, passages
