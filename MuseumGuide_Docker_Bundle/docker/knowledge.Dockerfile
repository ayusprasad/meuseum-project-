FROM museum-guide-app:local AS original

# The immutable Vite export in the supplied base is the input to the
# dashboard compiler. Only freshly compiled assets enter the final stage.
FROM node:24-bookworm-slim AS dashboard
WORKDIR /src/MuseumGuide_Docker_Bundle/fixes
RUN npm install --no-audit --no-fund --ignore-scripts typescript@5.9.3
COPY --from=original /app/frontend/dist/ /src/docker-image-source/frontend/dist/
COPY fixes/*.js fixes/*.cjs fixes/*.jsx fixes/*.ts fixes/*.css ./
RUN node build-ui.cjs

FROM original AS ocr
USER root
COPY docker/install-paddle.sh docker/paddle.requirements docker/paddle-vl.requirements /tmp/
ARG PADDLE_OCR=auto
RUN mkdir -p /opt/paddle && sh /tmp/install-paddle.sh "$PADDLE_OCR"

FROM original AS dependencies
USER root
COPY docker/knowledge.requirements /tmp/knowledge.requirements
RUN python -m pip install --disable-pip-version-check --no-cache-dir --timeout 180 --retries 5 -r /tmp/knowledge.requirements && python -m pip check
RUN python -c "import spacy; print(spacy.load('en_core_web_sm').pipe_names)"
# PyMuPDF supplies OCR. Package the requested Latin, Devanagari and Bengali models.
RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng tesseract-ocr-hin tesseract-ocr-mar tesseract-ocr-ben tesseract-ocr-spa \
    && test -s /usr/share/tesseract-ocr/5/tessdata/eng.traineddata \
    && test -s /usr/share/tesseract-ocr/5/tessdata/hin.traineddata \
    && test -s /usr/share/tesseract-ocr/5/tessdata/mar.traineddata \
    && test -s /usr/share/tesseract-ocr/5/tessdata/ben.traineddata \
    && test -s /usr/share/tesseract-ocr/5/tessdata/spa.traineddata \
    && rm -rf /var/lib/apt/lists/*
COPY --from=ocr /opt/paddle/ /opt/paddle/
COPY docker/knowledge-adapt.py docker/knowledge-boundary.py /tmp/
RUN python -B /tmp/knowledge-adapt.py
COPY backend/app/ backend/app/
COPY docker/knowledge-manifest.json /app/knowledge-manifest.json
COPY fixes/main.py fixes/dashboard.py fixes/dashboard_semantics.py fixes/access.py fixes/reports.py backend/app/
COPY fixes/local_models.py fixes/generate.py fixes/structured.py fixes/integrity.py backend/app/rag/
COPY fixes/util.py backend/app/qr/util.py
COPY --from=dashboard /src/MuseumGuide_Docker_Bundle/fixes/folder-dist/ frontend/dist/
COPY --from=original /opt/museum/content/images/CMA-135180.webp frontend/dist/assets/
COPY docker/health.py /usr/local/bin/museum-health.py
COPY --chmod=755 docker/knowledge-entrypoint.sh /usr/local/bin/museum-entrypoint
RUN python -B /tmp/knowledge-boundary.py /app/backend/app
USER museum
ENV KNOWLEDGE_DIR=/knowledge HF_HUB_OFFLINE=1 STORAGE_DIR=/state/storage
