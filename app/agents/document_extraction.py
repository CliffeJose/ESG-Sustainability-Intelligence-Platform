from ..extraction import build_chunks, extract_file, extract_metrics
from ..registry import BaseAgent
from ..utils import now_iso


class DocumentExtractionAgent(BaseAgent):
    name = "document_extraction"
    description = ("Reads PDF (with OCR fallback), Excel (merged cells, hidden sheets, formulas), Word, text; produces page/cell-referenced "
                   "chunks and normalised metrics (value, unit, year, facility, ref, confidence). Results cached per document.")
    input_schema = {"doc_ids": "list[str]", "force": "bool"}
    output_schema = {"documents": "list[{doc_id, chunks, metrics, info}]"}
    tools = ["pymupdf", "pytesseract/Tesseract OCR (optional)", "openpyxl", "python-docx"]

    def __init__(self, store):
        super().__init__()
        self.store = store

    def run(self, ctx, p):
        out, errors = [], []
        force = bool(p.get("force", False))
        for doc_id in p.get("doc_ids", []):
            meta = self.store.get_document(doc_id)
            if not meta:
                errors.append({"doc_id": doc_id, "error": "unknown document"})
                continue
            cached = None if force else self.store.load_extraction(doc_id)
            if cached:
                self.store.update_document(doc_id, {
                    "processing_status": "processed",
                    "chunks_count": len(cached["chunks"]),
                    "metrics_count": len(cached["metrics"]),
                    "pages_count": (cached.get("info") or {}).get("pages"),
                    "extraction_error": None,
                })
                out.append({"doc_id": doc_id, "chunks": len(cached["chunks"]), "metrics": len(cached["metrics"]),
                            "info": cached["info"], "cached": True})
                continue
            self.store.update_document(doc_id, {"processing_status": "processing", "extraction_error": None})
            try:
                units, info = extract_file(meta["path"])
                chunks = build_chunks(units, meta)
                metrics = extract_metrics(chunks, meta)
                self.store.save_extraction(doc_id, chunks, metrics, info)
                self.store.update_document(doc_id, {
                    "processing_status": "processed",
                    "chunks_count": len(chunks),
                    "metrics_count": len(metrics),
                    "pages_count": info.get("pages"),
                    "info": info,
                    "processed_at": now_iso(),
                    "extraction_error": None,
                })
                out.append({"doc_id": doc_id, "chunks": len(chunks), "metrics": len(metrics), "info": info, "cached": False})
            except Exception as e:
                err_msg = f"{type(e).__name__}: {e}"
                self.store.update_document(doc_id, {"processing_status": "failed", "extraction_error": err_msg})
                errors.append({"doc_id": doc_id, "error": err_msg})
        if not out:
            raise RuntimeError(f"No documents could be extracted: {errors}")
        return {"documents": out, "errors": errors}
