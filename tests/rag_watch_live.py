"""Integration checks for a private, disposable project with writable /fixtures."""
import hashlib
import os
from pathlib import Path
import time
import uuid

import httpx

assert os.environ["ACCEPTANCE_PROJECT"] == "rag1222"
root = Path("/fixtures")
assert (root / ".rag-test-only").is_file()
name = "Watch regression " + uuid.uuid4().hex[:10]
path = root / name
path.mkdir()
guest = httpx.Client(base_url="http://frontend:8000", timeout=35, trust_env=False)
staff = httpx.Client(base_url="http://frontend:8000", timeout=35, trust_env=False)
login = staff.post("/api/auth/login", json={
    "username": "manager", "password": Path("/run/keys/MANAGER_PASSWORD").read_text(),
}).raise_for_status().json()
assert login["role"] == "MANAGER"
staff.headers.update({"X-CSRF-Token": login["csrf_token"]})
started = time.monotonic()


def until(label, read, seconds=160):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        value = read()
        if value:
            print(label, round(time.monotonic() - started, 2), flush=True)
            return value
        time.sleep(3)
    raise TimeoutError(label)


def discover():
    rows = guest.get("/api/artifacts", params={"search": name}).raise_for_status().json()["items"]
    return next((r["folder_id"] for r in rows if r["name"] == name), None)


def documents():
    return staff.get(url).raise_for_status().json()["items"]


def current():
    return [d for d in documents() if d["index_status"] == "indexed"]


def source(doc):
    r = guest.get(url + "/" + doc + "/source?page=1")
    return r.json()["text"] if r.status_code == 200 else ""


def writer(fname, data):
    with (path / fname).open("xb") as f:
        f.write(data)
    return path / fname


one = b"Coral observatory is in Cedar Port."
two = b"Indigo observatory is in Quartz Bay."
a = writer("catalogue.txt", one)
id_ = until("new collection", discover)
url = f"/api/folders/{id_}/documents"
assert guest.get(url).status_code in (401, 403)
[doc] = until("searchable", current)
assert source(doc["doc_id"]) == one.decode()
dup = writer("duplicate.txt", one)
bad = writer("damaged.pdf", b"%PDF-1.7\nnot a pdf\n")
until("corrupt quarantined", lambda: any(d["index_status"] == "failed" for d in documents()))
assert len(documents()) == 2 and len(current()) == 1
print("duplicate skipped", flush=True)
assert hashlib.sha256(a.read_bytes()).digest() == hashlib.sha256(one).digest()
a.write_bytes(two)
until("alias split after modification", lambda: len(current()) == 2)
ids = {source(d["doc_id"]): d["doc_id"] for d in current()}
assert set(ids) == {one.decode(), two.decode()}
dup.unlink()
until("deleted alias hidden", lambda: len(current()) == 1 and not source(ids[one.decode()]))
assert source(ids[two.decode()]) == two.decode()
a.write_bytes(one)
until("modified same path", lambda: source(ids[two.decode()]) == one.decode())
a.unlink()
bad.unlink()
until("all fixture files deleted", lambda: not documents())
assert not source(ids[two.decode()])
assert guest.get("/api/health").raise_for_status().json()["status"] == "ok"
staff.post("/api/auth/logout", json={}).raise_for_status()
print("PASS collection", id_, "documents", *ids.values())
