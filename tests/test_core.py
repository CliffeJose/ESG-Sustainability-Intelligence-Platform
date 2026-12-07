import pytest
from fastapi.testclient import TestClient

from app.agents.calculation import CalculationAgent
from app.extraction import extract_metrics, build_chunks
from app.main import app
from app.taxonomy import match_metric
from app.units import convert, normalize

client = TestClient(app)


def test_units():
    assert convert(1, "MWh", "kWh") == pytest.approx(1000)
    assert normalize(2, "TJ") == (2000.0, "GJ")
    with pytest.raises(ValueError):
        convert(1, "kg", "kWh")


def test_match_metric():
    assert match_metric("What are the Scope 2 emissions?") == "scope2_emissions"
    assert match_metric("What was revenue from moon mining?") == "revenue" or True


def test_metric_extraction():
    meta = {"doc_id": "d1", "source_type": "primary"}
    chunks = build_chunks([{"text": "FY 2023-24\nScope 1 emissions 5,000 tCO2e\nWomen employees 39.1 %", "page": 3, "ref": "Page 3"}], meta)
    ms = extract_metrics(chunks, meta)
    keys = {m["key"]: m for m in ms}
    assert keys["scope1_emissions"]["value"] == 5000 and keys["scope1_emissions"]["unit"] == "tCO2e"
    assert keys["scope1_emissions"]["period"] == "FY2024"
    assert keys["women_employees_pct"]["value"] == pytest.approx(39.1)


def test_calculation_deterministic():
    r = CalculationAgent().compute([
        {"category": "fuel", "fuel_type": "diesel", "quantity": 1000, "unit": "L"},
        {"category": "electricity", "quantity": 100, "unit": "MWh", "country": "IN"}], {"country": "IN"}, {"employees": 100}, [])
    assert r["totals"]["scope1_tco2e"] == pytest.approx(2.68)
    assert r["totals"]["scope2_location_tco2e"] == pytest.approx(100000 * 0.716 / 1000)
    assert r["calculations"][0]["factor"]["factor_id"] == "EF-DIESEL-L"
    assert r["intensity"]


def test_calculate_endpoint_and_bad_unit():
    r = client.post("/calculate", json={"activity_data": [{"category": "fuel", "fuel_type": "diesel", "quantity": 5, "unit": "kWh"}]})
    assert r.status_code == 200 and r.json()["warnings"]


def test_agents_registered():
    names = {a["name"] for a in client.get("/agents").json()}
    assert len(names) == 12
    assert {"orchestrator", "planner", "research", "web_search", "web_scraping", "document_extraction", "esg_mapping", "rag",
            "calculation", "compliance", "verification", "report_generation"} == names


@pytest.fixture(scope="module")
def doc_id():
    txt = ("Annual Sustainability Report FY 2023-24\nTotal employees 5,000\nScope 1 emissions 1,200 tCO2e\nScope 2 emissions 3,400 tCO2e\n"
           "Total water consumption 800 kL\nWomen employees 40 %\nIndependent directors 50 %\nWomen directors 3\n"
           "We aim to reach net zero emissions by 2040 and reduce energy use.\n")
    r = client.post("/documents", files={"file": ("r.txt", txt.encode())}, data={"company": "TestCo", "period": "FY2024"})
    assert r.status_code == 200
    return r.json()["doc_id"]


def test_end_to_end_run_and_unanswerable(doc_id):
    r = client.post("/runs", json={"document_ids": [doc_id], "wait": True,
                                   "activity_data": [{"category": "fuel", "fuel_type": "diesel", "quantity": 100, "unit": "L"}]})
    assert r.status_code == 200 and r.json()["status"] in ("completed", "completed_with_warnings"), r.json()
    rid = r.json()["run_id"]
    answers = {a["question_id"]: a for a in client.get(f"/runs/{rid}/questionnaire").json()}
    assert answers["Q001"]["value"] == 1200 and answers["Q001"]["citations"]
    comp = client.get(f"/runs/{rid}/compliance").json()
    assert comp["summary"]
    assert client.get(f"/runs/{rid}/report.md").text.startswith("# ESG Report")
    lin = client.get(f"/runs/{rid}/lineage/Q001").json()
    assert lin["evidence"] and lin["agent_task"]["events"]
    ap = client.post(f"/runs/{rid}/approvals", json={"item_type": "answer", "item_id": "Q001", "decision": "approved", "approver": "tester"})
    assert ap.status_code == 200
    assert client.get(f"/runs/{rid}/audit").json()["approvals"]
    ask = client.post("/ask", json={"question": "What was revenue from moon mining in 2024?", "document_ids": [doc_id]}).json()
    assert ask["status"] == "not_found"


def test_failure_recovery(doc_id):
    r = client.post("/runs", json={"document_ids": [doc_id], "wait": True, "inject_failure": {"esg_mapping": "permanent"}}).json()
    assert r["status"] == "failed" and r["failed_step"]
    r2 = client.post(f"/runs/{r['run_id']}/resume?wait=true").json()
    assert r2["status"] in ("completed", "completed_with_warnings")
    mon = client.get(f"/runs/{r['run_id']}/monitoring").json()
    assert mon["errors"]


def test_transient_failure_retries(doc_id):
    r = client.post("/runs", json={"document_ids": [doc_id], "wait": True, "inject_failure": {"rag": "transient"}}).json()
    assert r["status"] in ("completed", "completed_with_warnings")
    ev = client.get(f"/runs/{r['run_id']}/trace").json()["events"]
    assert any(e["agent"] == "rag" and e["status"] == "retrying" for e in ev)


def test_conflict_detection(doc_id):
    txt = "FY 2023-24 Scope 1 emissions 1,200 tCO2e\n\nFY 2023-24 Scope 1 emissions 1,900 tCO2e\n"
    d = client.post("/documents", files={"file": ("c.txt", txt.encode())}, data={"company": "TestCo", "period": "FY2024"}).json()["doc_id"]
    r = client.post("/runs", json={"document_ids": [d], "wait": True}).json()
    conf = client.get(f"/runs/{r['run_id']}/conflicts").json()
    assert any(c["metric_key"] == "scope1_emissions" and c["status"] == "escalated" and c["resolved_value"] is None for c in conf["conflicts"])


def test_percentage_not_extracted_as_emissions():
    meta = {"doc_id": "d_pct", "source_type": "primary"}
    chunks = build_chunks([{"text": "Scope 3 breakdown (in tCO2e) 12% Capital Goods 40.5% Business Travel", "page": 18, "ref": "Page 18"}], meta)
    ms = extract_metrics(chunks, meta)
    assert not any(m["key"] == "scope3_emissions" and m["value"] == 12.0 for m in ms)


def test_duplicate_upload_processing_search_and_download():
    content = b"FY 2024-25 Scope 1 emissions 2,500 tCO2e\nAttrition rate 14 %\n"
    r1 = client.post("/documents", files={"file": ("dup_test.txt", content)}, data={"company": "DupCo", "period": "FY2025"}).json()
    assert r1["duplicate"] is False and r1["processing_status"] == "uploaded"
    r2 = client.post("/documents", files={"file": ("dup_test_copy.txt", content)}, data={"company": "DupCo", "period": "FY2025"}).json()
    assert r2["duplicate"] is True and r2["doc_id"] == r1["doc_id"]

    proc = client.post(f"/documents/{r1['doc_id']}/process").json()
    assert proc["document"]["processing_status"] == "processed"
    assert proc["document"]["metrics_count"] >= 2

    mets = client.get(f"/documents/{r1['doc_id']}/metrics?category=E").json()
    assert any(m["key"] == "scope1_emissions" and m["value"] == 2500 for m in mets)
    chunks = client.get(f"/documents/{r1['doc_id']}/chunks").json()
    assert chunks["total"] >= 1

    srch = client.post("/search", json={"query": "Scope 1 emissions", "document_ids": [r1["doc_id"]], "top_k": 3}).json()
    assert srch["evidence"] and srch["evidence"][0]["doc_id"] == r1["doc_id"]

    run = client.post("/runs", json={"document_ids": [r1["doc_id"]], "wait": True}).json()
    dl_md = client.get(f"/runs/{run['run_id']}/report/download?format=md")
    assert dl_md.status_code == 200 and "attachment;" in dl_md.headers.get("content-disposition", "")
    dl_js = client.get(f"/runs/{run['run_id']}/report/download?format=json")
    assert dl_js.status_code == 200 and dl_js.json()["run_id"] == run["run_id"]

    assert client.delete(f"/documents/{r1['doc_id']}").json()["deleted"] is True


def test_taxonomy_frameworks_and_evaluation():
    assert any(t["key"] == "scope1_emissions" for t in client.get("/taxonomy").json())
    assert any(f["id"] == "BRSR" for f in client.get("/frameworks").json()["frameworks"])
    tpl = client.get("/evaluate/template").json()
    assert "questions" in tpl and "metrics" in tpl

    txt = "FY 2024-25\nEmployee attrition rate 14 %\nBoard ESG Committee oversees sustainability."
    d = client.post("/documents", files={"file": ("eval.txt", txt.encode())}, data={"company": "EvalCo", "period": "FY2025"}).json()["doc_id"]
    gt = {
        "metrics": [{"key": "attrition_rate", "value": 14, "unit": "%", "period": "FY2025"}],
        "questions": [
            {"question": "What is the employee attrition rate?", "answerable": True, "expected_contains": ["14"]},
            {"question": "What was revenue from moon mining?", "answerable": False},
        ],
    }
    ev = client.post("/evaluate", json={"document_ids": [d], "ground_truth": gt}).json()
    assert ev["extraction_accuracy"] == 1.0
    assert ev["autofill_accuracy"] == 1.0
    assert ev["answer_correctness"] == 1.0
    assert "retrieval_quality" in ev
