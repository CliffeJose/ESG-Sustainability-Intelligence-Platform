import re
from collections import defaultdict

from ..registry import BaseAgent
from ..units import dimension_of

TOL = 0.01


class VerificationAgent(BaseAgent):
    name = "verification"
    description = ("Validates answers (citation present, numbers grounded in cited text, sane ranges), detects conflicting values across "
                   "period/boundary/unit/actual-vs-estimated, de-duplicates repeated evidence, and ESCALATES instead of silently choosing a value.")
    input_schema = {"answers": "list", "doc_ids": "list", "calculations": "dict"}
    output_schema = {"conflicts": "list", "answer_checks": "list", "validation_pass_rate": "float", "evidence_coverage": "float"}
    tools = ["rules engine"]

    @staticmethod
    def _numbers(text):
        return {m.replace(",", "") for m in re.findall(r"\d[\d,]*\.?\d*", text or "")}

    def _conflicts(self, metrics, calcs):
        groups = defaultdict(list)
        seen = set()
        for m in metrics:
            sig = (m["key"], m["normalized_value"], m.get("period_year"), m["doc_id"])
            if sig in seen:  # same value repeated in same doc is not independent confirmation
                continue
            seen.add(sig)
            if m["confidence"] >= 0.6:
                groups[(m["key"], m.get("period_year"), m["facility"])].append(m)
        out = []
        for (key, py, fac), ms in groups.items():
            vals = sorted({round(m["normalized_value"], 6) for m in ms})
            if len(vals) < 2 or py is None and len(vals) < 2:
                continue
            lo, hi = vals[0], vals[-1]
            if hi == 0 or (hi - lo) / abs(hi) <= TOL:
                continue
            units = {m["unit"] for m in ms}
            boundaries = {m["boundary"] for m in ms}
            bases = {m["basis"] for m in ms}
            dims = []
            if len(units) > 1:
                dims.append("unit")
            if len(boundaries) > 1:
                dims.append("boundary")
            if len(bases) > 1:
                dims.append("actual_vs_estimated")
            if py is None:
                dims.append("period_unspecified")
            out.append({"type": "value_conflict", "metric_key": key, "period_year": py, "facility": fac,
                        "dimensions": dims or ["unexplained_mismatch"],
                        "values": [{"value": m["value"], "unit": m["unit"], "boundary": m["boundary"], "basis": m["basis"], "doc_id": m["doc_id"],
                                    "ref": m["ref"], "source_type": m["source_type"], "confidence": m["confidence"]} for m in ms[:6]],
                        "resolved_value": None, "status": "escalated",
                        "evidence_request": f"Confirm the authoritative {key} for {fac} / {py or 'unknown period'} (conflicting values across sources/boundaries)."})
        for c in (calcs or {}).get("calculations", []):
            pass
        return out

    def _reported_vs_calc(self, metrics, calcs):
        out = []
        totals = (calcs or {}).get("totals", {})
        for key, tkey in (("scope1_emissions", "scope1_tco2e"), ("scope2_emissions", "scope2_location_tco2e")):
            comp = totals.get(tkey)
            rep = [m for m in metrics if m["key"] == key and m.get("normalized_unit") == "tCO2e" and m["source_type"] == "primary" and m["confidence"] >= 0.7]
            if comp and rep:
                r = max(rep, key=lambda m: (m.get("period_year") or 0, m["confidence"]))
                if abs(r["normalized_value"] - comp) / max(r["normalized_value"], comp) > 0.05:
                    out.append({"type": "calculated_vs_reported", "metric_key": key, "dimensions": ["method_or_boundary"],
                                "values": [{"source": "reported", "value": r["normalized_value"], "ref": r["ref"]}, {"source": "calculated", "value": comp}],
                                "resolved_value": None, "status": "escalated",
                                "evidence_request": "Reported and calculated values differ >5%: confirm boundary, location vs market-based method and factors."})
        return out

    def verify_answer(self, store, a):
        if a["status"] in ("not_found", "error"):
            return {"question_id": a["question_id"], "result": "n/a", "problems": [], "note": "no answer produced (missing disclosure candidate)"}
        problems = []
        cites = a.get("citations", [])
        if not cites:
            problems.append("no citation")
        ctext = " ".join(c["snippet"] for c in cites)
        # grounding: the value must appear in the cited chunk (use full chunk text if cached)
        if isinstance(a.get("value"), (int, float)) and cites:
            full = ""
            for c in cites:
                ex = store.load_extraction(c["doc_id"])
                if ex:
                    full += " ".join(ch["text"] for ch in ex["chunks"] if ch["chunk_id"] == c["chunk_id"])
            nums = self._numbers(full or ctext)
            v = a["value"]
            forms = {f"{v:g}", f"{v:.1f}", f"{v:.2f}", f"{int(v)}" if float(v).is_integer() else f"{v}"}
            if not (forms & nums) and not any(abs(float(n) - v) <= abs(v) * 0.005 + 1e-9 for n in nums if re.fullmatch(r"\d+\.?\d*", n)):
                problems.append("value not found in cited evidence (possible scale/unit change)")
        if a.get("unit") == "%" and isinstance(a.get("value"), (int, float)) and not 0 <= a["value"] <= 100:
            problems.append("percentage out of range")
        if problems:
            a["needs_review"] = True
        return {"question_id": a["question_id"], "result": "pass" if not problems else "fail", "problems": problems}

    def run(self, ctx, p):
        answers = p.get("answers", [])
        metrics = ctx.store.collect_metrics(p.get("doc_ids", []))
        checks, passed, total = [], 0, 0
        cited = answerable = 0
        for a in answers:
            chk = self.verify_answer(ctx.store, a)
            checks.append(chk)
            if chk["result"] == "n/a":
                continue
            answerable += 1
            if a.get("citations"):
                cited += 1
            total += 1
            if chk["result"] == "pass":
                passed += 1
        conflicts = self._conflicts(metrics, p.get("calculations")) + self._reported_vs_calc(metrics, p.get("calculations"))
        for i, c in enumerate(conflicts):
            c["conflict_id"] = f"cf-{i}"
        conflicts.sort(key=lambda c: (c["type"] != "calculated_vs_reported", -len(c["values"])))
        return {"answer_checks": checks, "conflicts": conflicts[:100], "conflict_count": len(conflicts),
                "validation_pass_rate": round(passed / total, 4) if total else None,
                "evidence_coverage": round(cited / answerable, 4) if answerable else None,
                "answered": answerable, "not_found": len(answers) - answerable,
                "note": "Conflicts are never auto-resolved; each is escalated for human approval via POST /runs/{id}/approvals."}
