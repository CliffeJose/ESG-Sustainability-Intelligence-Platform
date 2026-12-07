"""ESG metric taxonomy used for extraction, semantic mapping and compliance."""

METRICS = {
    "scope1_emissions": dict(label="Scope 1 GHG emissions", category="E", kind="emissions",
        keywords=["scope 1 emissions", "scope 1", "direct emissions"], frameworks=["BRSR P6 E7", "GRI 305-1", "ESRS E1-6", "IFRS S2 29(a)"]),
    "scope2_emissions": dict(label="Scope 2 GHG emissions", category="E", kind="emissions",
        keywords=["scope 2 emissions", "scope 2", "indirect emissions"], frameworks=["BRSR P6 E7", "GRI 305-2", "ESRS E1-6", "IFRS S2 29(a)"]),
    "scope3_emissions": dict(label="Scope 3 GHG emissions", category="E", kind="emissions",
        keywords=["scope 3 emissions", "scope 3", "value chain emissions"], frameworks=["GRI 305-3", "ESRS E1-6", "IFRS S2 29(a)"]),
    "total_energy_consumption": dict(label="Total energy consumption", category="E", kind="energy",
        keywords=["total energy consumption", "total energy consumed", "energy consumption"], frameworks=["BRSR P6 E1", "GRI 302-1", "ESRS E1-5"]),
    "electricity_consumption": dict(label="Electricity consumption", category="E", kind="energy",
        keywords=["electricity consumption", "electricity consumed", "total electricity"], frameworks=["BRSR P6 E1", "GRI 302-1"]),
    "renewable_energy_share": dict(label="Renewable energy share", category="E", kind="pct", min=0, max=100,
        keywords=["renewable energy share", "share of renewable", "renewable electricity", "renewable energy"], frameworks=["BRSR P6 E1", "GRI 302-1"]),
    "water_consumption": dict(label="Water consumption / withdrawal", category="E", kind="volume",
        keywords=["total water consumption", "water consumption", "total water withdrawal", "water withdrawal"], frameworks=["BRSR P6 E3", "GRI 303-3/5", "ESRS E3"]),
    "waste_generated": dict(label="Total waste generated", category="E", kind="mass",
        keywords=["total waste generated", "waste generated", "total waste"], frameworks=["BRSR P6 E9", "GRI 306-3", "ESRS E5"]),
    "employees_total": dict(label="Total employees", category="S", kind="count", min=100, max=5_000_000,
        keywords=["total number of employees", "total employees", "employee headcount", "number of employees", "headcount"], frameworks=["BRSR P3 E1", "GRI 2-7", "ESRS S1-6"]),
    "women_employees_pct": dict(label="Women employees (%)", category="S", kind="pct", min=0, max=100,
        keywords=["women employees", "female employees", "women representation", "women in workforce", "gender diversity"], frameworks=["BRSR P5", "GRI 405-1", "ESRS S1-9"]),
    "attrition_rate": dict(label="Employee attrition rate (%)", category="S", kind="pct", min=0, max=100,
        keywords=["attrition rate", "employee attrition", "attrition"], frameworks=["GRI 401-1", "ESRS S1-6"]),
    "csr_spend": dict(label="CSR expenditure", category="S", kind="currency",
        keywords=["csr expenditure", "csr spend", "csr spending", "corporate social responsibility expenditure"], frameworks=["BRSR P8", "Companies Act s.135"]),
    "revenue": dict(label="Revenue", category="G", kind="currency",
        keywords=["revenue from operations", "total revenue", "revenues"], frameworks=["BRSR A-IV", "GRI 201-1"]),
    "independent_directors_pct": dict(label="Independent directors (% of board)", category="G", kind="pct", min=0, max=100,
        keywords=["independent directors", "independent director"], frameworks=["BRSR P1", "GRI 2-9", "SEBI LODR Reg 17"]),
    "board_size": dict(label="Board size", category="G", kind="count", min=3, max=30,
        keywords=["board size", "total number of directors", "number of directors on the board"], frameworks=["GRI 2-9"]),
    "women_directors": dict(label="Women directors on the board", category="G", kind="count", min=0, max=15, allow_zero=True,
        keywords=["women directors", "woman director", "female directors"], frameworks=["BRSR P5", "Companies Act s.149"]),
    "data_privacy_complaints": dict(label="Data privacy complaints/breaches", category="G", kind="count", min=0, max=100000, allow_zero=True,
        keywords=["complaints on data privacy", "data privacy complaints", "privacy breaches", "data breaches"], frameworks=["BRSR P9", "GRI 418-1"]),
}


def match_metric(question):
    """Deterministic semantic-ish mapping of a question to a taxonomy key (longest keyword wins)."""
    q = (question or "").lower()
    best, best_score = None, 0
    for key, d in METRICS.items():
        for kw in d["keywords"]:
            if kw in q:
                score = len(kw.split()) * 10 + len(kw)
                if score > best_score:
                    best, best_score = key, score
    return best
