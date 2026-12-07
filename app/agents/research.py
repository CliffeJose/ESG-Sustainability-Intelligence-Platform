import re
from urllib.parse import urlparse

from ..registry import BaseAgent
from ..utils import extract_json

BLOCKED = ("facebook.com", "twitter.com", "x.com", "instagram.com", "pinterest.com", "youtube.com", "tiktok.com")
GOOD_WORDS = ("sustainab", "esg", "brsr", "annual", "integrated", "responsib", "csr", "climate", "emission")


class ResearchAgent(BaseAgent):
    name = "research"
    description = "Plans web research queries and selects/ranks credible sources (primary vs secondary, de-duplicated)."
    input_schema = {"action": "plan_queries|select_sources", "objective": "str", "company": "str", "period": "str", "results": "list"}
    output_schema = {"queries": "list[str]", "selected": "list[{url,title,score,evidence_type}]"}
    tools = ["llm (optional)", "heuristics"]

    def run(self, ctx, p):
        return self.plan_queries(ctx, p) if p.get("action") == "plan_queries" else self.select_sources(ctx, p)

    def plan_queries(self, ctx, p):
        company, period = p.get("company") or "", p.get("period") or ""
        user_q = [q for q in (p.get("queries") or []) if q.strip()]
        if user_q:
            return {"queries": user_q, "mode": "user_supplied"}
        queries = [f"{company} sustainability report {period}", f"{company} BRSR report {period}",
                   f"{company} GHG emissions scope 1 scope 2 scope 3 {period}",
                   f"{company} ESG energy water waste disclosure {period}"]
        mode = "template"
        if ctx.llm.available:
            msg = [{"role": "system", "content": "Return ONLY a JSON list of up to 5 concise web search queries to find primary ESG evidence."},
                   {"role": "user", "content": f"Objective: {p.get('objective')}\nCompany: {company}\nPeriod: {period}"}]
            out = extract_json(ctx.llm.chat(ctx, self.name, "query_planning", msg))
            if isinstance(out, list) and out:
                queries, mode = [str(q) for q in out[:5]], "llm"
        return {"queries": [q.strip() for q in queries], "mode": mode}

    def select_sources(self, ctx, p):
        company = (p.get("company") or "").lower()
        tokens = [t for t in re.findall(r"[a-z0-9]+", company) if len(t) > 2]
        seen, selected, dups = set(), [], 0
        for r in p.get("results") or []:
            url = r.get("url") or ""
            host = urlparse(url).netloc.lower().replace("www.", "")
            if not url or any(b in host for b in BLOCKED):
                continue
            key = url.split("#")[0].rstrip("/").lower()
            if key in seen:
                dups += 1
                continue
            seen.add(key)
            blob = f"{r.get('title','')} {url} {r.get('snippet','')}".lower()
            is_primary = any(t in host for t in tokens)
            score = (3 if is_primary else 0) + sum(1 for w in GOOD_WORDS if w in blob) + (1 if url.lower().endswith(".pdf") else 0)
            selected.append({"url": url, "title": r.get("title"), "score": score,
                             "evidence_type": "primary" if is_primary else "secondary"})
        selected.sort(key=lambda x: -x["score"])
        return {"selected": selected[: int(p.get("max_sources") or 5)], "duplicates_removed": dups, "considered": len(seen)}
