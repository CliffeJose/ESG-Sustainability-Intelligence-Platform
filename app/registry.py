import time
import traceback

from .config import MAX_RETRIES


class InjectedFailure(RuntimeError):
    pass


class AgentExecutionError(RuntimeError):
    def __init__(self, agent, cause):
        super().__init__(f"Agent '{agent}' failed after retries: {cause}")
        self.agent, self.cause = agent, cause


class BaseAgent:
    name = "base"
    description = ""
    input_schema = {}
    output_schema = {}
    tools = []

    def __init__(self):
        self.stats = {"runs": 0, "successes": 0, "failures": 0, "status": "idle", "last_error": None, "last_duration_ms": None}

    def run(self, ctx, payload):
        raise NotImplementedError

    def describe(self):
        return {"name": self.name, "description": self.description, "input_schema": self.input_schema,
                "output_schema": self.output_schema, "tools": self.tools, **self.stats}


class AgentRegistry:
    """Dynamic agent registry: register/look up agents, execute with retries, tracing and error handling."""

    def __init__(self):
        self._agents = {}

    def register(self, agent):
        self._agents[agent.name] = agent
        return agent

    def get(self, name):
        if name not in self._agents:
            raise KeyError(f"Unknown agent '{name}'")
        return self._agents[name]

    def names(self):
        return list(self._agents)

    def list(self):
        return [a.describe() for a in self._agents.values()]

    def execute(self, ctx, name, payload, step_id, action=None):
        agent = self.get(name)
        inject = ctx.params.get("inject_failure") or {}
        attempts = MAX_RETRIES + 1
        last = None
        for attempt in range(1, attempts + 1):
            ev = ctx.start_event(step_id, name, action, attempt, payload)
            agent.stats["status"] = "running"
            agent.stats["runs"] += 1
            try:
                mode = inject.get(name)
                if mode == "permanent" or (mode == "transient" and attempt == 1):
                    raise InjectedFailure(f"Injected {mode} failure for agent '{name}' (fault-injection test)")
                out = agent.run(ctx, payload)
                ctx.end_event(ev, "success", output=out)
                agent.stats.update(status="idle", last_duration_ms=ev["duration_ms"])
                agent.stats["successes"] += 1
                return out
            except Exception as e:
                last = e
                err = f"{type(e).__name__}: {e}"
                final = attempt == attempts
                ctx.end_event(ev, "error" if final else "retrying", error=err)
                agent.stats.update(status="error" if final else "retrying", last_error=err)
                agent.stats["failures"] += 1
                if not final:
                    time.sleep(0.5 * attempt)
        raise AgentExecutionError(name, last)
