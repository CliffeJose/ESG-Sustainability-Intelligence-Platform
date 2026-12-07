import React from 'react';

const STYLES: Record<string, string> = {
  E: 'bg-emerald-100 text-emerald-800 border-emerald-200',
  S: 'bg-sky-100 text-sky-800 border-sky-200',
  G: 'bg-indigo-100 text-indigo-800 border-indigo-200',
  answered: 'bg-emerald-100 text-emerald-800 border-emerald-200',
  compliant: 'bg-emerald-100 text-emerald-800 border-emerald-200',
  processed: 'bg-emerald-100 text-emerald-800 border-emerald-200',
  completed: 'bg-emerald-100 text-emerald-800 border-emerald-200',
  pass: 'bg-emerald-100 text-emerald-800 border-emerald-200',
  approved: 'bg-emerald-100 text-emerald-800 border-emerald-200',
  resolved_by_human: 'bg-emerald-100 text-emerald-800 border-emerald-200',
  partial: 'bg-amber-100 text-amber-800 border-amber-200',
  partial_disclosure: 'bg-amber-100 text-amber-800 border-amber-200',
  completed_with_warnings: 'bg-amber-100 text-amber-800 border-amber-200',
  processing: 'bg-amber-100 text-amber-800 border-amber-200',
  running: 'bg-amber-100 text-amber-800 border-amber-200',
  escalated: 'bg-amber-100 text-amber-800 border-amber-200',
  not_found: 'bg-slate-100 text-slate-700 border-slate-200',
  missing_disclosure: 'bg-orange-100 text-orange-800 border-orange-200',
  uploaded: 'bg-slate-100 text-slate-700 border-slate-200',
  pending: 'bg-slate-100 text-slate-700 border-slate-200',
  not_applicable: 'bg-slate-100 text-slate-500 border-slate-200',
  not_material: 'bg-slate-100 text-slate-500 border-slate-200',
  non_compliant: 'bg-rose-100 text-rose-800 border-rose-200',
  failed: 'bg-rose-100 text-rose-800 border-rose-200',
  fail: 'bg-rose-100 text-rose-800 border-rose-200',
  error: 'bg-rose-100 text-rose-800 border-rose-200',
  rejected: 'bg-rose-100 text-rose-800 border-rose-200',
};

const LABELS: Record<string, string> = {
  E: 'Environment',
  S: 'Social',
  G: 'Governance',
};

export const Badge: React.FC<{ value: string; className?: string }> = ({ value, className = '' }) => {
  const style = STYLES[value] || 'bg-slate-100 text-slate-700 border-slate-200';
  const label = LABELS[value] || value.replace(/_/g, ' ');
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium border ${style} ${className}`}>
      {label}
    </span>
  );
};

export const EmptyState: React.FC<{ title: string; subtitle: string; action?: React.ReactNode }> = ({
  title,
  subtitle,
  action,
}) => (
  <div className="rounded-xl border border-dashed border-slate-300 bg-white p-10 text-center">
    <h3 className="text-base font-semibold text-slate-800">{title}</h3>
    <p className="mt-1 text-sm text-slate-500 max-w-md mx-auto">{subtitle}</p>
    {action && <div className="mt-4">{action}</div>}
  </div>
);
