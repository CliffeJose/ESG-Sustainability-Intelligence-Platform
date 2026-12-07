export interface HealthResponse {
  status: string;
  llm_available: boolean;
  llm_status: 'ok' | 'configured' | 'invalid_api_key' | 'not_configured' | 'error';
  llm_error: string | null;
  llm_model: string | null;
  semantic_search_enabled: boolean;
  retrieval_mode: string;
  web_search_provider: string;
  agents: string[];
}

export interface AgentInfo {
  name: string;
  description: string;
  tools: string[];
  runs: number;
  successes: number;
  failures: number;
  status: string;
  last_error: string | null;
  last_duration_ms: number | null;
}

export interface DocumentItem {
  doc_id: string;
  filename: string;
  title?: string;
  company?: string | null;
  period?: string | null;
  source_type?: string;
  origin?: string;
  size_bytes?: number;
  uploaded_at?: string;
  processed_at?: string;
  processing_status?: 'uploaded' | 'processing' | 'processed' | 'failed';
  pages_count?: number | null;
  chunks_count?: number;
  metrics_count?: number;
  extraction_error?: string | null;
  duplicate?: boolean;
  message?: string;
}

export interface ExtractedMetric {
  metric_id: string;
  key: string;
  label: string;
  category?: 'E' | 'S' | 'G' | string;
  frameworks?: string[];
  value: number;
  unit: string | null;
  normalized_value: number;
  normalized_unit: string | null;
  period: string | null;
  period_year: number | null;
  facility: string;
  boundary: string;
  basis: string;
  confidence: number;
  doc_id: string;
  page: number | null;
  ref: string;
  chunk_id: string;
  source_type: string;
  raw: string;
}

export interface Citation {
  doc_id: string;
  doc_title?: string | null;
  page: number | null;
  ref: string;
  url?: string | null;
  evidence_type?: string | null;
  chunk_id: string;
  score: number;
  retrieved_at?: string | null;
  snippet: string;
}

export interface VerificationCheck {
  question_id: string;
  result: 'pass' | 'fail' | 'n/a';
  problems: string[];
  note?: string;
}

export interface AnswerItem {
  question_id: string;
  question: string;
  framework_ref?: string | null;
  category?: 'E' | 'S' | 'G' | string | null;
  metric_key?: string | null;
  task_id?: string | null;
  approval_status?: 'pending' | 'approved' | 'rejected' | 'needs_changes';
  answer: string;
  status: 'answered' | 'partial' | 'not_found' | 'error';
  value: number | null;
  unit: string | null;
  period: string | null;
  confidence: number;
  mode: string;
  citations: Citation[];
  needs_review: boolean;
  retrieval?: {
    mode: string;
    duplicates_ignored: number;
    independent_sources: number;
  };
  verification?: VerificationCheck;
  llm_status?: string;
  llm_error?: string | null;
}

export interface SearchResult {
  evidence: Array<{
    chunk_id: string;
    doc_id: string;
    doc_title?: string;
    text: string;
    page: number | null;
    ref: string;
    source_type?: string;
    score: number;
    bm25: number;
    semantic: number | null;
  }>;
  duplicates: Array<{ chunk_id: string; duplicate_of: string; ref: string }>;
  independent_sources: number;
  mode: string;
}

export interface StepSummary {
  id: string;
  agent: string;
  action: string | null;
  status: string;
  optional: boolean;
  error: string | null;
}

export interface RunSummary {
  run_id: string;
  status: 'queued' | 'running' | 'completed' | 'completed_with_warnings' | 'failed' | 'interrupted';
  created_at: string;
  updated_at: string;
  company?: string | null;
  period?: string | null;
  document_ids?: string[];
  objective?: string;
  steps: StepSummary[];
  failed_step?: string | null;
  warnings: string[];
  mapping_summary?: {
    status_counts?: Record<string, number>;
    llm_used?: boolean;
    llm_status?: string;
    llm_error?: string | null;
    retrieval_mode?: string;
  };
}

export interface CalculationResult {
  calculations: Array<{
    id: string;
    scope: number;
    method: string;
    facility: string;
    period?: string | null;
    result_tco2e: number;
    formula: string;
    note?: string | null;
    factor: {
      factor_id: string;
      value_kgco2e_per_unit: number;
      unit: string;
      source: string;
      version: string;
      verified: boolean;
    };
    input: {
      quantity: number;
      unit: string;
      converted_quantity: number;
      converted_unit: string;
      derived_from_metric?: string | null;
      ref?: string | null;
    };
  }>;
  totals: {
    scope1_tco2e: number;
    scope2_location_tco2e: number;
    scope2_market_tco2e: number;
    scope3_tco2e: number;
  };
  intensity: Array<{
    kpi: string;
    value: number;
    unit: string;
    formula: string;
  }>;
  warnings: Array<{ row: number; error: string; input: Record<string, unknown> }>;
  factor_set_version: string;
  derived_from_extraction: boolean;
  denominators_used: Record<string, number>;
  guardrail: string;
}

export interface ComplianceFinding {
  framework: string;
  requirement_id: string;
  topic: string;
  applicability: string;
  metric_keys: string[];
  status: 'compliant' | 'partial_disclosure' | 'missing_disclosure' | 'non_compliant' | 'not_applicable' | 'not_material';
  reason?: string;
  evidence?: Record<string, { value: number; ref: string | null; confidence: number; origin: string }>;
}

export interface ComplianceResult {
  findings: ComplianceFinding[];
  summary: Record<string, number>;
  evidence_requests: Array<{ requirement_id: string; request: string }>;
  profile_used: Record<string, unknown>;
}

export interface ConflictItem {
  conflict_id: string;
  type: string;
  metric_key: string;
  period_year?: number | null;
  facility?: string;
  dimensions: string[];
  values: Array<{
    value: number;
    unit?: string;
    boundary?: string;
    basis?: string;
    doc_id?: string;
    ref?: string;
    source?: string;
    source_type?: string;
    confidence?: number;
  }>;
  resolved_value: number | null;
  resolved_by?: string;
  status: string;
  evidence_request: string;
}

export interface VerificationResult {
  answer_checks: VerificationCheck[];
  conflicts: ConflictItem[];
  conflict_count: number;
  validation_pass_rate: number | null;
  evidence_coverage: number | null;
  answered: number;
  not_found: number;
  note: string;
}

export interface MonitoringResult {
  run_id: string;
  status: string;
  llm: {
    calls: number;
    errors: number;
    prompt_tokens: number;
    completion_tokens: number;
    cost_usd: number;
    avg_latency_ms: number;
  };
  agents: Record<string, { executions: number; errors: number; retries: number; total_ms: number }>;
  errors: Array<{ ts: string; agent: string; step_id: string; attempt: number; error: string }>;
}

export interface EvaluationResult {
  run_id: string;
  run_status: string;
  extraction_accuracy: number | null;
  autofill_accuracy: number | null;
  answer_correctness: number | null;
  evidence_coverage: number | null;
  validation_pass_rate: number | null;
  retrieval_quality: {
    page_hit_rate: number | null;
    avg_top_rrf_score: number;
    avg_independent_sources: number;
  };
  counts: { gt_metrics: number; gt_questions: number };
  detail: {
    metrics: Array<{ key: string; expected: number; matched: boolean }>;
    questions: Array<{ question: string; correct: boolean; answer?: string; status?: string; pages_cited?: number[]; note?: string }>;
  };
}
