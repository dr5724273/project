"""Named local operators with hashed random tokens, revocation, and audit events."""
import hashlib
import json
import secrets
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

def connection(db):
    Path(db).parent.mkdir(parents=True,exist_ok=True)
    conn=sqlite3.connect(db,timeout=10)
    conn.execute("CREATE TABLE IF NOT EXISTS operators (name TEXT PRIMARY KEY, role TEXT NOT NULL, digest TEXT UNIQUE NOT NULL, active INTEGER NOT NULL)")
    conn.execute("CREATE TABLE IF NOT EXISTS audit (id INTEGER PRIMARY KEY, at TEXT, actor TEXT, method TEXT, path TEXT, status INTEGER)")
    return conn

def register(db,name,role):
    token=secrets.token_urlsafe(40)
    with closing(connection(db)) as conn,conn:
        conn.execute("INSERT INTO operators VALUES (?,?,?,1)",(name,role,hashlib.sha256(token.encode()).hexdigest()))
    return {"name":name,"role":role,"token":token}

def identify(db,token):
    with closing(connection(db)) as conn:
        return conn.execute("SELECT name,role FROM operators WHERE digest=? AND active=1",(hashlib.sha256(token.encode()).hexdigest(),)).fetchone()

def operators(db):
    with closing(connection(db)) as conn:
        return [{"name":n,"role":r,"active":bool(a)} for n,r,a in conn.execute("SELECT name,role,active FROM operators ORDER BY name")]

def deactivate(db,name):
    with closing(connection(db)) as conn,conn:
        return conn.execute("UPDATE operators SET active=0 WHERE name=? AND active=1",(name,)).rowcount==1

def record(db,actor,method,path,status):
    with closing(connection(db)) as conn,conn:
        conn.execute("INSERT INTO audit(at,actor,method,path,status) VALUES (?,?,?,?,?)",(datetime.now(timezone.utc).isoformat(),actor,method,path,status))

def recent(db):
    with closing(connection(db)) as conn:
        return [dict(zip(("at","actor","method","path","status"),r)) for r in conn.execute("SELECT at,actor,method,path,status FROM audit ORDER BY id DESC LIMIT 200")]
