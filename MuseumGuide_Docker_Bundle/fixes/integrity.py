"""Stable identifiers for saved catalogue evidence and scoring records."""

import hashlib


def text_hash(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def chunk_id(artifact_id, page, section, text):
    fields = (artifact_id, str(page), section or "", text)
    return text_hash("\0".join(fields))


def chunk_reference(artifact_id, chunk):
    return {
        "id": chunk_id(artifact_id, chunk["page"], chunk.get("section"), chunk["text"]),
        "artifact_id": artifact_id,
        "page": chunk["page"],
        "section": chunk.get("section") or "",
        "text": chunk["text"],
        "text_sha256": text_hash(chunk["text"]),
    }
