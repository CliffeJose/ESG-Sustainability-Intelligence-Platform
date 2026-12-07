# ESG Sustainability Intelligence Platform

## Live Demo

[(https://esg-sustainability-intelligence-platform-dzxp.onrender.com/)](YOUR_RENDER_URL)

Full-stack multi-agent ESG intelligence platform built with **FastAPI**, **PyMuPDF**, **SentenceTransformers (`all-MiniLM-L6-v2`)**, **FAISS**, **Groq (`openai/gpt-oss-120b`)**, and a **React + Vite + TypeScript + Tailwind CSS** dashboard.

## Architecture (12 Registered Agents)
| Agent | Role |
|---|---|
| `orchestrator` | Executes the workflow plan, checkpoints state after every step, retries, and resumes failed runs |
| `planner` | Selects workflow steps via rules + optional LLM refinement |
| `research` | Plans web queries and ranks/deduplicates primary vs secondary sources |
| `web_search` | Tavily (when configured) or DuckDuckGo HTML search with retrieval timestamps |
| `web_scraping` | Fetches HTML/PDF sources respecting `robots.txt` and per-domain rate limits |
| `document_extraction` | Extracts PDF (+OCR fallback), Excel, Word, and text into page/cell-cited chunks & normalized metrics |
| `rag` | Hybrid BM25 + semantic (FAISS) retrieval with RRF fusion and duplicate-evidence filtering |
| `esg_mapping` | Maps ESG questions to taxonomy metrics and retrieved evidence with grounded citations |
| `calculation` | Deterministic Python Scope 1, Scope 2 (location & market), Scope 3, and intensity KPIs |
| `compliance` | Maps disclosures to BRSR, GRI, IFRS S1/S2, ESRS, and GHG Protocol; distinguishes missing disclosures from non-compliance |
| `verification` | Verifies numbers against cited chunks, detects cross-source conflicts, and escalates for human approval |
| `report_generation` | Generates structured JSON and downloadable Markdown ESG reports |

## Setup & Run

### 1. Backend (FastAPI)
```bash
cd ESG-Intelligence-Backend
python -m venv venv
# Windows PowerShell:
.\venv\Scripts\Activate.ps1
# macOS/Linux:
# source venv/bin/activate

pip install -r requirements.txt
cp .env.example .env   # set GROQ_API_KEY=<your_key>
uvicorn app.main:app --reload --port 8000
```
API Swagger docs: http://localhost:8000/docs

### 2. Frontend (React + Vite + TypeScript + Tailwind CSS)
```bash
cd ESG-Intelligence-Backend/frontend
npm install
npm run dev
```
Open the dashboard at: http://localhost:5173

The Vite dev server proxies `/api/*` requests directly to `http://127.0.0.1:8000` (configurable via `VITE_API_URL`).

## Key Capabilities
- **ESG Dashboard**: Environment, Social, and Governance sections populated from live backend runs.
- **Document Ingestion & Search**: Upload PDF/XLSX/DOCX/CSV/TXT reports (with SHA-256 duplicate protection), or load the bundled Infosys ESG Report 2024–25 (`infosys_esg.pdf`), inspect processing status, extracted metrics, chunks, and run hybrid semantic + BM25 search.
- **ESG Chatbot (`/ask`)**: Grounded Q&A with page citations, evidence snippets, verification checks, and explicit LLM configuration error reporting.
- **Questionnaire Auto-Fill (`/runs`)**: Default 20-question BRSR/GRI/IFRS questionnaire or custom `.xlsx/.csv/.json/.txt` upload, audit lineage, and human approval workflow.
- **Deterministic Calculations (`/calculate`)**: Reproducible formulas, unit conversions, and versioned emission factors.
- **Compliance & Verification**: Separates missing disclosures from confirmed non-compliance, flags ungrounded numbers, and escalates conflicts.
- **Reports & Evaluation**: Download `.md`/`.json` reports (`/runs/{id}/report/download`) and benchmark accuracy against ground truth (`/evaluate`, `/evaluate/template`).

## Tests
```bash
pytest -q tests
```
