import json
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from service.lab import run,utc

def execute(db,key,kind,dry=False,cooldown=10):
    if not key or len(key)>128 or kind not in ("process","http","restore"):
        raise ValueError("Invalid drill or request ID")
    Path(db).parent.mkdir(parents=True,exist_ok=True)
    with closing(sqlite3.connect(db,timeout=12)) as conn, conn:
        conn.execute("CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, kind TEXT, dry INTEGER, reserved REAL, body TEXT)")
        conn.execute("BEGIN IMMEDIATE")
        previous=conn.execute("SELECT kind,dry,body FROM runs WHERE id=?",(key,)).fetchone()
        if previous:
            if previous[:2]!=(kind,int(dry)):
                raise ValueError("Idempotency key belongs to another request")
            return json.loads(previous[2])
        reserved=conn.execute("SELECT MAX(reserved) FROM runs WHERE kind=? AND dry=0",(kind,)).fetchone()[0]
        if not dry and reserved and time.time()-reserved<cooldown:
            raise RuntimeError("Drill cooldown active")
        result={"kind":kind,"status":"running","started":utc()}
        conn.execute("INSERT INTO runs VALUES (?,?,?,?,?)",(key,kind,int(dry),time.time(),json.dumps(result)))
        conn.commit()
        try:
            result=run(kind,dry)
        except Exception as exc:
            result={"kind":kind,"status":"escalated","error":str(exc),"finished":utc()}
        conn.execute("UPDATE runs SET body=? WHERE id=?",(json.dumps(result),key))
        return result

def history(db):
    if not Path(db).exists():
        return []
    with closing(sqlite3.connect(db)) as conn:
        return [dict(json.loads(body),id=key) for key,body in conn.execute("SELECT id,body FROM runs ORDER BY reserved DESC LIMIT 100")]
