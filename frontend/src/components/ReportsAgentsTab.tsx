import React from 'react';
import { Download, Activity, Cpu, Clock } from 'lucide-react';
import { api } from '../api';
import type { AgentInfo, MonitoringResult, RunSummary } from '../types';
import { Badge, EmptyState } from './Badge';

interface Props {
  agents: AgentInfo[];
  activeRun: RunSummary | null;
  reportMd: string;
  monitoring: MonitoringResult | null;
  audit: { audit: Array<Record<string, unknown>>; approvals: Array<Record<string, unknown>> } | null;
  onResumeRun: (runId: string) => Promise<void>;
}

export const ReportsAgentsTab: React.FC<Props> = ({
  agents,
  activeRun,
  reportMd,
  monitoring,
  audit,
  onResumeRun,
}) => {
  return (
    <div className="space-y-6">
      {/* Report Section */}
      {!activeRun ? (
        <EmptyState
          title="No generated report selected"
          subtitle="Run the end-to-end workflow to generate downloadable Markdown and JSON ESG reports."
        />
      ) : (
        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold text-slate-900">Generated ESG Report ({activeRun.run_id})</h2>
              <p className="text-xs text-slate-500">
                Status: <Badge value={activeRun.status} /> · Updated {activeRun.updated_at}
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              {activeRun.status === 'failed' && (
                <button
                  onClick={() => onResumeRun(activeRun.run_id)}
                  className="px-3 py-1.5 rounded-lg bg-amber-600 text-white text-xs font-medium hover:bg-amber-700"
                >
                  Resume Failed Run
                </button>
              )}
              <a
                href={api.reportDownloadUrl(activeRun.run_id, 'md')}
                download={`esg-report-${activeRun.run_id}.md`}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-600 text-white text-xs font-medium hover:bg-emerald-700"
              >
                <Download className="w-3.5 h-3.5" /> Download Markdown (.md)
              </a>
              <a
                href={api.reportDownloadUrl(activeRun.run_id, 'json')}
                download={`esg-report-${activeRun.run_id}.json`}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-300 bg-white text-slate-700 text-xs font-medium hover:bg-slate-50"
              >
                <Download className="w-3.5 h-3.5" /> Download JSON (.json)
              </a>
            </div>
          </div>

          <pre className="bg-slate-50 border border-slate-200 rounded-xl p-4 text-xs text-slate-800 whitespace-pre-wrap max-h-[420px] overflow-y-auto font-mono">
            {reportMd || 'Report not generated yet.'}
          </pre>
        </div>
      )}

      {/* Monitoring & Steps */}
      {activeRun && monitoring && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs space-y-3">
            <h3 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
              <Activity className="w-4 h-4 text-emerald-600" /> Orchestrator Workflow Steps & LLM Telemetry
            </h3>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
              <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-200">
                <div className="text-slate-500">LLM Calls</div>
                <div className="font-bold text-slate-900 mt-0.5">{monitoring.llm.calls} ({monitoring.llm.errors} err)</div>
              </div>
              <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-200">
                <div className="text-slate-500">Tokens</div>
                <div className="font-bold text-slate-900 mt-0.5">
                  {monitoring.llm.prompt_tokens + monitoring.llm.completion_tokens}
                </div>
              </div>
              <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-200">
                <div className="text-slate-500">Avg Latency</div>
                <div className="font-bold text-slate-900 mt-0.5">{monitoring.llm.avg_latency_ms} ms</div>
              </div>
              <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-200">
                <div className="text-slate-500">Cost (USD)</div>
                <div className="font-bold text-slate-900 mt-0.5">${monitoring.llm.cost_usd}</div>
              </div>
            </div>

            <div className="space-y-1.5">
              {activeRun.steps.map((s) => (
                <div key={s.id} className="flex items-center justify-between px-3 py-2 rounded-lg bg-slate-50 border border-slate-200 text-xs">
                  <div>
                    <span className="font-mono text-slate-500 mr-2">{s.id}</span>
                    <span className="font-semibold text-slate-800">{s.agent}</span>
                    {s.action && <span className="text-slate-500"> ({s.action})</span>}
                  </div>
                  <Badge value={s.status} />
                </div>
              ))}
            </div>
          </div>

          <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs space-y-3">
            <h3 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
              <Clock className="w-4 h-4 text-indigo-600" /> Audit Trail & Approvals
            </h3>
            <div className="space-y-1.5 max-h-80 overflow-y-auto">
              {(audit?.audit || []).map((ev, idx) => (
                <div key={idx} className="text-xs px-3 py-2 rounded-lg bg-slate-50 border border-slate-200 flex items-start justify-between gap-2">
                  <div>
                    <span className="font-semibold text-slate-800">{String(ev.actor)}</span> ·{' '}
                    <span className="text-emerald-700">{String(ev.action)}</span>
                  </div>
                  <span className="text-[11px] text-slate-400 font-mono shrink-0">{String(ev.ts).slice(11, 19)}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* 12 Registered Agents */}
      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs space-y-3">
        <h3 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
          <Cpu className="w-4 h-4 text-emerald-600" /> Multi-Agent Architecture ({agents.length} Registered Agents)
        </h3>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
          {agents.map((a) => (
            <div key={a.name} className="p-3.5 rounded-xl border border-slate-200 bg-slate-50/60 space-y-1.5">
              <div className="flex items-center justify-between">
                <span className="font-mono text-xs font-bold text-slate-900">{a.name}</span>
                <span className="text-[11px] text-slate-500">
                  {a.runs} runs · {a.failures} err
                </span>
              </div>
              <p className="text-xs text-slate-600">{a.description}</p>
              <div className="flex flex-wrap gap-1 pt-1">
                {a.tools.map((t) => (
                  <span key={t} className="text-[10px] px-1.5 py-0.5 rounded bg-white border border-slate-200 text-slate-600">
                    {t}
                  </span>
                ))}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
