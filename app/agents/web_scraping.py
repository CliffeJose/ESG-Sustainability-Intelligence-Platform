import re
import time
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import requests

from ..config import SCRAPE_DELAY, SCRAPE_MAX_PAGES, SCRAPE_USER_AGENT, STORAGE_DIR
from ..extraction import build_chunks, extract_file, extract_metrics, split_text
from ..registry import BaseAgent
from ..utils import now_iso, sha1


class WebScrapingAgent(BaseAgent):
    name = "web_scraping"
    description = ("Fetches selected URLs (HTML/PDF) respecting robots.txt and per-domain rate limits; follows pagination; "
                   "optional Playwright rendering for JS pages; registers results as secondary/primary evidence documents.")
    input_schema = {"sources": "list[{url,title,evidence_type}]", "company": "str", "period": "str"}
    output_schema = {"doc_ids": "list[str]", "pages": "list[{url,status,reason}]"}
    tools = ["requests", "robotparser", "BeautifulSoup", "playwright (optional)"]

    def __init__(self, store):
        super().__init__()
        self.store, self._robots, self._last = store, {}, {}

    def _allowed(self, url):
        host = urlparse(url)
        base = f"{host.scheme}://{host.netloc}"
        if base not in self._robots:
            rp = RobotFileParser()
            try:
                r = requests.get(base + "/robots.txt", headers={"User-Agent": SCRAPE_USER_AGENT}, timeout=10)
                rp.parse(r.text.splitlines() if r.status_code == 200 else [])
            except Exception:
                rp.parse([])
            self._robots[base] = rp
        return self._robots[base].can_fetch(SCRAPE_USER_AGENT, url)

    def _get(self, url):
        host = urlparse(url).netloc
        wait = SCRAPE_DELAY - (time.time() - self._last.get(host, 0))
        if wait > 0:
            time.sleep(wait)
        r = requests.get(url, headers={"User-Agent": SCRAPE_USER_AGENT}, timeout=25)
        self._last[host] = time.time()
        r.raise_for_status()
        return r

    def _render_js(self, url):
        try:
            from playwright.sync_api import sync_playwright
        except Exception:
            return None
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            pg = b.new_page(user_agent=SCRAPE_USER_AGENT)
            pg.goto(url, timeout=30000)
            pg.wait_for_load_state("networkidle")
            html = pg.content()
            b.close()
        return html

    def _html_to_text(self, html, base_url):
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(html, "html.parser")
        date = None
        for sel in ({"property": "article:published_time"}, {"name": "date"}, {"itemprop": "datePublished"}):
            tag = soup.find("meta", attrs=sel)
            if tag and tag.get("content"):
                date = tag["content"]
                break
        nxt = soup.find("link", rel="next")
        next_url = urljoin(base_url, nxt["href"]) if nxt and nxt.get("href") else None
        if not next_url:
            a = soup.find("a", string=re.compile(r"^\s*(next|next page|›|»)\s*$", re.I))
            next_url = urljoin(base_url, a["href"]) if a and a.get("href") else None
        for t in soup(["script", "style", "nav", "footer", "header", "noscript"]):
            t.decompose()
        title = soup.title.get_text(strip=True) if soup.title else base_url
        return title, soup.get_text("\n", strip=True), date, next_url

    def run(self, ctx, p):
        sources = p.get("sources") or []
        if not sources:
            return {"doc_ids": [], "pages": [], "note": "no sources selected"}
        doc_ids, report = [], []
        for src in sources:
            url = src["url"]
            try:
                if not self._allowed(url):
                    report.append({"url": url, "status": "skipped", "reason": "disallowed by robots.txt"})
                    continue
                doc_id = "web-" + sha1(url)[:10]
                retrieved = now_iso()
                r = self._get(url)
                ctype = r.headers.get("content-type", "").lower()
                meta = {"doc_id": doc_id, "company": p.get("company"), "period": p.get("period"), "url": url,
                        "source_type": src.get("evidence_type", "secondary"), "retrieved_at": retrieved,
                        "title": src.get("title") or url, "filename": url, "origin": "web"}
                pub_date = None
                if "pdf" in ctype or url.lower().endswith(".pdf"):
                    path = STORAGE_DIR / "uploads" / f"{doc_id}.pdf"
                    path.write_bytes(r.content)
                    units, info = extract_file(str(path))
                else:
                    texts, cur, page_no, html = [], url, 1, r.text
                    while True:
                        title, text, d, nxt = self._html_to_text(html, cur)
                        pub_date = pub_date or d
                        if len(text) < 300:  # likely JS-rendered
                            rendered = self._render_js(cur)
                            if rendered:
                                title, text, d, nxt = self._html_to_text(rendered, cur)
                        texts.append((page_no, text))
                        if not nxt or page_no >= SCRAPE_MAX_PAGES or not self._allowed(nxt):
                            break
                        cur, page_no = nxt, page_no + 1
                        html = self._get(cur).text
                    units = [{"text": t, "page": n, "ref": f"{url} (page {n})"} for n, t in texts if t.strip()]
                    info = {"pages_fetched": len(texts)}
                meta["published_date"] = pub_date
                chunks = build_chunks(units, meta)
                metrics = extract_metrics(chunks, meta)
                self.store.add_document(meta)
                self.store.save_extraction(doc_id, chunks, metrics, info)
                doc_ids.append(doc_id)
                report.append({"url": url, "status": "ok", "doc_id": doc_id, "chunks": len(chunks), "metrics": len(metrics),
                               "retrieved_at": retrieved, "published_date": pub_date})
            except Exception as e:
                report.append({"url": url, "status": "failed", "reason": str(e)[:200]})
        if sources and not doc_ids and all(x["status"] == "failed" for x in report):
            raise RuntimeError("All page fetches failed: " + report[0]["reason"])
        return {"doc_ids": doc_ids, "pages": report}
