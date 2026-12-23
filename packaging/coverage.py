from pathlib import Path
import re
P=Path
log=P('route-evidence.log').read_text(encoding='utf-8')
prefix={'access.py':'/api/auth','dashboard.py':'/api/manager','management.py':'/api','reports.py':'/api'}
seen=re.findall(r'^(\w+)-1\s+\|.*?"(GET|POST|PATCH|DELETE) ([^ ?]+)(?:\?[^ ]*)? HTTP/\d\.\d" (\d+)',log,re.M)
out=[]
for line in P('docs/route-declarations.txt').read_text().splitlines():
 f,handler,method,path=line.split(' ',3)
 path=prefix.get(f,'')+path
 pat=re.sub(r'{[^}]+}',lambda m:'.*' if ':path' in m[0] else '[^/]+',path)
 allowed=('visitor','worker') if f=='bridge.py' else ('backend',)
 hits=[s for c,m,p,s in seen if c in allowed and m==method and re.fullmatch(pat,p) and (not path.startswith('/{') or p=='/')]
 out.append(f"{'/'.join(allowed)} {method} {path} {','.join(sorted(set(hits))) or 'UNSEEN'}")
P('docs/route-results.txt').write_text('\n'.join(out)+'\n')
print(len(out),'declarations',len(seen),'requests')
print('\n'.join(row for row in out if 'UNSEEN' in row or ' 5' in row))
