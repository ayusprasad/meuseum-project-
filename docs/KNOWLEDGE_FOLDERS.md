# Knowledge folders

The source root defaults to `MuseumGuide_Docker_Bundle/knowledge`. Set KNOWLEDGE_DIR to a path relative to that bundle or an absolute path. Spaces are allowed. Use one ordinary directory per document. No derived files go into those directories.

Run `node scripts/migrate.cjs` for a dry run and append `--copy` to copy without overwriting. The migration manifest in `docker/knowledge-manifest.json` records both paths and SHA-256. The original dataset remains untouched. Do not migrate again after intentionally moving or editing the new sources.

A QR-bearing primary or an explicit QR override establishes an identity. The immutable registry in the state volume preserves the original ID and accession number, assigns new KN numbers and reserves retired identities. Normalized QR values must be unique. A folder may contain multiple primary files. Supplemental notes use an explicit file directive, then an artifact-ID filename such as `artifact-CMA-94979-notes.docx`, then the sole primary, then an unambiguous title or alias match at 94/100. Remaining sections are lower-priority shared context for that folder. Ambiguous sections naming multiple objects are withheld.

Optional meta.yaml

```yaml
title: Garden study
aliases: [Garden portrait]
files:
  garden.pdf:
    qr: "museum:garden:01"
    title: Garden study
    aliases: [Garden study]
  notes.docx:
    artifact: KN-000201
```

