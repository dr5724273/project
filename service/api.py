"""Private local operator API. Bind only to loopback unless a TLS gateway is present."""
import hmac
import os
import threading
import time
from collections import deque
from pathlib import Path
from typing import Literal
import boto3
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from service.aws_observer import METRICS, Observer
from service.store import execute, history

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
    return response


def role(authorization: str=Header(default="")):
    candidate=authorization.removeprefix("Bearer ")
    if authorization.startswith("Bearer ") and candidate:
        for level in ("VIEWER","ENGINEER","ADMIN"):
            token=os.environ.get("CLOUDRESCUE_"+level+"_TOKEN","")
            if token and hmac.compare_digest(token.encode(),candidate.encode()):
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
    if metric not in METRICS:
        raise HTTPException(404,"Unknown metric")
    return observer().metric(metric,resource,hours,service)


@app.get("/aws/{view}")
def aws_view(view: Literal["inventory","ecs","security","cost","alarms","logs"],user=Depends(role)):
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
