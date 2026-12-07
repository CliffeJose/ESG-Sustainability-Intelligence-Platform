import React, { useEffect, useState } from 'react';
import { Gauge, Play } from 'lucide-react';
import { api } from '../api';
import type { EvaluationResult } from '../types';
import { Badge } from './Badge';

interface Props {
  selectedDocIds: string[];
  notify: (type: 'success' | 'error' | 'info', msg: string) => void;
}

const DEFAULT_GT = JSON.stringify(
  {
    metrics: [{ key: 'attrition_rate', value: 14, unit: '%', period: 'FY2025' }],
    questions: [
      {
        question: 'What is the employee attrition rate?',
        answerable: true,
        expected_contains: ['14'],
        expected_pages: [56],
      },
      {
        question: 'How does the board oversee ESG or sustainability matters?',
        answerable: true,
        expected_contains: ['ESG Committee'],
        expected_pages: [61],
      },
      {
        question: "What was Infosys's revenue from moon mining in 2024?",
        answerable: false,
      },
    ],
  },
  null,
  2,
);

export const EvaluationTab: React.FC<Props> = ({ selectedDocIds, notify }) => {
  const [gtJson, setGtJson] = useState(DEFAULT_GT);
  const [result, setResult] = useState<EvaluationResult | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    api.evaluateTemplate().catch(() => undefined);
  }, []);

  const loadTemplate = async () => {
    try {
      const tpl = await api.evaluateTemplate();
      setGtJson(JSON.stringify(tpl, null, 2));
      notify('info', 'Loaded ground-truth template from backend.');
    } catch (err) {
      notify('error', (err as Error).message);
    }
  };

  const runEval = async () => {
    if (selectedDocIds.length === 0) {
      notify('error', 'Select at least one document in the Documents tab.');
      return;
    }
    let parsed: Record<string, unknown>;
    try {
      parsed = JSON.parse(gtJson);
    } catch {
      notify('error', 'Ground truth JSON is invalid.');
      return;
    }
    setLoading(true);
    try {
      const res = await api.evaluate({ document_ids: selectedDocIds, ground_truth: parsed });
      setResult(res);
      notify('success', `Evaluation completed (${res.run_id})`);
    } catch (err) {
      notify('error', (err as Error).message);
    } finally {
      setLoading(false);
    }
  };

  const pct = (v: number | null | undefined) => (v !== null && v !== undefined ? `${Math.round(v * 100)}%` : 'N/A');

  return (
    <div className="space-y-6">
      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-semibold text-slate-900 flex items-center gap-2">
              <Gauge className="w-4 h-4 text-emerald-600" /> Benchmark & Accuracy Evaluation
            </h2>
            <p className="text-xs text-slate-500">
              Measures Extraction Accuracy, Questionnaire Auto-fill Accuracy, Answer Correctness, Evidence Coverage, Retrieval Quality, and Validation Pass Rate.
            </p>
          </div>
          <div className="flex gap-2">
            <button
              onClick={loadTemplate}
              className="px-3 py-1.5 rounded-lg border border-slate-300 text-xs font-medium hover:bg-slate-50"
            >
              Load Blank Template
            </button>
            <button
              onClick={runEval}
              disabled={loading || selectedDocIds.length === 0}
              className="px-4 py-1.5 rounded-lg bg-emerald-600 text-white text-xs font-medium hover:bg-emerald-700 disabled:opacity-50 inline-flex items-center gap-1.5"
            >
              <Play className="w-3.5 h-3.5" /> {loading ? 'Evaluating...' : 'Run Evaluation'}
            </button>
          </div>
        </div>

        <textarea
          value={gtJson}
          onChange={(e) => setGtJson(e.target.value)}
          rows={12}
          className="w-full font-mono text-xs p-3 rounded-lg border border-slate-300 bg-slate-50 focus:outline-none focus:ring-2 focus:ring-emerald-500"
        />
      </div>

      {result && (
        <div className="space-y-4">
          <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
            {[
              ['Extraction Accuracy', pct(result.extraction_accuracy)],
              ['Auto-fill Accuracy', pct(result.autofill_accuracy)],
              ['Answer Correctness', pct(result.answer_correctness)],
              ['Evidence Coverage', pct(result.evidence_coverage)],
              ['Page Hit Rate', pct(result.retrieval_quality.page_hit_rate)],
              ['Validation Pass', pct(result.validation_pass_rate)],
            ].map(([label, val]) => (
              <div key={String(label)} className="bg-white rounded-xl border border-slate-200 p-4 shadow-xs">
                <div className="text-xs text-slate-500">{label}</div>
                <div className="mt-1 text-2xl font-bold text-slate-900">{val}</div>
              </div>
            ))}
          </div>

          <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs space-y-3">
            <h3 className="text-sm font-semibold text-slate-900">Per-Question Evaluation Breakdown</h3>
            <div className="space-y-2">
              {result.detail.questions.map((q, i) => (
                <div key={i} className="p-3 rounded-lg border border-slate-200 bg-slate-50 text-xs space-y-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-slate-900">{q.question}</span>
                    <Badge value={q.correct ? 'pass' : 'fail'} />
                  </div>
                  <p className="text-slate-700">{q.answer || q.note}</p>
                  {q.pages_cited && q.pages_cited.length > 0 && (
                    <div className="text-slate-500">Pages cited: {q.pages_cited.join(', ')}</div>
                  )}
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
