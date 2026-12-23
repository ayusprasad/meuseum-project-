"""Run in the app image with a dedicated loopback-only, disposable PostgreSQL DB.

Uses the real app lifespan, request middleware, PDF parser, models, queue and
vector database. Only session lookup and the staff address book are fixtures.
"""
import json
import os
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import pymupdf
from fastapi.testclient import TestClient
from backend.app import access, config, main
from backend.app.knowledge import reviews, storage
from backend.app.store import pgvector
from test_document_reviews import MANAGER, CURATOR, VISITOR


def pdf(text):
    with pymupdf.open() as doc:
        doc.new_page().insert_text((40, 60), text)
        return doc.tobytes()


def check(client, principal):
    with storage.database(True) as db:
        folder = storage.create(db, "Archive sample", "", "curator")["folder_id"]
        other = storage.create(db, "Other archive", "", "curator")["folder_id"]
    path = f"/api/folders/{folder}/documents"
    client.headers["x-csrf-token"] = "test_token"

    def sign_in(who):
        principal.return_value = dict(who, csrf_hash=access.digest("test_token"))

    def upload(name, content, status=201, previous=None):
        sign_in(CURATOR)
        data = {"replaces_doc_id": previous} if previous else {}
        response = client.post(path, files={"file": (name, content, "application/pdf")}, data=data)
        assert response.status_code == status, response.text
        return response.json().get("doc_id")

    def wait_for(key, condition):
        deadline = time.monotonic()+150
        while time.monotonic() < deadline:
            with storage.database() as db:
                doc = storage.document(db, folder, key)
            if condition(doc):
                return doc
            assert doc["index_status"] != "failed", doc["error"]
            time.sleep(.5)
        raise TimeoutError((doc["index_status"], doc["error"], main.state["readiness"]))

    def approve(key):
        sign_in(MANAGER)
        response = client.post(f"{path}/{key}/approve")
        assert response.status_code == 200, response.text
        assert response.json()["index_status"] == "queued"
        assert client.post(f"{path}/{key}/approve").status_code == 409
        doc = wait_for(key, lambda d: d["index_status"] == "indexed")
        assert doc["chunk_count"] == pgvector.inventory()[key]["chunk_count"] > 0
        print("Automatically indexed", doc["original_filename"], doc["chunk_count"], storage.search_status(doc))

    def ask(question, focus, expected=200, artifact=folder):
        sign_in(VISITOR)
        response = client.post("/api/chat", json={"folder_id": folder, "artifact_id": artifact,
                                                   "document_id": focus, "question": question})
        assert response.status_code == expected, response.text
        if expected != 200:
            return
        result = next(json.loads(part.split("data: ",1)[1]) for part in response.text.split("\n\n")
                      if part.startswith("event: result"))
        print(question, result["answer"])
        for ref in result["citations"]:
            assert ref["folder_id"] == folder
            page = client.get(f"{path}/{ref['doc_id']}/source?page={ref['page']}")
            assert ref["text"] in page.json()["text"]
        return result

    for _ in range(180):
        if main.state.get("models"):
            break
        time.sleep(.5)
    assert main.state["models"].reranker is not None
    data = pdf("MAKER\nAmelia Quince\nDATE\n1955\nNOTES\nA studio record for the archive sample.")
    key = upload("studio.pdf", data)
    upload("duplicate.pdf", data, 409)
    ask("Who made it?", key, 404)
    assert not ask("Who made it?", None)["citations"]
    assert key not in pgvector.inventory()
    print("PASS duplicate and unapproved")
    approve(key)
    assert client.get("/api/diagnostics").json()["scan_to_chat"]["status"] == "PASS"
    ask("Who made it?", key, 404, other)
    assert "Amelia Quince" in ask("Who made it?", key)["answer"]
    second = upload("note.pdf", pdf("MATERIALS AND TECHNIQUE\nviolet porcelain\nDATE\n1960\nNOTES\nThe studio archive catalogue."))
    approve(second)
    assert "violet porcelain" in ask("What is the material?", key)["answer"]
    conflict = ask("What is the date?", key)
    assert {c["doc_id"] for c in conflict["citations"]} == {key,second}
    assert all(year in conflict["answer"] for year in ["1955","1960"])
    print("PASS supporting file, folder checks and conflict")
    change = upload("revision.pdf", pdf("MAKER\nOrion Azure\nNOTES\nA corrected maker attribution from the studio."), previous=key)
    assert "Amelia Quince" in ask("Who made it?", key)["answer"]
    approve(change)
    ask("Who made it?", key, 404)
    assert key not in pgvector.inventory()
    assert any(p.read_bytes() == data for p in (storage.ROOT/".versions").glob("*.pdf"))
    assert "Orion Azure" in ask("Who made it?", change)["answer"]
    sign_in(MANAGER)
    assert client.delete(f"{path}/{second}").status_code == 200
    ask("What is the material?", second, 404)
    assert second not in pgvector.inventory()
    assert client.get(f"{path}/{second}/source?page=1").status_code == 404
    assert "violet porcelain" not in ask("Who made it?", change)["answer"]
    print("PASS replacement, archive and removal")
    wait_for(change, lambda d: d["graph_status"] == "ready")
    print("PASS background graph ready")
    # Simulate loss of a derived test index. Do not invoke the repair sweep.
    pgvector.delete_document(change)
    repaired = wait_for(change, lambda d: d["index_epoch"] > 0 and d["index_status"] == "indexed")
    assert repaired["chunk_count"] == pgvector.inventory()[change]["chunk_count"] == 1
    wait_for(change, lambda d: d["graph_status"] == "ready")
    assert "Orion Azure" in ask("Who made it?", change)["answer"]
    print("PASS automatic periodic repair without duplicates")


if __name__ == "__main__":
    assert os.getenv("VECTOR_DB_HOST") == "127.0.0.1" and os.getenv("VECTOR_DB_NAME","").startswith("proof_")
    assert not config.MYSQL_ENABLED and not os.getenv("RUST_RETRIEVAL_URL")
    with TemporaryDirectory() as base:
        config.DATA = Path(base)
        (config.DATA/"documents").mkdir()
        os.environ["DOCS_DIR"] = str(config.DATA/"documents")
        storage.ROOT = config.DATA/"storage"
        with (patch.object(access,"enabled",return_value=True), patch.object(access,"SECONDARY",False),
              patch.object(access,"principal_for") as session, patch.object(reviews,"managers",return_value=[9]),
              TestClient(main.app) as client):
            check(client,session)
