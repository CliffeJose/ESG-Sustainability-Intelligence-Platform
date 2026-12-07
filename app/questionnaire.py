"""Questionnaire loader that does not rely on fixed column names or exact wording."""
import csv
import json
from pathlib import Path

from .config import DATA_DIR


def default_questions():
    return json.loads((DATA_DIR / "default_questionnaire.json").read_text())


def _from_rows(rows):
    rows = [r for r in rows if any(str(c).strip() for c in r if c is not None)]
    if not rows:
        return []
    width = max(len(r) for r in rows)
    body = rows[1:] if rows else rows
    best, best_score = 0, -1
    for ci in range(width):
        vals = [str(r[ci]).strip() for r in body if ci < len(r) and r[ci] is not None and str(r[ci]).strip()]
        if not vals:
            continue
        # question column = long text cells, mostly containing '?' or several words
        score = sum(len(v.split()) for v in vals) / len(vals) + 3 * sum("?" in v for v in vals) / len(vals)
        if score > best_score:
            best, best_score = ci, score
    id_col = None
    for ci in range(width):
        vals = [str(r[ci]).strip() for r in body if ci < len(r) and r[ci] is not None]
        if ci != best and vals and len(set(vals)) == len(vals) and all(len(v) <= 12 for v in vals):
            id_col = ci
            break
    qs = []
    for n, r in enumerate(body, start=1):
        if best < len(r) and r[best] and str(r[best]).strip():
            qs.append({"id": str(r[id_col]).strip() if id_col is not None and id_col < len(r) and r[id_col] else f"Q{n:04d}",
                       "question": str(r[best]).strip(), "row": n + 1})
    return qs


def load_questionnaire(path):
    ext = Path(path).suffix.lower()
    if ext == ".json":
        data = json.loads(Path(path).read_text())
        data = data.get("questions", data) if isinstance(data, dict) else data
        out = []
        for i, q in enumerate(data, start=1):
            if isinstance(q, str):
                out.append({"id": f"Q{i:04d}", "question": q})
            else:
                text = q.get("question") or q.get("text") or q.get("prompt") or max((v for v in q.values() if isinstance(v, str)), key=len, default="")
                out.append({**q, "id": str(q.get("id") or f"Q{i:04d}"), "question": text})
        return out
    if ext == ".csv":
        with open(path, newline="", encoding="utf-8", errors="ignore") as f:
            return _from_rows(list(csv.reader(f)))
    if ext in (".xlsx", ".xlsm"):
        import openpyxl
        wb = openpyxl.load_workbook(path, data_only=True)
        out = []
        for ws in wb.worksheets:
            out.extend(_from_rows([list(r) for r in ws.iter_rows(values_only=True)]))
        return out
    if ext == ".txt":
        lines = [l.strip() for l in Path(path).read_text(errors="ignore").splitlines() if l.strip()]
        return [{"id": f"Q{i:04d}", "question": l} for i, l in enumerate(lines, start=1)]
    raise ValueError(f"Unsupported questionnaire format: {ext}")
