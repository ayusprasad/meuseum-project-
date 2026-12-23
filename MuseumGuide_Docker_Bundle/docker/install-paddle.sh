#!/bin/sh
# Isolate ML packages from the server. Offline builds retain Tesseract.
set -eu
mode=${1:-auto}
requirements=/tmp/paddle.requirements
case "$mode" in
  off) exit 0 ;;
  auto) deadline=900 ;;
  required) deadline=1800 ;;
  vl) deadline=3600; requirements=/tmp/paddle-vl.requirements ;;
  *) echo "Set PADDLE_OCR to auto, required, vl or off" >&2; exit 2 ;;
esac

export PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_NO_INPUT=1 PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK=True
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
if python -m venv /opt/paddle &&
    timeout -k 10 "$deadline" /opt/paddle/bin/python -m pip install --only-binary=:all: \
        --no-cache-dir --timeout 180 --retries 5 -r "$requirements" &&
    /opt/paddle/bin/python -m pip check &&
    timeout 90 /opt/paddle/bin/python -c 'import paddle; from paddleocr import PaddleOCR'; then
    printf '%s\n' "$mode" > /opt/paddle/ready
elif [ "$mode" = auto ]; then
    echo "PaddleOCR unavailable. Using local Tesseract. For a strict build set PADDLE_OCR=required." >&2
else
    exit 1
fi
