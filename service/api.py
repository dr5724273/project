"""Private local operator API. Bind only to loopback unless a TLS gateway is present."""
import hmac
import os
import sqlite3
import threading
import time
from collections import deque
from pathlib import Path
from typing import Literal
import boto3
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from service.aws_observer import METRICS, Observer
from service.store import execute, history
from service import access
from service.secrets import bootstrap_tokens
from fastapi.staticfiles import StaticFiles

app=FastAPI(title="CloudRescue operator API",version="1.0")
db=Path(os.environ.get("DATA_DIR","cr-data"))/"lab.db"
window=deque()
lock=threading.Lock()


@app.middleware("http")
async def limit(request: Request, call_next):
    with lock:
        now=time.monotonic()
        while window and now-window[0]>=60:
            window.popleft()
        allowed=len(window)<120
        if allowed:
            window.append(now)
    response=await call_next(request) if allowed else JSONResponse({"detail":"Rate limit exceeded"},status_code=429)
    response.headers["X-Content-Type-Options"]="nosniff"
    response.headers["Cache-Control"]="no-store"
    response.headers["X-Frame-Options"]="DENY"
    if request.method in {"POST","DELETE"} or response.status_code in {401,403}:
        access.record(db.parent/"access.db",getattr(request.state,"actor","anonymous"),request.method,request.url.path,response.status_code)
    return response


bearer=HTTPBearer(auto_error=False)

def role(request: Request, credentials: HTTPAuthorizationCredentials | None=Depends(bearer)):
    candidate=credentials.credentials if credentials else ""
    if candidate:
        configured=bootstrap_tokens(boto3.Session)
        for level in ("VIEWER","ENGINEER","ADMIN"):
            token=configured.get(level,"")
            if token and hmac.compare_digest(token.encode(),candidate.encode()):
                request.state.actor="bootstrap-"+level.lower()
                return level
        found=access.identify(db.parent/"access.db",candidate)
        if found:
            request.state.actor,level=found
            return level
    raise HTTPException(401,"Valid operator bearer token required")


@app.get("/health")
def health():
    return {"service":"cloudrescue","status":"ok"}


@app.get("/incidents")
def incidents(user=Depends(role)):
    return history(db)


class Drill(BaseModel):
    kind: Literal["http","process","restore"]
    request_id: str=Field(min_length=8,max_length=128)
    dry_run: bool=True


@app.post("/drills")
def drill(body: Drill,user=Depends(role)):
    if user=="VIEWER":
        raise HTTPException(403,"Engineer or admin role required")
    try:
        return execute(db,body.request_id,body.kind,body.dry_run)
    except ValueError as exc:
        raise HTTPException(409,str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(429,str(exc)) from exc


def observer():
    if os.environ.get("CLOUDRESCUE_AWS")!="enabled":
        raise HTTPException(503,"AWS integration disabled")
    return Observer(boto3.Session())


@app.exception_handler(BotoCoreError)
@app.exception_handler(ClientError)
async def aws_error(request,exc):
    return JSONResponse({"detail":"AWS data unavailable","type":type(exc).__name__},status_code=503)


@app.get("/aws/metrics/{metric}")
def metrics(metric: str, resource: str=Query(min_length=1,max_length=256), hours: int=Query(6,ge=1,le=24),
            service: str|None=None,user=Depends(role)):
    if metric=="alb_error_rate":
        return observer().error_rate(resource,hours)
    if metric not in METRICS:
        raise HTTPException(404,"Unknown metric")
    return observer().metric(metric,resource,hours,service)


@app.get("/aws/{view}")
def aws_view(view: Literal["inventory","ecs","security","cost","alarms","logs","budgets","incidents","recommendations","notifications","load_balancer"],user=Depends(role)):
    return getattr(observer(),view)()

from service.backup import BackupRequest, RestoreRequest, backup, restore, jobs

@app.get("/backup/history")
def backup_history(user=Depends(role)):
    return jobs(observer().session)

@app.post("/backup/requests")
def backup_request(body: BackupRequest,user=Depends(role)):
    if user=="VIEWER":
        raise HTTPException(403,"Engineer or admin role required")
    return backup(observer().session,body)

@app.post("/backup/restores")
def restore_request(body: RestoreRequest,user=Depends(role)):
    if user!="ADMIN":
        raise HTTPException(403,"Admin role required")
    return restore(observer().session,body)

class NewUser(BaseModel):
    name: str=Field(pattern=r"^[a-zA-Z0-9_-]{3,50}$")
    role: Literal["VIEWER","ENGINEER","ADMIN"]


def admin(level):
    if level!="ADMIN":
        raise HTTPException(403,"Admin role required")


@app.get("/users")
def users(level=Depends(role)):
    admin(level)
    return access.operators(db.parent/"access.db")


@app.post("/users",status_code=201)
def issue_user(body:NewUser,level=Depends(role)):
    admin(level)
    try:
        return access.register(db.parent/"access.db",body.name,body.role)
    except sqlite3.IntegrityError as exc:
        raise HTTPException(409,"Operator name already in use") from exc


@app.delete("/users/{name}")
def revoke_user(name:str,level=Depends(role)):
    admin(level)
    if not access.deactivate(db.parent/"access.db",name):
        raise HTTPException(404,"Active named operator not found")
    return {"name":name,"active":False}


@app.get("/audit")
def audit(level=Depends(role)):
    admin(level)
    return access.recent(db.parent/"access.db")


@app.get("/settings")
def settings(level=Depends(role)):
    return {"role":level,"aws_enabled":os.getenv("CLOUDRESCUE_AWS")=="enabled",
            "region":os.getenv("AWS_DEFAULT_REGION"),"drill_cooldown_seconds":10,
            "backup_retention_days":int(os.getenv("BACKUP_RETENTION_DAYS","7"))}


app.mount("/operator",StaticFiles(directory=Path(__file__).with_name("operator"),html=True),name="operator")
