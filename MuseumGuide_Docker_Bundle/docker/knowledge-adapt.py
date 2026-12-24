"""Retire legacy upload/QR code shipped inside the read-only base image."""
from pathlib import Path
import shutil

app = Path('/app/backend/app')
management = app / 'management.py'
staff, marker, _ = management.read_text().partition("@router.get('/curator/uploads')")
if not marker:
    raise RuntimeError('Unexpected management module in base image')
management.write_text(staff)
config = app / 'config.py'
settings = [line for line in config.read_text().splitlines() if not line.startswith(
    ('UPLOAD_MAX_MB=', 'UPLOAD_MAX_PAGES=', 'UPLOAD_QR_BASE_URL='))]
config.write_text(('\n'.join(settings) + '\n').replace(" or os.getenv('UPLOAD_QR_BASE_URL')", '')
                  .replace('UPLOAD_QR_BASE_URL or ', '').replace(' / UPLOAD_QR_BASE_URL', ''))
# Retain the immutable, verified content archive for first-start migration only.
(app / 'db/catalog.py').unlink()
shutil.rmtree('/app/ingest')
shutil.rmtree('/app/frontend/dist')
(app / 'rag/roam.py').write_text('"""Cross-folder search is disabled."""\n')

reports = app / 'reports.py'
source = reports.read_text()
reports.write_text(source[:source.index('        raw = await screenshot.read')] +
                   source[source.index('        try:\n            picture = Image.open'):].replace('io.BytesIO(raw)', 'screenshot.file'))
stt = app / 'voice/stt.py'
stt.write_text(stt.read_text().replace('MAX_BYTES=2*1024*1024', '').replace('av.open(io.BytesIO(data)', 'av.open(data'))

# Keep the original event producers available to the analytics storage overlay.
(app / 'qa_logging.py').rename(app / '_qa_logging_base.py')
