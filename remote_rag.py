"""Streamlit server-side client for the local museum RAG API."""
import json
import os
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def settings():
    url = os.environ.get("MUSEUM_RAG_URL", "").strip().rstrip("/")
    token = os.environ.get("MUSEUM_RAG_TOKEN", "").strip()
    parsed = urlparse(url)
    if not url or not token:
        raise RuntimeError("The museum's local RAG connection is not configured.")
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment or parsed.path not in ("", "/"):
        raise RuntimeError("The museum's RAG connection must use an HTTPS origin.")
    return url, token

def call(endpoint, body=None, timeout=180):
    url, token = settings()
    data = None if body is None else json.dumps(body).encode("utf-8")
    headers = {"Authorization": "Bearer " + token, "Content-Type": "application/json"}
    access_id = os.environ.get("CLOUDFLARE_ACCESS_CLIENT_ID", "").strip()
    access_secret = os.environ.get("CLOUDFLARE_ACCESS_CLIENT_SECRET", "").strip()
    if bool(access_id) != bool(access_secret):
        raise RuntimeError("Cloudflare Access credentials are incomplete.")
    if access_id:
        headers["CF-Access-Client-Id"] = access_id
        headers["CF-Access-Client-Secret"] = access_secret
    request = Request(
        url + endpoint, data=data, headers=headers,
        method="GET" if body is None else "POST",
    )
    try:
        with build_opener(NoRedirect()).open(request, timeout=timeout) as response:
            result = json.loads(response.read(1000000).decode("utf-8"))
    except HTTPError as exc:
        if exc.code == 401:
            raise RuntimeError("The museum's local RAG connection could not authenticate.") from exc
        if exc.code == 503:
            raise RuntimeError("The museum's local model is busy or unavailable. Please retry shortly.") from exc
        raise RuntimeError(f"The museum's local RAG service returned HTTP {exc.code}.") from exc
    except (URLError, TimeoutError, OSError, ValueError) as exc:
        raise RuntimeError("The museum's local RAG service is unreachable. The museum PC and tunnel must be running.") from exc
    if not isinstance(result, dict):
        raise RuntimeError("The museum's local RAG service returned an invalid response.")
    return result

def answer_question(exhibit_id, question):
    result = call("/chat", {"exhibit_id": exhibit_id, "question": question})
    if result.get("status") not in {"accepted", "llm_abstained", "grounding_check_rejected", "no_retrieval_rows"}:
        raise RuntimeError("The museum's local RAG service could not complete the request.")
    answer = result.get("answer")
    sources = result.get("sources")
    if not isinstance(sources, list) or (answer is not None and not isinstance(answer, str)):
        raise RuntimeError("The museum's local RAG service returned an invalid response.")
    if answer and (result["status"] != "accepted" or not sources):
        raise RuntimeError("The museum's local RAG service returned an unverified answer.")
    return answer, sources, result["status"]
