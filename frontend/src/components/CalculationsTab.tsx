import React, { useState } from 'react';
import { Calculator, Plus, Trash2 } from 'lucide-react';
import { api } from '../api';
import type { CalculationResult } from '../types';

interface Props {
  runCalculations: CalculationResult | null;
  notify: (type: 'success' | 'error' | 'info', msg: string) => void;
}

interface ActivityRow {
  category: string;
  fuel_type: string;
  quantity: number;
  unit: string;
  country: string;
  renewable_certified_quantity: number;
}

export const CalculationsTab: React.FC<Props> = ({ runCalculations, notify }) => {
  const [rows, setRows] = useState<ActivityRow[]>([
    { category: 'fuel', fuel_type: 'diesel', quantity: 1000, unit: 'L', country: 'IN', renewable_certified_quantity: 0 },
    { category: 'electricity', fuel_type: 'grid electricity IN', quantity: 250, unit: 'MWh', country: 'IN', renewable_certified_quantity: 100 },
    { category: 'scope3', fuel_type: 'air travel', quantity: 15000, unit: 'pkm', country: 'IN', renewable_certified_quantity: 0 },
  ]);
  const [employees, setEmployees] = useState<string>('300000');
  const [revenueInrCr, setRevenueInrCr] = useState<string>('160000');
  const [country, setCountry] = useState('IN');
  const [calcResult, setCalcResult] = useState<CalculationResult | null>(null);
  const [loading, setLoading] = useState(false);

  const displayResult = calcResult || runCalculations;

  const addRow = () => {
    setRows((r) => [
      ...r,
      { category: 'fuel', fuel_type: 'diesel', quantity: 100, unit: 'L', country, renewable_certified_quantity: 0 },
    ]);
  };

  const updateRow = (idx: number, patch: Partial<ActivityRow>) => {
    setRows((prev) => prev.map((r, i) => (i === idx ? { ...r, ...patch } : r)));
  };

  const removeRow = (idx: number) => {
    setRows((prev) => prev.filter((_, i) => i !== idx));
  };

  const handleCompute = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    try {
      const denominators: Record<string, number> = {};
      if (Number(employees) > 0) denominators.employees = Number(employees);
      if (Number(revenueInrCr) > 0) denominators.revenue_inr_cr = Number(revenueInrCr);
      const res = await api.calculate({
        activity_data: rows.map((r) => ({ ...r })),
        entity: { country },
        denominators,
      });
      setCalcResult(res);
      notify('success', 'Deterministic GHG emissions & intensity KPIs calculated.');
    } catch (err) {
      notify('error', (err as Error).message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <form onSubmit={handleCompute} className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-semibold text-slate-900 flex items-center gap-2">
              <Calculator className="w-4 h-4 text-emerald-600" /> Deterministic GHG & Intensity Calculator
            </h2>
            <p className="text-xs text-slate-500">
              Pure Python deterministic arithmetic with unit conversions & versioned emission factors (no LLM math).
            </p>
          </div>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={addRow}
              className="px-3 py-1.5 rounded-lg border border-slate-300 text-xs font-medium hover:bg-slate-50 inline-flex items-center gap-1"
            >
              <Plus className="w-3.5 h-3.5" /> Add Activity Row
            </button>
            <button
              type="submit"
              disabled={loading}
              className="px-4 py-1.5 rounded-lg bg-emerald-600 text-white text-xs font-medium hover:bg-emerald-700 disabled:opacity-50"
            >
              {loading ? 'Calculating...' : 'Calculate Emissions'}
            </button>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <div>
            <label className="text-xs font-medium text-slate-700">Country Grid</label>
            <select value={country} onChange={(e) => setCountry(e.target.value)} className="mt-1 w-full px-3 py-1.5 text-sm rounded-lg border border-slate-300">
              <option value="IN">India (IN)</option>
              <option value="US">United States (US)</option>
              <option value="GB">United Kingdom (GB)</option>
            </select>
          </div>
          <div>
            <label className="text-xs font-medium text-slate-700">Employees (Intensity Denominator)</label>
            <input
              type="number"
              value={employees}
              onChange={(e) => setEmployees(e.target.value)}
              className="mt-1 w-full px-3 py-1.5 text-sm rounded-lg border border-slate-300"
            />
          </div>
          <div>
            <label className="text-xs font-medium text-slate-700">Revenue INR Crore (Intensity Denominator)</label>
            <input
              type="number"
              value={revenueInrCr}
              onChange={(e) => setRevenueInrCr(e.target.value)}
              className="mt-1 w-full px-3 py-1.5 text-sm rounded-lg border border-slate-300"
            />
          </div>
        </div>

        <div className="space-y-2">
          {rows.map((row, idx) => (
            <div key={idx} className="grid grid-cols-2 sm:grid-cols-6 gap-2 items-center bg-slate-50 p-2.5 rounded-lg border border-slate-200">
              <select
                value={row.category}
                onChange={(e) => {
                  const cat = e.target.value;
                  const defaults =
                    cat === 'electricity'
                      ? { fuel_type: 'grid electricity IN', unit: 'MWh' }
                      : cat === 'scope3'
                      ? { fuel_type: 'air travel', unit: 'pkm' }
                      : { fuel_type: 'diesel', unit: 'L' };
                  updateRow(idx, { category: cat, ...defaults });
                }}
                className="px-2 py-1.5 text-xs rounded border border-slate-300 bg-white"
              >
                <option value="fuel">Scope 1 Fuel</option>
                <option value="electricity">Scope 2 Electricity</option>
                <option value="scope3">Scope 3</option>
              </select>
              <input
                type="text"
                value={row.fuel_type}
                onChange={(e) => updateRow(idx, { fuel_type: e.target.value })}
                placeholder="Fuel/activity"
                className="px-2 py-1.5 text-xs rounded border border-slate-300 bg-white"
              />
              <input
                type="number"
                value={row.quantity}
                onChange={(e) => updateRow(idx, { quantity: Number(e.target.value) })}
                placeholder="Qty"
                className="px-2 py-1.5 text-xs rounded border border-slate-300 bg-white"
              />
              <input
                type="text"
                value={row.unit}
                onChange={(e) => updateRow(idx, { unit: e.target.value })}
                placeholder="Unit (L, MWh, kWh...)"
                className="px-2 py-1.5 text-xs rounded border border-slate-300 bg-white"
              />
              <input
                type="number"
                value={row.renewable_certified_quantity}
                onChange={(e) => updateRow(idx, { renewable_certified_quantity: Number(e.target.value) })}
                placeholder="Certified RE qty"
                title="Renewable certified quantity (for Scope 2 market-based)"
                className="px-2 py-1.5 text-xs rounded border border-slate-300 bg-white"
              />
              <div className="flex justify-end">
                <button type="button" onClick={() => removeRow(idx)} className="p-1.5 text-rose-600 hover:bg-rose-50 rounded">
                  <Trash2 className="w-4 h-4" />
                </button>
              </div>
            </div>
          ))}
        </div>
      </form>

      {displayResult && (
        <div className="space-y-4">
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            {[
              ['Scope 1 (Direct)', displayResult.totals.scope1_tco2e],
              ['Scope 2 (Location-based)', displayResult.totals.scope2_location_tco2e],
              ['Scope 2 (Market-based)', displayResult.totals.scope2_market_tco2e],
              ['Scope 3 (Value chain)', displayResult.totals.scope3_tco2e],
            ].map(([label, val]) => (
              <div key={String(label)} className="bg-white rounded-xl border border-slate-200 p-4 shadow-xs">
                <div className="text-xs text-slate-500 font-medium">{label}</div>
                <div className="mt-1 text-2xl font-bold text-slate-900">{Number(val).toLocaleString()} tCO2e</div>
              </div>
            ))}
          </div>

          {displayResult.warnings.length > 0 && (
            <div className="bg-amber-50 border border-amber-200 rounded-xl p-3 text-xs text-amber-800 space-y-1">
              {displayResult.warnings.map((w, i) => (
                <div key={i}>
                  Row {w.row + 1}: {w.error}
                </div>
              ))}
            </div>
          )}

          {displayResult.intensity.length > 0 && (
            <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-xs">
              <h3 className="text-sm font-semibold text-slate-900 mb-2">Intensity KPIs</h3>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {displayResult.intensity.map((k, i) => (
                  <div key={i} className="p-3 rounded-lg bg-slate-50 border border-slate-200">
                    <div className="text-xs text-slate-600">{k.kpi}</div>
                    <div className="text-lg font-bold text-emerald-700 mt-0.5">
                      {k.value} <span className="text-xs font-normal text-slate-600">{k.unit}</span>
                    </div>
                    <div className="text-[11px] font-mono text-slate-500 mt-1">Formula: {k.formula}</div>
                  </div>
                ))}
              </div>
            </div>
          )}

          <div className="bg-white rounded-xl border border-slate-200 shadow-xs overflow-hidden">
            <div className="px-5 py-3 border-b border-slate-200 flex items-center justify-between">
              <h3 className="text-sm font-semibold text-slate-900">Explicit Formula Breakdown ({displayResult.factor_set_version})</h3>
              <span className="text-xs text-slate-500">{displayResult.guardrail}</span>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="bg-slate-50 text-slate-500 uppercase">
                  <tr>
                    <th className="px-4 py-2.5">Scope / Method</th>
                    <th className="px-4 py-2.5">Formula</th>
                    <th className="px-4 py-2.5">Factor</th>
                    <th className="px-4 py-2.5 text-right">Result</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {displayResult.calculations.map((c) => (
                    <tr key={c.id}>
                      <td className="px-4 py-2.5 font-medium text-slate-800">
                        Scope {c.scope} · {c.method}
                      </td>
                      <td className="px-4 py-2.5 font-mono text-slate-700">{c.formula}</td>
                      <td className="px-4 py-2.5 text-slate-600">
                        {c.factor.factor_id} ({c.factor.version})
                      </td>
                      <td className="px-4 py-2.5 text-right font-bold text-slate-900">{c.result_tco2e} tCO2e</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
