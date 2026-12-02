# Museum QR Guide — Streamlit deployment

This public-safe deployment is a mobile-first Streamlit app. On Android, open the app URL, allow camera access, scan one exhibit QR, and ask questions. The app parses the exhibit ID from each QR (including the older local QR links), scopes retrieval to that exhibit, and cites the profile page and museum catalogue record.

## Deploy on Streamlit Community Cloud

1. Sign in to Streamlit Community Cloud with the GitHub account that owns this repository.
2. Create an app from `ayusprasad/meuseum-project-`, branch `main`, main file `streamlit_app.py`.
3. In the app settings, add the secrets below, then deploy. The first query downloads the pinned quantized E5 ONNX model from Hugging Face; later runs use Streamlit's cache.
4. Copy the app URL from Streamlit and paste it in **Get this exhibit's QR code** to download new per-exhibit QR PNGs for public use.

```toml
LLM_API_KEY = "your Groq API key"
LLM_BASE_URL = "https://api.groq.com/openai/v1"
LLM_MODEL = "openai/gpt-oss-20b"
# Optional: reachable hosted PostgreSQL with pgvector; without this, the bundled pgvector export is searched.
DATABASE_URL = "postgresql://..."
```

No passwords or machine-specific IPs are in this repo. At runtime, the app computes a multilingual E5 query embedding, searches only passages for the selected exhibit, sends those retrieved passages to the configured LLM, and runs a second LLM grounding check before showing an answer. Add `DATABASE_URL` to use live hosted PostgreSQL/pgvector; with no database secret, it uses the bundled 384D pgvector export and exact cosine search. The local desktop PostgreSQL server is not reachable from Streamlit Cloud.

## Hallucination controls

- The language model can only see passages retrieved for the selected exhibit.
- Generated answers must cite retrieved passage IDs and pass a separate grounding check.
- Every answered response displays the cited PDF profile page and passage excerpt.
- Unsupported or unverified answers are withheld.

## Data and source attribution

The RAG passages and vectors are from 200 exhibit profiles (2,370 passages, 378 pages). Artwork preview images link to their museum open-access records. Review the source museums' terms and image credits before republishing or printing QR materials for a public institution. The Cleveland Museum of Art profile image records identify CC0; other providers' terms remain with those records.

## Local development

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
streamlit run streamlit_app.py
```

Camera scanning is handled by the phone browser's camera capture and QR decoder. The same page supports manual exhibit selection if camera access is unavailable.

