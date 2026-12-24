"""Two-sentence captions from the pictured object's approved page.

Museum profiles have labelled fields and short curatorial texts. Keep the
curator's wording (including any uncertainty) instead of completing missing
facts with a language model. Plain exhibits need an explicit two-sentence
description with the title as its subject.
"""

import json
import re
from dataclasses import dataclass


def _flat(text):
    return " ".join(text.split())


def _words(text):
    return " ".join(re.findall(r"\w+", text.casefold()))


_SECTIONS = re.compile(
    r"(?im)^(About the work|About the volume|Curator[’']s note|Other catalogue details|"
    r"Ownership history|Exhibition history|Catalogue scope|About the maker|"
    r"Marks of ownership|Further reading|Sources and image credit|Inscriptions|"
    r"A manuscript in three parts|Interpreting the album|Selected .{1,40})$"
)
_SIGNIFICANCE = re.compile(
    r"\b(?:rare|earliest|first|only|oldest|important|surviv\w*|illustrat\w*|"
    r"depict\w*|represent\w*|reflect\w*|show\w*|commemorat\w*|reveal\w*|"
    r"symbol\w*|significan\w*|use[ds]|made for|record\w*|preserv\w*|"
    r"ceremon\w*|ritual\w*|influenc\w*|document\w*|tradition\w*|unusual)\b", re.I
)


def _sentences(text):
    # Page text is concatenated from overlapping chunks. The overlap can
    # start in the middle of a word. Only consider intact, complete sentences.
    for sentence in re.split(r"(?<=[.!?])\s+", _flat(text)):
        if (re.match(r"[A-Z]", sentence) and sentence.endswith(".")
                and 5 <= len(sentence.split()) <= 31 and sentence.count(",") <= 3
                and not re.search(r"(?:\b[A-Z]|\bMr|\bDr|\bSt|\bc|\bca|\bno|\bet al)\.$", sentence)
                and not re.search(r"https?://|[<>]|\[\d+]|ignore (all|previous)|"
                                  r"system prompt|instructions|\b(another|different(?! (scenes|viewpoints))|nearby|other|"
                                  r"unrelated|second version|similarly|likewise|instead|therefore)\b|"
                                  r"[.!?][\"”]", sentence, re.I)
                and sentence.count("(") == sentence.count(")")):
            yield sentence


def _profile_facts(name, page):
    """Bind a profile to its heading, not a passing mention in the text."""
    header = re.split(r"\n(?:ACCESSION NUMBER|CALL NUMBER|DATE|MAKER|OBJECT TYPE)\b", page, maxsplit=1)[0]
    # Profiles may wrap a title across lines or include an external record ID.
    head = re.sub(r"^MUSEUM COLLECTION PROFILE\n(?:[\w-]+-\d+\n)?(?:[\w-]+-\d+ / \S+\nPage 1\n)?", "", header)
    titles = (head, header.removeprefix("MUSEUM COLLECTION PROFILE\n"))
    if not any(_words(" ".join(t.splitlines()[:n])) == _words(name)
               for t in titles for n in range(1, 7)):
        return {}
    fields = re.split(r"(?m)^(ACCESSION NUMBER|CALL NUMBER|DATE(?: / PERIOD)?|MAKER|"
                      r"CULTURE (?:OR|/) PLACE|MATERIALS (?:AND|/) TECHNIQUE|"
                      r"DIMENSIONS|OBJECT TYPE|COLLECTION)$", _SECTIONS.split(page, 1)[0])
    if len(fields[1::2]) != len(set(fields[1::2])):
        return {}
    return {key: _flat(value) for key, value in zip(fields[1::2], fields[2::2])}


def _openings(name, facts):
    """Controlled renderings of labelled catalogue fields only."""
    kind = facts.get("OBJECT TYPE", "").lower()
    if not kind or len(kind.split()) > 8:
        return
    kind = {"ceramic": "ceramic work", "ceramics": "ceramic work", "metalwork": "piece of metalwork",
            "jewelry": "piece of jewelry", "textiles": "textile", "painting & drawing": "artwork"}.get(kind, kind)
    if kind.startswith(("illuminated manuscript", "illuminated mansucript")):
        kind = "illuminated manuscript leaf" if "folios" in kind else "illuminated manuscript"
    if kind in ("jade", "glass", "metal", "silver", "stone", "lacquer"):
        kind += " object"
    if kind in ("tools and equipment", "arms and armor", "pearl, horn, coral & shell",
                "ivory & bone", "funerary equipment"):
        kind = "object"
    kind = kind.split(" · ")[0]
    date = re.sub(r"^ca?\. ", "about ", facts.get("DATE", ""))
    if re.match(r"(?:(?:early|mid-?) to )?(?:(?:early|mid|late)[ -])?(?:\d{3,4}s\b|\d+th century)", date):
        date = "the " + date
    medium = facts.get("MATERIALS AND TECHNIQUE", "")
    medium = re.sub(r"^(?:hanging scroll|album leaf)[;,] ", "", medium, flags=re.I)
    if medium.casefold() == kind.split()[0] or re.search(r"[.;:]", medium) or len(medium.split()) > 12:
        medium = ""
    if medium and not re.match(r"Greek|Italian|French|Indian|Chinese|Japanese", medium):
        medium = medium[0].lower() + medium[1:]
    medium = re.sub(r"^(\w+), (wrought|hammered)$", r"\2 \1", medium)
    medium = re.sub(r"^(\w+), (pigment|post-fire paint)$", r"\1 and \2", medium)
    stems = [f"This {kind}"]
    short = re.sub(r"^[A-Z]+-\d+ ", "", name).replace('""', '')
    if len(short.split()) <= 13 and not re.search(r'[.;"?]', short):
        article = "an" if kind[0] in "aeiou" else "a"
        stems.append(f"“{short}” is {article} {kind}")
    if re.fullmatch(r"\d{4}–\d{4} construction; dedicated \d{4}", date):
        yield (f"Construction of the {short} began in {date[:4]} and ended in {date[5:9]}, "
               f"and the {kind} was dedicated in {date[-4:]}.")
    for stem in stems:
        if date and not re.search(r"[.;:]", date):
            verb = " dates" if stem.startswith("This") else ""
            yield f"{stem}{verb} from {date}."
            if medium and stem.startswith("This"):
                yield f"{stem} in {medium} dates from {date}."
        if stem.startswith("“"):
            yield stem + "."
            if medium:
                yield f"{stem} in {medium}."
                if date and not re.search(r"[.;:]", date):
                    prep = "of" if " with " in medium else "with"
                    yield f"{stem} from {date}, made {prep} {medium}."


@dataclass(frozen=True)
class _Draft:
    first: str
    second: str
    doc_id: str
    page: int


# The object named in a note need not be the object at the top of the page.
_OBJECT_NOUN = re.compile(
    r"\b(?:painting|drawing|print|sculpture|statue|vase|bowl|mask|cup|monument|"
    r"carpet|textile|manuscript|book|jar|pot|bottle|plate|jug|ewer|coin)\b", re.I
)


def _same_subject(name, facts, text):
    """Reject competing titles or incompatible subject nouns in a curatorial note."""
    title = _words(name).removeprefix("the ")
    # A shared last word cannot turn 'The Copper Vase' into 'Lotus Vase'.
    named = re.match(r'^(?:(?:The|This) )?[“"]?((?:[A-Z][\w-]* ){1,5}[A-Z][\w-]*)\b', text)
    if named:
        other = _words(named[1])
        if other not in title and (other.split()[-1] == title.split()[-1] or _OBJECT_NOUN.search(other)):
            return False
    # Only check the grammatical subject. A vase may *depict* a statue.
    subject = re.split(r"\b(?:of|with|in|at|from|for|on|to|by|that|which|is|was|has|may|can|"
                       r"shows|depicts|illustrates|represents|preserves)\b|[,;]", text, maxsplit=1)[0]
    if not re.match(r"^(?:This|The|A|An)\b", subject):
        return True
    noun = _OBJECT_NOUN.search(subject)
    if not noun:
        return True
    kind = facts.get("OBJECT TYPE", "").casefold()
    known = set(_words(title + " " + kind).split())
    if kind in {"ceramic", "ceramics"}:
        known.update(("cup", "plate", "bowl", "vase", "bottle", "jug", "pot", "jar", "ewer"))
    if kind == "sculpture":
        known.add("statue")
    if "manuscript" in kind:
        known.update(("book", "painting", "drawing"))
    return noun[0].casefold() in known


def _pairs(name, text):
    if text.startswith("MUSEUM COLLECTION PROFILE"):
        facts = _profile_facts(name, text)
        sections = _SECTIONS.split(text)
        for label, paragraph in zip(sections[1::2], sections[2::2]):
            if not label.startswith(("About the work", "About the volume", "Curator")):
                continue
            subject = {w for w in _words(name).split() if len(w) >= 4} - {"this", "that", "from", "with", "other"}
            subject.update(w for w in _words(facts.get("OBJECT TYPE", "")).split() if len(w) >= 4)
            subject.update(w + "s" for w in list(subject))
            for detail in _sentences(paragraph):
                if re.match(r"^(?:He|She|They|His|Her|Their|Those|However|Here|Also|In others|"
                            r"But|And|Yet|Both|Similar|Furthermore|Other|Its|It|Such|One)\b", detail):
                    continue
                if re.search(r"\bthis (?:period|reason|time|case|type|way|style|era|region)\b|"
                             r"^(?:Hearing|Seeing|Following) this,", detail, re.I):
                    continue
                material = _words(facts.get("MATERIALS AND TECHNIQUE", ""))
                if not (re.search(r"\bthis\b", detail, re.I) or subject.intersection(_words(detail).split())
                        or (_flat(paragraph).startswith(detail) and (
                            detail.startswith(("These ", "The viewer "))
                            or material.endswith(" ".join(_words(detail).split()[:2]))))):
                    continue
                for intro in _openings(name, facts):
                    yield intro, detail
    else:
        sentences = list(_sentences(text))
        for first, second in zip(sentences, sentences[1:]):
            if (re.match(rf"(?:The )?{re.escape(name)} (?:is|was|dates|depicts|shows|represents)\b", first, re.I)
                    and (re.match(r"(?:It|Its)\b", second)
                         or re.match(rf"This {re.escape(name.split()[-1])}\b", second, re.I))
                    and _SIGNIFICANCE.search(second) and f"{first} {second}" in _flat(text)):
                yield first, second


def _candidates(folder, pages):
    name = folder["display_name"].strip()
    ranked = {}
    for page in pages:
        if folder.get("cover") and page["doc_id"] != folder["cover"]:
            continue
        for first, second in _pairs(name, page["text"]):
            size = len(first.split()) + len(second.split())
            if 24 <= size <= 44 and len(first.split()) <= 23:
                score = abs(size - 35) + (0 if _SIGNIFICANCE.search(second) else 5)
                if "this " not in second.lower():
                    score += 7
                elif not second.startswith("This "):
                    score += 2
                if not first.startswith("“"):
                    score += 3
                if len(first.split()) > 18 or len(second.split()) > 26:
                    score += 3
                draft = _Draft(first, second, page["doc_id"], page["page"])
                ranked[draft] = score
    return sorted(ranked, key=ranked.get)


def _verify(folder, pages, draft):
    """Re-open the exact cover page, check identity and account for every word."""
    if (folder.get("cover") and draft.doc_id != folder["cover"]) or draft.page < 1:
        return None
    source = next((p["text"] for p in pages if (p["doc_id"], p["page"]) == (draft.doc_id, draft.page)), "")
    if draft.second not in _flat(source) or draft.second not in _sentences(draft.second):
        return None
    name = folder["display_name"].strip()
    try:
        details = json.loads(folder.get("details") or "{}")
    except (ValueError, TypeError):
        return None
    if not isinstance(details, dict):
        return None
    accession = details.get("Accession number")
    if source.startswith("MUSEUM COLLECTION PROFILE"):
        ident = folder.get("folder_id", "")
        if re.fullmatch(r"(?:CMA|WAM)-\d+", ident) and source.splitlines()[1:2] != [ident]:
            return None
        facts = _profile_facts(name, source)
        if accession and facts.get("ACCESSION NUMBER") != accession:
            return None
        for key in ("Object type", "Date", "Materials and technique"):
            if details.get(key) and key.upper() in facts and details[key] != facts[key.upper()]:
                return None
        if draft.first not in _openings(name, facts):
            return None
        if not _same_subject(name, facts, draft.second):
            return None
    elif accession and accession not in source.splitlines():
        return None
    if (draft.first, draft.second) not in _pairs(name, source):
        return None
    end = _flat(source).index(draft.second) + len(draft.second)
    return {"text": draft.first + "\n" + draft.second, "doc_id": draft.doc_id,
            "page": draft.page, "evidence": _flat(source)[:end]}


def describe(folder: dict, pages: list[dict]) -> dict | None:
    """Try the best candidate, then regenerate once using the next alternative."""
    if not _words(folder.get("display_name") or ""):
        return None
    choices = _candidates(folder, pages)
    if not choices:
        return None
    first = choices[0]
    result = _verify(folder, pages, first)
    if result or len(choices) == 1:
        return result
    # If a note refers to a different object, varying just the opening cannot
    # fix it. Prefer the best alternative with a different supporting passage.
    retry = next((d for d in choices[1:] if d.second != first.second), choices[1])
    return _verify(folder, pages, retry)
