import React from 'react';
import { Leaf, Users, ShieldCheck, FileText, CheckCircle2, AlertTriangle, Calculator, ArrowRight } from 'lucide-react';
import type {
  AnswerItem,
  CalculationResult,
  ComplianceResult,
  DocumentItem,
  ExtractedMetric,
  RunSummary,
  VerificationResult,
} from '../types';
import { Badge, EmptyState } from './Badge';

interface Props {
  documents: DocumentItem[];
  activeRun: RunSummary | null;
  answers: AnswerItem[];
  metrics: ExtractedMetric[];
  calculations: CalculationResult | null;
  compliance: ComplianceResult | null;
  verification: VerificationResult | null;
  onNavigate: (tab: string) => void;
  onLoadSampleAndRun: () => void;
  busy: boolean;
}

export const DashboardTab: React.FC<Props> = ({
  documents,
  activeRun,
  answers,
  metrics,
  calculations,
  compliance,
  verification,
  onNavigate,
  onLoadSampleAndRun,
  busy,
}) => {
  const byCat = (cat: 'E' | 'S' | 'G') => answers.filter((a) => a.category === cat);

  const pillarCards: Array<{
    cat: 'E' | 'S' | 'G';
    title: string;
    subtitle: string;
    icon: React.ReactNode;
    accent: string;
  }> = [
    {
      cat: 'E',
      title: 'Environment',
      subtitle: 'GHG Emissions, Energy, Water, Waste, Climate Targets',
      icon: <Leaf className="w-5 h-5 text-emerald-600" />,
      accent: 'border-emerald-200 bg-emerald-50/40',
    },
    {
      cat: 'S',
      title: 'Social',
      subtitle: 'Workforce, Diversity, Attrition, CSR, Health & Safety',
      icon: <Users className="w-5 h-5 text-sky-600" />,
      accent: 'border-sky-200 bg-sky-50/40',
    },
    {
      cat: 'G',
      title: 'Governance',
      subtitle: 'Board Independence, Diversity, ESG Oversight, Ethics & Privacy',
      icon: <ShieldCheck className="w-5 h-5 text-indigo-600" />,
      accent: 'border-indigo-200 bg-indigo-50/40',
    },
  ];

  if (!activeRun && documents.length === 0) {
    return (
      <EmptyState
        title="No ESG documents or analysis runs yet"
        subtitle="Load the bundled Infosys ESG Report 2024–25 or upload your own PDF/XLSX/DOCX report to extract evidence, run the 12-agent workflow, and populate real ESG KPIs."
        action={
          <div className="flex flex-wrap justify-center gap-3">
            <button
              onClick={onLoadSampleAndRun}
              disabled={busy}
              className="px-4 py-2 rounded-lg bg-emerald-600 text-white text-sm font-medium hover:bg-emerald-700 disabled:opacity-50"
            >
              {busy ? 'Running Workflow...' : 'Load Infosys Report & Run Analysis'}
            </button>
            <button
              onClick={() => onNavigate('documents')}
              className="px-4 py-2 rounded-lg border border-slate-300 bg-white text-slate-700 text-sm font-medium hover:bg-slate-50"
            >
              Upload Custom Document
            </button>
          </div>
        }
      />
    );
  }

  const answeredCount = answers.filter((a) => a.status === 'answered' || a.status === 'partial').length;
  const compSummary = compliance?.summary || {};
  const totals = calculations?.totals;

  return (
    <div className="space-y-6">
      {/* Top KPI Summary Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-xs">
          <div className="flex items-center justify-between text-slate-500 text-xs font-medium">
            <span>DOCUMENTS REGISTERED</span>
            <FileText className="w-4 h-4 text-slate-400" />
          </div>
          <div className="mt-2 text-2xl font-bold text-slate-900">{documents.length}</div>
          <div className="mt-1 text-xs text-slate-500">
            {documents.filter((d) => d.processing_status === 'processed').length} processed · {metrics.length} extracted metrics
          </div>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-xs">
          <div className="flex items-center justify-between text-slate-500 text-xs font-medium">
            <span>QUESTIONNAIRE EVIDENCE</span>
            <CheckCircle2 className="w-4 h-4 text-emerald-500" />
          </div>
          <div className="mt-2 text-2xl font-bold text-slate-900">
            {answers.length ? `${answeredCount} / ${answers.length}` : '—'}
          </div>
          <div className="mt-1 text-xs text-slate-500">
            Evidence coverage:{' '}
            {verification?.evidence_coverage !== null && verification?.evidence_coverage !== undefined
              ? `${Math.round(verification.evidence_coverage * 100)}%`
              : 'Not yet run'}
          </div>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-xs">
          <div className="flex items-center justify-between text-slate-500 text-xs font-medium">
            <span>COMPLIANCE & GAPS</span>
            <AlertTriangle className="w-4 h-4 text-amber-500" />
          </div>
          <div className="mt-2 text-2xl font-bold text-slate-900">
            {compliance ? `${compSummary.compliant || 0} Compliant` : '—'}
          </div>
          <div className="mt-1 text-xs text-slate-500">
            {compliance
              ? `${compSummary.missing_disclosure || 0} missing · ${compSummary.non_compliant || 0} non-compliant · ${verification?.conflict_count || 0} conflicts`
              : 'Run workflow to assess BRSR/GRI/IFRS'}
          </div>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-xs">
          <div className="flex items-center justify-between text-slate-500 text-xs font-medium">
            <span>VERIFICATION PASS RATE</span>
            <Calculator className="w-4 h-4 text-indigo-500" />
          </div>
          <div className="mt-2 text-2xl font-bold text-slate-900">
            {verification?.validation_pass_rate !== null && verification?.validation_pass_rate !== undefined
              ? `${Math.round(verification.validation_pass_rate * 100)}%`
              : '—'}
          </div>
          <div className="mt-1 text-xs text-slate-500">
            {totals
              ? `Calc S1: ${totals.scope1_tco2e} · S2: ${totals.scope2_location_tco2e} tCO2e`
              : 'No deterministic calc rows supplied'}
          </div>
        </div>
      </div>

      {!activeRun && (
        <div className="bg-amber-50 border border-amber-200 rounded-xl p-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="text-sm font-semibold text-amber-900">Documents loaded, but no analysis workflow run selected.</p>
            <p className="text-xs text-amber-700">Run the 12-agent ESG workflow to populate E/S/G answers, compliance, and reports.</p>
          </div>
          <button
            onClick={() => onNavigate('questionnaire')}
            className="px-3.5 py-2 rounded-lg bg-amber-600 text-white text-xs font-medium hover:bg-amber-700"
          >
            Go to Questionnaire & Run Workflow
          </button>
        </div>
      )}

      {/* Environment, Social, Governance Sections */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        {pillarCards.map(({ cat, title, subtitle, icon, accent }) => {
          const items = byCat(cat);
          const ansCount = items.filter((i) => i.status === 'answered' || i.status === 'partial').length;
          return (
            <div key={cat} className="bg-white rounded-xl border border-slate-200 shadow-xs flex flex-col">
              <div className={`p-4 border-b border-slate-200 rounded-t-xl ${accent}`}>
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    {icon}
                    <h3 className="font-semibold text-slate-900">{title}</h3>
                  </div>
                  <span className="text-xs font-medium text-slate-600">
                    {items.length ? `${ansCount}/${items.length} disclosed` : 'No run data'}
                  </span>
                </div>
                <p className="mt-1 text-xs text-slate-600">{subtitle}</p>
              </div>
              <div className="p-4 space-y-3 flex-1">
                {items.length === 0 ? (
                  <p className="text-xs text-slate-400 py-6 text-center">Run workflow to view {title.toLowerCase()} disclosures.</p>
                ) : (
                  items.map((item) => (
                    <div key={item.question_id} className="border border-slate-100 rounded-lg p-3 bg-slate-50/60">
                      <div className="flex items-start justify-between gap-2">
                        <span className="text-xs font-medium text-slate-800">{item.question}</span>
                        <Badge value={item.status} className="shrink-0" />
                      </div>
                      <p className="mt-1.5 text-xs text-slate-600 line-clamp-3">
                        {item.value !== null && item.value !== undefined
                          ? `${item.value.toLocaleString()} ${item.unit || ''} ${item.period ? `(${item.period})` : ''} — ${item.answer}`
                          : item.answer}
                      </p>
                      <div className="mt-2 flex flex-wrap items-center gap-2 text-[11px] text-slate-500">
                        {item.framework_ref && <span className="bg-white px-1.5 py-0.5 rounded border border-slate-200">{item.framework_ref}</span>}
                        {item.citations.length > 0 && (
                          <span className="text-emerald-700 font-medium">
                            Sources: {Array.from(new Set(item.citations.map((c) => c.ref))).join(', ')}
                          </span>
                        )}
                      </div>
                    </div>
                  ))
                )}
              </div>
              <div className="px-4 py-2.5 border-t border-slate-100 bg-slate-50/50 rounded-b-xl">
                <button
                  onClick={() => onNavigate('questionnaire')}
                  className="text-xs font-medium text-slate-700 hover:text-emerald-700 inline-flex items-center gap-1"
                >
                  Inspect citations & lineage <ArrowRight className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};
