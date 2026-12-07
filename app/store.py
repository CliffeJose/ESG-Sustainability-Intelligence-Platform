import json
import os
import threading
from pathlib import Path

from .config import STORAGE_DIR
from .utils import new_id, now_iso


class Store:
    """Thread-safe JSON-file persistence for documents, questionnaires and runs."""

    def __init__(self, root=STORAGE_DIR):
        self.root = Path(root)
        for d in ("uploads", "cache", "runs", "reports", "questionnaires"):
            (self.root / d).mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.documents = self._load_json(self.root / "documents.json", {})
        self.runs = {}
        for p in (self.root / "runs").glob("*.json"):
            try:
                r = json.loads(p.read_text())
                self.runs[r["run_id"]] = r
                if r.get("status") in ("running", "queued"):  # process died mid-run
                    r["status"] = "interrupted"
            except Exception:
                continue

    @staticmethod
    def _load_json(path, default):
        try:
            return json.loads(Path(path).read_text())
        except Exception:
            return default

    @staticmethod
    def _write(path, obj):
        tmp = str(path) + ".tmp"
        with open(tmp, "w") as f:
            json.dump(obj, f, default=str)
        os.replace(tmp, path)

    # documents
    def _enrich_doc(self, meta):
        doc_id = meta["doc_id"]
        if "processing_status" not in meta:
            ex = self.load_extraction(doc_id)
            if ex:
                meta["processing_status"] = "processed"
                meta["chunks_count"] = len(ex.get("chunks", []))
                meta["metrics_count"] = len(ex.get("metrics", []))
                meta["pages_count"] = (ex.get("info") or {}).get("pages")
            else:
                meta["processing_status"] = "uploaded"
        return meta

    def add_document(self, meta):
        with self.lock:
            meta.setdefault("doc_id", new_id("doc"))
            meta.setdefault("uploaded_at", now_iso())
            meta.setdefault("processing_status", "uploaded")
            self.documents[meta["doc_id"]] = meta
            self._write(self.root / "documents.json", self.documents)
            return dict(self._enrich_doc(meta))

    def update_document(self, doc_id, patch):
        with self.lock:
            doc = self.documents.get(doc_id)
            if not doc:
                return None
            doc.update(patch)
            self._write(self.root / "documents.json", self.documents)
            return dict(doc)

    def find_document_by_hash(self, file_hash):
        if not file_hash:
            return None
        with self.lock:
            for d in self.documents.values():
                if d.get("file_hash") == file_hash and Path(d.get("path", "")).exists():
                    return dict(self._enrich_doc(d))
        return None

    def get_document(self, doc_id):
        d = self.documents.get(doc_id)
        return dict(self._enrich_doc(d)) if d else None

    def list_documents(self):
        return [dict(self._enrich_doc(d)) for d in self.documents.values()]

    def delete_document(self, doc_id):
        with self.lock:
            d = self.documents.pop(doc_id, None)
            if not d:
                return None
            self._write(self.root / "documents.json", self.documents)
            cache = self.root / "cache" / f"{doc_id}.json"
            cache.unlink(missing_ok=True)
            if d.get("origin") != "sample" and d.get("path"):
                Path(d["path"]).unlink(missing_ok=True)
            return d

    def save_extraction(self, doc_id, chunks, metrics, info):
        self._write(self.root / "cache" / f"{doc_id}.json", {"chunks": chunks, "metrics": metrics, "info": info})

    def load_extraction(self, doc_id):
        return self._load_json(self.root / "cache" / f"{doc_id}.json", None)

    def clear_extraction(self, doc_id):
        (self.root / "cache" / f"{doc_id}.json").unlink(missing_ok=True)

    # questionnaires
    def add_questionnaire(self, name, questions):
        qid = new_id("q")
        obj = {"questionnaire_id": qid, "name": name, "created_at": now_iso(), "questions": questions}
        self._write(self.root / "questionnaires" / f"{qid}.json", obj)
        return obj

    def get_questionnaire(self, qid):
        return self._load_json(self.root / "questionnaires" / f"{qid}.json", None)

    def list_questionnaires(self):
        out = []
        for p in (self.root / "questionnaires").glob("*.json"):
            q = self._load_json(p, None)
            if q:
                out.append({k: q[k] for k in ("questionnaire_id", "name", "created_at")} | {"n_questions": len(q["questions"])})
        return out

    # runs
    def create_run(self, params):
        with self.lock:
            run = {
                "run_id": new_id("run"), "status": "queued", "created_at": now_iso(), "updated_at": now_iso(),
                "params": params, "plan": {"steps": [{"id": "s0", "agent": "planner", "action": None, "status": "pending", "optional": False}]},
                "state": {}, "events": [], "llm_calls": [], "audit": [], "approvals": [], "errors": [],
            }
            self.runs[run["run_id"]] = run
            self.save_run(run)
            return run

    def save_run(self, run):
        with self.lock:
            run["updated_at"] = now_iso()
            self._write(self.root / "runs" / f"{run['run_id']}.json", run)

    def get_run(self, run_id):
        return self.runs.get(run_id)

    def list_runs(self):
        return sorted(self.runs.values(), key=lambda r: r["created_at"], reverse=True)

    def all_doc_ids(self, run):
        st = run["state"]
        return list(dict.fromkeys(list(run["params"].get("document_ids", [])) + list(st.get("web_docs", []))))

    def collect_metrics(self, doc_ids):
        out = []
        for d in doc_ids:
            ex = self.load_extraction(d)
            if ex:
                out.extend(ex["metrics"])
        return out
