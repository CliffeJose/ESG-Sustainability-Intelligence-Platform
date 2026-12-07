from ..registry import BaseAgent
from ..utils import extract_json

OPTIONAL = ["calculation", "compliance"]


class PlannerAgent(BaseAgent):
    name = "planner"
    description = "Decides which agents to run, in what order, for the given ESG objective and inputs."
    input_schema = {"objective": "str", "has_documents": "bool", "enable_web": "bool", "has_activity_data": "bool"}
    output_schema = {"steps": "list[{agent, action, optional}]", "rationale": "str", "mode": "llm|rules"}
    tools = ["llm (optional)", "rules"]

    def run(self, ctx, payload):
        objective = (payload.get("objective") or "").lower()
        steps = []
        if payload.get("enable_web"):
            steps += [("research", "plan_queries", True), ("web_search", None, True),
                      ("research", "select_sources", True), ("web_scraping", None, True)]
        if payload.get("has_documents"):
            steps.append(("document_extraction", None, False))
        steps += [("rag", "index", False), ("esg_mapping", None, False), ("calculation", None, True),
                  ("compliance", None, True), ("verification", None, False), ("report_generation", None, False)]
        if not payload.get("has_documents") and not payload.get("enable_web"):
            raise ValueError("No evidence sources: provide document_ids and/or set enable_web=true")

        skip, rationale, mode = set(), "Default end-to-end ESG workflow selected.", "rules"
        # rule-based pruning from the objective text
        if any(w in objective for w in ("only questionnaire", "questionnaire only", "just the questionnaire")):
            skip |= {"calculation", "compliance"}
        if ctx.llm.available:
            msg = [{"role": "system", "content": "You plan ESG analysis workflows. Reply ONLY with JSON: "
                    '{"skip": [..], "rationale": "..."} where skip may only contain items from ["calculation","compliance"].'},
                   {"role": "user", "content": f"Objective: {payload.get('objective')}\nHas activity data for calculations: {payload.get('has_activity_data')}"}]
            out = extract_json(ctx.llm.chat(ctx, self.name, "plan_refinement", msg))
            if isinstance(out, dict):
                skip |= {s for s in out.get("skip", []) if s in OPTIONAL}
                rationale, mode = str(out.get("rationale", rationale))[:400], "llm"
        final = [{"agent": a, "action": act, "optional": opt} for a, act, opt in steps if a not in skip]
        return {"steps": final, "rationale": rationale, "mode": mode, "skipped": sorted(skip)}
