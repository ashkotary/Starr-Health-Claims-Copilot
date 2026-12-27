import os, json, uuid, asyncio, hashlib, shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from backend.ingestion.pipeline import process_files
from backend.adjudication.engine import adjudicate
from backend.llm.reasoning import explain_claim
from backend.fraud.signals import fraud_signals
from backend.audit.store import append_event, read_events
from backend.soap.adapter import CoreAdapter, CoreSOAPError
from typing import Optional

ROOT = Path(__file__).resolve().parents[1]
def load_json(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return default

DATA = ROOT / "data"
UPLOADS = Path("/tmp/uploads") if os.getenv("VERCEL") else DATA / "uploads"
UPLOADS.mkdir(parents=True, exist_ok=True)
INDEX_PATH = DATA / "claims_index.json"
CLAIMS_PATH = DATA / "claims"
POLICIES_PATH = DATA / "policies"
GOLD_PATH = DATA / "gold_set_20.json"
if not GOLD_PATH.exists():
    GOLD_PATH = DATA / "gold_set.json"
core_adapter: Optional[CoreAdapter] = None

def get_core() -> CoreAdapter:
    global core_adapter
    if core_adapter is None:
        core_adapter = CoreAdapter()
    return core_adapter

def load_gold_map():
    rows = load_json(GOLD_PATH, [])
    return {str(row.get("claim_id", "")).upper(): row for row in rows if row.get("claim_id")}

gold_by_claim = load_gold_map()

def gold_reference(claim_id: str):
    row = gold_by_claim.get(claim_id.upper())
    if not row:
        return None
    # Return a copy so callers cannot mutate the benchmark fixture.
    return dict(row)

async def lookup_member(policy_number: str) -> dict[str, Any]:
    """Fetch authoritative member attributes from the SOAP core."""
    if not policy_number:
        raise ValueError("policy_number is required for SOAP GetPolicy")
    response = await get_core().get_policy(policy_number)
    try:
        age = int(response["Age"]) if response.get("Age") not in (None, "") else None
    except (TypeError, ValueError):
        age = None
    try:
        sum_insured = float(response["SumInsured"]) if response.get("SumInsured") not in (None, "") else None
    except (TypeError, ValueError):
        sum_insured = None
    return {
        "member_name": response.get("MemberName"),
        "plan": response.get("Plan"),
        "age": age,
        "gender": response.get("Gender"),
        "date_of_birth": response.get("DateOfBirth"),
        "sum_insured": sum_insured,
        "first_policy_start_date": response.get("FirstPolicyStartDate"),
        "policy_number": response.get("PolicyNumber", policy_number),
    }
app = FastAPI(title="Starr Health Claims Copilot", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
jobs: dict[str, dict[str, Any]] = {}
claims: dict[str, dict[str, Any]] = {}

def seed_claims():
    for item in load_json(INDEX_PATH, []):
        cid=item["claim_id"]
        claims[cid]={"claim_id":cid,"policy_number":item["policy_number"],"files":item.get("files",[]),
                     "status":"queued","result":None,"documents":[],"hospital_network":None,"llm_reasoning":None}
seed_claims()

@app.get("/api/health")
def health():
    return {"status":"ok","service":"starr-health-claims-copilot","time":datetime.now(timezone.utc).isoformat()}

@app.get("/api/claims")
def list_claims():
    rows = []
    for c in claims.values():
        gold = gold_reference(c["claim_id"])
        rows.append({"claim_id": c["claim_id"], "policy_number": c["policy_number"], "status": c["status"],
                     "decision": (c.get("result") or {}).get("decision"),
                     "claim_type": (c.get("result") or {}).get("claim_type"),
                     "hospital_network": c.get("hospital_network"),
                     "payable_amount": (c.get("result") or {}).get("payable_amount"),
                     "gold_decision": gold.get("decision") if gold else None,
                     "gold_payable_amount": gold.get("payable_amount") if gold else None})
    return {"claims": rows}

@app.get("/api/claims/{claim_id}")
def get_claim(claim_id:str):
    if claim_id not in claims: raise HTTPException(404,"Claim not found")
    return {**claims[claim_id], "gold_reference": gold_reference(claim_id)}

@app.get("/api/gold-set/{claim_id}")
def get_gold_decision(claim_id: str):
    reference = gold_reference(claim_id)
    if reference is None:
        raise HTTPException(404, "Claim ID is not present in gold_set_20.json")
    return {"claim_id": claim_id.upper(), "source": GOLD_PATH.name, "gold_reference": reference}

async def run_claim(claim_id, file_paths, policy_number):
    claims[claim_id]["status"]="processing"
    append_event(claim_id,"ingestion_started",{"files":len(file_paths)})
    try:
        extracted=await process_files(file_paths)
        policy_text=load_policy_text()
        member={}
        try:
            member = await lookup_member(policy_number)
            claims[claim_id]["member"] = member
        except Exception as core_error:
            # Keep ingestion available, but do not guess a policy when core data is unavailable.
            claims[claim_id]["member_lookup_error"] = str(core_error)
        result=adjudicate(extracted, policy_number, member, policy_text, network=claims[claim_id].get("hospital_network"))
        # LLM is an explanation layer only; it cannot change the deterministic result.
        claims[claim_id]["member"] = member
        llm_reasoning = await explain_claim(
            claim=claims[claim_id], extracted=extracted,
            adjudication=result, policy_dir=POLICIES_PATH
        )
        claims[claim_id]["llm_reasoning"] = llm_reasoning
        append_event(claim_id, "llm_policy_reasoning", {
            "status": llm_reasoning.get("status"),
            "summary": llm_reasoning.get("summary"),
            "clause_analysis": llm_reasoning.get("clause_analysis", []),
            "evidence_gaps": llm_reasoning.get("evidence_gaps", []),
        })
        flags=fraud_signals(claim_id, extracted, claims)
        if flags:
            result["fraud_flags"]=flags
            if any(f in flags for f in ["impossible_dates","total_mismatch","name_age_mismatch","duplicate_bill"]):
                result["decision"]="query"
        else: result["fraud_flags"]=[]
        claims[claim_id].update({"status":"ready","documents":extracted.get("documents",[]),"extracted":extracted,"result":result})
        append_event(claim_id,"automated_decision",result)
    except Exception as e:
        claims[claim_id]["status"]="failed"
        claims[claim_id]["error"]=str(e)
        append_event(claim_id,"processing_failed",{"error":str(e)})

def load_policy_text():
    # PDF text is extracted locally at runtime when PyMuPDF is installed.
    texts={}
    try:
        import fitz
        for p in POLICIES_PATH.glob("*.pdf"):
            doc=fitz.open(p); texts[p.stem]="\n".join(page.get_text() for page in doc)
    except Exception: pass
    return texts

@app.post("/api/claims/{claim_id}/upload")
async def upload_claim(claim_id:str, background:BackgroundTasks, files:list[UploadFile]=File(...), policy_number:str=Form("")):
    if claim_id not in claims:
        claims[claim_id]={"claim_id":claim_id,"policy_number":policy_number,"files":[],"status":"queued","result":None,"documents":[],"hospital_network":None,"llm_reasoning":None}
    dest=UPLOADS/claim_id; dest.mkdir(parents=True,exist_ok=True)
    saved=[]
    for f in files:
        suffix=Path(f.filename).suffix.lower()
        if suffix not in [".pdf",".jpg",".jpeg",".png"]: raise HTTPException(400,f"Unsupported file: {f.filename}")
        name=f"{uuid.uuid4().hex[:8]}_{Path(f.filename).name}"
        p=dest/name
        with p.open("wb") as out: shutil.copyfileobj(f.file,out)
        saved.append(str(p))
    claims[claim_id]["files"]=[Path(p).name for p in saved]
    claims[claim_id]["policy_number"]=policy_number or claims[claim_id].get("policy_number","")
    background.add_task(run_claim,claim_id,saved,claims[claim_id]["policy_number"])
    append_event(claim_id,"files_uploaded",{"count":len(saved)})
    return {"claim_id":claim_id,"status":"queued","file_count":len(saved)}

@app.post("/api/claims/{claim_id}/process")
def process_existing(claim_id:str, background:BackgroundTasks):
    if claim_id not in claims: raise HTTPException(404,"Claim not found")
    paths=[]
    for p in (CLAIMS_PATH/claim_id).glob("*") if (CLAIMS_PATH/claim_id).exists() else []: paths.append(str(p))
    if not paths: raise HTTPException(404,"No local claim files found. Upload files first.")
    background.add_task(run_claim,claim_id,paths,claims[claim_id]["policy_number"])
    return {"claim_id":claim_id,"status":"queued"}

class NetworkStatusUpdate(BaseModel):
    network: Optional[bool] = None


@app.post("/api/claims/{claim_id}/network-status")
async def update_hospital_network(claim_id: str, body: NetworkStatusUpdate):
    if claim_id not in claims:
        raise HTTPException(404, "Claim not found")
    previous = claims[claim_id].get("hospital_network")
    claims[claim_id]["hospital_network"] = body.network
    append_event(claim_id, "hospital_network_status_updated",
                 {"previous": previous, "new": body.network, "source": "officer_workbench"})
    # Recalculate from already extracted evidence; no document re-upload is needed.
    extracted = claims[claim_id].get("extracted")
    if extracted:
        result = adjudicate(extracted, claims[claim_id].get("policy_number", ""),
                            claims[claim_id].get("member", {}), load_policy_text(), network=body.network)
        claims[claim_id]["result"] = result
        llm_reasoning = await explain_claim(
            claim=claims[claim_id], extracted=extracted,
            adjudication=result, policy_dir=POLICIES_PATH
        )
        claims[claim_id]["llm_reasoning"] = llm_reasoning
        append_event(claim_id, "automated_decision_recalculated", result)
        append_event(claim_id, "llm_policy_reasoning", {
            "status": llm_reasoning.get("status"),
            "summary": llm_reasoning.get("summary"),
            "clause_analysis": llm_reasoning.get("clause_analysis", []),
            "evidence_gaps": llm_reasoning.get("evidence_gaps", []),
        })
    return {"status": "saved", "network": body.network, "result": claims[claim_id].get("result"),
            "llm_reasoning": claims[claim_id].get("llm_reasoning")}


@app.post("/api/claims/{claim_id}/llm-reasoning")
async def refresh_llm_reasoning(claim_id: str):
    if claim_id not in claims:
        raise HTTPException(404, "Claim not found")
    extracted = claims[claim_id].get("extracted")
    result = claims[claim_id].get("result")
    if not extracted or not result:
        raise HTTPException(409, "Claim must be processed before LLM reasoning")
    reasoning = await explain_claim(
        claim=claims[claim_id], extracted=extracted,
        adjudication=result, policy_dir=POLICIES_PATH
    )
    claims[claim_id]["llm_reasoning"] = reasoning
    append_event(claim_id, "llm_policy_reasoning_refreshed", {
        "status": reasoning.get("status"),
        "summary": reasoning.get("summary"),
        "clause_analysis": reasoning.get("clause_analysis", []),
        "evidence_gaps": reasoning.get("evidence_gaps", []),
    })
    return {"llm_reasoning": reasoning, "decision": result.get("decision"),
            "payable_amount": result.get("payable_amount")}


class DecisionUpdate(BaseModel):
    decision:str
    payable_amount:float
    reason:str

@app.post("/api/claims/{claim_id}/decision")
def officer_decision(claim_id:str, body:DecisionUpdate):
    if claim_id not in claims: raise HTTPException(404,"Claim not found")
    if body.decision not in ["approve","partial","reject","query"]: raise HTTPException(400,"Invalid decision")
    previous=claims[claim_id].get("result")
    claims[claim_id]["result"]={**(previous or {}),"decision":body.decision,"payable_amount":body.payable_amount,"officer_reason":body.reason,"overridden":True}
    append_event(claim_id,"officer_override",{"previous":previous,"new":claims[claim_id]["result"]})
    return {"status":"saved","result":claims[claim_id]["result"]}

@app.post("/api/claims/{claim_id}/submit")
async def submit_claim_decision(claim_id: str):
    """Explicitly submit the current officer-reviewed decision to the SOAP core."""
    if claim_id not in claims:
        raise HTTPException(404, "Claim not found")
    result = claims[claim_id].get("result")
    if not result or result.get("decision") not in ["approve", "partial", "reject", "query"]:
        raise HTTPException(409, "No valid decision is available to submit")
    try:
        response = await get_core().submit_decision(
            claim_id=claim_id,
            decision=result["decision"],
            payable_amount=float(result.get("payable_amount") or 0),
            remarks=str(result.get("officer_reason") or result.get("reason") or ""),
        )
    except Exception as exc:
        append_event(claim_id, "core_submission_failed", {"error": str(exc)})
        raise HTTPException(502, f"SOAP decision submission failed: {exc}")
    claims[claim_id]["core_submission"] = response
    append_event(claim_id, "core_decision_submitted", response)
    return {"status": response.get("Status", "submitted"), "core_response": response}

@app.get("/api/claims/{claim_id}/core-status")
async def claim_core_status(claim_id: str):
    if claim_id not in claims:
        raise HTTPException(404, "Claim not found")
    try:
        response = await get_core().get_claim_status(claim_id)
    except Exception as exc:
        raise HTTPException(502, f"SOAP status lookup failed: {exc}")
    claims[claim_id]["core_status"] = response
    return response

@app.get("/api/core/policy/{policy_number}")
async def core_policy(policy_number: str):
    try:
        return await lookup_member(policy_number)
    except Exception as exc:
        raise HTTPException(502, f"SOAP policy lookup failed: {exc}")

@app.get("/api/audit")
def audit(claim_id: Optional[str] = None):
    return {"events":read_events(claim_id)}

# Automated evaluator contract from the brief. Enabled explicitly for deployments.
class EvalRequest(BaseModel):
    claim_id:str
    policy_number:str
    files:list[str]
    network: Optional[bool] = None

@app.post("/api/eval/claims")
async def eval_claim(req:EvalRequest, background:BackgroundTasks):
    if os.getenv("ENABLE_EVAL_ENDPOINT","false").lower() not in ("1","true","yes"):
        raise HTTPException(404,"Evaluation endpoint disabled")
    if not req.claim_id.strip() or not req.policy_number.strip() or not req.files:
        raise HTTPException(400, "claim_id, policy_number and at least one file are required")
    if req.claim_id not in claims:
        claims[req.claim_id] = {"claim_id": req.claim_id, "policy_number": req.policy_number, "files": [], "status": "queued", "result": None, "documents": []}
    claims[req.claim_id]["policy_number"] = req.policy_number
    # In the client contract, network now means hospital network membership.
    claims[req.claim_id]["hospital_network"] = req.network
    job_id=uuid.uuid4().hex
    jobs[job_id]={"status":"queued","result":None,"gold_reference":gold_reference(req.claim_id)}
    async def task():
        jobs[job_id]["status"]="processing"
        claims[req.claim_id]["status"] = "processing"
        try:
            paths=[]
            for i,url in enumerate(req.files):
                if url.startswith(("http://","https://")):
                    # URL retrieval is a deployment capability, separate from hospital network status.
                    if os.getenv("ENABLE_EVAL_URL_DOWNLOADS", "false").lower() not in ("1", "true", "yes"):
                        raise ValueError("URL downloads are disabled; enable ENABLE_EVAL_URL_DOWNLOADS for this deployment")
                    import httpx
                    async with httpx.AsyncClient(timeout=45) as client:
                        r=await client.get(url); r.raise_for_status()
                    p=UPLOADS/req.claim_id/f"remote_{i}_{Path(url.split('?')[0]).name or 'document'}"
                    p.parent.mkdir(parents=True,exist_ok=True); p.write_bytes(r.content); paths.append(str(p))
                else:
                    p=Path(url)
                    if not p.exists(): raise FileNotFoundError(url)
                    paths.append(str(p))
            extracted=await process_files(paths)
            member={}
            try:
                member=await lookup_member(req.policy_number)
            except Exception as core_error:
                # A missing core lookup routes to query; it must not silently assume a plan.
                member={}
            claims[req.claim_id]["member"] = member
            result=adjudicate(extracted,req.policy_number,member,load_policy_text(),network=req.network)
            llm_reasoning = await explain_claim(
                claim=claims[req.claim_id], extracted=extracted,
                adjudication=result, policy_dir=POLICIES_PATH
            )
            claims[req.claim_id]["llm_reasoning"] = llm_reasoning
            result["llm_reasoning"] = llm_reasoning
            result["fraud_flags"]=fraud_signals(req.claim_id,extracted,claims)
            # Gold data is an evaluation reference, never substituted for the live prediction.
            result.setdefault("fields", {})
            result["fields"]={k: result["fields"].get(k) for k in ["patient_name","admission_date","discharge_date","diagnosis","total_billed"]}
            claims[req.claim_id].update({"status": "ready", "policy_number": req.policy_number,
                                         "files": [Path(p).name for p in paths],
                                         "documents": extracted.get("documents", []),
                                         "extracted": extracted, "result": result})
            jobs[job_id]={"status":"ready","result":result,"gold_reference":gold_reference(req.claim_id)}
        except Exception as e:
            claims[req.claim_id].update({"status": "failed", "error": str(e)})
            jobs[job_id]={"status":"failed","error":str(e),"gold_reference":gold_reference(req.claim_id)}
    background.add_task(task)
    return {"status_url":f"/api/eval/claims/{job_id}"}

@app.get("/api/eval/claims/{job_id}")
def eval_status(job_id:str):
    if job_id not in jobs: raise HTTPException(404,"Job not found")
    return jobs[job_id]

app.mount("/",StaticFiles(directory=str(ROOT/"frontend"),html=True),name="frontend")
