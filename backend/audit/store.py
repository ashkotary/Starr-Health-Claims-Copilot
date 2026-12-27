import json, os
from datetime import datetime, timezone
from pathlib import Path
PATH = (Path("/tmp") if os.getenv("VERCEL") else Path(__file__).resolve().parents[2] / "data") / "audit.jsonl"
def append_event(claim_id,event,payload):
    PATH.parent.mkdir(parents=True,exist_ok=True)
    row={"timestamp":datetime.now(timezone.utc).isoformat(),"claim_id":claim_id,"event":event,"payload":payload}
    with PATH.open("a",encoding="utf-8") as f: f.write(json.dumps(row,default=str)+"\n")
def read_events(claim_id=None):
    if not PATH.exists(): return []
    rows=[json.loads(x) for x in PATH.read_text(encoding="utf-8").splitlines() if x.strip()]
    return [r for r in rows if not claim_id or r["claim_id"]==claim_id]
