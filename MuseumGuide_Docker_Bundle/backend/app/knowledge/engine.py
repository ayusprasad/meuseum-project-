"""Serial, coalescing worker. Publication runs without an await on the serving loop."""
import asyncio, contextlib, json, logging, os, re, sqlite3, stat, subprocess, sys, time
from collections import defaultdict
from pathlib import Path
import yaml
from ingest.document import parse_profile, page_chunks
from ..db.sqlite_util import connect_db
from .. import kg
from ..rag.query.scope import Guard
from ..store import scoped
from . import storage, associate, digest, normalize, extract_artifact_candidate

LIMIT=int(os.getenv('KNOWLEDGE_MAX_MB','32'))*1048576
TIMEOUT=float(os.getenv('KNOWLEDGE_TIMEOUT','25'))
POLL=max(.5,float(os.getenv('KNOWLEDGE_POLL','3')))
EXT={'.pdf','.docx','.txt','.md','.png','.jpeg','.jpg','.tiff'}
log=logging.getLogger(__name__)

def placeholder(st):
    return bool(getattr(st,'st_file_attributes',0) & 0x441000)

def stamp(st):
    return f'{st.st_size}:{st.st_mtime_ns}'

def parse(path,root,expected,known):
    # Open relative to trusted directory descriptors, rejecting swapped symlinks.
    import fcntl
    with contextlib.ExitStack() as stack:
        fd=os.open(root,os.O_DIRECTORY|os.O_NOFOLLOW)
        stack.callback(os.close,fd)
        fd=os.open(path.parent.name,os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=fd)
        stack.callback(os.close,fd)
        with os.fdopen(os.open(path.name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd),'rb') as stream:
            info=os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1:raise ValueError('unsafe_path')
            if info.st_size>LIMIT:raise ValueError('file_size')
            fcntl.flock(stream,fcntl.LOCK_SH|fcntl.LOCK_NB)
            data=stream.read(LIMIT+1)
            if len(data)!=info.st_size or expected!=stamp(os.fstat(stream.fileno())):raise BlockingIOError()
    if not data:raise ValueError('empty_file')
    sha=digest(data)
    if path.name=='meta.yaml':
        if len(data)>65536 or any(isinstance(x,yaml.tokens.AliasToken) for x in yaml.scan(data)):raise ValueError('invalid_meta')
        meta=yaml.safe_load(data)
        for opt in [meta,*meta.get('files',{}).values()]:
            aliases=opt.get('aliases',[])
            if not isinstance(aliases,list) or len(aliases)>50 or any(not isinstance(a,str) for a in aliases):raise ValueError('invalid_meta')
            for k in ('title','artifact','artifact_id','qr'):
                if k in opt and not isinstance(opt[k],str):raise ValueError('invalid_meta')
        raw={'meta':meta}
    elif (sha,path.suffix.lower()) in known:
        raw=known[sha,path.suffix.lower()]['raw']
    else:
        env={k:v for k,v in os.environ.items() if k.startswith('KNOWLEDGE_') or k in ('PATH','LANG')}
        out=subprocess.run([sys.executable,'-I','-B',str(Path(__file__).with_name('parse.py')),path.suffix.lower()],
            env=dict(env,OPENBLAS_NUM_THREADS='1'),input=data,capture_output=True,timeout=TIMEOUT,check=True)
        raw=json.loads(out.stdout.splitlines()[-1])
        if 'error' in raw:raise ValueError(raw['error'])
    return dict(raw=raw,sha=sha,stamp=expected,doc='')

def profile(raw,key):
    if 'chunks' in raw:return raw['title'],dict(raw['details']),raw['chunks']
    pages=raw['pages']
    title,details=parse_profile(pages[0],key)
    lines=[s.strip(' #\t') for s in '\n'.join(pages).splitlines() if s.strip()]
    if title==key:title=lines[0][:150]
    for line in lines:
        k,_,v=line.partition(':')
        if not v.strip():continue
        label=kg.LABELS.get(k.casefold().strip())
        if k.lower()=='title':title=v.strip()[:180]
        elif label:details.setdefault(label,v.strip()[:500])
    return title,details,list(page_chunks(pages,key))

class Engine:
    def __init__(self,state,data,remove,sync,root=None):
        self.state,self.data,self.remove,self.sync=state,data,remove,sync
        self.root=Path(root or os.getenv('KNOWLEDGE_DIR','./knowledge')).absolute()
        self.db=data/'museum.db'
        self.wake=asyncio.Event()
        self.report={'status':'queued','documents':[]}
        self.files={}
        with contextlib.closing(connect_db(self.db,readonly=True)) as db:
            for p,sha,d,r,s in db.execute('select * from knowledge_files'):
                self.files[p]=dict(sha=sha,doc=d,raw=json.loads(r),stamp=s)
        self.last={};self.pending={};self.stamps=None
        (data/'logs').mkdir(exist_ok=True)
        self.log=data/'logs'/'knowledge.log'
        self.status=data/'logs'/'knowledge.json'
        if self.status.exists():
            with contextlib.suppress(ValueError, OSError, KeyError):
                for entry in json.loads(self.status.read_text())['documents']:
                    for a in entry['artifacts']:self.last[a]=entry.get('last_ingested') or time.time()

    def idle(self):
        while (self.state['chat_active'] or time.monotonic()<self.state.get('chat_quiet_after',0)) and not self.state['stopping']:time.sleep(.08)
        if self.state['stopping']:raise InterruptedError()

    def inventory(self):
        if self.root.is_symlink() or not self.root.is_dir():raise ValueError('missing_mount')
        stamps={}
        marker=Path('/scan-status/placeholders.json')
        blocked=set(json.loads(marker.read_text(encoding='utf-8-sig'))) if marker.is_file() else set()
        for folder in self.root.iterdir():
            if folder.name.startswith(('.','~')):continue
            if folder.is_symlink():stamps[folder.name+'/!']='unsafe';continue
            if not folder.is_dir():continue
            for path in folder.iterdir():
                if path.name.startswith(('.','~')) or (path.suffix.lower() not in EXT and path.name!='meta.yaml'):continue
                info=path.lstat()
                rel=folder.name+'/'+path.name
                stamps[rel]='placeholder' if placeholder(info) or rel in blocked else stamp(info) if stat.S_ISREG(info.st_mode) else 'unsafe'
        if not stamps and len(self.files)>5:raise ValueError('empty_mount')
        return stamps

    def prepare(self,stamps,command):
        self.idle()
        time.sleep(.28)
        if stamps!=self.inventory():raise BlockingIOError()
        previous=self.files
        files={};errors={};groups=defaultdict(dict);changes={};reports=[]
        known={(x['sha'],Path(p).suffix.lower()):x for p,x in previous.items()}
        for p,s in stamps.items():
            old=previous.get(p)
            if self.stamps is not None and old and s==old['stamp'] and not command:files[p]=old;continue
            self.idle()
            try:
                if s=='unsafe':raise ValueError('unsafe_path')
                if s=='placeholder':raise ValueError('placeholder')
                files[p]=parse(self.root/p,self.root,s,known)
            except BlockingIOError:raise
            except Exception as exc:
                code=str(exc) if re.fullmatch('[a-z_]{3,32}',str(exc)) else 'timeout' if isinstance(exc,subprocess.TimeoutExpired) else 'invalid_document'
                errors[p]=code
                if old:files[p]=old
        for p in stamps:
            folder,name=p.split('/',1)
            groups[folder][name]=files.get(p)
        with contextlib.closing(connect_db(self.db,readonly=True)) as db:
            registry={k:(a,n,d,s,v) for k,a,n,d,s,v,_ in db.execute('select * from knowledge_registry')}
            mixed=scoped.unmapped(db)
            active={a:(v,f,h) for a,v,f,h,_ in db.execute('select * from knowledge_state')}
        seq=max((x[3] for x in registry.values()),default=0)
        used={};keep=set()
        # Existing owners have priority over a newly copied file regardless of directory order.
        owners={}
        for p,x in previous.items():
            if p in stamps:
                payload=x['raw'].get('payload')
                if payload:owners[normalize(payload)]=p
        existing={v[1] for v in active.values()}
        for folder,items in sorted(groups.items(),key=lambda pair:(pair[0] not in existing,pair[0])):
            prefix=folder+'/'
            report={'folder':folder,'status':'ready','files':[],'unattributed':0,'artifacts':[]}
            reports.append(report)
            try:
                if prefix+'meta.yaml' in errors:raise ValueError('invalid_meta')
                meta=(items.get('meta.yaml') or {'raw':{}})['raw'].get('meta',{})
                primary={};sources={};doc=None
                for name,x in sorted(items.items()):
                    if not x or name=='meta.yaml':continue
                    opt=meta.get('files',{}).get(name,{})
                    raw=x['raw']
                    payload=opt.get('qr') or raw.get('payload')
                    if not payload:sources[name]=raw;continue
                    key=normalize(payload)
                    if not key or len(payload)>4096 or '\x00' in payload:raise ValueError('invalid_qr')
                    p=prefix+name
                    if key in used or owners.get(key,p)!=p:raise ValueError('duplicate_qr')
                    if key not in registry:
                        candidate=extract_artifact_candidate(payload)
                        if (candidate and (candidate in self.state['records'] or candidate.startswith('KN-'))) or key in self.state['index']:
                            raise ValueError('duplicate_qr')
                        seq+=1
                        registry[key]=(f'KN-{seq:06d}',str(seq),digest(key)[:24],seq,0)
                    ident,no,d,order,version=registry[key]
                    doc=doc or d
                    used[key]=p
                    title,fields,chunks=profile(raw,ident)
                    primary[ident]=dict(title=opt.get('title') or meta.get('title') or title,
                            aliases=opt.get('aliases',[])+meta.get('aliases',[]),fields=fields,chunks=chunks,
                            doc=d,file=name,number=no,seq=order,version=version+1,payload=payload,key=key)
                if not primary:raise ValueError('missing_qr')
                for p,old in previous.items():
                    if p.startswith(prefix) and old['raw'].get('payload') and p in files and not files[p]['raw'].get('payload') and not meta.get('files',{}).get(p.split('/',1)[1],{}).get('qr'):
                        raise ValueError('invalid_qr')
                linked=associate(primary,sources,meta)
                report.update(artifacts=list(primary),unattributed=len(linked['shared'])+len(linked['ambiguous']),
                              excluded_files=sorted({n for k in ('shared','ambiguous') for n,_,_ in linked[k]}))
                staged={}
                for ident,row in primary.items():
                    x=items[row['file']]
                    parts=sorted(linked[ident],key=lambda t:(t[0],t[1]))
                    sig=digest(json.dumps(['scoped',x['sha'],row['file'],meta,[(n,items[n]['sha']) for n in sorted({n for n,_,_ in parts})]],sort_keys=True)) if parts or meta else x['sha']
                    if (active.get(ident)==(row['version']-1,folder,sig) and command!='rebuild'
                            and ident not in mixed and self.state['records'].get(ident,{}).get('pdf')==row['file']):
                        continue
                    self.idle()
                    chunks=list(row['chunks'])
                    if not chunks or any(c['artifact_id']!=ident or c['section']!='catalogue' for c in chunks):
                        raise ValueError('invalid_primary')
                    pages={c['page']:(row['file'],c['page'],x['sha']) for c in chunks}
                    base=max(pages)
                    virtual={}
                    for n,pg,text in parts:
                        number=virtual.setdefault((n,pg),base+1+len(virtual))
                        for c in page_chunks([text],ident):
                            c.update(page=number,section='note')
                            pages[number]=(n,pg,items[n]['sha'])
                            chunks.append(c)
                    fields=row['fields']
                    if ident.startswith('KN-'):fields.setdefault('Accession number',row['number'])
                    facts=kg.extract(ident,row['title'],fields,chunks,row['aliases'])
                    summary,questions=kg.story(row['title'],facts)
                    record=dict(id=ident,pdf=row['file'],hash=x['sha'],normalized=row['key'],payload=row['payload'],
                         title=row['title'],details=json.dumps(fields),summary=summary,questions=json.dumps(questions),
                         confidence='high',issue='',source='knowledge',publication='published',ingest_status='ready',uploaded_at=None)
                    path,index,corpus=storage.stage(self.data,row['doc'],row['version'],ident,chunks,record,self.state['models'].embed,self.idle,x['raw'].get('thumb'))
                    staged[ident]=dict(record=record,number=row['number'],seq=row['seq'],version=row['version'],folder=folder,
                        signature=sig,doc=row['doc'],pages=pages,chunks=chunks,facts=facts,path=path,index=index,corpus=corpus)
                for name,x in items.items():
                    if x and x['doc']!=doc:files[prefix+name]=dict(x,doc=doc)
                changes.update(staged)
                keep.update(primary)
            except InterruptedError:raise
            except Exception as exc:
                reason=str(exc) if str(exc) in ('unknown_attribution','invalid_qr','duplicate_qr','missing_qr','invalid_meta') else 'processing_error'
                report['error']=reason
                report['status']='duplicate_qr' if reason=='duplicate_qr' else 'error'
                # A lost/invalid QR on replacement must not retire an existing identity.
                for p in list(files):
                    if p.startswith(prefix):files.pop(p)
                old={p:x for p,x in previous.items() if p.startswith(prefix)}
                if reason!='missing_qr' or any(p in stamps and x['raw'].get('payload') for p,x in old.items()):
                    files.update(old)
                    keep.update(a for a,v in active.items() if v[1]==folder)
            for n,x in items.items():
                err=errors.get(prefix+n)
                if err:report['status']='needs_ocr' if err=='needs_ocr' else 'error'
                report['files'].append(dict(name=n,error=err,flagged=bool(x and x['raw'].get('flagged'))))
        return changes,active.keys()-keep,files,reports

    def publish(self,result):
        changes,removed,files,reports=result
        st=self.state
        with contextlib.closing(connect_db(self.db,readonly=False)) as db:
            storage.publish(db,changes,removed,files,self.files)
            graphs=kg.load(db,changes) if changes else {}
        self.files=files
        for a in removed|changes.keys():
            old=st['records'].get(a,{})
            st['qr_urls'].discard(old.get('normalized'))
            self.remove(a)
            for k in ('graphs','versions','managed'):st[k].pop(a,None)
            self.pending[a]=None
        if removed or changes:
            if st.get('warm_task'):st['warm_task'].cancel()
            st['last_warmed']=None;st['chain_expires']=0
        for a,x in changes.items():
            r=x['record']
            st['records'][a]=self.pending[a]=r
            st['index'][r['normalized']]=st['index'][normalize(a)]=a
            st['qr_urls'].add(r['normalized'])
            st['chunks'][a]=x['chunks'];st['spans'].update(x['spans'])
            st['versions'][a]=x['version'];st['managed'][a]=x['path']
            st['graphs'][a]=graphs[a]
            models=st['models']
            models.indexes[a]=x['index'];models.corpora[a]=x['corpus'];models.manifest[a]={'hash':'managed'}
            self.last[a]=time.time()
        if changes or removed:st['title_guard']=Guard(st['records'],st['chunks'],st['graphs'])
        for r in reports:
            ids=r['artifacts']
            r.update(chunks=sum(len(st['chunks'].get(a,[])) for a in ids),
                     nodes=sum(len(st['graphs'][a]) for a in ids if a in st['graphs']),
                     edges=sum(st['graphs'][a].number_of_edges() for a in ids if a in st['graphs']),
                     index_version=max((st['versions'].get(a,0) for a in ids),default=0),
                     last_ingested=max((self.last.setdefault(a,time.time()) for a in ids),default=0))
        self.report={'status':'ready','documents':reports,'checked':time.time(),'errors':sum(r['status']!='ready' for r in reports)}
        partial=self.status.with_suffix('.tmp')
        partial.write_text(json.dumps(self.report))
        partial.replace(self.status)
        with self.log.open('a') as f:f.write(f"{time.time():.0f} changed={len(changes)} retired={len(removed)} errors={self.report['errors']}\n")

    def command(self,request=None):
        with contextlib.closing(connect_db(self.db,readonly=False)) as db,db:
            old=db.execute('select request from knowledge_control where id=1').fetchone()[0]
            if request or old:db.execute('update knowledge_control set request=? where id=1',(request or '',))
            return old

    async def run(self):
        from watchdog.observers import Observer
        from watchdog.observers.polling import PollingObserver
        from watchdog.events import FileSystemEventHandler
        loop=asyncio.get_running_loop()
        handler=FileSystemEventHandler()
        handler.on_any_event=lambda e:loop.call_soon_threadsafe(self.wake.set) if e.event_type in ('created','deleted','moved','modified') else None
        observer=None
        for cls in ([PollingObserver] if Path('/.dockerenv').exists() else [Observer,PollingObserver]):
            try:
                # Use lstat so directory symlinks are never followed by the poller.
                if cls is PollingObserver:
                    from watchdog.observers.polling import PollingObserverVFS
                    observer=PollingObserverVFS(stat=os.lstat,listdir=os.scandir,polling_interval=POLL)
                else:observer=cls(timeout=POLL)
                observer.schedule(handler,str(self.root),recursive=True)
                observer.start();break
            except OSError:observer=None
        from concurrent.futures import ThreadPoolExecutor
        pool=ThreadPoolExecutor(1,initializer=lambda:os.nice(8))
        try:
            while not self.state['stopping']:
                self.wake.clear()
                try:
                    command=self.command()
                    stamps=await loop.run_in_executor(pool,self.inventory)
                    if self.stamps!=stamps or command:
                        self.report['status']='processing'
                        result=await loop.run_in_executor(pool,self.prepare,stamps,command)
                        while self.state['chat_active'] or time.monotonic()<self.state.get('chat_quiet_after',0):await asyncio.sleep(.08)
                        self.publish(result)
                        self.stamps=stamps
                    if self.pending:
                        await asyncio.to_thread(self.sync,self.pending.copy())
                        self.pending.clear()
                except BlockingIOError:self.report['status']='queued'
                except Exception as exc:
                    self.report.update(status='error',error=type(exc).__name__)
                    log.warning('Knowledge refresh failed (%s)',type(exc).__name__)
                try:await asyncio.wait_for(self.wake.wait(),POLL)
                except asyncio.TimeoutError:pass
        finally:
            if observer:observer.stop()
            pool.shutdown(wait=False,cancel_futures=True)

