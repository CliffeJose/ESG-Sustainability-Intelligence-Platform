import type {
  AgentInfo,
  AnswerItem,
  CalculationResult,
  ComplianceResult,
  DocumentItem,
  EvaluationResult,
  ExtractedMetric,
  HealthResponse,
  MonitoringResult,
  RunSummary,
  SearchResult,
  VerificationResult,
} from './types';

const BASE = (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/$/, '') || '/api';

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, init);
  if (!res.ok) {
    let msg = `${res.status} ${res.statusText}`;
    try {
      const body = await res.json();
      if (body?.detail) msg = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail);
    } catch {
      const txt = await res.text().catch(() => '');
      if (txt) msg = txt.slice(0, 300);
    }
    throw new Error(msg);
  }
  const ct = res.headers.get('content-type') || '';
  if (ct.includes('application/json')) {
    return (await res.json()) as T;
  }
  return (await res.text()) as unknown as T;
}

export const api = {
  baseUrl: BASE,
  health: () => request<HealthResponse>('/health'),
  agents: () => request<AgentInfo[]>('/agents'),
  taxonomy: () => request<Array<{ key: string; label: string; category: string; kind: string; frameworks: string[] }>>('/taxonomy'),
  frameworks: () => request<{ frameworks: Array<{ id: string; name: string; requirements: unknown[] }> }>('/frameworks'),

  listDocuments: () => request<DocumentItem[]>('/documents'),
  loadSampleDocument: () => request<DocumentItem>('/documents/sample', { method: 'POST' }),
  uploadDocument: (file: File, meta: { company?: string; period?: string; source_type?: string; auto_process?: boolean }) => {
    const fd = new FormData();
    fd.append('file', file);
    if (meta.company) fd.append('company', meta.company);
    if (meta.period) fd.append('period', meta.period);
    fd.append('source_type', meta.source_type || 'primary');
    fd.append('auto_process', String(Boolean(meta.auto_process)));
    return request<DocumentItem>('/documents', { method: 'POST', body: fd });
  },
  processDocument: (docId: string, force = false) =>
    request<{ document: DocumentItem; extraction: unknown; rag: unknown }>(`/documents/${docId}/process`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ force }),
    }),
  deleteDocument: (docId: string) => request<{ deleted: boolean }>(`/documents/${docId}`, { method: 'DELETE' }),
  documentMetrics: (docId: string, category?: string) =>
    request<ExtractedMetric[]>(`/documents/${docId}/metrics${category ? `?category=${encodeURIComponent(category)}` : ''}`),
  documentChunks: (docId: string, page?: number) =>
    request<{ total: number; chunks: Array<{ chunk_id: string; page: number | null; ref: string; text: string }> }>(
      `/documents/${docId}/chunks${page !== undefined ? `?page=${page}&limit=30` : '?limit=30'}`,
    ),

  search: (query: string, documentIds: string[], topK = 5) =>
    request<SearchResult>('/search', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ query, document_ids: documentIds, top_k: topK }),
    }),

  ask: (question: string, documentIds: string[], topK = 5) =>
    request<AnswerItem>('/ask', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question, document_ids: documentIds, top_k: topK }),
    }),

  listQuestionnaires: () => request<Array<{ questionnaire_id: string; name: string; created_at: string; n_questions: number }>>('/questionnaires'),
  defaultQuestionnaire: () => request<Array<{ id: string; question: string; category: string; framework_ref: string }>>('/questionnaires/default'),
  uploadQuestionnaire: (file: File) => {
    const fd = new FormData();
    fd.append('file', file);
    return request<{ questionnaire_id: string; name: string; questions: unknown[] }>('/questionnaires', { method: 'POST', body: fd });
  },

  listRuns: () => request<RunSummary[]>('/runs'),
  getRun: (runId: string) => request<RunSummary>(`/runs/${runId}`),
  createRun: (payload: {
    document_ids: string[];
    questionnaire_id?: string | null;
    company?: string;
    period?: string;
    objective?: string;
    enable_web?: boolean;
    activity_data?: Array<Record<string, unknown>>;
    denominators?: Record<string, number>;
    wait?: boolean;
  }) =>
    request<RunSummary>('/runs', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  resumeRun: (runId: string, wait = true) =>
    request<RunSummary>(`/runs/${runId}/resume?wait=${wait}`, { method: 'POST' }),

  runQuestionnaire: (runId: string) => request<AnswerItem[]>(`/runs/${runId}/questionnaire`),
  runMetrics: (runId: string) => request<ExtractedMetric[]>(`/runs/${runId}/metrics`),
  runCalculations: (runId: string) => request<CalculationResult>(`/runs/${runId}/calculations`),
  runCompliance: (runId: string) => request<ComplianceResult>(`/runs/${runId}/compliance`),
  runConflicts: (runId: string) => request<VerificationResult>(`/runs/${runId}/conflicts`),
  runReport: (runId: string) => request<Record<string, unknown>>(`/runs/${runId}/report`),
  runReportMd: (runId: string) => request<string>(`/runs/${runId}/report.md`),
  runTrace: (runId: string) => request<{ run_id: string; status: string; events: Array<Record<string, unknown>>; errors: Array<Record<string, unknown>> }>(`/runs/${runId}/trace`),
  runMonitoring: (runId: string) => request<MonitoringResult>(`/runs/${runId}/monitoring`),
  runAudit: (runId: string) => request<{ audit: Array<Record<string, unknown>>; approvals: Array<Record<string, unknown>> }>(`/runs/${runId}/audit`),
  runLineage: (runId: string, qid: string) => request<Record<string, unknown>>(`/runs/${runId}/lineage/${qid}`),

  approve: (runId: string, payload: { item_type: 'answer' | 'conflict' | 'report'; item_id: string; decision: string; approver: string; comment?: string; resolution_value?: number }) =>
    request<Record<string, unknown>>(`/runs/${runId}/approvals`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  calculate: (payload: { activity_data: Array<Record<string, unknown>>; entity: Record<string, string>; denominators: Record<string, number> }) =>
    request<CalculationResult>('/calculate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  evaluateTemplate: () => request<Record<string, unknown>>('/evaluate/template'),
  evaluate: (payload: { document_ids: string[]; ground_truth: Record<string, unknown>; company?: string; period?: string }) =>
    request<EvaluationResult>('/evaluate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  reportDownloadUrl: (runId: string, format: 'md' | 'json') => `${BASE}/runs/${runId}/report/download?format=${format}`,
};
