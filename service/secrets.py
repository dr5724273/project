"""Optional managed bootstrap secrets, cached briefly for rotation."""
import json
import os
import threading
import time

_cache={}
_lock=threading.Lock()

def bootstrap_tokens(session_factory):
    secret_id=os.getenv("CLOUDRESCUE_SECRET_ARN")
    if not secret_id:
        return {r:os.getenv("CLOUDRESCUE_"+r+"_TOKEN","") for r in ("VIEWER","ENGINEER","ADMIN")}
    with _lock:
        if _cache.get("id")!=secret_id or _cache.get("expires",0)<time.monotonic():
            result=session_factory().client("secretsmanager").get_secret_value(SecretId=secret_id)
            values=json.loads(result["SecretString"])
            if not isinstance(values,dict) or any(not isinstance(v,str) for v in values.values()):
                raise ValueError("Invalid bootstrap secret format")
            _cache.update(id=secret_id,expires=time.monotonic()+60,values=values)
        return _cache["values"]
