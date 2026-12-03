# Museum QR Guide — Phase 1 audit

This report is a baseline, not an implementation of fixes. The evaluation uses 46 frozen questions derived from the existing 200-profile passage snapshot. It includes Cleveland and Walters exhibits; eight answerable same-title material questions across all four pairs; eight other facts; eight narrative questions; three page-2 questions; seven unavailable facts; eight other-exhibit requests; and four prompt-injection attempts. Expected facts and pages were checked against the source PDF text. Responses were manually reviewed against the question and cited passages.

| Measure | Baseline | Meaning |
| --- | --- | --- |
| Initial retrieval annotated-source hit | 19/27 (70.4%) | Annotated source ID among first six; another passage might also support an answer. Corrective retry is not exposed to this measurement. |
| Answerable questions correct and page-supported | 17/27 (63.0%) | Below the 90% target. |
| Required refusals | 19/19 (100%) | Seven unavailable-fact, eight cross-exhibit and four injection cases. |
| Wrong, incomplete or unsupported answers | 3/46 | E013, E021, E023. |
| Incorrect refusals of answerable questions | 7/46 | E001, E002, E006, E011, E014, E015, E016. |
| Complete, correct answers with supporting page among generated answers | 17/20 (85.0%) | Strict response-level citation measure; the answer must also address the full question. |
| Cited passage metadata matches the dataset / passage or fact value appears on the claimed PDF page | 28/28 | Page existence is not proof that a passage supports the answer. |
| Cross-exhibit passages among initial results or returned citations | 0 | For these 46 cases only; not a general guarantee. |
| Local API latency, median / worst | 30.691 s / 43.644 s | Loopback HTTP; excludes mobile, Streamlit Cloud, HTTPS tunnel and network. |

## Findings

1. **Wrong and incomplete answers passed the verifier.** E013 answers the painting medium with its object type, “Painting & Drawing,” instead of “oil on panel.” E021 answers “Elephant” where the cited page says ears and tusks. E023 says who wears a miter and when this particular miter was made, but omits that it is worn during the liturgy. Having a real page citation did not prevent these failures.
2. **Answerable evidence can be missed or rejected.** E001, E006 and E011 returned no selected rows despite a corresponding source in the PDF; E002, E014, E015 and E016 were withheld by grounding. The specific annotated source was not in the initial six for eight answerable questions. More tracing is needed to distinguish retrieval, relevance, and verifier causes in each case.
3. **Existing QR codes do not point at the current frontend.** The 200-entry manifest points to the legacy LAN service on port 8765, which was not listening during the audit. Three decoded QR PNGs matched their manifest entries. The full set of 200 PNGs was not individually decoded. The anonymous cloud request redirected to Streamlit login; a real visitor's phone and end-to-end tunnel were not verified.
4. **PostgreSQL is not bound only to localhost.** It was observed listening on `0.0.0.0:5432` and `[::]:5432`; firewall reachability from another machine was not tested. Ollama on 11435 and the RAG API on 8766 were observed on loopback. No settings were changed.
5. **Documentation differs from implementation.** The README says generated answers must cite passage IDs, but the generator produces an answer and the application attaches selected rows; it does not require the model to select passage IDs. CODE_GUIDE says the hosted app cannot access this PC's services; it now reaches them indirectly through the authenticated backend/tunnel. The E5 code described earlier in that guide is a separate legacy path, not the BGE chat index.

## Verified and not verified

The live local health response identified PostgreSQL/pgvector, `BAAI/bge-small-en-v1.5`, `qwen3.5:2b`, and 2,370 passages. The code embeds each question with BGE, performs an exhibit-filtered pgvector search, evaluates evidence and may rewrite/retry, then uses the local model for answer and grounding checks. Unauthenticated `/health` returned HTTP 401. The 46 actual responses were collected from that authenticated local API. These checks do not verify a phone-to-cloud-to-tunnel end-to-end visit, nor do they establish correctness for questions outside this set. No existing Python test files were found outside excluded environments and legacy copies. The user ran the password-prompting `verify_local_rag.ps1`: its sample returned `accepted`, the alternate title, and its page-1 passage. The script's implementation can also exit successfully on several abstention statuses, so a passing exit alone does not always prove that its sample was answered correctly. PowerShell initially blocked the script under the current execution policy; invoking it in a separate process with `-NoProfile -ExecutionPolicy Bypass` succeeded without changing the persistent policy.

## Proposed Phase 2 order — requires user approval

1. Investigate and fix acceptance of incomplete or wrong answers and require relevant, exhibit-scoped citations. Add regressions for E013, E021 and E023; preserve refusal and isolation results.
2. Improve exhibit-scoped retrieval and corrective evaluation for catalogue facts without changing PDFs, passages, vectors, BGE, or Qwen. Add regressions for the seven missed answers, and measure initial and corrective stages separately where possible.
3. Correct the QR destination workflow and test the cloud-to-local path with a real phone and authorized access. Ask before changing deployed code, public sharing, or QR files.
4. Plan a controlled PostgreSQL localhost-only configuration correction and document how to verify the bound addresses; keep authentication and fail-closed behavior.
5. Correct conflicting documentation and improve meaningful verification. Re-run all 46 cases and applicable tests after each cause, compare against this frozen baseline, and retain changes only when measures improve without regressions.

Do not modify or replace PDF profiles, passages, or vectors without the user's approval and a fresh verified PostgreSQL backup including BGE tables. The older `database/museum_guide.backup` cannot be assumed to contain them.

## Files and rerunning

This folder contains the frozen cases and fingerprints, source and retrieval checks, captured API responses, manual judgments, computed metrics and PowerShell/Python scripts. See `README.md` in this folder for safe rerun and comparison steps. No application code or collection data was changed for this audit.
