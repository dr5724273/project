"""A bounded local CPU saturation and scale-out experiment with on-demand workers."""
import hashlib
import json
import os
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path


def task(seed):
    begin=time.process_time()
    digest=hashlib.pbkdf2_hmac("sha256",str(seed).encode(),b"cloudrescue-lab",120000)
    return {"checksum":digest.hex(),"cpu_seconds":time.process_time()-begin}


def measure():
    queue=list(range(16))
    workers=min(2,os.cpu_count() or 1) if len(queue)>8 else 1
    records=[]
    for replicas in sorted({1,workers}):
        before=time.perf_counter()
        with ProcessPoolExecutor(max_workers=replicas) as pool:
            results=list(pool.map(task,queue))
        wall=time.perf_counter()-before
        records.append({"workers":replicas,"requests":len(results),"wall_seconds":wall,
                        "throughput_per_second":len(results)/wall,
                        "equivalent_busy_cores":sum(r["cpu_seconds"] for r in results)/wall,
                        "digest_set":hashlib.sha256("".join(r["checksum"] for r in results).encode()).hexdigest()})
    return {"mode":"isolated local CPU experiment","trigger":"16 queued requests exceed the demo scale-out threshold of 8",
            "cpu_count":os.cpu_count(),"observations":records,
            "outputs_match":len({r["digest_set"] for r in records})==1}

if __name__=="__main__":
    report=measure()
    print(json.dumps(report,indent=2))
    out=Path(__file__).resolve().parents[1]/"docs"/"cpu-scale.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(report,indent=2))
