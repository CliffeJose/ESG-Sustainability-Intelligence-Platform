"""ESG Mapping Agent: semantic mapping of questionnaire questions -> evidence -> grounded, cited answers."""
from concurrent.futures import ThreadPoolExecutor

from ..config import MAPPING_WORKERS, TOP_K
from ..registry import BaseAgent
from ..taxonomy import METRICS, match_metric
from ..utils import NOT_FOUND_MESSAGE, content_tokens, extract_json, period_year, truncate

SYSTEM_PROMPT = (
    "You are an ESG report assistant. Answer the question using ONLY the provided evidence. "
    "Do not use outside knowledge and do not guess. "
    f"If the evidence does not contain the answer, set found=false and answer exactly: {NOT_FOUND_MESSAGE}. "
    "Keep the answer concise (at most 3-4 sentences) and keep numbers exactly as written in the evidence. "
    'Reply ONLY with JSON: {"found": bool, "answer": str, "value": number|null, "unit": str|null, '
    '"period": str|null, "evidence_ids": [list of evidence labels like "E1" that support the answer], "confidence": 0..1}'
)


class ESGMappingAgent(BaseAgent):
    name = "esg_mapping"
    description = ("Maps each questionnaire question (any wording/columns) to ESG metrics and retrieved evidence, then produces a "
                   "grounded answer with citations (LLM if available, otherwise deterministic extracted-metric / extractive fallback).")
    input_schema = {"questions": "list[{id,question}]", "doc_ids": "list[str]", "company": "str", "period": "str"}
    output_schema = {"answers": "list[{question_id, answer, status, value, unit, period, confidence, citations}]"}
    tools = ["RAG agent", "taxonomy matcher", "llm (optional)"]

    def __init__(self, store, rag):
        super().__init__()
        self.store, self.rag = store, rag

    # --- helpers
    def _best_metric(self, metrics, key, period):
        cands = [m for m in metrics if m["key"] == key]
        if not cands:
            return None
        py = period_year(period)

        def score(m):
            return ((m.get("period_year") == py) * 2 if py else 0) + (m["source_type"] == "primary") + m["confidence"]
        return max(cands, key=score)

    def _citation(self, e):
        return {"doc_id": e["doc_id"], "doc_title": e.get("doc_title"), "page": e.get("page"), "ref": e["ref"],
                "url": e.get("url"), "evidence_type": e.get("source_type"), "chunk_id": e["chunk_id"],
                "score": e["score"], "retrieved_at": e.get("retrieved_at"), "snippet": truncate(e["text"], 300)}

    def _answer_one(self, ctx, q, doc_ids, metrics, company, period, top_k=TOP_K):
        text = q["question"]
        key = match_metric(text)
        hint_kw = " ".join(METRICS[key]["keywords"][:2]) if key else ""
        filters = {"doc_ids": doc_ids} if doc_ids else None
        r = self.rag.retrieve(doc_ids, f"{text} {hint_kw}".strip(), top_k, filters)
        ev = r["evidence"]
        base = {"question_id": q["id"], "question": text, "framework_ref": q.get("framework_ref"), "category": q.get("category"),
                "metric_key": key, "task_id": ctx.state.get("_current_step"), "approval_status": "pending",
                "retrieval": {"mode": r["mode"], "duplicates_ignored": len(r["duplicates"]), "independent_sources": r["independent_sources"]}}
        if not ev:
            return {**base, "answer": NOT_FOUND_MESSAGE, "status": "not_found", "value": None, "unit": None, "period": None,
                    "confidence": 0.0, "mode": "no_evidence", "citations": [], "needs_review": True}
        hint = self._best_metric(metrics, key, period) if key else None
        citations = [self._citation(e) for e in ev]

        if ctx.llm.available:
            blocks = "\n\n".join(f"[E{i}] ({e['ref']}; {e.get('source_type')}):\n{e['text']}" for i, e in enumerate(ev, 1))
            hint_txt = (f"\n\nCandidate value from deterministic extraction (verify against evidence): {hint['value']} {hint['unit'] or ''} "
                        f"({hint.get('period')}), {hint['ref']}") if hint else ""
            out = ctx.llm.chat(ctx, self.name, "answer_generation",
                               [{"role": "system", "content": SYSTEM_PROMPT},
                                {"role": "user", "content": f"Evidence:\n{blocks}{hint_txt}\n\nQuestion:\n{text}"}],
                               meta={"question_id": q["id"]})
            data = extract_json(out)
            if isinstance(data, dict) and "answer" in data:
                found = bool(data.get("found", True)) and NOT_FOUND_MESSAGE.lower() not in str(data["answer"]).lower()
                used = [int(str(x).strip("E[] ")) - 1 for x in data.get("evidence_ids", []) if str(x).strip("E[] ").isdigit()]
                cites = [citations[i] for i in used if 0 <= i < len(citations)] or (citations[:2] if found else [])
                return {**base, "answer": data["answer"] if found else NOT_FOUND_MESSAGE,
                        "status": "answered" if found else "not_found", "value": data.get("value") if found else None,
                        "unit": data.get("unit"), "period": data.get("period"),
                        "confidence": float(data.get("confidence") or 0.6) if found else 0.0, "mode": "llm_grounded",
                        "citations": cites if found else [], "needs_review": not found}
            if out:  # non-JSON reply: keep text, mark for review
                nf = NOT_FOUND_MESSAGE.lower() in out.lower()
                return {**base, "answer": out, "status": "not_found" if nf else "partial", "value": None, "unit": None,
                        "period": None, "confidence": 0.0 if nf else 0.4, "mode": "llm_unstructured",
                        "citations": [] if nf else citations[:2], "needs_review": True}
            # LLM failed -> fall through to deterministic fallback

        if hint:
            val = f"{hint['value']:,.2f}".rstrip("0").rstrip(".")
            return {**base, "answer": f"{hint['label']}: {val} {hint['unit'] or ''} ({hint.get('period') or 'period not stated'}) - {hint['ref']}".replace("  ", " "),
                    "status": "answered", "value": hint["value"], "unit": hint["unit"], "period": hint.get("period"),
                    "confidence": round(hint["confidence"] * 0.8, 2), "mode": "extracted_metric",
                    "citations": [c for c in citations if c["chunk_id"] == hint["chunk_id"]] or citations[:1], "needs_review": True}
        skip = set(content_tokens(company or "")) | {t for t in content_tokens(text) if t.isdigit()}
        q_tokens = {t for t in content_tokens(text) if t not in skip} or set(content_tokens(text))
        best_cov = max((len(q_tokens & set(content_tokens(e["text"]))) / max(1, len(q_tokens))) for e in ev)
        if best_cov < 0.7:
            return {**base, "answer": NOT_FOUND_MESSAGE, "status": "not_found", "value": None, "unit": None, "period": None,
                    "confidence": 0.0, "mode": "coverage_check", "citations": [], "needs_review": True}
        return {**base, "answer": f"Most relevant evidence ({ev[0]['ref']}): {truncate(ev[0]['text'], 350)}", "status": "partial",
                "value": None, "unit": None, "period": None, "confidence": round(min(0.5, best_cov * 0.5), 2),
                "mode": "extractive_snippet", "citations": citations[:2], "needs_review": True}

    def run(self, ctx, p):
        questions, doc_ids = p["questions"], p["doc_ids"]
        metrics = self.store.collect_metrics(doc_ids)
        if not questions:
            raise ValueError("Questionnaire is empty")
        results = [None] * len(questions)

        def work(i):
            try:
                results[i] = self._answer_one(ctx, questions[i], doc_ids, metrics, p.get("company"), p.get("period"))
            except Exception as e:  # one bad question must not kill the batch
                results[i] = {"question_id": questions[i]["id"], "question": questions[i]["question"], "answer": NOT_FOUND_MESSAGE,
                              "status": "error", "error": f"{type(e).__name__}: {e}", "citations": [], "confidence": 0.0,
                              "needs_review": True, "value": None, "unit": None, "period": None, "metric_key": None,
                              "approval_status": "pending", "mode": "error"}
        with ThreadPoolExecutor(max_workers=max(1, MAPPING_WORKERS)) as ex:
            list(ex.map(work, range(len(questions))))
        counts = {}
        for r in results:
            counts[r["status"]] = counts.get(r["status"], 0) + 1
        if counts.get("error") == len(results):
            raise RuntimeError("All questions failed: " + results[0].get("error", ""))
        return {
            "answers": results,
            "status_counts": counts,
            "llm_used": ctx.llm.available,
            "llm_status": ctx.llm.status,
            "llm_error": ctx.llm.last_error or ctx.llm.init_error,
            "retrieval_mode": self.rag.mode,
        }
