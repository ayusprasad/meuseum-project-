"""Search hints stay out of the evidence and never replace the visitor's question."""
import asyncio
import json
import logging
import re

import httpx

from . import generate

log = logging.getLogger("museum.retrieval")
_WIDE = re.compile(
    r"\b(?:compar\w+|contrast|differences?|similarities|(?:list|show|name|give|find|identify)\s+"
    r"(?:me\s+)?(?:all|every\w*)|(?:summari[sz]\w*|summary|overview|synopsis|sum up|recap)"
    r"|everything|(?:all|each|every|across|both)\s+(?:the\s+)?(?:documents?|files?|books?|sources?|records?))\b"
    r"|तुलना|सारांश|सभी दस्तावेज|सर्व कागदपत्र|তুলনা|সারাংশ|resum[ei]|comparar|enumera tod", re.IGNORECASE,
)

# Common catalogue lookups have exact, unambiguous equivalents and need no generation.
_FIELDS = {
    "date": ("date of creation", "when was it made", "year or period"),
    "material": ("materials", "medium and materials", "what is it made of"),
    "maker": ("maker and creator", "who created it", "artist or maker"),
    "accession number": ("accession identifier", "museum accession number", "accession no."),
}


async def expand(client, name, question, resolved, labels):
    wide = bool(_WIDE.search(question))
    if labels:
        terms = next(values for key, values in _FIELDS.items() if key in labels)
        return [f"{name} {term}" for term in terms], wide, []
    if not client:
        return [], wide, []
    instruction = (
        "For the museum folder " + json.dumps(name, ensure_ascii=False) + ", generate 3 to 5 distinct, short search queries. "
        "Preserve the visitor's meaning, language, entities, constraints and negation. Use paraphrases, "
        "synonyms and closely related terms. For multipart requests include separate subquestions. "
        "Do not answer, guess facts or introduce new names, dates or assumptions. "
        "Set wide true for folder-wide requests such as comparisons, summaries and exhaustive lists. "
        "Return steps=[] for a simple question or independent parts. ONLY if one lookup supplies "
        "the subject of another, put just the first unresolved lookup in steps. For example, for "
        "'Where did the painter of the mural train?' start with 'Who painted the mural?'. "
        "Subsequent searches depend on evidence, never plan them in advance. Use the visitor's language."
    )
    try:
        async with asyncio.timeout(35):
            result = await generate.fast_json(
                client, instruction, {"question": resolved, "original": question},
                fields={"queries": {"type": "array", "items": {"type": "string"}, "minItems": 3, "maxItems": 5},
                        "wide": {"type": "boolean"},
                        "steps": {"type": "array", "items": {"type": "string"}, "maxItems": 1}},
                predicted=240,
            )
        if result and isinstance(result["queries"], list):
            seen = {question.casefold(), resolved.casefold()}
            variants = []
            for query in result["queries"]:
                if not isinstance(query, str) or not 1 <= len(query.strip()) <= 500 or "\x00" in query:
                    continue
                query = query.strip()
                if query.casefold() not in seen:
                    variants.append(query)
                    seen.add(query.casefold())
            if 3 <= len(variants) <= 5:
                steps = result.get("steps", [])
                if (not isinstance(steps, list) or len(steps) > 1
                        or any(not isinstance(q, str) or not 1 <= len(q.strip()) <= 350
                               or "\x00" in q or "{fact}" in q for q in steps)):
                    steps = []
                return variants, wide or result["wide"] is True, steps
    except (generate.ProviderError, TimeoutError, ValueError, TypeError, AttributeError, KeyError,
            RuntimeError, httpx.HTTPError) as exc:
        log.warning("Expansion unavailable (%s), using original question", type(exc).__name__)
    return [], wide, []
