import time
from urllib.parse import parse_qs, unquote, urlparse

import requests

from ..config import SCRAPE_USER_AGENT, TAVILY_API_KEY
from ..registry import BaseAgent
from ..utils import now_iso


class WebSearchAgent(BaseAgent):
    name = "web_search"
    description = "Runs web searches (Tavily if TAVILY_API_KEY set, else DuckDuckGo HTML) and records URLs with retrieval timestamps."
    input_schema = {"queries": "list[str]", "max_results": "int"}
    output_schema = {"results": "list[{title,url,snippet,query,retrieved_at}]", "provider": "str", "warnings": "list"}
    tools = ["Tavily API", "DuckDuckGo HTML", "requests"]

    def _tavily(self, q, n):
        r = requests.post("https://api.tavily.com/search", json={"api_key": TAVILY_API_KEY, "query": q, "max_results": n}, timeout=20)
        r.raise_for_status()
        return [{"title": x.get("title"), "url": x.get("url"), "snippet": x.get("content", "")[:300]} for x in r.json().get("results", [])]

    def _ddg(self, q, n):
        from bs4 import BeautifulSoup
        r = requests.post("https://html.duckduckgo.com/html/", data={"q": q}, headers={"User-Agent": SCRAPE_USER_AGENT}, timeout=20)
        r.raise_for_status()
        soup, out = BeautifulSoup(r.text, "html.parser"), []
        for a in soup.select("a.result__a")[:n]:
            href = a.get("href", "")
            if "uddg=" in href:
                href = unquote(parse_qs(urlparse(href).query).get("uddg", [href])[0])
            sn = a.find_parent(class_="result")
            snippet = sn.select_one(".result__snippet").get_text(" ", strip=True) if sn and sn.select_one(".result__snippet") else ""
            out.append({"title": a.get_text(strip=True), "url": href, "snippet": snippet})
        return out

    def run(self, ctx, p):
        queries, n = p.get("queries") or [], int(p.get("max_results") or 8)
        if not queries:
            raise ValueError("No queries supplied")
        provider = "tavily" if TAVILY_API_KEY else "duckduckgo"
        results, warnings, ok = [], [], 0
        for q in queries:
            try:
                rows = self._tavily(q, n) if TAVILY_API_KEY else self._ddg(q, n)
                ok += 1
            except Exception as e:
                warnings.append(f"query '{q}' failed: {e}")
                continue
            for r in rows:
                r.update({"query": q, "retrieved_at": now_iso(), "provider": provider})
                results.append(r)
            time.sleep(1.0)  # rate limit
        if ok == 0:
            raise RuntimeError(f"All web searches failed ({warnings[0] if warnings else 'unknown'})")
        return {"results": results, "provider": provider, "warnings": warnings}
