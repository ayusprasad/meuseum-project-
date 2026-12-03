"""Mobile-first Streamlit QR exhibit guide backed by the museum RAG corpus."""

from __future__ import annotations

from io import BytesIO
import hashlib
import json
import os
import re
from pathlib import Path
from urllib.parse import urlparse

import streamlit as st
import zxingcpp
from PIL import Image

from streamlit_rag import answer_question, last_rag_status, load_index, parse_exhibit_code, qr_bytes, vector_backend_label
import remote_rag


ROOT = Path(__file__).resolve().parent
st.set_page_config(page_title="Museum QR Guide", page_icon="🏛️", layout="centered")

try:
    for secret_name, env_name in [
        ("DATABASE_URL", "MUSEUM_DATABASE_URL"),
        ("LLM_API_KEY", "LLM_API_KEY"),
        ("GROQ_API_KEY", "GROQ_API_KEY"),
        ("LLM_BASE_URL", "LLM_BASE_URL"),
        ("LLM_MODEL", "LLM_MODEL"),
        ("LLM_PROVIDER", "LLM_PROVIDER"),
        ("MUSEUM_RAG_MODE", "MUSEUM_RAG_MODE"),
        ("MUSEUM_RAG_URL", "MUSEUM_RAG_URL"),
        ("MUSEUM_RAG_TOKEN", "MUSEUM_RAG_TOKEN"),
        ("CLOUDFLARE_ACCESS_CLIENT_ID", "CLOUDFLARE_ACCESS_CLIENT_ID"),
        ("CLOUDFLARE_ACCESS_CLIENT_SECRET", "CLOUDFLARE_ACCESS_CLIENT_SECRET"),
    ]:
        secret_value = st.secrets.get(secret_name, "")
        if secret_value:
            os.environ.setdefault(env_name, str(secret_value))
except Exception:
    pass

st.markdown("""
<style>
  .block-container { max-width: 820px; padding-top: 1.3rem; padding-bottom: 5rem; }
  [data-testid="stChatMessage"] { border-radius: 12px; }
</style>
""", unsafe_allow_html=True)


@st.cache_data(show_spinner=False)
def exhibit_catalogue():
    records = json.loads((ROOT / "streamlit_data" / "exhibits.json").read_text(encoding="utf-8"))
    return {item["exhibit_id"]: item for item in records}


def camera_qr():
    image = st.camera_input("Take a photo of an exhibit QR code", help="Allow camera access, frame one exhibit QR, then tap the shutter.")
    if not image:
        return None
    photo = image.getvalue()
    digest = hashlib.sha256(photo).hexdigest()
    if st.session_state.get("last_scan_digest") == digest:
        return None
    st.session_state.last_scan_digest = digest
    try:
        codes = zxingcpp.read_barcodes(Image.open(BytesIO(photo)))
    except Exception:
        return None
    for code in codes:
        found = parse_exhibit_code(code.text)
        if found:
            return found
    return None


def set_exhibit(exhibit_id: str):
    st.session_state.exhibit_id = exhibit_id
    st.session_state.chat = []
    st.query_params["exhibit"] = exhibit_id


try:
    index = load_index()
    catalogue = exhibit_catalogue()
except Exception as exc:
    st.error("The exhibit search data could not load. Refresh the page and retry.")
    st.exception(exc)
    st.stop()

if "chat" not in st.session_state:
    st.session_state.chat = []
if "exhibit_id" not in st.session_state:
    query_id = parse_exhibit_code(str(st.query_params.get("exhibit", "")))
    st.session_state.exhibit_id = query_id if query_id in index["exhibits"] else None

st.title("Museum QR Guide")
st.caption("Scan an exhibit, then ask questions grounded in its museum profile.")
llm_provider = os.environ.get("LLM_PROVIDER", "openai").strip().casefold()
remote_mode = os.environ.get("MUSEUM_RAG_MODE", "remote").strip().casefold() != "local"
llm_model = os.environ.get("LLM_MODEL", "qwen3.5:2b" if llm_provider == "ollama" else "cloud model").strip()
llm_configured = llm_provider == "ollama" or bool(
    os.environ.get("LLM_API_KEY", "").strip() or os.environ.get("GROQ_API_KEY", "").strip()
)
llm_label = f"local Ollama ({llm_model})" if llm_provider == "ollama" else (
    "cloud model configured" if llm_configured else "needs API key"
)
embedding_label = "BGE-small-en-v1.5" if llm_provider == "ollama" else "multilingual E5"
if remote_mode:
    st.caption("Answers use the museum computer's PostgreSQL, BGE embeddings and local Qwen model.")
    if not os.environ.get("MUSEUM_RAG_URL", "").strip() or not os.environ.get("MUSEUM_RAG_TOKEN", "").strip():
        st.warning("The museum's local RAG connection is not configured yet.")
else:
    st.caption(f"Vector retrieval: {vector_backend_label()} · Question embeddings: {embedding_label} · LLM answer generation: {llm_label}")
if not remote_mode and not llm_configured:
    st.info("Configure a local Ollama model or add LLM_API_KEY in Streamlit Cloud → App settings → Secrets.")

with st.expander("Scan an exhibit QR code", expanded=not bool(st.session_state.exhibit_id)):
    scanned_id = camera_qr()
    if scanned_id:
        if scanned_id in index["exhibits"]:
            set_exhibit(scanned_id)
            st.rerun()
        else:
            st.warning("That QR code is not in this exhibit collection.")

ids = sorted(index["exhibits"])
options = {f"{index['exhibits'][code]['title']} · {code}": code for code in ids}
current_id = st.session_state.exhibit_id
current_label = next((label for label, code in options.items() if code == current_id), None)
selected_label = st.selectbox("Or choose an exhibit", list(options), index=list(options).index(current_label) if current_label else 0)
selected_id = options[selected_label]
if selected_id != st.session_state.exhibit_id:
    set_exhibit(selected_id)

record = catalogue.get(selected_id, {})
payload = index["exhibits"][selected_id]
image_record = record.get("image") or {}
image_url = image_record.get("image_url")
source_url = image_record.get("source_url")

st.divider()
if image_url:
    st.image(image_url, width="stretch", caption=image_record.get("credit") or record.get("museum", ""))
st.subheader(payload.get("title") or selected_id)
st.caption(f"{payload.get('museum', record.get('museum', 'Museum'))} · {selected_id} · Accession {payload.get('accession_number', '')}")
if payload.get("description"):
    st.write(payload["description"])
if source_url:
    st.link_button("Open the museum catalogue record", source_url, width="stretch")

with st.expander("Catalogue facts"):
    for key, label in [("date", "Date"), ("maker", "Maker"), ("culture", "Culture or place"), ("material", "Materials and technique"), ("dimensions", "Dimensions"), ("object_type", "Object type"), ("collection", "Collection")]:
        value = (payload.get("fields") or {}).get(key)
        if value:
            st.markdown(f"**{label}:** {value}")

if st.session_state.chat:
    st.subheader("Exhibit chat")
    for item in st.session_state.chat:
        with st.chat_message(item["role"]):
            st.text(item["content"])
            for source in item.get("sources", []):
                with st.container(border=True):
                    st.caption(f"PDF page {source['page']} · {source['section']}")
                    st.text(source["excerpt"])
            if item.get("rag_status"):
                st.caption(f"RAG diagnostic: {item['rag_status']}")

question = st.chat_input(f"Ask about {payload.get('title') or 'this exhibit'}…", max_chars=400)
if question:
    st.session_state.chat.append({"role": "user", "content": question})
    request_error = None
    remote_status = None
    with st.spinner("Searching this exhibit's vectors and checking a grounded LLM answer…"):
        try:
            if remote_mode:
                answer, sources, remote_status = remote_rag.answer_question(selected_id, question)
            else:
                if llm_provider != "ollama" or urlparse(os.environ.get("MUSEUM_DATABASE_URL", "")).hostname not in {"127.0.0.1", "localhost", "::1"}:
                    raise RuntimeError("Local mode requires the local PostgreSQL and Ollama services.")
                answer, sources = answer_question(selected_id, question)
        except Exception as exc:
            request_error = str(exc) if remote_mode and isinstance(exc, RuntimeError) else (
                "The local model, PostgreSQL connection, or vector index could not be used. "
                "Check the server and database, then retry."
            )
            answer, sources = None, []
    if answer:
        response = answer
        rendered_sources = [{"page": source["page"], "section": source["section"], "excerpt": source["text"]} for source in sources]
    else:
        response = ("The RAG request failed: " + request_error) if request_error else "I couldn't find enough support for that question in this exhibit's profile. Try asking about its appearance, history, maker, materials, or date."
        rendered_sources = []
    status = (remote_status or ("connection_error" if request_error else last_rag_status())) if not answer else "accepted"
    st.session_state.chat.append({"role": "assistant", "content": response, "sources": rendered_sources, "rag_status": status if not answer else None})
    st.rerun()

with st.expander("Get this exhibit's QR code"):
    default_public_url = os.environ.get("APP_PUBLIC_URL", "").strip()
    try:
        default_public_url = default_public_url or st.secrets.get("APP_PUBLIC_URL", "")
    except Exception:
        pass
    public_url = st.text_input("Streamlit app URL", value=default_public_url, placeholder="Paste the deployed app URL")
    if public_url.strip():
        link = f"{public_url.rstrip('/')}?exhibit={selected_id}"
        st.image(qr_bytes(link), width=210)
        st.code(link, language=None)
        st.download_button("Download this exhibit QR", qr_bytes(link), file_name=f"{selected_id}-qr.png", mime="image/png", width="stretch")

st.caption("Answers are generated by an LLM from retrieved vector-store passages, then checked against cited evidence. Unsupported answers are withheld.")
