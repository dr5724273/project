import json
import sys
import uuid
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from service.lab import utc
from service.store import execute

if __name__=="__main__":
    runs=[execute(root/"cr-data"/"drills.db",str(uuid.uuid4()),kind,cooldown=0) for kind in ("process","http","restore")]
    out=root/"public"/"evidence.json"
    out.write_text(json.dumps({"captured":utc(),"mode":"Isolated process laboratory","runs":runs},indent=2))
    print(json.dumps(runs,indent=2))
    sys.exit(int(any(r["status"]!="recovered" for r in runs)))
