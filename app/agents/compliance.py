import json
import operator

from ..config import DATA_DIR
from ..registry import BaseAgent

OPS = {">=": operator.ge, "<=": operator.le, ">": operator.gt, "<": operator.lt, "==": operator.eq}
DEFAULT_PROFILE = {"country": "IN", "listed": True, "csrd_in_scope": False,
                   "voluntary_frameworks": ["GRI", "IFRS S1/S2", "GHG Protocol"], "material_topics": None}


class ComplianceAgent(BaseAgent):
    name = "compliance"
    description = ("Configurable framework mapping (BRSR, GRI, IFRS S1/S2, ESRS, GHG Protocol) that distinguishes a MISSING DISCLOSURE from a "
                   "NON-COMPLIANCE finding after applicability and materiality checks.")
    input_schema = {"entity_profile": "{country,listed,csrd_in_scope,voluntary_frameworks,material_topics}", "answers": "list", "doc_ids": "list"}
    output_schema = {"findings": "list[{requirement_id,status,...}]", "summary": "counts", "evidence_requests": "list"}
    tools = ["frameworks.json (configurable)"]

    def _applicable(self, fw, prof):
        a = fw["applicability"]
        if a.get("countries"):
            ok = prof["country"] in a["countries"] and (prof["listed"] or not a.get("requires_listed"))
            return ok, f"country={prof['country']}, listed={prof['listed']}"
        if a.get("requires_flag"):
            return bool(prof.get(a["requires_flag"])), f"{a['requires_flag']}={prof.get(a['requires_flag'])}"
        if a.get("voluntary"):
            ok = fw["id"] in prof["voluntary_frameworks"]
            return ok, "voluntary framework " + ("adopted" if ok else "not adopted")
        return True, "default"

    def run(self, ctx, p):
        prof = {**DEFAULT_PROFILE, **(p.get("entity_profile") or {})}
        cfg = json.loads((DATA_DIR / "frameworks.json").read_text())
        values = {}
        for m in ctx.store.collect_metrics(p.get("doc_ids", [])):  # extracted metrics (lower trust)
            if m["source_type"] == "primary" and m["confidence"] >= 0.6:
                cur = values.get(m["key"])
                if not cur or m["confidence"] > cur["confidence"]:
                    values[m["key"]] = {"value": m["value"], "ref": m["ref"], "confidence": m["confidence"], "origin": "extracted_metric"}
        for a in p.get("answers", []):  # reviewed answers win
            if a.get("status") == "answered" and a.get("metric_key") and isinstance(a.get("value"), (int, float)):
                values[a["metric_key"]] = {"value": a["value"], "ref": (a["citations"][0]["ref"] if a.get("citations") else None),
                                           "confidence": a.get("confidence", 0.5), "origin": "questionnaire_answer"}
        calc = p.get("calculations") or {}
        for k, t in (("scope1_emissions", "scope1_tco2e"), ("scope2_emissions", "scope2_location_tco2e")):
            if k not in values and calc.get("totals", {}).get(t):
                values[k] = {"value": calc["totals"][t], "ref": "calculation", "confidence": 0.9, "origin": "calculated"}
        material = prof.get("material_topics")
        findings, requests = [], []
        for fw in cfg["frameworks"]:
            app, why = self._applicable(fw, prof)
            for r in fw["requirements"]:
                f = {"framework": fw["id"], "requirement_id": r["id"], "topic": r["topic"], "applicability": why, "metric_keys": r["metric_keys"]}
                if not app:
                    f["status"] = "not_applicable"
                elif r.get("materiality_gated") and material is not None and r.get("materiality_topic") not in material:
                    f["status"] = "not_material"
                    f["reason"] = f"topic '{r.get('materiality_topic')}' not in assessed material topics"
                else:
                    found = {k: values[k] for k in r["metric_keys"] if k in values}
                    missing = [k for k in r["metric_keys"] if k not in values]
                    f["evidence"] = found
                    if r.get("rule") and r["rule"]["metric"] in values:
                        rule = r["rule"]
                        val = values[rule["metric"]]["value"]
                        if OPS[rule["op"]](val, rule["value"]):
                            f["status"], f["reason"] = "compliant", f"{rule['metric']}={val} satisfies {rule['op']} {rule['value']} ({rule['basis']})"
                        else:
                            f["status"] = "non_compliant"
                            f["reason"] = f"{rule['metric']}={val} violates {rule['op']} {rule['value']} ({rule['basis']}) - verify evidence before escalation"
                    elif not missing:
                        f["status"] = "compliant"
                        f["reason"] = "all required metrics disclosed"
                    elif found:
                        f["status"], f["reason"] = "partial_disclosure", f"missing: {missing}"
                    else:
                        f["status"] = "missing_disclosure"
                        f["reason"] = ("No evidence found. This is a MISSING DISCLOSURE (evidence gap), not a confirmed non-compliance."
                                       + (" Materiality assumed (no assessment provided)." if material is None and r.get("materiality_gated") else ""))
                    if f["status"] in ("missing_disclosure", "partial_disclosure"):
                        requests.append({"requirement_id": r["id"], "request": f"Provide evidence for {missing or r['metric_keys']} ({r['topic']})"})
                findings.append(f)
        summary = {}
        for f in findings:
            summary[f["status"]] = summary.get(f["status"], 0) + 1
        return {"findings": findings, "summary": summary, "evidence_requests": requests, "profile_used": prof}
