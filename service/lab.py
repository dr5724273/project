"""Measure a deliberately isolated HTTP workload with real processes and file I/O."""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener

CLIENT = build_opener(ProxyHandler({}))

def utc():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")

def checksum(data):
    return hashlib.sha256(data).hexdigest()

def restore(snapshot, expected, dest):
    payload = snapshot.read_bytes()
    if checksum(payload) != expected:
        raise ValueError("Backup integrity check failed")
    temp = dest.with_suffix(".restoring")
    temp.write_bytes(payload)
    os.replace(temp, dest)

def probe(url):
    start=time.perf_counter()
    try:
        with CLIENT.open(url,timeout=0.6) as response:
            revision=json.load(response)["revision"]
            return {"ok": response.status==200,"revision":revision,
                    "ms":round((time.perf_counter()-start)*1000,3)}
    except (OSError, URLError, ValueError, KeyError):
        return {"ok":False,"ms":round((time.perf_counter()-start)*1000,3)}

def launch(folder,data,children):
    ready=folder/("port-"+str(len(children)))
    child=subprocess.Popen([sys.executable,str(Path(__file__).with_name("workload.py")),str(ready),str(data)])
    children.append(child)
    end=time.monotonic()+10
    while time.monotonic()<end:
        if child.poll() is not None:
            raise RuntimeError("Child process exited")
        if ready.exists():
            port=ready.read_text()
            if port.isdigit():
                url="http://127.0.0.1:"+port+"/health"
                if probe(url)["ok"]:
                    return url
        time.sleep(.015)
    raise TimeoutError("Child health check timed out")

def stop(child):
    if child.poll() is None:
        child.terminate()
        try:
            child.wait(timeout=2)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait(timeout=2)

def run(kind,dry=False):
    if kind not in ("process","restore","http"):
        raise ValueError("Unsupported drill")
    start=utc()
    if dry:
        return {"kind":kind,"status":"planned","started":start}
    with tempfile.TemporaryDirectory(prefix="cloudrescue-drill-") as tmp:
        folder=Path(tmp)
        data,snapshot=folder/"state.json",folder/"backup.json"
        children,events=[],[]
        begin=time.perf_counter()
        def mark(message):
            events.append({"at":utc(),"ms":round((time.perf_counter()-begin)*1000,3),"message":message})
        try:
            data.write_text(json.dumps({"revision":1}))
            url=launch(folder,data,children)
            baseline=[probe(url)["ms"] for _ in range(5)]
            snapshot.write_bytes(data.read_bytes())
            sha=checksum(snapshot.read_bytes())
            backup_time=time.perf_counter()
            mark("Saved and hashed revision 1")
            data.write_text(json.dumps({"revision":2}))
            commit_time=time.perf_counter()
            if probe(url).get("revision")!=2:
                raise RuntimeError("Baseline write was not observable")
            fault=time.perf_counter()
            if kind=="process":
                stop(children[-1])
            elif kind=="restore":
                data.unlink()
            else:
                data.write_text("invalid state")
            if probe(url)["ok"]:
                raise RuntimeError("Injected fault did not fail the health check")
            detected=time.perf_counter()
            mark("Detected failed HTTP health check")
            for attempt in range(1,4):
                try:
                    if kind=="process":
                        url=launch(folder,data,children)
                    else:
                        restore(snapshot,sha,data)
                    sample=probe(url)
                    if sample["ok"]:
                        break
                except (OSError,RuntimeError,TimeoutError) as exc:
                    mark("Transient recovery failure: "+type(exc).__name__)
                if kind=="process":
                    stop(children[-1])
                time.sleep(.05*attempt)
            else:
                raise RuntimeError("Recovery exhausted three attempts")
            expected=2 if kind=="process" else 1
            if sample.get("revision")!=expected:
                raise RuntimeError("Recovery verification failed")
            recovered=time.perf_counter()
            mark("Verified restored revision "+str(expected))
            return {"kind":kind,"status":"recovered","started":start,"finished":utc(),"attempts":attempt,
                    "detection_ms":round((detected-fault)*1000,3),"recovery_ms":round((recovered-detected)*1000,3),
                    "downtime_ms":round((recovered-fault)*1000,3),"lost_revisions":2-expected,
                    "rpo_ms":round((commit_time-backup_time)*1000,3) if expected==1 else 0,
                    "baseline_ms":baseline,"after_ms":sample["ms"],"snapshot_sha256":sha,"events":events}
        finally:
            for child in children:
                stop(child)
