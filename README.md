# Museum QR Guide — Streamlit deployment

This public-safe deployment is a mobile-first Streamlit app. On Android, open the app URL, allow camera access, scan one exhibit QR, and ask questions. The app parses the exhibit ID from each QR (including the older local QR links), scopes retrieval to that exhibit, and cites the profile page and museum catalogue record.

## Streamlit Cloud and the local RAG backend

The public frontend calls an authenticated HTTPS RAG API on the museum computer. That API uses local BGE embeddings, PostgreSQL/pgvector and the local Qwen model. It fails closed when the connection is missing or unavailable. Follow CLOUD_CONNECTION.md to start the backend and tunnel, configure Streamlit secrets and set up a stable named tunnel. Never commit credentials.

## Hallucination controls

- The language model can only see passages retrieved for the selected exhibit.
- Generated answers must cite retrieved passage IDs and pass a separate grounding check.
- Every answered response displays the cited PDF profile page and passage excerpt.
- Unsupported or unverified answers are withheld.

## Data and source attribution

The RAG passages and vectors are from 200 exhibit profiles (2,370 passages, 378 pages). Artwork preview images link to their museum open-access records. Review the source museums' terms and image credits before republishing or printing QR materials for a public institution. The Cleveland Museum of Art profile image records identify CC0; other providers' terms remain with those records.

## Run the local PostgreSQL + Ollama version

Open PowerShell in this folder and run:

    powershell -ExecutionPolicy Bypass -File ./run_local.ps1

The launcher prompts for the PostgreSQL password without saving it, checks that museum_guide contains 200 exhibits and 2,370 pgvector passages, starts the local Ollama service if needed, and downloads qwen3.5:2b if it is not installed. The 2B model and 4K context are configured for this laptop's available memory. It then runs Streamlit against the local PostgreSQL database and local model. Ollama stores model files in this project at local_llm/models.

The project already includes a Python environment at app/.venv. If rebuilding it on this PC, create that environment and install requirements.txt before running the launcher. The launcher prints this PC's LAN URL and pre-fills the QR generator with it, so a phone on the same Wi-Fi can open the QR link and chat with the local backend. Ollama stays loopback-only; only Streamlit binds to the LAN. Windows Firewall may need an administrator to allow TCP 8501 on a trusted private network. Camera capture and QR decoding are handled by the Streamlit page; manual exhibit selection is available if camera access is unavailable.

The deployed Streamlit Cloud app remains separate: it cannot reach this PC's localhost PostgreSQL or Ollama service. Use the local launcher when answers must be generated on this PC from its pgvector database.

## Local corrective RAG path

1. The scanned QR selects one exhibit ID.
2. The BGE-small-en-v1.5 model embeds the question. PostgreSQL ranks passages for the selected exhibit using cosine distance against BGE vectors in public.museum_bge_embeddings.
3. Local Ollama evaluates the retrieved passages for relevance. When none are relevant, it rewrites the question and repeats the exhibit-filtered search once. If no relevant passages remain, the app withholds the answer.
4. Ollama generates a concise JSON answer from the selected passages.
5. Ollama checks the draft against the same cited passages; unsupported answers are withheld.

The database query, model generation, and verification all run on this PC. No external search is used as a fallback.

The BGE index is built by build_bge_index.py from the existing PostgreSQL passages in one transaction, with model revision and passage-count checks. The original E5 index remains in museum_passages for the separate legacy backend. Run the builder again after changing the source corpus; the local guide refuses to search if the BGE index is missing or incomplete. The bundled export and original indexing workflow remain E5.

To run a sample end-to-end check without saving the PostgreSQL password:

    powershell -ExecutionPolicy Bypass -File ./verify_local_rag.ps1

The script prompts securely and prints the initial retrieval, RAG status, answer, and cited passages. Pass -Question and -ExhibitId to check another question.
