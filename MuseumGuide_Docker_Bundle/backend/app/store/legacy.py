"""Maintenance operations in the frozen base image, never a visitor query."""
def first_rows(db):
    return db.execute('select a.id,c.text from chunks c join artifacts a on a.id=c.artifact_id where c.rowid=(select min(rowid) from chunks where artifact_id=a.id)')

def passages(db):
    return db.execute("select artifact_id,text from chunks where section!='details' order by artifact_id,rowid")

def add_many(db,rows):
    db.executemany('insert into chunks values (?,?,?,?)',rows)

def add(db,row):
    db.execute('insert into chunks values (?,?,?,?)',row)

def remove(db,args):
    db.execute('delete from chunks where artifact_id=?',args)

def enrichment(db,a):
    return db.execute('select text from chunks where artifact_id=? order by page',(a,)).fetchall()
