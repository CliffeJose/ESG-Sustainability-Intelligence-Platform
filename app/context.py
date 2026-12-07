import time
import traceback

from .utils import new_id, now_iso, summarize


class RunContext:
    """Per-run handle given to every agent: shared state, tracing, audit and LLM access."""

    def __init__(self, store, run, llm, registry):
        self.store, self.run, self.llm, self.registry = store, run, llm, registry
        self.lock = store.lock

    @property
    def state(self):
        return self.run["state"]

    @property
    def params(self):
        return self.run["params"]

    def save(self):
        self.store.save_run(self.run)

    def set_status(self, status):
        with self.lock:
            self.run["status"] = status
            self.store.save_run(self.run)

    def audit(self, actor, action, detail=None):
        with self.lock:
            self.run["audit"].append({"ts": now_iso(), "actor": actor, "action": action, "detail": detail or {}})

    def start_event(self, step_id, agent, action, attempt, payload):
        ev = {"event_id": new_id("ev"), "step_id": step_id, "agent": agent, "action": action, "attempt": attempt,
              "status": "running", "started_at": now_iso(), "_t0": time.time(), "input": summarize(payload)}
        with self.lock:
            self.run["events"].append(ev)
            self.store.save_run(self.run)
        return ev

    def end_event(self, ev, status, output=None, error=None):
        with self.lock:
            ev["status"] = status
            ev["ended_at"] = now_iso()
            ev["duration_ms"] = int((time.time() - ev.pop("_t0", time.time())) * 1000)
            if output is not None:
                ev["output"] = summarize(output)
            if error:
                ev["error"] = error
                self.run["errors"].append({"ts": now_iso(), "agent": ev["agent"], "step_id": ev["step_id"],
                                           "attempt": ev["attempt"], "error": error})
            self.store.save_run(self.run)

    def record_llm(self, rec):
        with self.lock:
            rec["ts"] = now_iso()
            rec["step_id"] = self.state.get("_current_step")
            self.run["llm_calls"].append(rec)
