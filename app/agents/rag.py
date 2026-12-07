"""Hybrid RAG: semantic (SentenceTransformer + FAISS, from the original working code) + BM25 keyword,
fused with Reciprocal Rank Fusion, with company/period/doc/source filters and duplicate-evidence detection."""
import math
import re
import threading
from collections import Counter

import numpy as np

from ..config import EMBEDDING_MODEL, ENABLE_SEMANTIC
from ..registry import BaseAgent
from ..utils import content_tokens, period_year, tokenize


class BM25:
    def __init__(self, docs_tokens, k1=1.5, b=0.75):
        self.k1, self.b = k1, b
        self.docs = docs_tokens
        self.N = len(docs_tokens)
        self.avg = (sum(len(d) for d in docs_tokens) / self.N) if self.N else 0
        self.tf = [Counter(d) for d in docs_tokens]
        df = Counter()
        for d in self.tf:
            df.update(d.keys())
        self.idf = {t: math.log(1 + (self.N - n + 0.5) / (n + 0.5)) for t, n in df.items()}

    def scores(self, q_tokens):
        s = np.zeros(self.N, dtype="float32")
        for t in set(q_tokens):
            idf = self.idf.get(t)
            if idf is None:
                continue
            for i, tf in enumerate(self.tf):
                f = tf.get(t)
                if f:
                    s[i] += idf * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * len(self.docs[i]) / (self.avg or 1)))
        return s


class HybridIndex:
    def __init__(self, chunks, model):
        self.chunks = chunks
        self.bm25 = BM25([tokenize(c["text"]) for c in chunks])
        self.emb = None
        self.faiss = None
        if model is not None and chunks:
            e = model.encode([c["text"] for c in chunks], normalize_embeddings=True, show_progress_bar=False)
            self.emb = np.array(e).astype("float32")
            try:
                import faiss
                self.faiss = faiss.IndexFlatIP(self.emb.shape[1])
                self.faiss.add(self.emb)
            except Exception:
                self.faiss = None

    def semantic_scores(self, qv):
        if self.emb is None:
            return None
        if self.faiss is not None:
            d, ids = self.faiss.search(qv, len(self.chunks))
            s = np.zeros(len(self.chunks), dtype="float32")
            for dist, i in zip(d[0], ids[0]):
                if i >= 0:
                    s[i] = dist
            return s
        return (self.emb @ qv[0]).astype("float32")


def _shingles(text, n=5):
    w = re.findall(r"[a-z0-9]+", text.lower())
    return {" ".join(w[i:i + n]) for i in range(max(1, len(w) - n + 1))}


class RAGAgent(BaseAgent):
    name = "rag"
    description = "Hybrid (semantic + keyword) retrieval with period/company/facility/source filters, primary vs secondary labelling and duplicate-evidence detection."
    input_schema = {"action": "index|retrieve", "doc_ids": "list[str]", "question": "str", "top_k": "int", "filters": "{company,period,doc_ids,source_type}"}
    output_schema = {"evidence": "list[chunk+score]", "duplicates": "list", "independent_sources": "int", "mode": "hybrid|keyword-only"}
    tools = ["sentence-transformers", "FAISS", "BM25"]

    def __init__(self, store):
        super().__init__()
        self.store = store
        self._model, self._model_err, self._tried = None, None, False
        self._cache, self._lock = {}, threading.Lock()

    def _get_model(self):
        if not ENABLE_SEMANTIC:
            return None
        if not self._tried:
            self._tried = True
            try:
                from sentence_transformers import SentenceTransformer
                self._model = SentenceTransformer(EMBEDDING_MODEL)
            except Exception as e:
                self._model_err = f"{type(e).__name__}: {e}"
        return self._model

    @property
    def mode(self):
        return "hybrid" if self._model is not None else "keyword-only"

    def invalidate(self, doc_id):
        with self._lock:
            stale = [k for k in self._cache if doc_id in k]
            for k in stale:
                self._cache.pop(k, None)

    def build(self, doc_ids):
        key = tuple(sorted(doc_ids))
        with self._lock:
            if key in self._cache:
                return self._cache[key]
            chunks = []
            for d in key:
                ex = self.store.load_extraction(d)
                if ex:
                    chunks.extend(ex["chunks"])
            idx = HybridIndex(chunks, self._get_model())
            self._cache[key] = idx
            return idx

    def run(self, ctx, p):
        if p.get("action") == "retrieve":
            return self.retrieve(p["doc_ids"], p["question"], p.get("top_k", 5), p.get("filters"))
        idx = self.build(p["doc_ids"])
        if not idx.chunks:
            raise RuntimeError("Index is empty: no extracted chunks for the selected documents")
        return {"indexed_chunks": len(idx.chunks), "mode": self.mode, "semantic_error": self._model_err,
                "documents": len(p["doc_ids"])}

    @staticmethod
    def _mask(chunks, f):
        f = f or {}
        py = period_year(f.get("period")) if f.get("period") else None
        ok = []
        for c in chunks:
            good = True
            if f.get("doc_ids") and c["doc_id"] not in f["doc_ids"]:
                good = False
            if f.get("source_type") and c.get("source_type") != f["source_type"]:
                good = False
            if f.get("company") and c.get("company") and f["company"].lower() not in c["company"].lower():
                good = False
            if py and c.get("period") and period_year(c["period"]) not in (None, py):
                good = False
            ok.append(good)
        return np.array(ok, dtype=bool)

    def retrieve(self, doc_ids, question, top_k=5, filters=None):
        idx = self.build(doc_ids)
        if not idx.chunks:
            return {"evidence": [], "duplicates": [], "independent_sources": 0, "mode": self.mode}
        mask = self._mask(idx.chunks, filters)
        bm = idx.bm25.scores(content_tokens(question))
        sem = None
        if idx.emb is not None and self._model is not None:
            qv = np.array(self._model.encode([question], normalize_embeddings=True, show_progress_bar=False)).astype("float32")
            sem = idx.semantic_scores(qv)
        fused = {}
        for scores in (bm, sem):
            if scores is None:
                continue
            order = [i for i in np.argsort(-scores) if mask[i] and scores[i] > 0][:40]
            for rank, i in enumerate(order):
                fused[i] = fused.get(i, 0.0) + 1.0 / (60 + rank + 1)
        ranked = sorted(fused, key=lambda i: -fused[i])
        evidence, duplicates, sigs = [], [], []
        for i in ranked:
            c = idx.chunks[i]
            sh = _shingles(c["text"])
            dup_of = None
            for prev_id, prev_sh in sigs:
                if len(sh & prev_sh) / max(1, len(sh | prev_sh)) >= 0.8:
                    dup_of = prev_id
                    break
            item = dict(c, score=round(fused[i], 5), bm25=round(float(bm[i]), 3),
                        semantic=round(float(sem[i]), 3) if sem is not None else None)
            if dup_of:
                duplicates.append(dict(item, duplicate_of=dup_of))
                continue
            sigs.append((c["chunk_id"], sh))
            evidence.append(item)
            if len(evidence) >= top_k:
                break
        return {"evidence": evidence, "duplicates": duplicates,
                "independent_sources": len({e["doc_id"] for e in evidence}), "mode": self.mode}
