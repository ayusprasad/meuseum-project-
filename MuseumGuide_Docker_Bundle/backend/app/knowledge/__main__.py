import json, sys
from .. import config
from ..db.sqlite_util import connect_db
cmd=sys.argv[1]
db=connect_db(config.DATA/'museum.db')
if cmd in ('ingest','rebuild','watch'):
    with db:db.execute('update knowledge_control set request=?',('rebuild' if cmd=='rebuild' else 'rescan',))
    print('Queued on the running watcher')
elif cmd=='verify':
    from .. import kg
    for a,g in kg.load(db).items():
        assert kg.verify(db,a,g.graph['version'],kg.facts(g)),a
    print('Graph evidence verified')
else:
    print((config.DATA/'logs'/'knowledge.json').read_text())

