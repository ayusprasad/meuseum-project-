# Flatten only the installed production environment. The source image contains
# model weights so never publish this intermediate stage.
FROM museum-guide-folders:local AS installed
USER root
RUN set -eu; cd /usr/local/lib/python3.12/site-packages; \
    rm -rf en_core_web_sm faster_whisper/assets/silero_vad_v6.onnx onnxruntime/datasets \
      pytest pytest-*.dist-info _pytest torch/bin/test*; \
    ln -s /state/models/silero_vad_v6.onnx faster_whisper/assets/silero_vad_v6.onnx; \
    find . -type d \( -name __pycache__ -o -name tests \) -prune -exec rm -rf '{}' +; \
    rm -rf /opt/museum /app /root/.cache /var/lib/apt/lists/* /var/cache/apt/* /var/log/* /tmp/* /state /knowledge /usr/share/tesseract-ocr /usr/local/bin/museum-entrypoint /usr/local/bin/verify-content.py; \
    mkdir -p /state/models /knowledge /scan-status /run/keys; chown -R 10001:10001 /state /knowledge
FROM scratch AS runtime
COPY --from=installed / /
ENV PATH=/usr/local/bin:/usr/local/sbin:/usr/sbin:/usr/bin:/sbin:/bin LANG=C.UTF-8 PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HOME=/state/models MUSEUM_DATA_DIR=/state DOCKER_CONTAINER=true \
    STORAGE_DIR=/state/storage KNOWLEDGE_DIR=/knowledge KNOWLEDGE_TESSDATA=/state/models/ocr PYTHONPATH=/app:/state/models/python:/visitor \
    MUSEUM_BUILD_COMMIT=3daaee325edb590f93a0fd216ae2e2c6e0796f29 MUSEUM_BUILD_DATE=2026-12-14T05:08:37.1469593Z
WORKDIR /app
FROM runtime AS app
COPY live/ /app/
COPY visitor/ /visitor/
COPY seed/ /seed/
COPY glue/ /glue/
RUN python /glue/connectivity.py
USER 10001:10001
ENTRYPOINT ["python","/glue/start.py"]
CMD ["backend"]
