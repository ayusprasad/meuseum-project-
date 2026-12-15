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


## Everyday use

1. Open MuseumGuide_Docker_Bundle/knowledge in VS Code or Explorer. Use an ordinary folder such as garden-study. Avoid nested trees and cloud-only placeholders.
2. Finish copying the primary document into it. Prefer a text PDF with one unique QR, ideally on the last page. Embedded DOCX QR images are supported by the parser. For text files or absent codes, use the explicit override shown above. The scanner must see the same QR payload. A QR can be a short opaque museum ID. A normal phone camera needs a reachable link, while the in-app scanner can resolve an opaque code.
3. Wait for the folder in **Manager → Knowledge**. Scan the QR on [the museum PC](http://localhost:8000/). Add notes to the same folder and ask a new question. An existing open transcript is historical. Refresh to read the new summary.

Use one key per line in short source records. Title, Date, Maker, Material, Culture or place, Object type and Dimensions work well. Use a separate paragraph for a fact such as "Inscription: Morning light". Keep contradictory notes separate until a curator resolves them. A header or file name cannot grant access to another folder. Shared sections are lower priority than individually assigned notes. Ambiguous references are withheld. Supplement page numbers are local virtual pages after the primary record.

The original 200 folders are copies. Do not replace the whole root with an incomplete collection. An empty mount is guarded when more than five files existed, but missing individual folders represent deletions. Preserve backups. Remove a supplement to retire its facts. Removing a primary retires its artifact, preserves analytics and reserves the code. Renames within the watched root retain identity. Never reuse a historical QR for a different object. Original scanner accession numbers and dashboard record IDs are retained.

## Terminal and limits

From the VS Code project root use ./scripts/knowledge.ps1 status, watch, verify, ingest or rebuild. Watch prints snapshots every three seconds. Ingest queues a hash rescan and rebuild queues fresh indexes for all active records. Neither command waits for completion. Migrate is a dry run unless -Copy is supplied. Use the original manifest only for the initial copy. Check ./doctor.ps1 for an end-to-end diagnosis.

Set KNOWLEDGE_DIR in the terminal before launching Compose to use another complete source root. Relative paths resolve from the bundle. The internal mount is /knowledge. The worker uses watchdog polling on Docker and native notifications with a polling fallback elsewhere. The parser and file locking run in the Linux app image. Windows runs the launcher. Default KNOWLEDGE_POLL is 3 seconds, followed by a 280 ms stability check. A single low-priority worker waits for chat activity to subside, with a 650 ms quiet interval and batches of three embeddings. Continuous chat traffic can delay publication.

Defaults are KNOWLEDGE_MAX_MB 32, KNOWLEDGE_MAX_PAGES 100, KNOWLEDGE_TIMEOUT 25 seconds per parse, KNOWLEDGE_ZIP_MB 48 expanded, KNOWLEDGE_ZIP_RATIO 120 and 400,000 extracted characters. DOCX archives are limited to 1,024 entries. Macros, external entities, encrypted files, invalid containers and symlinks are rejected. No OCR is installed. Give image-only documents a text layer or supply typed notes. Filtering instruction-like lines is heuristic. Review every flagged source.

## Troubleshooting and recovery

The manager list shows file errors, flags, version, artifact IDs and counts. Queued or processing means work is pending. A duplicate QR requires correcting the duplicate, not deleting the good copy. A missing QR needs a primary or override. Invalid replacements leave the previous published version available. Recheck errors after dropping a corrected file and use Rescan now if timestamps did not change. Status and event counts are under /state/logs. The CLI reads the last completed snapshot. The manager endpoint shows in-progress status.

On first start Docker initializes the original catalogue and the version-1 graph seed. Later SQLite commits point to immutable version directories under /state/index. Old and interrupted stages may consume disk space. Do not manually remove indexes that a database backup might still reference.

Use STOP.bat before BACKUP.bat. The timestamped private archive contains the source tree and both volumes. Protect it as staff data. Environment files are excluded. Keep credentials independently protected. RESTORE.bat verifies hashes and targets an empty installation with the matching Docker image already built. It refuses to overwrite existing volumes or source folders. The restore path has not been exercised against live data.
