"""Accuracy scoring against a ground-truth set (extraction, auto-fill, evidence coverage, validation pass rate)."""
import re

from .units import normalize
from .utils import NOT_FOUND_MESSAGE, period_year


def _norm(s):
    return re.sub(r"[\s,]", "", str(s).lower())


def score(store, run, gt):
    doc_ids = store.all_doc_ids(run)
    metrics = store.collect_metrics(doc_ids)
    detail = {"metrics": [], "questions": []}
    hit = 0
    gm = gt.get("metrics", [])
    for g in gm:
        target = g["value"]
        if g.get("unit"):
            target, _ = normalize(target, g["unit"])
        ok = False
        for m in metrics:
            if m["key"] != g["key"]:
                continue
            if g.get("period") and m.get("period_year") != period_year(g["period"]):
                continue
            v = m["normalized_value"] if g.get("unit") else m["value"]
            if target and abs(v - target) / abs(target) <= 0.01 or v == target:
                ok = True
                break
        hit += ok
        detail["metrics"].append({"key": g["key"], "expected": g["value"], "matched": ok})
    answers = {a["question_id"]: a for a in run["state"].get("answers", [])}
    af_ok = ev_ok = ev_den = page_hits = page_den = 0
    top_scores, src_counts = [], []
    gq = gt.get("questions", [])
    for i, g in enumerate(gq):
        a = answers.get(f"GT{i+1:03d}")
        if not a:
            detail["questions"].append({"question": g["question"], "correct": False, "note": "no answer"})
            continue
        cites = a.get("citations", [])
        if cites:
            top_scores.append(max((c.get("score") or 0.0) for c in cites))
        src_counts.append((a.get("retrieval") or {}).get("independent_sources", 0))
        if g.get("answerable", True):
            text = _norm(a["answer"])
            correct = a["status"] != "not_found" and all(_norm(x) in text for x in g.get("expected_contains", []))
            ev_den += 1
            pages = g.get("expected_pages")
            cited = {c.get("page") for c in cites}
            hit_ev = bool(cited & set(pages)) if pages else bool(cites)
            ev_ok += hit_ev
            if pages:
                page_den += 1
                page_hits += bool(cited & set(pages))
        else:
            correct = a["status"] == "not_found" and a["answer"].strip() == NOT_FOUND_MESSAGE
        af_ok += correct
        detail["questions"].append({
            "question": g["question"],
            "correct": correct,
            "answer": a["answer"],
            "status": a["status"],
            "pages_cited": sorted(p for p in {c.get("page") for c in cites} if p is not None),
        })
    ver = run["state"].get("verification", {})
    ev_cov = round(ev_ok / ev_den, 4) if ev_den else None
    af_acc = round(af_ok / len(gq), 4) if gq else None
    retrieval_quality = {
        "page_hit_rate": round(page_hits / page_den, 4) if page_den else ev_cov,
        "avg_top_rrf_score": round(sum(top_scores) / len(top_scores), 5) if top_scores else 0.0,
        "avg_independent_sources": round(sum(src_counts) / len(src_counts), 2) if src_counts else 0.0,
    }
    return {
        "extraction_accuracy": round(hit / len(gm), 4) if gm else None,
        "autofill_accuracy": af_acc,
        "answer_correctness": af_acc,
        "evidence_coverage": ev_cov,
        "validation_pass_rate": ver.get("validation_pass_rate"),
        "retrieval_quality": retrieval_quality,
        "counts": {"gt_metrics": len(gm), "gt_questions": len(gq)},
        "detail": detail,
    }
