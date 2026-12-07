import hashlib
import json
import re
import uuid
from datetime import datetime, timezone

NOT_FOUND_MESSAGE = "Not found in available evidence"

STOPWORDS = set(
    "a an the of and or to in on for with by is are was were be been what which who how many much does do did "
    "from at as that this these those it its into their our your about per than then there please".split()
)


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_id(prefix):
    return f"{prefix}-{uuid.uuid4().hex[:10]}"


def sha1(text):
    return hashlib.sha1(text.encode("utf-8", "ignore")).hexdigest()


def tokenize(text):
    return re.findall(r"[a-z0-9]+", (text or "").lower())


def content_tokens(text):
    return [t for t in tokenize(text) if t not in STOPWORDS and len(t) > 1]


def truncate(s, n=200):
    s = " ".join(str(s).split())
    return s if len(s) <= n else s[: n - 3] + "..."


def extract_json(text):
    if not text:
        return None
    t = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    try:
        return json.loads(t)
    except Exception:
        pass
    m = re.search(r"\{.*\}|\[.*\]", t, re.S)
    if m:
        try:
            return json.loads(m.group(0))
        except Exception:
            return None
    return None


def parse_number(s):
    try:
        return float(str(s).replace(",", "").strip())
    except Exception:
        return None


def summarize(obj, limit=160):
    """Short, safe description of a payload/output for traces."""
    if isinstance(obj, dict):
        parts = []
        for k, v in list(obj.items())[:12]:
            if isinstance(v, (list, dict, tuple, set)):
                parts.append(f"{k}[{len(v)}]")
            else:
                parts.append(f"{k}={truncate(v, 40)}")
        return truncate(", ".join(parts), limit)
    return truncate(obj, limit)


def period_year(s):
    """'FY2023-24' / 'FY24' / '2024' -> 2024 (end year)."""
    if s is None:
        return None
    s = str(s)
    m = re.search(r"(\d{4})\s*[-–/]\s*(\d{2,4})", s)
    if m:
        end = m.group(2)
        return int(end) if len(end) == 4 else int(m.group(1)[:2] + end)
    m = re.search(r"(20\d{2})", s)
    if m:
        return int(m.group(1))
    m = re.search(r"FY\s?'?(\d{2})\b", s, re.I)
    if m:
        return 2000 + int(m.group(1))
    return None
