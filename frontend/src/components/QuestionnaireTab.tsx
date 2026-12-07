import React, { useState } from 'react';
import { Play, Upload, Check, X, GitBranch, BookOpen } from 'lucide-react';
import { api } from '../api';
import type { AnswerItem, DocumentItem, RunSummary } from '../types';
import { Badge, EmptyState } from './Badge';

interface Props {
  documents: DocumentItem[];
  selectedDocIds: string[];
  activeRun: RunSummary | null;
  answers: AnswerItem[];
  questionnaires: Array<{ questionnaire_id: string; name: string; created_at: string; n_questions: number }>;
  onStartRun: (opts: { questionnaireId?: string | null; objective?: string; enableWeb?: boolean }) => Promise<void>;
  onRefreshRun: () => Promise<void>;
  onRefreshQuestionnaires: () => Promise<void>;
  notify: (type: 'success' | 'error' | 'info', msg: string) => void;
  busy: boolean;
}

export const QuestionnaireTab: React.FC<Props> = ({
  documents,
  selectedDocIds,
  activeRun,
  answers,
  questionnaires,
  onStartRun,
  onRefreshRun,
  onRefreshQuestionnaires,
  notify,
  busy,
}) => {
  const [selectedQid, setSelectedQid] = useState<string>('');
  const [objective, setObjective] = useState(
    'Auto-fill the ESG questionnaire with evidence, calculate emissions, check compliance and report.',
  );
  const [enableWeb, setEnableWeb] = useState(false);
  const [catFilter, setCatFilter] = useState<'ALL' | 'E' | 'S' | 'G'>('ALL');
  const [statusFilter, setStatusFilter] = useState<string>('ALL');
  const [lineageData, setLineageData] = useState<Record<string, unknown> | null>(null);
  const [qFile, setQFile] = useState<File | null>(null);
  const [uploadingQ, setUploadingQ] = useState(false);

  const handleUploadQ = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!qFile) return;
    setUploadingQ(true);
    try {
      const res = await api.uploadQuestionnaire(qFile);
      await onRefreshQuestionnaires();
      setSelectedQid(res.questionnaire_id);
      setQFile(null);
      notify('success', `Uploaded questionnaire ${res.name} (${res.questions.length} questions)`);
    } catch (err) {
      notify('error', (err as Error).message);
    } finally {
      setUploadingQ(false);
    }
  };

  const handleApproval = async (questionId: string, decision: 'approved' | 'rejected') => {
    if (!activeRun) return;
    try {
      await api.approve(activeRun.run_id, {
        item_type: 'answer',
        item_id: questionId,
        decision,
        approver: 'ESG Reviewer',
      });
      await onRefreshRun();
      notify('success', `Marked ${questionId} as ${decision}`);
    } catch (err) {
      notify('error', (err as Error).message);
    }
  };

  const openLineage = async (qid: string) => {
    if (!activeRun) return;
    try {
      const data = await api.runLineage(activeRun.run_id, qid);
      setLineageData(data);
    } catch (err) {
      notify('error', (err as Error).message);
    }
  };

  const filtered = answers.filter((a) => {
    if (catFilter !== 'ALL' && a.category !== catFilter) return false;
    if (statusFilter !== 'ALL' && a.status !== statusFilter) return false;
    return true;
  });

  return (
    <div className="space-y-6">
      {/* Workflow Launch Card */}
      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-semibold text-slate-900">ESG Workflow & Questionnaire Auto-Fill</h2>
            <p className="text-xs text-slate-500">
              Orchestrates Planner → Extraction → Hybrid RAG → ESG Mapping → Calculations → Compliance → Verification → Report
            </p>
          </div>
          <button
            onClick={() => onStartRun({ questionnaireId: selectedQid || null, objective, enableWeb })}
            disabled={busy || (selectedDocIds.length === 0 && !enableWeb)}
            className="px-4 py-2 rounded-lg bg-emerald-600 text-white text-sm font-medium hover:bg-emerald-700 disabled:opacity-50 inline-flex items-center gap-2"
          >
            <Play className="w-4 h-4" /> {busy ? 'Executing 12-Agent Workflow...' : 'Run End-to-End Workflow'}
          </button>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          <div>
            <label className="text-xs font-medium text-slate-700">Questionnaire Template</label>
            <select
              value={selectedQid}
              onChange={(e) => setSelectedQid(e.target.value)}
              className="mt-1 w-full px-3 py-2 text-sm rounded-lg border border-slate-300"
            >
              <option value="">Default 20-Question ESG Questionnaire (BRSR/GRI/IFRS)</option>
              {questionnaires.map((q) => (
                <option key={q.questionnaire_id} value={q.questionnaire_id}>
                  {q.name} ({q.n_questions} questions)
                </option>
              ))}
            </select>
          </div>
          <div className="md:col-span-2">
            <label className="text-xs font-medium text-slate-700">Workflow Objective</label>
            <input
              type="text"
              value={objective}
              onChange={(e) => setObjective(e.target.value)}
              className="mt-1 w-full px-3 py-2 text-sm rounded-lg border border-slate-300"
            />
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-4 pt-2 border-t border-slate-100">
          <div className="flex items-center gap-4 text-xs text-slate-600">
            <span>Selected documents: <strong>{selectedDocIds.length}</strong> ({documents.length} total)</span>
            <label className="inline-flex items-center gap-1.5 cursor-pointer">
              <input
                type="checkbox"
                checked={enableWeb}
                onChange={(e) => setEnableWeb(e.target.checked)}
                className="rounded border-slate-300 text-emerald-600"
              />
              Enable optional Web Search & Scraping agents
            </label>
          </div>

          <form onSubmit={handleUploadQ} className="flex items-center gap-2">
            <input
              type="file"
              accept=".xlsx,.xlsm,.csv,.json,.txt"
              onChange={(e) => setQFile(e.target.files?.[0] || null)}
              className="text-xs text-slate-600 file:mr-2 file:py-1 file:px-2.5 file:rounded file:border-0 file:text-xs file:bg-slate-100 file:text-slate-700"
            />
            <button
              type="submit"
              disabled={!qFile || uploadingQ}
              className="px-3 py-1.5 rounded-lg border border-slate-300 text-xs font-medium hover:bg-slate-50 disabled:opacity-50 inline-flex items-center gap-1"
            >
              <Upload className="w-3.5 h-3.5" /> {uploadingQ ? 'Parsing...' : 'Upload Custom Questionnaire'}
            </button>
          </form>
        </div>
      </div>

      {/* Results Table */}
      {!activeRun ? (
        <EmptyState
          title="No workflow run selected"
          subtitle="Click 'Run End-to-End Workflow' above to automatically answer the ESG questionnaire with page citations."
        />
      ) : (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              {(['ALL', 'E', 'S', 'G'] as const).map((c) => (
                <button
                  key={c}
                  onClick={() => setCatFilter(c)}
                  className={`px-3 py-1.5 rounded-lg text-xs font-medium border ${
                    catFilter === c ? 'bg-slate-900 text-white border-slate-900' : 'bg-white text-slate-700 border-slate-300'
                  }`}
                >
                  {c === 'ALL' ? `All (${answers.length})` : c === 'E' ? 'Environment' : c === 'S' ? 'Social' : 'Governance'}
                </button>
              ))}
            </div>
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="px-3 py-1.5 text-xs rounded-lg border border-slate-300 bg-white"
            >
              <option value="ALL">All Statuses</option>
              <option value="answered">Answered</option>
              <option value="partial">Partial</option>
              <option value="not_found">Not Found</option>
            </select>
          </div>

          <div className="space-y-3">
            {filtered.map((a) => (
              <div key={a.question_id} className="bg-white rounded-xl border border-slate-200 p-4 shadow-xs space-y-2.5">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-xs font-bold text-slate-500">{a.question_id}</span>
                      {a.category && <Badge value={a.category} />}
                      <Badge value={a.status} />
                      {a.approval_status && a.approval_status !== 'pending' && <Badge value={a.approval_status} />}
                      {a.framework_ref && (
                        <span className="text-[11px] bg-slate-100 text-slate-600 px-2 py-0.5 rounded">{a.framework_ref}</span>
                      )}
                    </div>
                    <h4 className="text-sm font-semibold text-slate-900">{a.question}</h4>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <button
                      onClick={() => handleApproval(a.question_id, 'approved')}
                      title="Approve answer"
                      className="p-1.5 rounded-lg border border-slate-200 text-emerald-700 hover:bg-emerald-50"
                    >
                      <Check className="w-3.5 h-3.5" />
                    </button>
                    <button
                      onClick={() => handleApproval(a.question_id, 'rejected')}
                      title="Flag / Reject answer"
                      className="p-1.5 rounded-lg border border-slate-200 text-rose-700 hover:bg-rose-50"
                    >
                      <X className="w-3.5 h-3.5" />
                    </button>
                    <button
                      onClick={() => openLineage(a.question_id)}
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-200 text-xs font-medium text-slate-700 hover:bg-slate-50"
                    >
                      <GitBranch className="w-3.5 h-3.5" /> Lineage
                    </button>
                  </div>
                </div>

                <p className="text-sm text-slate-800">{a.answer}</p>

                <div className="flex flex-wrap items-center gap-4 text-xs text-slate-500">
                  {a.value !== null && a.value !== undefined && (
                    <span>
                      Extracted Value: <strong className="text-slate-900">{a.value.toLocaleString()} {a.unit || ''}</strong>
                    </span>
                  )}
                  {a.period && <span>Period: <strong>{a.period}</strong></span>}
                  <span>Confidence: <strong>{Math.round(a.confidence * 100)}%</strong></span>
                  <span>Mode: <code>{a.mode}</code></span>
                </div>

                {a.citations.length > 0 && (
                  <div className="pt-2 border-t border-slate-100 space-y-1.5">
                    <div className="text-[11px] font-semibold text-slate-600 flex items-center gap-1">
                      <BookOpen className="w-3.5 h-3.5 text-emerald-600" /> Evidence Citations
                    </div>
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                      {a.citations.map((c, idx) => (
                        <div key={`${c.chunk_id}-${idx}`} className="p-2 rounded-lg bg-slate-50 border border-slate-200 text-xs">
                          <div className="font-semibold text-emerald-800">
                            {c.ref} {c.doc_title ? `· ${c.doc_title}` : ''}
                          </div>
                          <p className="text-slate-600 mt-0.5 line-clamp-3">{c.snippet}</p>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Lineage Modal */}
      {lineageData && (
        <div className="fixed inset-0 bg-slate-900/50 z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl max-w-2xl w-full max-h-[85vh] overflow-y-auto p-5 space-y-3 shadow-xl">
            <div className="flex items-center justify-between border-b border-slate-200 pb-3">
              <h3 className="font-semibold text-slate-900">Audit Lineage</h3>
              <button onClick={() => setLineageData(null)} className="text-xs px-2.5 py-1 rounded border border-slate-300">
                Close
              </button>
            </div>
            <pre className="text-xs bg-slate-50 p-3 rounded-lg overflow-x-auto text-slate-800">
              {JSON.stringify(lineageData, null, 2)}
            </pre>
          </div>
        </div>
      )}
    </div>
  );
};
