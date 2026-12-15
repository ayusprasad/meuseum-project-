FROM museum-guide-app:local AS dependencies
USER root
COPY docker/knowledge.requirements /tmp/knowledge.requirements
RUN python -m pip install --disable-pip-version-check --no-cache-dir -r /tmp/knowledge.requirements && python -m pip check
RUN python -c "import spacy; print(spacy.load('en_core_web_sm').pipe_names)"
USER museum
USER root
COPY backend/app/kg/ backend/app/kg/
COPY backend/app/knowledge/ backend/app/knowledge/
COPY fixes/integrity.py backend/app/rag/integrity.py
COPY docker/knowledge-manifest.json /app/knowledge-manifest.json
RUN python -B -c "from backend.app.knowledge.storage import build_seed; build_seed()" && chmod 444 /opt/knowledge-seed.db
USER museum
