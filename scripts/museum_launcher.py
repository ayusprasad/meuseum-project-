"""Single owner for the museum_guide stack. Python dependencies live in its Docker images."""
import contextlib
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / 'MuseumGuide_Docker_Bundle'
LOGS = ROOT / 'logs'
LOGS.mkdir(exist_ok=True)
LOG = LOGS / 'launcher.log'
LOCK = LOGS / 'museum.lock'
STOP = LOGS / 'stop.request'
APP_SOURCE_HASH = LOGS / 'folder-image.source.sha256'
ENV = BUNDLE / '.env.docker'
DEFAULTS = BUNDLE / '.env.docker.defaults'
WINDOWS = os.name == 'nt'
MODEL = 'gemma4:e2b-it-q4_K_M'
FLAGS = subprocess.CREATE_NO_WINDOW if WINDOWS else 0


def note(message):
    print(message.encode('ascii','replace').decode(), flush=True)
    with LOG.open('a', encoding='utf8') as log:
        print(time.strftime('%Y-%m-%d %H:%M:%S'), message, file=log)


def run(*args, optional=False, capture=False, cwd=BUNDLE):
    with LOG.open('a', encoding='utf8') as log:
        r = subprocess.run(args, cwd=cwd, stdin=subprocess.DEVNULL, creationflags=FLAGS,
                           stdout=subprocess.PIPE if capture else log, stderr=log,
                           text=True, encoding='utf8', errors='replace')
    if not optional and r.returncode:
        raise RuntimeError('Command failed: '+' '.join(map(str,args))+' (see logs/launcher.log)')
    return (r.stdout or '').strip() if capture else r.returncode == 0


def compose(*args, **kwargs):
    defaults = ['--env-file', DEFAULTS.name] if DEFAULTS.exists() else []
    return run('docker', 'compose', *defaults, '--env-file', ENV.name,
               '-p', 'museum_guide', '-f', 'compose.yaml', *args, **kwargs)


def lock():
    f = LOCK.open('a+b')
    f.seek(0)
    try:
        if WINDOWS:
            import msvcrt
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    return f


def stop():
    STOP.touch()
    for _ in range(180):
        handle = lock()
        if handle:
            handle.close()
            if not _:
                compose('stop', '--timeout', '35')
            note('Museum Guide stopped. Data volumes retained.')
            return
        time.sleep(1)
    raise RuntimeError('Shutdown is still pending. See logs/launcher.log.')


def private_file(path, lines):
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600),'w',encoding='utf8') as f:
        f.write('\n'.join(lines)+'\n')


def settings():
    if not ENV.exists():
        if run('docker','volume','inspect','museum_guide_mysql_state',optional=True,capture=True):
            raise RuntimeError('Restore the existing .env.docker for this database before starting.')
        lines=[]
        for line in (BUNDLE/'.env.docker.example').read_text().splitlines():
            k=line.partition('=')[0]
            if k.endswith('_PASSWORD') or k in ('MYSQL_SESSION_SALT', 'MUSEUM_RAG_TOKEN'):
                line=k+'='+secrets.token_hex(32)
            lines.append(line)
        private_file(ENV, lines)
    lines=ENV.read_text(encoding='utf-8-sig').splitlines()
    # Keep pre-token installations and the original credentials intact. The
    # primary --env-file always wins over supplementary legacy defaults.
    if not DEFAULTS.exists():
        keys = {match[1] for line in lines if (match := re.match(r'^\s*(?:export\s+)?(\w+)\s*=\s*[^\s#]', line))}
        missing = [key for key in ('VECTOR_DB_PASSWORD', 'VECTOR_DB_ADMIN_PASSWORD') if key not in keys]
        if 'MUSEUM_RAG_TOKEN' not in keys:
            missing.append('BUNDLE_RAG_TOKEN')
        if missing:
            private_file(DEFAULTS, [key+'='+secrets.token_hex(32) for key in missing])
    return dict(s.split('=',1) for s in lines if '=' in s and not s.startswith('#'))


def lan_ip():
    candidates=[]
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
        with contextlib.suppress(OSError):
            sock.connect(('192.0.2.1',80))
            candidates.append(sock.getsockname()[0])
    with contextlib.suppress(OSError):
        candidates.extend(socket.gethostbyname_ex(socket.gethostname())[2])
    for address in candidates:
        ip=ipaddress.ip_address(address)
        if ip.is_private and not ip.is_loopback and not ip.is_link_local:
            return address
    return None


def available_port(first):
    owned=compose('port','app','8000',optional=True,capture=True)
    for port in range(first,min(first+50,65536)):
        if owned.endswith(':'+str(port)):
            return port
        with socket.socket() as sock:
            if WINDOWS:
                sock.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
            try:
                sock.bind(('0.0.0.0',port))
                return port
            except OSError:
                pass
    raise RuntimeError('No free port. Set HOST_PORT in .env.docker.')


def image(name):
    return run('docker','image','inspect','--format','{{.Id}}',name,capture=True,optional=True)


def ensure_images():
    if not image('museum-guide-app:local') and not image('museum-guide-folders:local'):
        note('Loading the supplied base image archive...')
        run('docker','load','-i','images.tar')
    for name, service in [('museum-guide-folders:local', 'app'),
                          ('museum-guide-ollama:local', 'ollama'),
                          ('museum-guide-retrieval:local', 'retrieval')]:
        marker = APP_SOURCE_HASH if service == 'app' else LOGS / (service + '-image.source.sha256')
        fingerprint = source_fingerprint(service)
        try:
            previous = marker.read_text(encoding='utf8').strip()
        except OSError:
            previous = ''
        if not image(name) or previous != fingerprint:
            note('Building '+service+' in Docker...')
            compose('build',service)
            marker.write_text(fingerprint+'\n',encoding='utf8')


def source_fingerprint(service='app'):
    digest=hashlib.sha256()
    paths=[
        BUNDLE/'docker/knowledge.Dockerfile',
        BUNDLE/'docker/knowledge.requirements',
        BUNDLE/'docker/install-paddle.sh',
        BUNDLE/'docker/paddle.requirements',
        BUNDLE/'docker/paddle-vl.requirements',
        BUNDLE/'docker/knowledge-adapt.py',
        BUNDLE/'docker/knowledge-boundary.py',
        BUNDLE/'docker/knowledge-manifest.json',
    ]
    paths.extend((BUNDLE/'backend/app').rglob('*'))
    for name in (
        'main.py','dashboard.py','dashboard_semantics.py','access.py','local_models.py',
        'generate.py','structured.py','integrity.py','util.py',
    ):
        paths.append(BUNDLE/'fixes'/name)
    paths.extend(p for p in (BUNDLE/'fixes').glob('*') if p.suffix in {'.js','.cjs','.jsx','.ts','.css'})
    paths.extend([BUNDLE/'docker/health.py', BUNDLE/'docker/knowledge-entrypoint.sh', BUNDLE/'.dockerignore'])
    if service == 'retrieval':
        rust = BUNDLE / 'retrieval-rs'
        paths = [rust/name for name in ('Cargo.toml', 'Cargo.lock', 'Dockerfile', '.dockerignore')]
        paths.extend((rust/'src').rglob('*'))
    elif service == 'ollama':
        paths = [BUNDLE/'docker/ollama.Dockerfile', BUNDLE/'docker/ollama-start.sh', BUNDLE/'.dockerignore']
    for path in sorted(set(path for path in paths if path.is_file() and '__pycache__' not in path.parts)):
        digest.update(path.relative_to(BUNDLE).as_posix().encode())
        digest.update(b'\0')
        digest.update(path.read_bytes())
    if service == 'app':
        digest.update(os.getenv('PADDLE_OCR','auto').encode())
    return digest.hexdigest()


def backup():
    # SQLite's online backup includes committed WAL pages, even when the app is running.
    if run('docker','volume','inspect','museum_guide_app_state',capture=True,optional=True):
        run('docker','run','--rm','-v','museum_guide_app_state:/state','--entrypoint','python',
            'museum-guide-folders:local','-c',"""
from pathlib import Path
import sqlite3,time
p=Path('/state/museum.db')
if p.exists():
    target=p.with_name('before-launch-'+str(time.time_ns())+'.sqlite')
    dest=sqlite3.connect(target)
    sqlite3.connect('file:/state/museum.db?mode=ro',uri=True).backup(dest)
    assert dest.execute('pragma quick_check').fetchone()[0]=='ok'
    dest.close()
    print('Backup',target)
""")


def build_ui():
    ts=ROOT/'app/mobile/node_modules/typescript/lib/typescript.js'
    if not ts.exists() and not (BUNDLE/'fixes/node_modules/typescript/lib/typescript.js').exists():
        tool=shutil.which('npm') or shutil.which('pnpm')
        if not tool:
            raise RuntimeError('Install npm or pnpm to install the TypeScript compiler.')
        run(tool,'install','--ignore-scripts','typescript@5.9.3',cwd=BUNDLE/'fixes')
    run('node','fixes/build-ui.cjs')


def owner_alive(pid):
    if WINDOWS:
        import ctypes
        from ctypes import wintypes
        kernel=ctypes.WinDLL('kernel32')
        kernel.OpenProcess.restype=wintypes.HANDLE
        handle=kernel.OpenProcess(0x100000,False,pid)
        if not handle:
            return False
        try:
            return kernel.WaitForSingleObject(wintypes.HANDLE(handle),0)==258
        finally:
            kernel.CloseHandle(wintypes.HANDLE(handle))
    return os.getppid()==pid


def supervise(pid):
    handle=lock()
    if not handle:
        note('Museum Guide is already being managed by another launcher.')
        return
    STOP.unlink(missing_ok=True)
    started=False
    def cancelled():
        return STOP.exists() or not owner_alive(pid)
    try:
        if sys.version_info<(3,10):
            raise RuntimeError('Install Python 3.10 or newer.')
        if not shutil.which('node') or int(run('node','-p','process.versions.node.split(".")[0]',capture=True))<18:
            raise RuntimeError('Install Node.js 18+ and add node to PATH.')
        if not shutil.which('docker'):
            raise RuntimeError('Install Docker Desktop or Docker Engine with Compose.')
        if not run('docker','info','--format','{{.ServerVersion}}',optional=True):
            note('Waiting for Docker Desktop...')
            run('docker','desktop','start',optional=True)
            if not run('docker','info','--format','{{.ServerVersion}}',optional=True):
                raise RuntimeError('Start Docker Desktop with the Linux engine.')
        config=settings()
        port=available_port(int(os.getenv('HOST_PORT', config.get('HOST_PORT','8000'))))
        ip=lan_ip()
        local='http://127.0.0.1:'+str(port)
        lan='http://'+(ip or '127.0.0.1')+':'+str(port)
        public=os.getenv('PUBLIC_BASE_URL') or config.get('PUBLIC_BASE_URL','')
        # Preserve an explicit deployment origin. Replace local defaults and stale private IPs.
        from urllib.parse import urlsplit
        host=urlsplit(public).hostname or ''
        try:
            use_lan=not public.startswith('https://') and ipaddress.ip_address(host).is_private
        except ValueError:
            use_lan=host in ('localhost','')
        os.environ.update(HOST_PORT=str(port),MUSEUM_BIND='0.0.0.0',
                          PUBLIC_BASE_URL=lan if use_lan else public)
        note('Preparing the dashboard on port '+str(port)+'...')
        build_ui()
        ensure_images()
        if cancelled():return
        backup()
        started=True
        note('Starting MySQL, PostgreSQL, Ollama and Museum Guide...')
        compose('up','-d','--no-build','ollama')
        if not compose('exec','-T','ollama','ollama','show',MODEL,optional=True):
            note('Downloading the local guide model for first use...')
            compose('exec','-T','ollama','ollama','pull',MODEL)
        if cancelled():return
        compose('up','-d','--no-build')
        client=urllib.request.build_opener(urllib.request.ProxyHandler({}))
        for _ in range(300):
            if cancelled():return
            try:
                with client.open(local+'/api/health',timeout=3) as r:
                    h=json.load(r)
                ready=h.get('readiness',{})
                if (h.get('status')=='ok' and h.get('llm_state')=='warm'
                    and all(ready.get(k)=='ready' for k in ('database','mysql','knowledge','indexes'))):
                    break
            except (OSError, ValueError):
                pass
            time.sleep(2)
        else:
            compose('logs','--tail','80','app',optional=True)
            raise RuntimeError('Health check timed out. See logs/launcher.log.')
        if compose('exec','-T','app','python','-c',"""
import httpx,sys
response=httpx.get('http://127.0.0.1:8000/api/auth/setup',trust_env=False)
sys.exit(0 if response.raise_for_status().json()['available'] else 1)
""",optional=True):
            compose('--profile','init','run','--rm','--no-deps','readonly_init')
            compose('exec','-T','app','python','-c',"""
import httpx,secrets,os
password=secrets.token_hex(32)
with os.fdopen(os.open('/state/manager-password.txt',os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600),'w') as f:
    f.write(password)
httpx.post('http://127.0.0.1:8000/api/auth/bootstrap',
    json={'username':'manager','password':password},timeout=30,trust_env=False).raise_for_status()
""")
            note('First manager created. The private password is in /state/manager-password.txt inside app.')
        note('Ready on '+local)
        note('Phone on the same Wi-Fi: '+lan if ip else 'No LAN address found. Connect to Wi-Fi and restart.')
        note('Keep this window open. Close it or use Stop Museum Guide to stop all four services.')
        if not cancelled() and not os.getenv('MUSEUM_NO_BROWSER'):
            webbrowser.open(local+'/')
        while not cancelled():
            time.sleep(1)
    finally:
        if started:
            note('Stopping Museum Guide...')
            compose('stop','--timeout','35')
        handle.close()


def main():
    if '--stop' in sys.argv:
        return stop()
    if '--supervise' in sys.argv:
        return supervise(int(sys.argv[-1]))
    # The supervisor survives console close long enough to stop Compose on Windows.
    offset=LOG.stat().st_size if LOG.exists() else 0
    os.environ['PYTHONUTF8']='1'
    with LOG.open('ab') as out:
        child=subprocess.Popen([sys.executable,__file__,'--supervise',str(os.getpid())],
            stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=out,creationflags=FLAGS,
            start_new_session=not WINDOWS)
    for sig in (signal.SIGINT,signal.SIGTERM):
        signal.signal(sig,lambda *_: STOP.touch())
    with LOG.open(encoding='utf8',errors='replace') as reader:
        reader.seek(offset)
        while child.poll() is None:
            for line in reader:
                if len(line)>19 and line[4:5]=='-' and line[10:11]==' ':
                    print(line[20:],end='',flush=True)
            time.sleep(.4)
        for line in reader:
            if line[4:5]=='-' and line[10:11]==' ':print(line[20:],end='',flush=True)
    return child.returncode


if __name__=='__main__':
    try:
        sys.exit(main())
    except Exception as exc:
        note(str(exc))
        sys.exit(1)
