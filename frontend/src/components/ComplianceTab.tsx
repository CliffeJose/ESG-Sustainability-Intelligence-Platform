import React, { useState } from 'react';
import { ShieldAlert, CheckCircle2, HelpCircle } from 'lucide-react';
import { api } from '../api';
import type { ComplianceResult, RunSummary, VerificationResult } from '../types';
import { Badge, EmptyState } from './Badge';

interface Props {
  activeRun: RunSummary | null;
  compliance: ComplianceResult | null;
  verification: VerificationResult | null;
  onRefreshRun: () => Promise<void>;
  notify: (type: 'success' | 'error' | 'info', msg: string) => void;
}

export const ComplianceTab: React.FC<Props> = ({
  activeRun,
  compliance,
  verification,
  onRefreshRun,
  notify,
}) => {
  const [fwFilter, setFwFilter] = useState('ALL');
  const [resolutionInputs, setResolutionInputs] = useState<Record<string, string>>({});

  if (!activeRun || !compliance) {
    return (
      <EmptyState
        title="No compliance & verification results yet"
        subtitle="Run the end-to-end ESG workflow in the Questionnaire tab to assess BRSR, GRI, IFRS S1/S2, ESRS, and GHG Protocol compliance."
      />
    );
  }

  const frameworks = Array.from(new Set(compliance.findings.map((f) => f.framework)));
  const findings = compliance.findings.filter((f) => fwFilter === 'ALL' || f.framework === fwFilter);

  const resolveConflict = async (conflictId: string) => {
    const raw = resolutionInputs[conflictId];
    const num = Number(raw);
    if (!raw || Number.isNaN(num)) {
      notify('error', 'Enter a valid numeric resolution value.');
      return;
    }
    try {
      await api.approve(activeRun.run_id, {
        item_type: 'conflict',
        item_id: conflictId,
        decision: 'approved',
        approver: 'ESG Compliance Lead',
        resolution_value: num,
      });
      await onRefreshRun();
      notify('success', `Conflict ${conflictId} resolved with value ${num}`);
    } catch (err) {
      notify('error', (err as Error).message);
    }
  };

  return (
    <div className="space-y-6">
      {/* Compliance Summary */}
      <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
        {[
          ['Compliant', compliance.summary.compliant || 0, 'text-emerald-700'],
          ['Partial Disclosure', compliance.summary.partial_disclosure || 0, 'text-amber-700'],
          ['Missing Disclosure (Gap)', compliance.summary.missing_disclosure || 0, 'text-orange-700'],
          ['Non-Compliant', compliance.summary.non_compliant || 0, 'text-rose-700'],
          ['Not Applicable', (compliance.summary.not_applicable || 0) + (compliance.summary.not_material || 0), 'text-slate-500'],
        ].map(([label, count, color]) => (
          <div key={String(label)} className="bg-white rounded-xl border border-slate-200 p-4 shadow-xs">
            <div className="text-xs text-slate-500">{label}</div>
            <div className={`mt-1 text-2xl font-bold ${color}`}>{count}</div>
          </div>
        ))}
      </div>

      {/* Compliance Table */}
      <div className="bg-white rounded-xl border border-slate-200 shadow-xs overflow-hidden">
        <div className="px-5 py-3.5 border-b border-slate-200 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">Framework Compliance & Missing-Data Assessment</h3>
            <p className="text-xs text-slate-500">Explicitly separates missing disclosures (evidence gaps) from confirmed rule violations.</p>
          </div>
          <div className="flex flex-wrap gap-1.5">
            <button
              onClick={() => setFwFilter('ALL')}
              className={`px-2.5 py-1 rounded-lg text-xs font-medium border ${
                fwFilter === 'ALL' ? 'bg-slate-900 text-white border-slate-900' : 'bg-white text-slate-700 border-slate-300'
              }`}
            >
              All
            </button>
            {frameworks.map((fw) => (
              <button
                key={fw}
                onClick={() => setFwFilter(fw)}
                className={`px-2.5 py-1 rounded-lg text-xs font-medium border ${
                  fwFilter === fw ? 'bg-slate-900 text-white border-slate-900' : 'bg-white text-slate-700 border-slate-300'
                }`}
              >
                {fw}
              </button>
            ))}
          </div>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="bg-slate-50 text-slate-500 uppercase">
              <tr>
                <th className="px-4 py-3">Framework / ID</th>
                <th className="px-4 py-3">Topic</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Evidence / Missing Reason</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {findings.map((f) => (
                <tr key={`${f.framework}-${f.requirement_id}`}>
                  <td className="px-4 py-3 whitespace-nowrap">
                    <div className="font-semibold text-slate-900">{f.requirement_id}</div>
                    <div className="text-slate-500">{f.framework}</div>
                  </td>
                  <td className="px-4 py-3 text-slate-800">{f.topic}</td>
                  <td className="px-4 py-3 whitespace-nowrap">
                    <Badge value={f.status} />
                  </td>
                  <td className="px-4 py-3 text-slate-600">
                    <div>{f.reason || f.applicability}</div>
                    {f.evidence && Object.keys(f.evidence).length > 0 && (
                      <div className="mt-1 flex flex-wrap gap-1.5">
                        {Object.entries(f.evidence).map(([k, v]) => (
                          <span key={k} className="bg-emerald-50 text-emerald-800 border border-emerald-200 px-1.5 py-0.5 rounded text-[11px]">
                            {k}: {v.value} ({v.ref || v.origin})
                          </span>
                        ))}
                      </div>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Verification & Escalated Conflicts */}
      {verification && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
                <CheckCircle2 className="w-4 h-4 text-emerald-600" /> Answer Grounding Verification
              </h3>
              <span className="text-xs text-slate-500">
                Pass rate: {verification.validation_pass_rate !== null ? `${Math.round(verification.validation_pass_rate * 100)}%` : '—'}
              </span>
            </div>
            <div className="space-y-1.5 max-h-72 overflow-y-auto">
              {verification.answer_checks.map((c) => (
                <div key={c.question_id} className="flex items-center justify-between px-3 py-2 rounded-lg bg-slate-50 border border-slate-200 text-xs">
                  <div>
                    <span className="font-mono font-semibold text-slate-700 mr-2">{c.question_id}</span>
                    <span className="text-slate-600">{c.problems?.length ? c.problems.join(', ') : c.note || 'Numbers & citations verified'}</span>
                  </div>
                  <Badge value={c.result} />
                </div>
              ))}
            </div>
          </div>

          <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
                <ShieldAlert className="w-4 h-4 text-amber-600" /> Escalated Evidence Conflicts ({verification.conflict_count})
              </h3>
            </div>
            <p className="text-xs text-slate-500">{verification.note}</p>
            {verification.conflicts.length === 0 ? (
              <div className="p-6 text-center text-xs text-slate-400 border border-dashed border-slate-200 rounded-lg">
                No conflicting metric values detected across sources or boundaries.
              </div>
            ) : (
              <div className="space-y-3 max-h-72 overflow-y-auto">
                {verification.conflicts.map((cf) => (
                  <div key={cf.conflict_id} className="p-3 rounded-lg border border-amber-200 bg-amber-50/50 space-y-2 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-slate-900">
                        {cf.metric_key} ({cf.dimensions.join(', ')})
                      </span>
                      <Badge value={cf.status} />
                    </div>
                    <p className="text-slate-700">{cf.evidence_request}</p>
                    <div className="flex flex-wrap gap-1.5">
                      {cf.values.map((v, i) => (
                        <span key={i} className="bg-white px-2 py-0.5 rounded border border-slate-200">
                          {v.value} {v.unit || ''} ({v.ref || v.source})
                        </span>
                      ))}
                    </div>
                    {cf.status === 'escalated' && (
                      <div className="flex gap-2 pt-1">
                        <input
                          type="number"
                          placeholder="Authoritative value"
                          value={resolutionInputs[cf.conflict_id] || ''}
                          onChange={(e) => setResolutionInputs((p) => ({ ...p, [cf.conflict_id]: e.target.value }))}
                          className="px-2.5 py-1 rounded border border-slate-300 bg-white text-xs w-40"
                        />
                        <button
                          onClick={() => resolveConflict(cf.conflict_id)}
                          className="px-3 py-1 rounded bg-slate-900 text-white text-xs font-medium hover:bg-slate-800"
                        >
                          Resolve
                        </button>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {compliance.evidence_requests.length > 0 && (
        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs space-y-2">
          <h3 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
            <HelpCircle className="w-4 h-4 text-orange-600" /> Open Evidence Requests ({compliance.evidence_requests.length})
          </h3>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
            {compliance.evidence_requests.map((r) => (
              <div key={r.requirement_id} className="text-xs p-2.5 rounded-lg bg-orange-50/50 border border-orange-200 text-slate-700">
                <strong className="text-orange-900">{r.requirement_id}:</strong> {r.request}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
