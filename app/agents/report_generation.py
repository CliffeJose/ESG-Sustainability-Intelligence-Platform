from ..config import STORAGE_DIR
from ..registry import BaseAgent
from ..utils import now_iso


class ReportGenerationAgent(BaseAgent):
    name = "report_generation"
    description = "Builds the final structured JSON + Markdown ESG report (answers with citations, metrics, calculations, compliance, conflicts, scores, audit pointers)."
    input_schema = {"run": "state of the workflow"}
    output_schema = {"report": "dict", "markdown_path": "str"}
    tools = ["llm (optional, summary only)"]

    def run(self, ctx, p):
        st, params = ctx.state, ctx.params
        answers, ver = st.get("answers", []), st.get("verification", {})
        comp, calc = st.get("compliance", {}), st.get("calculation", {})
        scores = {"evidence_coverage": ver.get("evidence_coverage"), "validation_pass_rate": ver.get("validation_pass_rate"),
                  "answered": ver.get("answered"), "not_found": ver.get("not_found"), "total_questions": len(answers),
                  "extraction_and_autofill_accuracy": "computed against ground truth via POST /evaluate"}
        summary_text = (f"{scores['answered']} of {len(answers)} questions answered with evidence; "
                        f"{ver.get('conflict_count', 0)} conflict(s) escalated; compliance summary: {comp.get('summary', {})}.")
        if ctx.llm.available:
            out = ctx.llm.chat(ctx, self.name, "executive_summary",
                               [{"role": "system", "content": "Write a 3-sentence executive summary of this ESG analysis. Use ONLY the facts given; do not add numbers."},
                                {"role": "user", "content": summary_text + f" Objective: {params.get('objective')}"}])
            if out:
                summary_text = out
        report = {"run_id": ctx.run["run_id"], "generated_at": now_iso(), "company": params.get("company"), "period": params.get("period"),
                  "objective": params.get("objective"), "executive_summary": summary_text, "scores": scores,
                  "questionnaire": answers, "calculations": calc, "compliance": comp,
                  "conflicts": ver.get("conflicts", []), "plan": ctx.run["plan"]["steps"]}
        md = [f"# ESG Report - {params.get('company') or 'Company'} ({params.get('period') or 'period n/a'})", "",
              f"*Run `{ctx.run['run_id']}` generated {report['generated_at']}*", "", "## Executive summary", summary_text, "",
              "## Scores", f"- Evidence coverage: {scores['evidence_coverage']}", f"- Validation pass rate: {scores['validation_pass_rate']}",
              f"- Questions answered / total: {scores['answered']} / {scores['total_questions']}", "", "## Questionnaire"]
        for a in answers:
            cites = "; ".join(f"{c['ref']}" + (f" ({c['url']})" if c.get("url") else "") for c in a.get("citations", [])) or "none"
            md += [f"**{a['question_id']}. {a['question']}**", f"- Answer: {a['answer']}", f"- Status: {a['status']} | confidence {a.get('confidence')} | mode {a.get('mode')}",
                   f"- Sources: {cites}", ""]
        md += ["## Calculations (deterministic)"]
        t = calc.get("totals", {})
        md += [f"- Scope 1: {t.get('scope1_tco2e')} tCO2e | Scope 2 (location): {t.get('scope2_location_tco2e')} | Scope 2 (market): {t.get('scope2_market_tco2e')} | Scope 3: {t.get('scope3_tco2e')}"]
        for c in calc.get("calculations", []):
            md.append(f"- {c['id']} scope {c['scope']} {c['method']}: {c['formula']} = {c['result_tco2e']} tCO2e (factor {c['factor']['factor_id']}, {c['factor']['version']})")
        md += ["", "## Compliance", f"Summary: {comp.get('summary', {})}"]
        for f in comp.get("findings", []):
            if f["status"] not in ("not_applicable", "not_material"):
                md.append(f"- [{f['status']}] {f['requirement_id']} {f['topic']}: {f.get('reason', '')}")
        md += ["", "## Conflicts (escalated, never auto-resolved)"]
        for c in ver.get("conflicts", [])[:25]:
            md.append(f"- {c['type']} / {c['metric_key']} {c.get('dimensions')}: {c['evidence_request']}")
        path = STORAGE_DIR / "reports" / f"{ctx.run['run_id']}.md"
        path.write_text("\n".join(md), encoding="utf-8")
        return {"report": report, "markdown_path": str(path)}
