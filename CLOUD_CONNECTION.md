# Public Streamlit frontend with local corrective RAG

The public Streamlit app sends only the selected exhibit ID and question through an authenticated HTTPS connection to the local RAG API. The API embeds with local BGE, searches the exhibit's vectors in PostgreSQL, evaluates and if needed rewrites the query, generates with local Qwen, and checks its answer against the selected passages. The app fails closed when the API is unavailable; it does not switch to a cloud LLM or bundled vectors for chat.

## Start a temporary demo on this PC

PostgreSQL 18, pgvector, the museum BGE index, the project Python environment, Ollama and qwen3.5:2b must already be installed. In PowerShell:

    cd 'C:\Users\ayush\Desktop\museum project'
    powershell -ExecutionPolicy Bypass -File .\start_cloud_backend.ps1 -SshTunnel

Enter the PostgreSQL password when prompted. The script starts Ollama and a loopback-only authenticated API, checks the BGE index and model, and opens an HTTPS tunnel via localhost.run. Its SSH host key is pinned to the provider's published ED25519 fingerprint. Leave the window open and keep the PC awake.

The free tunnel is temporary. The provider terminates HTTPS and can see traffic passing through its service; its random address can rotate, and there is no availability guarantee. The API uses a separate random bearer token. For ongoing use, use a stable named tunnel and an access policy.

## Connect Streamlit Cloud

In a second PowerShell window, run:

    cd 'C:\Users\ayush\Desktop\museum project'
    powershell -ExecutionPolicy Bypass -File .\show_cloud_secrets.ps1

Copy the displayed TOML values into Streamlit Cloud → app settings → Secrets, and save. They include an API bearer token: keep them private and do not paste them into GitHub, chat, screenshots or public files. The token is encrypted for the current Windows user in local_llm/private/rag-token.dpapi.

After the tunnel address changes, repeat this step to update MUSEUM_RAG_URL in Streamlit secrets. The public QR codes can keep pointing to the Streamlit app; they do not contain the tunnel address.

After editing the local RAG pipeline, apply the changes without changing the active tunnel address:

    powershell -ExecutionPolicy Bypass -File .\restart_rag_backend.ps1

The restart script checks the replacement before switching the local API and prompts for the PostgreSQL password.

## Stable deployment

Create a named Cloudflare Tunnel with a DNS hostname, point it to http://127.0.0.1:8766, and protect that hostname with a Cloudflare Access Service Auth policy. Save the tunnel connector token to a private local file and run:

    powershell -ExecutionPolicy Bypass -File .\start_cloud_backend.ps1 -NamedTunnelTokenFile 'C:\path\to\private-token.txt'

Add MUSEUM_RAG_URL, MUSEUM_RAG_TOKEN, CLOUDFLARE_ACCESS_CLIENT_ID and CLOUDFLARE_ACCESS_CLIENT_SECRET to Streamlit secrets. The client sends both the Access service token and the API bearer token. Do not publish PostgreSQL or Ollama directly. This network must allow Cloudflare tunnel egress on port 7844.

For a temporary Cloudflare demo, use -QuickTunnel instead. It is not a production service and its URL changes when restarted. The demo backend requires the bearer token even when no Cloudflare Access policy is configured.

## Where the code lives

- rag_api.py: authenticated local API; one generation at a time.
- streamlit_rag.py and bge_embeddings.py: local retrieval, relevance evaluation, corrective search and grounded generation.
- build_bge_index.py: atomic BGE vector indexing.
- remote_rag.py and streamlit_app.py: server-side HTTPS client and Streamlit UI.
- run_local.ps1: runs the local Streamlit UI without a tunnel.
- restart_rag_backend.ps1: applies local RAG code changes without replacing the active tunnel.

The API and local Ollama listen only on 127.0.0.1. The PC, PostgreSQL, Ollama, API and tunnel must remain running to serve the public frontend.
