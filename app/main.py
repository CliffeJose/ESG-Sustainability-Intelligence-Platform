import hashlib
import json
import shutil
from pathlib import Path
from typing import Optional

from fastapi import BackgroundTasks, Body, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse, Response

from . import config
from .agents import build_system
from .agents.calculation import CalculationAgent
from .agents.verification import VerificationAgent
from .context import RunContext
from .evaluation import score
from .llm import LLMClient
from .questionnaire import default_questions, load_questionnaire
from .schemas import ApprovalRequest, AskRequest, CalcRequest, EvaluateRequest, ProcessDocumentRequest, RunRequest, SearchRequest
from .store import Store
from .taxonomy import METRICS
from .utils import new_id, now_iso, sha1

app = FastAPI(title="ESG Intelligence Backend", version="1.0.0",
              description="Multi-agent ESG platform: extraction, hybrid RAG, questionnaire auto-fill, calculations, compliance, verification, reporting, audit.")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

store = Store()
llm = LLMClient()
registry, orchestrator, rag_agent = build_system(store, llm)


def _run_or_404(run_id):
    run = store.get_run(run_id)
    if not run:
        raise HTTPException(404, "run not found")
    return run


def _doc_or_404(doc_id):
    doc = store.get_document(doc_id)
    if not doc:
        raise HTTPException(404, f"document {doc_id} not found")
    return doc


def _ensure_extracted(doc_ids, force=False):
    run = store.create_run({"objective": "document extraction", "document_ids": doc_ids})
    try:
        ctx = RunContext(store, run, llm, registry)
        ext_out = registry.get("document_extraction").run(ctx, {"doc_ids": doc_ids, "force": force})
        rag_out = registry.get("rag").run(ctx, {"action": "index", "doc_ids": doc_ids})
        return ext_out, rag_out
    finally:
        store.runs.pop(run["run_id"], None)
        (config.STORAGE_DIR / "runs" / f"{run['run_id']}.json").unlink(missing_ok=True)


# ---------------------------------------------------------------- system
@app.get("/health", tags=["system"])
def health():
    diag = llm.diagnostics()
    return {
        "status": "ok",
        "llm_available": diag["available"],
        "llm_status": diag["status"],
        "llm_error": diag["error"],
        "llm_model": config.LLM_MODEL if diag["model"] else None,
        "semantic_search_enabled": config.ENABLE_SEMANTIC,
        "retrieval_mode": rag_agent.mode,
        "web_search_provider": "tavily" if config.TAVILY_API_KEY else "duckduckgo",
        "agents": registry.names(),
    }


@app.get("/agents", tags=["system"])
def agents():
    return registry.list()


@app.get("/taxonomy", tags=["system"])
def taxonomy():
    return [
        {"key": k, **v}
        for k, v in METRICS.items()
    ]


@app.get("/frameworks", tags=["system"])
def frameworks():
    return json.loads((config.DATA_DIR / "frameworks.json").read_text(encoding="utf-8"))


# ---------------------------------------------------------------- documents
@app.post("/documents", tags=["documents"])
def upload_document(
    file: UploadFile = File(...),
    company: Optional[str] = Form(None),
    period: Optional[str] = Form(None),
    source_type: str = Form("primary"),
    auto_process: bool = Form(False),
):
    safe_name = Path(file.filename or "document").name
    suffix = Path(safe_name).suffix.lower()
    if suffix not in (".pdf", ".xlsx", ".xlsm", ".docx", ".txt", ".md", ".csv", ".html", ".htm"):
        raise HTTPException(400, f"Unsupported file type {suffix}")
    doc_id = new_id("doc")
    path = config.STORAGE_DIR / "uploads" / f"{doc_id}{suffix}"
    h = hashlib.sha256()
    size = 0
    with open(path, "wb") as f:
        while True:
            chunk = file.file.read(65536)
            if not chunk:
                break
            h.update(chunk)
            f.write(chunk)
            size += len(chunk)
    file_hash = h.hexdigest()
    existing = store.find_document_by_hash(file_hash)
    if existing:
        path.unlink(missing_ok=True)
        return {**existing, "duplicate": True, "message": f"Duplicate upload detected; reusing existing document {existing['doc_id']}"}
    meta = store.add_document({
        "doc_id": doc_id,
        "filename": safe_name,
        "path": str(path),
        "company": company,
        "period": period,
        "source_type": source_type,
        "title": safe_name,
        "size_bytes": size,
        "file_hash": file_hash,
        "origin": "upload",
        "processing_status": "uploaded",
    })
    if auto_process:
        _ensure_extracted([doc_id])
        meta = store.get_document(doc_id)
    return {**meta, "duplicate": False}


@app.post("/documents/sample", tags=["documents"], summary="Register the bundled Infosys ESG report")
def load_sample():
    src = config.DATA_DIR / "sample" / "infosys_esg.pdf"
    if not src.exists():
        raise HTTPException(404, "sample file missing")
    doc_id = "doc-sample-infosys"
    existing = store.get_document(doc_id)
    file_hash = hashlib.sha256(src.read_bytes()).hexdigest()
    meta = store.add_document({
        "doc_id": doc_id,
        "filename": src.name,
        "path": str(src),
        "company": "Infosys",
        "period": "FY2025",
        "source_type": "primary",
        "title": "Infosys ESG Report 2024-25",
        "size_bytes": src.stat().st_size,
        "file_hash": file_hash,
        "origin": "sample",
        "processing_status": (existing or {}).get("processing_status", "uploaded"),
    })
    return meta


@app.get("/documents", tags=["documents"])
def list_documents():
    return store.list_documents()


@app.get("/documents/{doc_id}", tags=["documents"])
def get_document(doc_id: str):
    return _doc_or_404(doc_id)


@app.post("/documents/{doc_id}/process", tags=["documents"], summary="Extract text/metrics and index document for RAG")
def process_document(doc_id: str, req: Optional[ProcessDocumentRequest] = Body(default=None)):
    _doc_or_404(doc_id)
    force = bool(req.force) if req else False
    if force:
        rag_agent.invalidate(doc_id)
    try:
        ext_out, rag_out = _ensure_extracted([doc_id], force=force)
    except Exception as e:
        raise HTTPException(500, f"Document processing failed: {e}")
    return {"document": store.get_document(doc_id), "extraction": ext_out, "rag": rag_out}


@app.get("/documents/{doc_id}/metrics", tags=["documents"])
def document_metrics(doc_id: str, category: Optional[str] = None, key: Optional[str] = None):
    _doc_or_404(doc_id)
    ex = store.load_extraction(doc_id)
    if not ex:
        return []
    out = []
    for m in ex.get("metrics", []):
        meta = METRICS.get(m["key"], {})
        cat = meta.get("category")
        if category and cat != category.upper():
            continue
        if key and m["key"] != key:
            continue
        out.append({**m, "category": cat, "frameworks": meta.get("frameworks", [])})
    return out


@app.get("/documents/{doc_id}/chunks", tags=["documents"])
def document_chunks(doc_id: str, page: Optional[int] = None, offset: int = 0, limit: int = 50):
    _doc_or_404(doc_id)
    ex = store.load_extraction(doc_id)
    if not ex:
        return {"total": 0, "chunks": []}
    chunks = ex.get("chunks", [])
    if page is not None:
        chunks = [c for c in chunks if c.get("page") == page]
    return {"total": len(chunks), "chunks": chunks[offset: offset + limit]}


@app.delete("/documents/{doc_id}", tags=["documents"])
def delete_document(doc_id: str):
    doc = _doc_or_404(doc_id)
    if doc.get("origin") == "sample":
        raise HTTPException(400, "Cannot delete bundled sample document")
    rag_agent.invalidate(doc_id)
    store.delete_document(doc_id)
    return {"deleted": True, "doc_id": doc_id}


# ---------------------------------------------------------------- questionnaires
@app.post("/questionnaires", tags=["questionnaires"])
def upload_questionnaire(file: UploadFile = File(...)):
    suffix = Path(file.filename).suffix.lower()
    tmp = config.STORAGE_DIR / "uploads" / f"{new_id('qtmp')}{suffix}"
    with open(tmp, "wb") as f:
        shutil.copyfileobj(file.file, f)
    try:
        questions = load_questionnaire(tmp)
    except Exception as e:
        raise HTTPException(400, f"Could not parse questionnaire: {e}")
    if not questions:
        raise HTTPException(400, "No questions detected")
    return store.add_questionnaire(file.filename, questions)


@app.get("/questionnaires", tags=["questionnaires"])
def list_questionnaires():
    return store.list_questionnaires()


@app.get("/questionnaires/default", tags=["questionnaires"])
def get_default_questionnaire():
    return default_questions()


# ---------------------------------------------------------------- workflow runs
@app.post("/runs", tags=["workflow"], summary="Start an ESG workflow (async unless wait=true)")
def create_run(req: RunRequest, bg: BackgroundTasks):
    for d in req.document_ids:
        if not store.get_document(d):
            raise HTTPException(404, f"document {d} not found")
    params = req.model_dump(exclude={"wait"})
    if req.document_ids:
        first = store.get_document(req.document_ids[0])
        params["company"] = params["company"] or first.get("company")
        params["period"] = params["period"] or first.get("period")
    if req.questionnaire_id:
        q = store.get_questionnaire(req.questionnaire_id)
        if not q:
            raise HTTPException(404, "questionnaire not found")
        params["questions"] = q["questions"]
    else:
        params["questions"] = default_questions()
    run = store.create_run(params)
    if req.wait:
        orchestrator.execute_run(run["run_id"])
        return _summary(store.get_run(run["run_id"]))
    bg.add_task(orchestrator.execute_run, run["run_id"])
    return _summary(run)


def _summary(run):
    return {
        "run_id": run["run_id"],
        "status": run["status"],
        "created_at": run["created_at"],
        "updated_at": run["updated_at"],
        "company": run["params"].get("company"),
        "period": run["params"].get("period"),
        "document_ids": run["params"].get("document_ids", []),
        "objective": run["params"].get("objective"),
        "steps": [{k: s.get(k) for k in ("id", "agent", "action", "status", "optional", "error")} for s in run["plan"]["steps"]],
        "failed_step": run["state"].get("failed_step"),
        "warnings": run["state"].get("warnings", []),
        "mapping_summary": run["state"].get("mapping_summary"),
    }


@app.get("/runs", tags=["workflow"])
def list_runs():
    return [_summary(r) for r in store.list_runs()]


@app.get("/runs/{run_id}", tags=["workflow"])
def get_run(run_id: str):
    return _summary(_run_or_404(run_id))


@app.post("/runs/{run_id}/resume", tags=["workflow"], summary="Resume a failed/interrupted run from the failed step")
def resume_run(run_id: str, bg: BackgroundTasks, wait: bool = False):
    run = _run_or_404(run_id)
    if run["status"] in ("running", "queued"):
        raise HTTPException(409, "run is currently executing")
    if wait:
        orchestrator.resume(run_id)
        return _summary(store.get_run(run_id))
    bg.add_task(orchestrator.resume, run_id)
    return _summary(run)


@app.get("/runs/{run_id}/trace", tags=["observability"], summary="Per-agent execution history / timeline")
def trace(run_id: str):
    run = _run_or_404(run_id)
    return {"run_id": run_id, "status": run["status"], "events": run["events"], "errors": run["errors"]}


@app.get("/runs/{run_id}/monitoring", tags=["observability"], summary="Tokens, latency, cost, retries, errors")
def monitoring(run_id: str):
    run = _run_or_404(run_id)
    llm_calls = run["llm_calls"]
    per_agent = {}
    for e in run["events"]:
        a = per_agent.setdefault(e["agent"], {"executions": 0, "errors": 0, "retries": 0, "total_ms": 0})
        a["executions"] += 1
        a["total_ms"] += e.get("duration_ms", 0)
        a["errors"] += e["status"] == "error"
        a["retries"] += e["status"] == "retrying"
    return {"run_id": run_id, "status": run["status"],
            "llm": {"calls": len(llm_calls), "errors": sum(c["status"] == "error" for c in llm_calls),
                    "prompt_tokens": sum(c["prompt_tokens"] for c in llm_calls), "completion_tokens": sum(c["completion_tokens"] for c in llm_calls),
                    "cost_usd": round(sum(c["cost_usd"] for c in llm_calls), 6),
                    "avg_latency_ms": int(sum(c["latency_ms"] for c in llm_calls) / len(llm_calls)) if llm_calls else 0},
            "agents": per_agent, "errors": run["errors"], "llm_calls": llm_calls[-200:]}


@app.get("/monitoring/summary", tags=["observability"])
def monitoring_summary():
    runs = store.list_runs()
    by = {}
    for r in runs:
        by[r["status"]] = by.get(r["status"], 0) + 1
    return {"runs": len(runs), "by_status": by, "agents": registry.list(),
            "total_llm_cost_usd": round(sum(c["cost_usd"] for r in runs for c in r["llm_calls"]), 6)}


# ---------------------------------------------------------------- results
@app.get("/runs/{run_id}/questionnaire", tags=["results"])
def run_questionnaire(run_id: str):
    return _run_or_404(run_id)["state"].get("answers", [])


@app.get("/runs/{run_id}/metrics", tags=["results"])
def run_metrics(run_id: str, key: Optional[str] = None):
    run = _run_or_404(run_id)
    m = store.collect_metrics(store.all_doc_ids(run))
    return [x for x in m if not key or x["key"] == key]


@app.get("/runs/{run_id}/calculations", tags=["results"])
def run_calc(run_id: str):
    return _run_or_404(run_id)["state"].get("calculation", {})


@app.get("/runs/{run_id}/compliance", tags=["results"])
def run_compliance(run_id: str):
    return _run_or_404(run_id)["state"].get("compliance", {})


@app.get("/runs/{run_id}/conflicts", tags=["results"])
def run_conflicts(run_id: str):
    return _run_or_404(run_id)["state"].get("verification", {})


@app.get("/runs/{run_id}/report", tags=["results"])
def run_report(run_id: str):
    r = _run_or_404(run_id)["state"].get("report")
    if not r:
        raise HTTPException(409, "report not generated yet")
    return r


@app.get("/runs/{run_id}/report.md", tags=["results"], response_class=PlainTextResponse)
def run_report_md(run_id: str):
    p = _run_or_404(run_id)["state"].get("report_path")
    if not p or not Path(p).exists():
        raise HTTPException(409, "report not generated yet")
    return Path(p).read_text(encoding="utf-8")


@app.get("/runs/{run_id}/report/download", tags=["results"], summary="Download generated report as Markdown or JSON")
def run_report_download(run_id: str, format: str = "md"):
    run = _run_or_404(run_id)
    fmt = format.lower()
    if fmt == "json":
        r = run["state"].get("report")
        if not r:
            raise HTTPException(409, "report not generated yet")
        return Response(
            content=json.dumps(r, indent=2, default=str),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="esg-report-{run_id}.json"'},
        )
    p = run["state"].get("report_path")
    if not p or not Path(p).exists():
        raise HTTPException(409, "report not generated yet")
    return Response(
        content=Path(p).read_text(encoding="utf-8"),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="esg-report-{run_id}.md"'},
    )


# ---------------------------------------------------------------- audit & approval
@app.post("/runs/{run_id}/approvals", tags=["audit"])
def approve(run_id: str, req: ApprovalRequest):
    run = _run_or_404(run_id)
    ctx = RunContext(store, run, llm, registry)
    rec = {"approval_id": new_id("ap"), "ts": now_iso(), **req.model_dump()}
    with store.lock:
        run["approvals"].append(rec)
        if req.item_type == "answer":
            for a in run["state"].get("answers", []):
                if a["question_id"] == req.item_id:
                    a["approval_status"] = req.decision
        elif req.item_type == "conflict":
            for c in run["state"].get("verification", {}).get("conflicts", []):
                if c["conflict_id"] == req.item_id:
                    c["status"] = "resolved_by_human" if req.decision == "approved" else c["status"]
                    if req.resolution_value is not None:
                        c["resolved_value"] = req.resolution_value
                    c["resolved_by"] = req.approver
    ctx.audit(req.approver, f"approval_{req.decision}", {"item_type": req.item_type, "item_id": req.item_id, "comment": req.comment})
    ctx.save()
    return rec


@app.get("/runs/{run_id}/audit", tags=["audit"])
def audit(run_id: str):
    run = _run_or_404(run_id)
    return {"audit": run["audit"], "approvals": run["approvals"]}


@app.get("/runs/{run_id}/lineage/{question_id}", tags=["audit"], summary="question -> agent task -> source -> evidence -> calculation -> approvals")
def lineage(run_id: str, question_id: str):
    run = _run_or_404(run_id)
    a = next((x for x in run["state"].get("answers", []) if x["question_id"] == question_id), None)
    if not a:
        raise HTTPException(404, "question not found")
    calcs = [c for c in run["state"].get("calculation", {}).get("calculations", [])
             if a.get("metric_key") and a["metric_key"].startswith("scope") and str(c["scope"]) == a["metric_key"][5]]
    return {"question": {"id": a["question_id"], "text": a["question"], "framework_ref": a.get("framework_ref")},
            "agent_task": {"step_id": a.get("task_id"), "events": [e for e in run["events"] if e["step_id"] == a.get("task_id")],
                           "llm_calls": [c for c in run["llm_calls"] if c.get("meta", {}).get("question_id") == question_id], "mode": a.get("mode")},
            "answer": {k: a.get(k) for k in ("answer", "status", "value", "unit", "period", "confidence", "needs_review")},
            "evidence": a.get("citations", []), "retrieval": a.get("retrieval"),
            "related_calculations": calcs,
            "verification": next((c for c in run["state"].get("verification", {}).get("answer_checks", []) if c["question_id"] == question_id), None),
            "approvals": [x for x in run["approvals"] if x["item_type"] == "answer" and x["item_id"] == question_id],
            "approval_status": a.get("approval_status")}


# ---------------------------------------------------------------- utilities
@app.post("/search", tags=["utilities"], summary="Hybrid semantic + BM25 evidence retrieval")
def search_evidence(req: SearchRequest):
    if not req.document_ids:
        raise HTTPException(400, "document_ids must not be empty")
    for d in req.document_ids:
        _doc_or_404(d)
    _ensure_extracted(req.document_ids)
    return rag_agent.retrieve(req.document_ids, req.query, req.top_k, req.filters)


@app.post("/ask", tags=["utilities"], summary="Quick single-question grounded RAG (like the original main.py)")
def ask(req: AskRequest):
    if not req.document_ids:
        raise HTTPException(400, "document_ids must not be empty")
    for d in req.document_ids:
        _doc_or_404(d)
    run = store.create_run({"objective": "ad-hoc question", "document_ids": req.document_ids})
    ctx = RunContext(store, run, llm, registry)
    for d in req.document_ids:  # ensure extracted
        registry.get("document_extraction").run(ctx, {"doc_ids": [d]})
    q = {"id": "ADHOC", "question": req.question}
    mapper = registry.get("esg_mapping")
    metrics = store.collect_metrics(req.document_ids)
    first = store.get_document(req.document_ids[0]) or {}
    ans = mapper._answer_one(ctx, q, req.document_ids, metrics, first.get("company"), first.get("period"), top_k=req.top_k)
    ver_check = VerificationAgent().verify_answer(store, ans)
    diag = llm.diagnostics()
    store.runs.pop(run["run_id"], None)
    p = config.STORAGE_DIR / "runs" / f"{run['run_id']}.json"
    p.unlink(missing_ok=True)
    return {
        **ans,
        "verification": ver_check,
        "llm_status": diag["status"],
        "llm_error": diag["error"],
    }


@app.post("/calculate", tags=["utilities"], summary="Deterministic emissions calculation (no LLM)")
def calculate(req: CalcRequest):
    return CalculationAgent().compute(req.activity_data, req.entity, req.denominators, [], req.emission_factors)


@app.get("/evaluate/template", tags=["utilities"], summary="Ground-truth JSON template for /evaluate")
def evaluate_template():
    tpl_path = config.BASE_DIR / "tests" / "ground_truth.template.json"
    if not tpl_path.exists():
        raise HTTPException(404, "ground truth template missing")
    return json.loads(tpl_path.read_text(encoding="utf-8"))


@app.post("/evaluate", tags=["utilities"], summary="Accuracy scores vs ground truth")
def evaluate(req: EvaluateRequest):
    for d in req.document_ids:
        if not store.get_document(d):
            raise HTTPException(404, f"document {d} not found")
    qs = [{"id": f"GT{i+1:03d}", "question": q["question"]} for i, q in enumerate(req.ground_truth.get("questions", []))]
    first = store.get_document(req.document_ids[0])
    run = store.create_run({"objective": "evaluation", "document_ids": req.document_ids, "questions": qs,
                            "company": req.company or first.get("company"), "period": req.period or first.get("period"),
                            "entity_profile": {}, "activity_data": []})
    orchestrator.execute_run(run["run_id"])
    run = store.get_run(run["run_id"])
    return {"run_id": run["run_id"], "run_status": run["status"], **score(store, run, req.ground_truth)}
