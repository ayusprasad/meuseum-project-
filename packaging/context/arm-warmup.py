"""Give slow ARM CPUs more time to load the first prompt. User requests retain their original deadlines."""
from pathlib import Path

def patch(name, changes):
    path = Path('/app/backend/app') / name
    text = path.read_text('utf-8')
    for before, after in changes:
        if text.count(before) != 1:
            raise RuntimeError('Review startup timeout adapter for ' + name)
        text = text.replace(before, after)
    compile(text, name, 'exec')
    path.write_text(text, 'utf-8')

patch('rag/generate.py', [
    ('trace=None, strict=False, temperature=None):', 'trace=None, strict=False, temperature=None, *, startup_timeout=None):'),
    ("first_timeout=getattr(config,'FIRST_TOKEN_TIMEOUT_S',35.0)", "first_timeout=startup_timeout or getattr(config,'FIRST_TOKEN_TIMEOUT_S',35.0)"),
    ('json=request_body,timeout=90) as resp:', 'json=request_body,timeout=startup_timeout or 90) as resp:'),
])
patch('main.py', [
    ("'What material?', '[page 1] Material: bronze.'):", "'What material?', '[page 1] Material: bronze.', startup_timeout=600):"),
])
