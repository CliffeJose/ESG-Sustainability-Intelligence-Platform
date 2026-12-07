import traceback

from ..registry import AgentExecutionError, BaseAgent
from ..context import RunContext
from ..questionnaire import default_questions


class Orchestrator(BaseAgent):
    """Coordinates all agents: plan -> execute steps -> checkpoint state after every step -> resume after failure."""
    name = "orchestrator"
    description = "Owns the workflow: asks the Planner for a plan, dispatches each step to the right agent via the registry, checkpoints state, handles failures and resume."
    input_schema = {"run_id": "str"}
    output_schema = {"status": "completed|failed|completed_with_warnings"}
    tools = ["agent registry", "run store"]

    def __init__(self, store, llm, registry):
        super().__init__()
        self.store, self.llm, self.registry = store, llm, registry

    # ---- payload builders per step
    def _payload(self, step, ctx):
        a, st, p = step["agent"], ctx.state, ctx.params
        docs = self.store.all_doc_ids(ctx.run)
        if a == "planner":
            return {"objective": p.get("objective"), "has_documents": bool(p.get("document_ids")), "enable_web": p.get("enable_web"),
                    "has_activity_data": bool(p.get("activity_data"))}
        if a == "research" and step["action"] == "plan_queries":
            return {"action": "plan_queries", "objective": p.get("objective"), "company": p.get("company"), "period": p.get("period"), "queries": p.get("web_queries")}
        if a == "web_search":
            return {"queries": st.get("web_queries", [])}
        if a == "research":
            return {"action": "select_sources", "results": st.get("search_results", []), "company": p.get("company"), "max_sources": p.get("max_web_sources", 5)}
        if a == "web_scraping":
            return {"sources": st.get("selected_sources", []), "company": p.get("company"), "period": p.get("period")}
        if a == "document_extraction":
            return {"doc_ids": p.get("document_ids", [])}
        if a == "rag":
            return {"action": "index", "doc_ids": docs}
        if a == "esg_mapping":
            return {"questions": p["questions"], "doc_ids": docs, "company": p.get("company"), "period": p.get("period")}
        if a == "calculation":
            return {"activity_data": p.get("activity_data"), "entity": p.get("entity_profile"), "denominators": p.get("denominators"),
                    "emission_factors": p.get("emission_factors"), "doc_ids": docs}
        if a == "compliance":
            return {"entity_profile": p.get("entity_profile"), "answers": st.get("answers", []), "calculations": st.get("calculation"), "doc_ids": docs}
        if a == "verification":
            return {"answers": st.get("answers", []), "doc_ids": docs, "calculations": st.get("calculation")}
        return {}

    def _apply(self, step, out, ctx):
        a, st = step["agent"], ctx.state
        if a == "planner":
            st["plan_rationale"], st["plan_mode"] = out["rationale"], out["mode"]
            existing = ctx.run["plan"]["steps"]
            for i, s in enumerate(out["steps"], start=1):
                existing.append({"id": f"s{i}", **s, "status": "pending"})
        elif a == "research" and step["action"] == "plan_queries":
            st["web_queries"] = out["queries"]
        elif a == "web_search":
            st["search_results"], st["search_warnings"] = out["results"], out["warnings"]
        elif a == "research":
            st["selected_sources"] = out["selected"]
        elif a == "web_scraping":
            st["web_docs"] = out["doc_ids"]
            st["web_pages"] = out["pages"]
        elif a == "document_extraction":
            st["extraction"] = out
        elif a == "rag":
            st["rag"] = out
        elif a == "esg_mapping":
            st["answers"], st["mapping_summary"] = out["answers"], {
                k: out.get(k) for k in ("status_counts", "llm_used", "llm_status", "llm_error", "retrieval_mode")
            }
            if out.get("llm_error") and out.get("llm_status") == "invalid_api_key":
                msg = f"LLM configuration error: {out['llm_error']} Answers fell back to deterministic extraction."
                if msg not in st.setdefault("warnings", []):
                    st["warnings"].append(msg)
        elif a in ("calculation", "compliance", "verification"):
            st[a] = out
        elif a == "report_generation":
            st["report"], st["report_path"] = out["report"], out["markdown_path"]

    def execute_run(self, run_id, resumed=False):
        run = self.store.get_run(run_id)
        ctx = RunContext(self.store, run, self.llm, self.registry)
        ctx.audit("orchestrator", "workflow_resumed" if resumed else "workflow_started", {"objective": run["params"].get("objective")})
        ctx.set_status("running")
        try:
            if "questions" not in run["params"] or not run["params"]["questions"]:
                run["params"]["questions"] = default_questions()
            i = 0
            while i < len(run["plan"]["steps"]):
                step = run["plan"]["steps"][i]
                i += 1
                if step["status"] in ("completed", "skipped", "degraded"):
                    continue
                from ..utils import now_iso
                step.update(status="running", started_at=now_iso(), error=None)
                ctx.state["_current_step"] = step["id"]
                ctx.save()
                try:
                    out = self.registry.execute(ctx, step["agent"], self._payload(step, ctx), step["id"], step["action"])
                    self._apply(step, out, ctx)
                    step.update(status="completed", ended_at=now_iso())
                    ctx.audit(step["agent"], "step_completed", {"step": step["id"], "action": step["action"]})
                except AgentExecutionError as e:
                    step.update(error=str(e), ended_at=now_iso())
                    if step["optional"]:
                        step["status"] = "degraded"
                        ctx.audit(step["agent"], "step_degraded", {"step": step["id"], "error": str(e)})
                        ctx.state.setdefault("warnings", []).append(f"{step['agent']} failed (optional): {e.cause}")
                    else:
                        step["status"] = "failed"
                        ctx.audit(step["agent"], "step_failed", {"step": step["id"], "error": str(e)})
                        ctx.state["failed_step"] = step["id"]
                        ctx.set_status("failed")
                        return run
                ctx.save()
            degraded = [s for s in run["plan"]["steps"] if s["status"] == "degraded"]
            ctx.state.pop("failed_step", None)
            ctx.audit("orchestrator", "workflow_completed", {"degraded_steps": [s["id"] for s in degraded]})
            ctx.set_status("completed_with_warnings" if degraded else "completed")
        except Exception as e:
            run["errors"].append({"agent": "orchestrator", "error": f"{type(e).__name__}: {e}", "trace": traceback.format_exc()[-800:]})
            ctx.audit("orchestrator", "workflow_crashed", {"error": str(e)})
            ctx.set_status("failed")
        return run

    def resume(self, run_id, clear_injected_failures=True):
        run = self.store.get_run(run_id)
        if clear_injected_failures and run["params"].get("inject_failure"):
            run["params"]["inject_failure"] = {}
        for s in run["plan"]["steps"]:
            if s["status"] in ("failed", "running"):
                s["status"] = "pending"
        return self.execute_run(run_id, resumed=True)
