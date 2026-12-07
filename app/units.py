"""Unit canonicalisation, conversion and detection (deterministic)."""
import re

# factor to the dimension's base unit
DIMENSIONS = {
    "energy": {"GJ": 1.0, "TJ": 1000.0, "MJ": 0.001, "kWh": 0.0036, "MWh": 3.6, "GWh": 3600.0},
    "mass": {"kg": 0.001, "tonnes": 1.0, "kt": 1000.0, "Mt": 1e6},
    "volume": {"L": 0.001, "kL": 1.0, "m3": 1.0, "ML": 1000.0},
    "emissions": {"kgCO2e": 0.001, "tCO2e": 1.0, "ktCO2e": 1000.0, "MtCO2e": 1e6},
    "currency": {"INR crore": 1.0, "INR million": 0.1, "INR lakh": 0.01},
    "distance": {"km": 1.0, "pkm": 1.0, "tkm": 1.0},
    "area": {"sqft": 1.0, "sqm": 10.7639},
}
BASE = {"energy": "GJ", "mass": "tonnes", "volume": "kL", "emissions": "tCO2e", "currency": "INR crore",
        "distance": "km", "area": "sqft"}

ALIASES = {
    "gj": "GJ", "tj": "TJ", "mj": "MJ", "kwh": "kWh", "mwh": "MWh", "gwh": "GWh",
    "kg": "kg", "t": "tonnes", "tonne": "tonnes", "tonnes": "tonnes", "ton": "tonnes", "tons": "tonnes",
    "kt": "kt", "mt": "Mt", "l": "L", "litre": "L", "litres": "L", "liter": "L", "liters": "L",
    "kl": "kL", "m3": "m3", "m³": "m3", "ml": "ML", "tco2e": "tCO2e", "kgco2e": "kgCO2e",
    "ktco2e": "ktCO2e", "mtco2e": "MtCO2e", "inr crore": "INR crore", "inr million": "INR million",
    "km": "km", "pkm": "pkm", "tkm": "tkm", "sqft": "sqft", "sqm": "sqm", "%": "%",
}

UNIT_PATTERNS = {
    "emissions": [
        (r"\bmt\s?co\s?[2₂]\s?(?:e|eq)?\b", "MtCO2e"),
        (r"\bkg\s?co\s?[2₂]\s?(?:e|eq)?\b", "kgCO2e"),
        (r"(?:\bt|tonnes?|tons?)\s?(?:of\s+)?co\s?[2₂]\s?(?:e|eq|equivalent)?", "tCO2e"),
    ],
    "energy": [
        (r"\bgwh\b", "GWh"), (r"\bmwh\b", "MWh"), (r"\bkwh\b", "kWh"),
        (r"\btj\b|terajoules?", "TJ"), (r"\bgj\b|gigajoules?", "GJ"), (r"\bmj\b", "MJ"),
    ],
    "volume": [
        (r"megalit(?:re|er)s?|\bml\b", "ML"), (r"\bkl\b|kilolit(?:re|er)s?", "kL"),
        (r"\bm3\b|m³|cubic met(?:re|er)s?", "m3"), (r"\blit(?:re|er)s?\b", "L"),
    ],
    "mass": [
        (r"\bkg\b|kilograms?", "kg"), (r"\b(?:metric\s+)?(?:tonnes?|tons?|mt)\b", "tonnes"),
    ],
    "currency": [
        (r"(?:inr|₹|rs\.?)\s?crores?|\bcrores?\b", "INR crore"),
        (r"(?:inr|₹|rs\.?)\s?(?:million|mn)\b", "INR million"),
    ],
}

SCALE_WORDS = {"million": 1e6, "mn": 1e6, "billion": 1e9, "bn": 1e9, "lakh": 1e5, "lakhs": 1e5, "thousand": 1e3}


def canon_unit(u):
    if u is None:
        return None
    return ALIASES.get(str(u).strip().lower(), str(u).strip())


def dimension_of(unit):
    u = canon_unit(unit)
    for dim, table in DIMENSIONS.items():
        if u in table:
            return dim
    return None


def convert(value, from_unit, to_unit):
    f, t = canon_unit(from_unit), canon_unit(to_unit)
    if f == t:
        return float(value)
    df, dt = dimension_of(f), dimension_of(t)
    if df is None or dt is None or df != dt:
        raise ValueError(f"Cannot convert '{from_unit}' to '{to_unit}' (incompatible or unknown units)")
    return float(value) * DIMENSIONS[df][f] / DIMENSIONS[dt][t]


def normalize(value, unit):
    """Return (value, unit) in the base unit of its dimension; unchanged if unknown."""
    dim = dimension_of(unit)
    if dim is None:
        return value, unit
    return convert(value, unit, BASE[dim]), BASE[dim]


def find_unit(kind, text):
    """Return the canonical unit whose pattern occurs earliest in text."""
    best = None
    for pattern, canon in UNIT_PATTERNS.get(kind, []):
        m = re.search(pattern, text, re.I)
        if m and (best is None or m.start() < best[0]):
            best = (m.start(), canon)
    return best[1] if best else None
