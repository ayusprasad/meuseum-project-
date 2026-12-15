# Museum Guide evaluation

Run PowerShell in the workspace root. Local Docker images for this study are frozen under the following tags.

|Image|Image ID|
|---|---|
|museum-guide-rag-baseline:local|f99007519c99d6698831f6d869bbeb6ae539cda0ab78fd8b4c5283b9559c03b1|
|museum-guide-rag-v2:local|b3bb5be0497df86d66b30a2df0df1acbfb3e59f692098d8ef83d4814ebf3df02|

The original app archive alone does not contain these derived images. Use the local tags. Avoid attaching the live source directory to the baseline. The benchmark runs inside temporary containers without mounting production databases.

* [Gold generator](gold.py) reads the mounted PDFs, original catalogue and vague set. The inputs and page-normalization snapshots are already frozen in [docs/rag](../../docs/rag). Regenerating them would invalidate comparisons.
* [Final comparison](final.ps1) runs a network-disabled retrieval pass and an application pass per frozen image. The latter uses Docker's existing museum_guide_local_private network and the local Ollama service. The JSONL files are append-only checkpoints. Completed IDs are skipped. Do not discard those rows or use final samples for tuning.
* [Analysis](report.ps1) needs the baseline image, original read-only knowledge folder for the [source check](flags.py) and saved rows. It regenerates aggregate tables, uncertainty estimates, failure ledgers, [the report](../../docs/rag_improvement_report.md) and [the review page](../../docs/rag_before_after.html). It makes no web or inference calls. The paired output uses shared observations for each metric. Rerun with `./tests/rag/report.ps1`.
* [Retrieval replay](sweep.py) tests alternative settings from cached development features. [Attribution](ablate.py) replays verification and routing on calibration only. [Prompt](oracle.py) and [threshold](tradeoff.py) results are saved. These two experiments used real local generation.
* [Upgrade tests](check.py) require a fresh disposable database. They exercise upgrade, repeat, disabled flag rollback, reactivation, graph validity, unchanged Manager fields, prefix and fusion behavior, ID scope and every corrected calibration question. [New PDF measurement](drop.py) copies the read-only collection to an ephemeral directory before adding a test file. Run `./tests/rag/verify.ps1` with the local v2 image. This needs no network, real Ollama, login or production service.

The benchmark is tied to the 200-object snapshot. It does not change mounted PDFs, credentials, production login data or live gallery events. Additional visitor questions should go into a new study.
