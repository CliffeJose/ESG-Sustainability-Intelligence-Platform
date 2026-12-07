import { useCallback, useEffect, useState } from 'react';
import {
  LayoutDashboard,
  FileText,
  MessageSquare,
  ClipboardCheck,
  Calculator,
  Scale,
  FileBarChart,
  Gauge,
  AlertTriangle,
  CheckCircle2,
  XCircle,
  RefreshCw,
} from 'lucide-react';
import { api } from './api';
import type {
  AgentInfo,
  AnswerItem,
  CalculationResult,
  ComplianceResult,
  DocumentItem,
  ExtractedMetric,
  HealthResponse,
  MonitoringResult,
  RunSummary,
  VerificationResult,
} from './types';
import { DashboardTab } from './components/DashboardTab';
import { DocumentsTab } from './components/DocumentsTab';
import { ChatTab } from './components/ChatTab';
import { QuestionnaireTab } from './components/QuestionnaireTab';
import { CalculationsTab } from './components/CalculationsTab';
import { ComplianceTab } from './components/ComplianceTab';
import { ReportsAgentsTab } from './components/ReportsAgentsTab';
import { EvaluationTab } from './components/EvaluationTab';

const TABS = [
  { id: 'dashboard', label: 'ESG Dashboard', icon: LayoutDashboard },
  { id: 'documents', label: 'Documents & Search', icon: FileText },
  { id: 'chat', label: 'ESG Chatbot', icon: MessageSquare },
  { id: 'questionnaire', label: 'Questionnaire', icon: ClipboardCheck },
  { id: 'calculations', label: 'Calculations', icon: Calculator },
  { id: 'compliance', label: 'Compliance & Verify', icon: Scale },
  { id: 'reports', label: 'Reports & Agents', icon: FileBarChart },
  { id: 'evaluation', label: 'Evaluation', icon: Gauge },
] as const;

type TabId = (typeof TABS)[number]['id'];

export function App() {
  const [tab, setTab] = useState<TabId>('dashboard');
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [backendError, setBackendError] = useState<string | null>(null);
  const [agents, setAgents] = useState<AgentInfo[]>([]);
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [selectedDocIds, setSelectedDocIds] = useState<string[]>([]);
  const [questionnaires, setQuestionnaires] = useState<Array<{ questionnaire_id: string; name: string; created_at: string; n_questions: number }>>([]);
  const [runs, setRuns] = useState<RunSummary[]>([]);
  const [activeRunId, setActiveRunId] = useState<string | null>(null);

  const [answers, setAnswers] = useState<AnswerItem[]>([]);
  const [metrics, setMetrics] = useState<ExtractedMetric[]>([]);
  const [calculations, setCalculations] = useState<CalculationResult | null>(null);
  const [compliance, setCompliance] = useState<ComplianceResult | null>(null);
  const [verification, setVerification] = useState<VerificationResult | null>(null);
  const [reportMd, setReportMd] = useState<string>('');
  const [monitoring, setMonitoring] = useState<MonitoringResult | null>(null);
  const [audit, setAudit] = useState<{ audit: Array<Record<string, unknown>>; approvals: Array<Record<string, unknown>> } | null>(null);

  const [busy, setBusy] = useState(false);
  const [toast, setToast] = useState<{ type: 'success' | 'error' | 'info'; msg: string } | null>(null);

  const notify = useCallback((type: 'success' | 'error' | 'info', msg: string) => {
    setToast({ type, msg });
    window.setTimeout(() => {
      setToast((cur) => (cur?.msg === msg ? null : cur));
    }, 5500);
  }, []);

  const loadRunDetails = useCallback(async (runId: string) => {
    try {
      const [ans, met, calc, comp, conf, mon, aud] = await Promise.all([
        api.runQuestionnaire(runId),
        api.runMetrics(runId),
        api.runCalculations(runId),
        api.runCompliance(runId),
        api.runConflicts(runId),
        api.runMonitoring(runId),
        api.runAudit(runId),
      ]);
      setAnswers(ans);
      setMetrics(met);
      setCalculations(calc);
      setCompliance(comp);
      setVerification(conf);
      setMonitoring(mon);
      setAudit(aud);
      try {
        const md = await api.runReportMd(runId);
        setReportMd(md);
      } catch {
        setReportMd('');
      }
    } catch (err) {
      notify('error', (err as Error).message);
    }
  }, [notify]);

  const refreshAll = useCallback(async () => {
    try {
      const [h, ag, docs, qs, rns] = await Promise.all([
        api.health(),
        api.agents(),
        api.listDocuments(),
        api.listQuestionnaires(),
        api.listRuns(),
      ]);
      setBackendError(null);
      setHealth(h);
      setAgents(ag);
      setDocuments(docs);
      setQuestionnaires(qs);
      setRuns(rns);
      setSelectedDocIds((prev) => {
        const valid = prev.filter((id) => docs.some((d) => d.doc_id === id));
        if (valid.length > 0) return valid;
        return docs.length > 0 ? [docs[0].doc_id] : [];
      });
      if (rns.length > 0) {
        const nextId = activeRunId && rns.some((r) => r.run_id === activeRunId) ? activeRunId : rns[0].run_id;
        setActiveRunId(nextId);
        await loadRunDetails(nextId);
      }
    } catch (err) {
      setBackendError((err as Error).message);
    }
  }, [activeRunId, loadRunDetails]);

  useEffect(() => {
    refreshAll();
  }, [refreshAll]);

  const handleToggleDoc = (docId: string) => {
    setSelectedDocIds((prev) => (prev.includes(docId) ? prev.filter((id) => id !== docId) : [...prev, docId]));
  };

  const handleStartRun = async (opts: { questionnaireId?: string | null; objective?: string; enableWeb?: boolean }) => {
    setBusy(true);
    try {
      const run = await api.createRun({
        document_ids: selectedDocIds,
        questionnaire_id: opts.questionnaireId || null,
        objective: opts.objective,
        enable_web: Boolean(opts.enableWeb),
        wait: true,
      });
      await refreshAll();
      setActiveRunId(run.run_id);
      await loadRunDetails(run.run_id);
      if (run.warnings?.length) {
        notify('error', run.warnings[0]);
      } else {
        notify('success', `Workflow ${run.run_id} completed (${run.status}).`);
      }
    } catch (err) {
      notify('error', (err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const handleLoadSampleAndRun = async () => {
    setBusy(true);
    try {
      const doc = await api.loadSampleDocument();
      await api.processDocument(doc.doc_id);
      setSelectedDocIds([doc.doc_id]);
      const run = await api.createRun({ document_ids: [doc.doc_id], wait: true });
      await refreshAll();
      setActiveRunId(run.run_id);
      await loadRunDetails(run.run_id);
      notify('success', 'Infosys ESG Report loaded, processed, and analyzed end-to-end.');
    } catch (err) {
      notify('error', (err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const handleResumeRun = async (runId: string) => {
    setBusy(true);
    try {
      const run = await api.resumeRun(runId, true);
      await refreshAll();
      await loadRunDetails(run.run_id);
      notify('success', `Resumed run ${run.run_id}: ${run.status}`);
    } catch (err) {
      notify('error', (err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const activeRun = runs.find((r) => r.run_id === activeRunId) || null;

  return (
    <div className="min-h-screen bg-slate-50 flex flex-col">
      {/* Header */}
      <header className="bg-white border-b border-slate-200 sticky top-0 z-30">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 py-3 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-xl bg-emerald-600 text-white flex items-center justify-center font-bold text-sm shadow-xs">
              ESG
            </div>
            <div>
              <h1 className="text-base font-bold text-slate-900 leading-tight">ESG Sustainability Intelligence Platform</h1>
              <p className="text-xs text-slate-500">
                12-Agent Evidence-Grounded RAG · BRSR / GRI / IFRS S1-S2 / ESRS / GHG Protocol
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2.5 text-xs">
            {runs.length > 0 && (
              <select
                value={activeRunId || ''}
                onChange={async (e) => {
                  const id = e.target.value;
                  setActiveRunId(id);
                  await loadRunDetails(id);
                }}
                className="px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-slate-700"
              >
                {runs.map((r) => (
                  <option key={r.run_id} value={r.run_id}>
                    {r.run_id} · {r.company || 'ESG'} ({r.status})
                  </option>
                ))}
              </select>
            )}

            {health && (
              <div className="flex items-center gap-2 px-2.5 py-1.5 rounded-lg border border-slate-200 bg-slate-50">
                <span className={`w-2 h-2 rounded-full ${health.llm_available ? 'bg-emerald-500' : 'bg-rose-500'}`} />
                <span className="text-slate-700 font-medium">
                  {health.llm_model || 'No LLM'} · {health.retrieval_mode}
                </span>
              </div>
            )}

            <button
              onClick={refreshAll}
              title="Refresh backend state"
              className="p-1.5 rounded-lg border border-slate-200 hover:bg-slate-50 text-slate-600"
            >
              <RefreshCw className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Navigation Tabs */}
        <div className="max-w-7xl mx-auto px-4 sm:px-6 flex overflow-x-auto gap-1 border-t border-slate-100">
          {TABS.map((t) => {
            const Icon = t.icon;
            const active = tab === t.id;
            return (
              <button
                key={t.id}
                onClick={() => setTab(t.id)}
                className={`px-3.5 py-2.5 text-xs font-medium inline-flex items-center gap-1.5 border-b-2 whitespace-nowrap transition ${
                  active
                    ? 'border-emerald-600 text-emerald-700'
                    : 'border-transparent text-slate-600 hover:text-slate-900'
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                {t.label}
              </button>
            );
          })}
        </div>
      </header>

      {/* Banners for Backend / Groq Key Issues */}
      <div className="max-w-7xl w-full mx-auto px-4 sm:px-6 pt-4 space-y-2">
        {backendError && (
          <div className="p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 text-xs flex items-center gap-2">
            <XCircle className="w-4 h-4 shrink-0" />
            <span>
              <strong>Backend Unreachable:</strong> {backendError}. Ensure FastAPI is running on port 8000.
            </span>
          </div>
        )}

        {health && (health.llm_status === 'invalid_api_key' || health.llm_status === 'not_configured') && (
          <div className="p-3.5 rounded-xl bg-amber-50 border border-amber-300 text-amber-900 text-xs flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 shrink-0 text-amber-600" />
            <span>
              <strong>Groq Configuration Notice ({health.llm_status}):</strong>{' '}
              {health.llm_error || 'Check GROQ_API_KEY in backend .env.'} Deterministic extraction and hybrid retrieval remain active.
            </span>
          </div>
        )}

        {toast && (
          <div
            className={`p-3 rounded-xl border text-xs flex items-center justify-between gap-2 ${
              toast.type === 'error'
                ? 'bg-rose-50 border-rose-200 text-rose-800'
                : toast.type === 'success'
                ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                : 'bg-sky-50 border-sky-200 text-sky-800'
            }`}
          >
            <div className="flex items-center gap-2">
              {toast.type === 'success' ? <CheckCircle2 className="w-4 h-4" /> : <AlertTriangle className="w-4 h-4" />}
              <span>{toast.msg}</span>
            </div>
            <button onClick={() => setToast(null)} className="font-semibold opacity-70 hover:opacity-100">
              Dismiss
            </button>
          </div>
        )}
      </div>

      {/* Main Content */}
      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 py-5">
        {tab === 'dashboard' && (
          <DashboardTab
            documents={documents}
            activeRun={activeRun}
            answers={answers}
            metrics={metrics}
            calculations={calculations}
            compliance={compliance}
            verification={verification}
            onNavigate={(t) => setTab(t as TabId)}
            onLoadSampleAndRun={handleLoadSampleAndRun}
            busy={busy}
          />
        )}
        {tab === 'documents' && (
          <DocumentsTab
            documents={documents}
            selectedDocIds={selectedDocIds}
            onToggleDoc={handleToggleDoc}
            onRefresh={refreshAll}
            notify={notify}
          />
        )}
        {tab === 'chat' && <ChatTab documents={documents} selectedDocIds={selectedDocIds} notify={notify} />}
        {tab === 'questionnaire' && (
          <QuestionnaireTab
            documents={documents}
            selectedDocIds={selectedDocIds}
            activeRun={activeRun}
            answers={answers}
            questionnaires={questionnaires}
            onStartRun={handleStartRun}
            onRefreshRun={async () => {
              await refreshAll();
              if (activeRunId) await loadRunDetails(activeRunId);
            }}
            onRefreshQuestionnaires={refreshAll}
            notify={notify}
            busy={busy}
          />
        )}
        {tab === 'calculations' && <CalculationsTab runCalculations={calculations} notify={notify} />}
        {tab === 'compliance' && (
          <ComplianceTab
            activeRun={activeRun}
            compliance={compliance}
            verification={verification}
            onRefreshRun={async () => {
              await refreshAll();
              if (activeRunId) await loadRunDetails(activeRunId);
            }}
            notify={notify}
          />
        )}
        {tab === 'reports' && (
          <ReportsAgentsTab
            agents={agents}
            activeRun={activeRun}
            reportMd={reportMd}
            monitoring={monitoring}
            audit={audit}
            onResumeRun={handleResumeRun}
          />
        )}
        {tab === 'evaluation' && <EvaluationTab selectedDocIds={selectedDocIds} notify={notify} />}
      </main>
    </div>
  );
}

export default App;
