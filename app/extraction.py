"""Universal extraction (PDF/OCR, Excel, Word, text/HTML) + normalised metric extraction."""
import re
from collections import Counter
from pathlib import Path

from .taxonomy import METRICS
from .units import SCALE_WORDS, find_unit, normalize
from .utils import truncate

NUM_RE = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?")
YEAR_RES = [
    re.compile(r"FY\s?'?(\d{4}|\d{2})(?:\s?[-–/]\s?(\d{4}|\d{2}))?", re.I),
    re.compile(r"\b(20\d{2})\s?[-–/]\s?(\d{2,4})\b"),
    re.compile(r"\b(20\d{2})\b"),
]
WINDOW = 140


# ----------------------------------------------------------------- chunking
def split_text(text, size=1100, overlap=150):
    text = text.strip()
    if len(text) <= size:
        return [text] if text else []
    out, i = [], 0
    while i < len(text):
        j = min(len(text), i + size)
        if j < len(text):
            k = text.rfind("\n", i + size // 2, j)
            if k == -1:
                k = text.rfind(". ", i + size // 2, j)
            if k != -1:
                j = k + 1
        out.append(text[i:j].strip())
        if j >= len(text):
            break
        i = max(j - overlap, i + 1)
    return [o for o in out if o]


def build_chunks(units, meta):
    chunks = []
    for u in units:
        for part in split_text(u["text"]):
            chunks.append({
                "chunk_id": f"{meta['doc_id']}:{len(chunks)}", "doc_id": meta["doc_id"], "text": part,
                "page": u.get("page"), "ref": u["ref"], "company": meta.get("company"),
                "period": meta.get("period"), "source_type": meta.get("source_type", "primary"),
                "url": meta.get("url"), "retrieved_at": meta.get("retrieved_at"),
                "doc_title": meta.get("title") or meta.get("filename"),
            })
    return chunks


# ----------------------------------------------------------------- readers
def extract_pdf(path):
    import pymupdf
    units, ocr_pages = [], 0
    doc = pymupdf.open(path)
    n_pages = len(doc)
    for n, page in enumerate(doc, start=1):
        text = page.get_text()
        if len(text.strip()) < 20:  # scanned page -> try OCR (needs Tesseract installed)
            try:
                tp = page.get_textpage_ocr(full=True)
                text = page.get_text(textpage=tp)
                ocr_pages += 1
            except Exception:
                pass
        if text.strip():
            units.append({"text": text, "page": n, "ref": f"Page {n}"})
    doc.close()
    return units, {"pages": n_pages, "ocr_pages": ocr_pages}


def extract_xlsx(path):
    import openpyxl
    wb_v = openpyxl.load_workbook(path, data_only=True)
    wb_f = openpyxl.load_workbook(path, data_only=False)
    units, hidden = [], []
    for ws in wb_v.worksheets:
        wsf = wb_f[ws.title]
        if ws.sheet_state != "visible":
            hidden.append(ws.title)
        merged = {}
        for rng in ws.merged_cells.ranges:
            val = ws.cell(rng.min_row, rng.min_col).value
            for r in range(rng.min_row, rng.max_row + 1):
                for c in range(rng.min_col, rng.max_col + 1):
                    merged[(r, c)] = val
        rows = []
        for row in ws.iter_rows():
            vals = []
            for c in row:
                v = c.value
                if v is None:
                    v = merged.get((c.row, c.column))
                if v is None:
                    fv = wsf[c.coordinate].value
                    if isinstance(fv, str) and fv.startswith("="):
                        v = f"[uncomputed formula {fv}]"
                if v is not None:
                    vals.append(f"{v:g}" if isinstance(v, float) else str(v))
            if vals:
                rows.append((row[0].row, " | ".join(vals)))
        tag = f"Sheet: {ws.title}" + (" (hidden)" if ws.sheet_state != "visible" else "")
        for i in range(0, len(rows), 25):
            block = rows[i:i + 25]
            text = tag + "\n" + "\n".join(f"Row {r}: {t}" for r, t in block)
            units.append({"text": text, "page": None, "ref": f"{ws.title}!rows {block[0][0]}-{block[-1][0]}"})
    return units, {"sheets": len(wb_v.worksheets), "hidden_sheets": hidden}


def extract_docx(path):
    import docx
    d = docx.Document(path)
    units, buf, start = [], [], 1
    for i, p in enumerate(d.paragraphs, start=1):
        if p.text.strip():
            buf.append(p.text.strip())
        if sum(len(b) for b in buf) > 1000:
            units.append({"text": "\n".join(buf), "page": None, "ref": f"Paragraphs {start}-{i}"})
            buf, start = [], i + 1
    if buf:
        units.append({"text": "\n".join(buf), "page": None, "ref": f"Paragraphs {start}-{len(d.paragraphs)}"})
    for t_i, table in enumerate(d.tables, start=1):
        rows = [" | ".join(c.text.strip() for c in r.cells) for r in table.rows]
        if rows:
            units.append({"text": "\n".join(rows), "page": None, "ref": f"Table {t_i}"})
    return units, {"paragraphs": len(d.paragraphs), "tables": len(d.tables)}


def extract_text(path):
    raw = Path(path).read_text(encoding="utf-8", errors="ignore")
    if Path(path).suffix.lower() in (".html", ".htm"):
        from bs4 import BeautifulSoup
        raw = BeautifulSoup(raw, "html.parser").get_text("\n")
    lines = raw.splitlines()
    units = []
    for i in range(0, len(lines), 40):
        block = "\n".join(lines[i:i + 40])
        if block.strip():
            units.append({"text": block, "page": None, "ref": f"Lines {i + 1}-{min(i + 40, len(lines))}"})
    return units, {"lines": len(lines)}


def extract_file(path):
    ext = Path(path).suffix.lower()
    if ext == ".pdf":
        return extract_pdf(path)
    if ext in (".xlsx", ".xlsm"):
        return extract_xlsx(path)
    if ext == ".docx":
        return extract_docx(path)
    if ext in (".txt", ".md", ".csv", ".html", ".htm", ".json"):
        return extract_text(path)
    raise ValueError(f"Unsupported file type: {ext}")


# ----------------------------------------------------------------- metrics
def find_years(text):
    found = []
    for rx in YEAR_RES:
        for m in rx.finditer(text):
            if any(s <= m.start() < e for s, e, _, _ in found):
                continue
            g = [x for x in m.groups() if x]
            last = g[-1]
            yr = int(last) if len(last) == 4 else 2000 + int(last)
            if len(g) == 1 and len(g[0]) == 2 and not m.group(0).upper().startswith("FY"):
                continue
            if not (1990 <= yr <= 2100):
                continue
            label = f"FY{yr}" if m.group(0).upper().startswith("FY") or len(g) == 2 else str(yr)
            found.append((m.start(), m.end(), yr, label))
    return sorted(found)


def _blank(text, spans):
    chars = list(text)
    for s, e, *_ in spans:
        for k in range(s, e):
            chars[k] = " "
    return "".join(chars)


def _candidate(flat, low, i, kwlen, d, chunk_year):
    end = i + kwlen
    window = flat[end:end + WINDOW]
    prefix = flat[max(0, i - 60):end]
    yrs = find_years(window)
    year, plabel = (yrs[0][2], yrs[0][3]) if yrs else (chunk_year or (None, None))
    cleaned = _blank(window, yrs)
    kind = d["kind"]
    lo, hi = d.get("min", 0 if d.get("allow_zero") else 0.0000001), d.get("max", float("inf"))
    for m in NUM_RE.finditer(cleaned):
        raw = m.group(0)
        try:
            val = float(raw.replace(",", ""))
        except ValueError:
            continue
        before = cleaned[:m.start()]
        if re.search(r"(scope|principle|p|section|note|annexure|table|fig\.?|figure)\s*$", before, re.I):
            continue
        after = cleaned[m.end():m.end() + 40]
        label_region = prefix + " " + before
        strong = weak = False
        unit = None
        scale = 1.0
        sm = re.match(r"\s*(million|mn|billion|bn|lakh|lakhs|thousand)\b", after, re.I)
        if sm and kind != "currency":
            scale = SCALE_WORDS[sm.group(1).lower()]
        if kind == "pct":
            if re.match(r"\s?(%|per\s?cent|percent)", after, re.I):
                strong, unit = True, "%"
            elif re.search(r"%|per\s?cent|percentage", label_region, re.I):
                weak, unit = True, "%"
        elif kind == "count":
            if re.match(r"\s?%", after):
                continue
            weak = True
        else:
            if re.match(r"\s*(?:%|per\s?cent|percent)\b", after, re.I) or re.match(r"\s*%", after):
                continue  # percentage share/breakdown, not an absolute quantity
            if kind == "emissions" and re.search(r"scope\s*[123]", before, re.I):
                continue  # header list ("Scope 1 Scope 2 Scope 3 ..."), not a value for this scope
            unit = find_unit(kind, after[:14])
            if unit:
                if re.search(r"(/|\bper\b)\s?(day|person|employee|year|inr|usd|rs|revenue|million)", after[:40], re.I):
                    continue  # intensity / rate, not an absolute amount
                strong = True
            else:
                unit = find_unit(kind, label_region[-100:])
                weak = bool(unit) and val >= 10
        if not (strong or weak):
            continue
        val *= scale
        if not (lo <= val <= hi) or (val == 0 and not d.get("allow_zero")):
            continue
        conf = (0.8 if strong else 0.55) + (0.05 if year else 0.0)
        basis = "estimated_or_target" if re.search(r"estimat|project|target|forecast", window[:100], re.I) else "reported"
        if basis != "reported":
            conf -= 0.1
        bm = re.search(r"\b(standalone|consolidated|india|global|group)\b", prefix + " " + window[:80], re.I)
        fm = re.search(r"\b([A-Z][a-z]+(?:\s[A-Z][a-z]+)?)\s+(?:campus|facility|plant|office|data cent(?:er|re))\b", prefix + " " + window[:80])
        alts = []
        for m2 in list(NUM_RE.finditer(cleaned[m.end():]))[:2]:
            v2 = m2.group(0).replace(",", "")
            alts.append(float(v2) * scale)
        return {
            "value": val, "unit": unit, "period": plabel, "period_year": year,
            "facility": fm.group(0) if fm else "Consolidated", "boundary": bm.group(1).lower() if bm else "unspecified",
            "basis": basis, "confidence": round(max(0.1, min(conf, 0.95)), 2),
            "raw": truncate(flat[max(0, i - 20):end + WINDOW], 200), "alt_values": alts[:2],
        }
    return None


def extract_metrics(chunks, doc_meta, cap=600):
    out, seen = [], set()
    for ch in chunks:
        flat = re.sub(r"\s+", " ", ch["text"])
        low = flat.lower()
        yrs = find_years(flat)
        cy = None
        if yrs:
            common = Counter(y[3] for y in yrs).most_common(1)[0][0]
            cy = next((y[2], y[3]) for y in yrs if y[3] == common)
        for key, d in METRICS.items():
            for kw in d["keywords"]:
                start = 0
                while True:
                    i = low.find(kw, start)
                    if i == -1:
                        break
                    start = i + len(kw)
                    c = _candidate(flat, low, i, len(kw), d, cy)
                    if not c:
                        continue
                    sig = (key, round(c["value"], 4), ch["ref"], ch["doc_id"])
                    if sig in seen:
                        continue
                    seen.add(sig)
                    nv, nu = normalize(c["value"], c["unit"]) if c["unit"] else (c["value"], c["unit"])
                    c.update({
                        "metric_id": f"m-{ch['doc_id']}-{len(out)}", "key": key, "label": d["label"],
                        "normalized_value": nv, "normalized_unit": nu, "doc_id": ch["doc_id"],
                        "page": ch["page"], "ref": ch["ref"], "chunk_id": ch["chunk_id"],
                        "source_type": ch.get("source_type"), "url": ch.get("url"),
                        "doc_period": doc_meta.get("period"),
                    })
                    out.append(c)
                    if len(out) >= cap:
                        return out
    return out
