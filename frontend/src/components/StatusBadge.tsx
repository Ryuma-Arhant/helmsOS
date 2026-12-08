import React from 'react';

const STYLES: Record<string, string> = {
  active: 'bg-emerald-950/10 text-emerald-900 border-emerald-800/30',
  ready: 'bg-emerald-950/10 text-emerald-900 border-emerald-800/30',
  completed: 'bg-emerald-950/10 text-emerald-900 border-emerald-800/30',
  approved: 'bg-emerald-950/10 text-emerald-900 border-emerald-800/30',
  executed: 'bg-emerald-950/10 text-emerald-900 border-emerald-800/30',
  'on-track': 'bg-emerald-950/10 text-emerald-900 border-emerald-800/30',
  done: 'bg-emerald-950/10 text-emerald-900 border-emerald-800/30',
  external_ai: 'bg-[#0A0A0A] text-[#F5F3EF] border-[#0A0A0A]',
  Signal: 'bg-emerald-950/10 text-emerald-900 border-emerald-800/30',

  running: 'bg-[#0A0A0A] text-[#F5F3EF] border-[#0A0A0A]',
  busy: 'bg-[#0A0A0A]/10 text-[#0A0A0A] border-[#0A0A0A]/30',
  in_progress: 'bg-[#0A0A0A]/10 text-[#0A0A0A] border-[#0A0A0A]/30',
  assigned: 'bg-[#EAE7E1] text-[#0A0A0A]/80 border-[rgba(10,10,10,0.18)]',
  made: 'bg-[#0A0A0A]/10 text-[#0A0A0A] border-[#0A0A0A]/25',

  pending: 'bg-amber-500/15 text-amber-900 border-amber-700/35',
  awaiting_approval: 'bg-amber-500/15 text-amber-900 border-amber-700/35',
  warnings: 'bg-amber-500/15 text-amber-900 border-amber-700/35',
  'at-risk': 'bg-amber-500/15 text-amber-900 border-amber-700/35',
  changes_requested: 'bg-amber-500/15 text-amber-900 border-amber-700/35',
  'Potentially Misleading': 'bg-amber-500/15 text-amber-900 border-amber-700/35',
  high: 'bg-amber-500/15 text-amber-900 border-amber-700/35',
  local_fallback: 'bg-[#EAE7E1] text-[#0A0A0A] border-[rgba(10,10,10,0.22)]',

  dormant: 'bg-[#EAE7E1]/80 text-[#6F6F6B] border-[rgba(10,10,10,0.14)]',
  not_executed: 'bg-[#EAE7E1]/80 text-[#6F6F6B] border-[rgba(10,10,10,0.14)]',
  Noise: 'bg-[#EAE7E1]/80 text-[#6F6F6B] border-[rgba(10,10,10,0.14)]',
  low: 'bg-[#EAE7E1]/80 text-[#6F6F6B] border-[rgba(10,10,10,0.14)]',
  medium: 'bg-[#0A0A0A]/5 text-[#0A0A0A] border-[rgba(10,10,10,0.2)]',
  deferred: 'bg-[#EAE7E1]/80 text-[#6F6F6B] border-[rgba(10,10,10,0.14)]',

  failed: 'bg-rose-500/10 text-rose-900 border-rose-700/35',
  rejected: 'bg-rose-500/10 text-rose-900 border-rose-700/35',
  blocked: 'bg-rose-500/10 text-rose-900 border-rose-700/35',
  critical: 'bg-rose-500/10 text-rose-900 border-rose-700/35',
  error: 'bg-rose-500/10 text-rose-900 border-rose-700/35',
  cancelled: 'bg-[#EAE7E1]/80 text-[#6F6F6B] border-[rgba(10,10,10,0.14)]',
};

const LABELS: Record<string, string> = {
  local_fallback: 'Local Fallback',
  external_ai: 'External AI',
};

export const StatusBadge: React.FC<{ value: string; className?: string }> = ({ value, className = '' }) => {
  const style = STYLES[value] || 'bg-[#EAE7E1] text-[#0A0A0A] border-[rgba(10,10,10,0.18)]';
  const label = LABELS[value] || value.replace(/_/g, ' ');
  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-semibold border tracking-wide ${
        value in LABELS ? '' : 'capitalize'
      } ${style} ${className}`}
    >
      <span className="w-1.5 h-1.5 rounded-full bg-current opacity-80" />
      {label}
    </span>
  );
};
