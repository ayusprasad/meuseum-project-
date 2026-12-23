"""Install the pinned local reranker into the existing app's model cache."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


revision = '1427fd652930e4ba29e8149678df786c240d8825'
prefix = 'hub/models--cross-encoder--mmarco-mMiniLMv2-L12-H384-v1/'
manifest = json.loads(Path('/import/ml.json').read_text(encoding='utf-8-sig'))
cache = Path(os.environ['HF_HOME']).resolve()
inputs = []
for relative, expected in manifest.items():
    if not relative.startswith(prefix):
        continue
    path = Path(relative)
    if path.parent.as_posix() == prefix + 'snapshots/' + revision:
        source = Path('/import/files') / path.name
    elif relative == prefix + 'refs/main':
        source = Path('/import/files/refs-main')
    else:
        raise ValueError('Unexpected snapshot path in model manifest')
    target = cache / path
    if not target.resolve().is_relative_to(cache) or digest(source) != expected:
        raise ValueError(f'Invalid model input for {path.name}')
    inputs.append((source, target, expected))

if len(inputs) != 7:
    raise ValueError('Incomplete multilingual reranker snapshot')
for source, target, expected in sorted(inputs, key=lambda row: row[1].name == 'main'):
    if target.is_file() and digest(target) == expected:
        continue
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as handle:
        with source.open('rb') as stream:
            shutil.copyfileobj(stream, handle, length=1048576)
    temporary = Path(handle.name)
    if digest(temporary) != expected:
        raise ValueError(f'Copy failed for {source.name}')
    temporary.replace(target)
print('Verified all seven files in the multilingual reranker cache.')
