FROM museum-guide-app:local AS dependencies
USER root
COPY docker/knowledge.requirements /tmp/knowledge.requirements
RUN python -m pip install --disable-pip-version-check --no-cache-dir -r /tmp/knowledge.requirements && python -m pip check
RUN python -c "import spacy; print(spacy.load('en_core_web_sm').pipe_names)"
USER museum
USER root
COPY backend/app/store/ backend/app/store/
COPY backend/app/kg/ backend/app/kg/
COPY backend/app/knowledge/ backend/app/knowledge/
COPY fixes/integrity.py backend/app/rag/integrity.py
COPY docker/knowledge-manifest.json /app/knowledge-manifest.json
RUN python -B -c "from backend.app.knowledge.storage import build_seed; build_seed()" && chmod 444 /opt/knowledge-seed.db
RUN --network=none HF_HUB_OFFLINE=1 HF_HOME=/opt/museum/content/models python -B -c "from backend.app.knowledge.seed_v2 import build; build()"
COPY docker/knowledge-runtime.py /app/ingest/runtime.py
COPY docker/knowledge-adapt.py docker/knowledge-boundary.py /tmp/
RUN python -B /tmp/knowledge-adapt.py
USER museum
COPY backend/app/rag/query/ backend/app/rag/query/
COPY fixes/main.py fixes/dashboard.py fixes/dashboard_semantics.py fixes/access.py backend/app/
COPY fixes/util.py backend/app/qr/util.py
COPY fixes/generate.py fixes/structured.py backend/app/rag/
COPY fixes/dist/ frontend/dist/
RUN python -B /tmp/knowledge-boundary.py /app/backend/app /app/ingest
ENV KNOWLEDGE_DIR=/knowledge HF_HUB_OFFLINE=1
