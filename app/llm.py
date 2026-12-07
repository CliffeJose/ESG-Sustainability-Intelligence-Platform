import time

from .config import GROQ_API_KEY, LLM_MODEL, LLM_PRICE_IN, LLM_PRICE_OUT


class LLMClient:
    """Groq wrapper with token/latency/cost/retry tracking and explicit auth/error diagnostics."""

    def __init__(self):
        self.client, self.init_error = None, None
        self.last_error, self.auth_invalid, self.last_ok_at = None, False, None
        if not GROQ_API_KEY:
            self.init_error = "GROQ_API_KEY is not configured in .env."
        else:
            try:
                from groq import Groq
                self.client = Groq(api_key=GROQ_API_KEY)
            except Exception as e:  # pragma: no cover
                self.init_error = str(e)

    @property
    def available(self):
        return self.client is not None and not self.auth_invalid

    @property
    def status(self):
        if not GROQ_API_KEY:
            return "not_configured"
        if self.auth_invalid:
            return "invalid_api_key"
        if self.init_error or (self.last_error and self.last_ok_at is None):
            return "error"
        return "ok" if self.last_ok_at else "configured"

    def diagnostics(self):
        return {
            "available": self.available,
            "status": self.status,
            "model": LLM_MODEL if GROQ_API_KEY else None,
            "error": self.last_error or self.init_error,
            "auth_invalid": self.auth_invalid,
        }

    def chat(self, ctx, agent, purpose, messages, temperature=0, meta=None, attempts=2):
        if not self.client or self.auth_invalid:
            return None
        for attempt in range(1, attempts + 1):
            t0 = time.time()
            try:
                resp = self.client.chat.completions.create(model=LLM_MODEL, messages=messages, temperature=temperature)
                text = (resp.choices[0].message.content or "").strip()
                u = getattr(resp, "usage", None)
                pin, pout = getattr(u, "prompt_tokens", 0) or 0, getattr(u, "completion_tokens", 0) or 0
                self.last_error = None
                self.auth_invalid = False
                self.last_ok_at = time.time()
                ctx.record_llm({"agent": agent, "purpose": purpose, "model": LLM_MODEL, "status": "ok",
                                "attempt": attempt, "latency_ms": int((time.time() - t0) * 1000),
                                "prompt_tokens": pin, "completion_tokens": pout,
                                "cost_usd": round(pin / 1e6 * LLM_PRICE_IN + pout / 1e6 * LLM_PRICE_OUT, 6),
                                "meta": meta or {}})
                if text:
                    return text
            except Exception as e:
                err_str = str(e)
                is_auth = "401" in err_str or "invalid_api_key" in err_str.lower() or "authentication" in type(e).__name__.lower()
                if is_auth:
                    self.auth_invalid = True
                    self.last_error = "Groq API key is invalid or unauthorized (401). Check GROQ_API_KEY in .env."
                else:
                    self.last_error = err_str[:300]
                ctx.record_llm({"agent": agent, "purpose": purpose, "model": LLM_MODEL, "status": "error",
                                "attempt": attempt, "latency_ms": int((time.time() - t0) * 1000),
                                "error": err_str[:300], "prompt_tokens": 0, "completion_tokens": 0, "cost_usd": 0.0,
                                "meta": meta or {}})
                if is_auth:
                    return None
                time.sleep(attempt)
        return None
