# Museum QR Guide — Streamlit deployment

This public-safe deployment is a mobile-first Streamlit app. On Android, open the app URL, allow camera access, scan one exhibit QR, and ask questions. The app parses the exhibit ID from each QR (including the older local QR links), scopes retrieval to that exhibit, and cites the profile page and museum catalogue record.

## Deploy on Streamlit Community Cloud

1. Sign in to Streamlit Community Cloud with the GitHub account that owns this repository.
2. Create an app from `ayusprasad/meuseum-project-`, branch `main`, main file `streamlit_app.py`.
3. Deploy. The first query downloads the pinned quantized E5 ONNX model from Hugging Face; later runs use Streamlit's cache.
4. Copy the app URL from Streamlit and paste it in **Get this exhibit's QR code** to download new per-exhibit QR PNGs for public use.

No passwords or machine-specific IPs are in this repo. The app uses the exported 384D vector data from the local pgvector index as a compressed corpus snapshot, so it runs without connecting to the developer PC. At runtime it computes query vectors with multilingual E5 and exact cosine search over only the scanned exhibit's passages. If you later provision a hosted PostgreSQL/pgvector database, you can connect the app with a Streamlit secret; the included snapshot keeps this deployment usable immediately.

## Hallucination controls

- The model embeds questions only; it does not write factual answers.
- Responses are exact text from retrieved passages or validated catalogue facts.
- Every answered response includes a PDF profile page and excerpt.
- Retrieval is restricted by exhibit ID; if no relevant text is found, the app says so.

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

