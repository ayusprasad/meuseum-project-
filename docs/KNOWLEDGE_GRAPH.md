# Evidence graph

The active SQLite database holds nodes, aliases and directed edges. Each object has a separate NetworkX multigraph. A single outward hop reaches all its facts. Nodes keep the original spelling, normalized date and dimension keys and person aliases. Matching an alias never joins objects. Shared paragraphs are indexed only for objects in their folder.

Fourteen relations cover maker, date, materials, place or culture, size, kind, collection, owner, technique, subject, inscription, style, exhibition and accession. Catalogue labels outrank explicit short notes. Rules and local English spaCy NER with a preceding relationship cue supply weaker candidates. No LLM proposes facts. Missing evidence produces no edge. Date of creation and current age are different, as are a listed culture and an exact birthplace.

Before answering, re-read the active version, document, scoped edge, destination and parent, recompute SHA-256 and compare the exact span. Never use NER guesses as definitive answers. Human accuracy is pending review in kg_review.html. Run scripts/kg_review.py inside the running application for a new seeded sample. Print the review to preserve verdicts. English rules, complex provenance and ambiguous names need human checking.
