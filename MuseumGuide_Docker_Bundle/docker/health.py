"""Check the same running FastAPI process and its database connections."""
import json
import sys
from urllib.request import urlopen


def probe(path):
    with urlopen('http://127.0.0.1:8000/api/health' + path, timeout=6) as response:
        return json.load(response)


health = probe('')
ready = health['readiness']
pending = [key for key in ('database', 'mysql', 'models', 'indexes', 'ollama', 'knowledge')
           if ready.get(key) != 'ready']
if health['status'] != 'ok' or health['llm_state'] != 'warm' or pending:
    sys.exit(f"API {health['status']}, LLM {health['llm_state']}, pending {pending}")
deep = probe('/deep')
if not (deep['sqlite']['ok'] and deep['mysql']['connected'] and deep['ollama']['reachable']):
    sys.exit('SQLite, MySQL or Ollama failed the live check')
