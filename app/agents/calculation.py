"""Deterministic calculation guardrail. NO LLM is used anywhere in this module."""
import json

from ..config import DATA_DIR
from ..registry import BaseAgent
from ..units import canon_unit, convert, dimension_of, normalize
from ..utils import period_year


def load_factors(overrides=None):
    data = json.loads((DATA_DIR / "emission_factors.json").read_text())
    factors = {f["id"]: f for f in data["factors"]}
    for f in overrides or []:
        factors[f["id"]] = {**f, "verified": f.get("verified", False), "overridden": True}
    return data["version"], factors


class CalculationAgent(BaseAgent):
    name = "calculation"
    description = ("Deterministic Scope 1, Scope 2 (location & market based), Scope 3 and intensity KPIs with unit conversion and "
                   "versioned, referenced emission factors. No LLM-only calculations.")
    input_schema = {"activity_data": "list[{scope,category,fuel_type|factor_id,quantity,unit,facility,period}]", "entity": "{country}",
                    "denominators": "{revenue_inr_cr,employees}", "emission_factors": "list (optional override)"}
    output_schema = {"calculations": "list", "totals": "{scope1,scope2_location,scope2_market,scope3 tCO2e}", "intensity": "list", "factor_set_version": "str"}
    tools = ["python (pure)", "emission factor DB"]

    def _factor(self, row, factors, country):
        if row.get("factor_id"):
            return factors.get(row["factor_id"])
        name = (row.get("fuel_type") or row.get("category_name") or "").lower()
        cat = row.get("category")
        for f in factors.values():
            if cat == "electricity" and f["category"] == "electricity" and f.get("country") == (row.get("country") or country):
                return f
            if f["name"] == name and (cat in (None, f["category"]) or cat == "scope3"):
                return f
        return None

    def compute(self, activity, entity, denominators, metrics, overrides=None):
        version, factors = load_factors(overrides)
        country = (entity or {}).get("country", "IN")
        calcs, warnings = [], []
        rows = list(activity or [])
        derived = False
        if not any(r.get("category") == "electricity" for r in rows):
            elec = [m for m in metrics if m["key"] == "electricity_consumption" and m.get("unit") and dimension_of(m["unit"]) == "energy"
                    and m["source_type"] == "primary" and m["confidence"] >= 0.7]
            if elec:
                m = max(elec, key=lambda x: (x.get("period_year") or 0, x["confidence"]))
                rows.append({"category": "electricity", "quantity": m["value"], "unit": m["unit"], "facility": m["facility"],
                             "period": m.get("period"), "derived_from_metric": m["metric_id"], "ref": m["ref"]})
                derived = True
        for i, r in enumerate(rows):
            try:
                f = self._factor(r, factors, country)
                if not f:
                    raise ValueError("no matching emission factor (supply factor_id or emission_factors)")
                qty_in = float(r["quantity"])
                qty = convert(qty_in, r["unit"], f["unit"]) if canon_unit(r["unit"]) != canon_unit(f["unit"]) else qty_in
                scope = r.get("scope") or f["scope"]
                base = qty * f["kgco2e_per_unit"] / 1000.0
                ref = {"factor_id": f["id"], "value_kgco2e_per_unit": f["kgco2e_per_unit"], "unit": f["unit"], "source": f["source"],
                       "version": f["version"], "verified": f.get("verified", False)}
                common = {"id": f"calc-{i}", "facility": r.get("facility", "Consolidated"), "period": r.get("period"), "factor": ref,
                          "input": {"quantity": qty_in, "unit": r["unit"], "converted_quantity": qty, "converted_unit": f["unit"],
                                    "derived_from_metric": r.get("derived_from_metric"), "ref": r.get("ref")}}
                if scope == 2:
                    calcs.append({**common, "scope": 2, "method": "location-based", "result_tco2e": round(base, 3),
                                  "formula": f"{qty:g} {f['unit']} x {f['kgco2e_per_unit']} kgCO2e/{f['unit']} / 1000"})
                    cert = float(r.get("renewable_certified_quantity", 0) or 0)
                    cert = convert(cert, r["unit"], f["unit"]) if cert and canon_unit(r["unit"]) != canon_unit(f["unit"]) else cert
                    mf = float(r.get("market_factor_kgco2e_per_unit", f["kgco2e_per_unit"]))
                    mkt = max(qty - cert, 0) * mf / 1000.0
                    calcs.append({**common, "id": f"calc-{i}m", "scope": 2, "method": "market-based", "result_tco2e": round(mkt, 3),
                                  "formula": f"({qty:g} - {cert:g} certified) {f['unit']} x {mf} kgCO2e/{f['unit']} / 1000",
                                  "note": "No contractual instruments supplied: market-based equals location-based." if cert == 0 and "market_factor_kgco2e_per_unit" not in r else None})
                else:
                    calcs.append({**common, "scope": scope, "method": "activity-based", "result_tco2e": round(base, 3),
                                  "formula": f"{qty:g} {f['unit']} x {f['kgco2e_per_unit']} kgCO2e/{f['unit']} / 1000"})
            except Exception as e:
                warnings.append({"row": i, "error": str(e), "input": {k: r.get(k) for k in ("category", "fuel_type", "quantity", "unit")}})
        s = lambda scope, method=None: round(sum(c["result_tco2e"] for c in calcs if c["scope"] == scope and (method is None or c["method"] == method)), 3)
        totals = {"scope1_tco2e": s(1), "scope2_location_tco2e": s(2, "location-based"), "scope2_market_tco2e": s(2, "market-based"), "scope3_tco2e": s(3)}
        intensity = []
        den = dict(denominators or {})
        if not den.get("revenue_inr_cr"):
            rv = [m for m in metrics if m["key"] == "revenue" and m.get("unit") == "INR crore" and m["source_type"] == "primary"]
            if rv:
                den["revenue_inr_cr"] = max(rv, key=lambda m: (m.get("period_year") or 0, m["confidence"]))["value"]
        if not den.get("employees"):
            em = [m for m in metrics if m["key"] == "employees_total" and m["source_type"] == "primary"]
            if em:
                den["employees"] = max(em, key=lambda m: (m.get("period_year") or 0, m["confidence"]))["value"]
        s12 = totals["scope1_tco2e"] + totals["scope2_location_tco2e"]
        if calcs and s12 > 0:
            if den.get("revenue_inr_cr"):
                intensity.append({"kpi": "Scope 1+2 (location) per INR crore revenue", "value": round(s12 / float(den["revenue_inr_cr"]), 6), "unit": "tCO2e/INR crore",
                                  "formula": f"{s12:g} / {den['revenue_inr_cr']}"})
            if den.get("employees"):
                intensity.append({"kpi": "Scope 1+2 (location) per employee", "value": round(s12 / float(den["employees"]), 6), "unit": "tCO2e/employee",
                                  "formula": f"{s12:g} / {den['employees']}"})
        return {"calculations": calcs, "totals": totals, "intensity": intensity, "warnings": warnings, "factor_set_version": version,
                "derived_from_extraction": derived, "denominators_used": den,
                "guardrail": "All figures computed deterministically in Python from referenced factors; no LLM arithmetic."}

    def run(self, ctx, p):
        metrics = ctx.store.collect_metrics(p.get("doc_ids", []))
        return self.compute(p.get("activity_data"), p.get("entity"), p.get("denominators"), metrics, p.get("emission_factors"))
