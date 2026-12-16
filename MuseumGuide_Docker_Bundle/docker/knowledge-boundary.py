"""Run at Docker build against the shipped overlay. Tooling and the original archive are outside this target."""
import ast,sys,re
from pathlib import Path

def check(root):
    failures=[]
    for path in root.rglob('*.py'):
        if 'store' in path.relative_to(root).parts:continue
        for node in ast.walk(ast.parse(path.read_text(encoding='utf-8-sig'))):
            bad=False
            if isinstance(node,(ast.Import,ast.ImportFrom)):
                names=[node.module] if isinstance(node,ast.ImportFrom) else [x.name for x in node.names]
                bad=any((name or '').split('.')[0] in ('faiss','qdrant_client','lancedb','chromadb') for name in names)
            elif isinstance(node,ast.Constant) and isinstance(node.value,str):
                bad=bool(re.search(r'\b(?:from|join|into|update)\s+[\x60"\[]?(?:main\.)?chunks\b',node.value,re.I))
            elif isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='search':
                bad=any(token in ast.unparse(node.func.value) for token in ('index','faiss','vectors'))
            if bad:failures.append(f'{path}:{node.lineno}')
    return failures

if __name__=='__main__':
    bad=sum([check(Path(p)) for p in sys.argv[1:]],[])
    if bad:raise SystemExit('Direct chunk/vector client access: '+', '.join(bad))
    print('Store boundary passed')
