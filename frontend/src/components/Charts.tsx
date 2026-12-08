import React, { useState } from 'react';
import type { Agent, Task } from '../types';

export const RunwayProjectionChart: React.FC<{
  cashOnHand: number;
  monthlyBurn: number;
  /** null means zero burn. */
  runwayMonths: number | null;
}> = ({ cashOnHand, monthlyBurn, runwayMonths }) => {
  const [hoveredIdx, setHoveredIdx] = useState<number | null>(null);
  const horizon = runwayMonths === null ? 12 : Math.min(12, Math.max(6, Math.ceil(runwayMonths)));
  const points = Array.from({ length: horizon + 1 }, (_, m) => ({
    month: m,
    cash: Math.max(0, cashOnHand - monthlyBurn * m),
  }));

  const maxCash = Math.max(cashOnHand, 1);
  const w = 460;
  const h = 148;
  const padX = 16;
  const padY = 18;
  const plotW = w - padX * 2;
  const plotH = h - padY * 2;

  const coords = points.map((pt, i) => ({
    x: padX + (i / Math.max(1, points.length - 1)) * plotW,
    y: padY + (1 - pt.cash / maxCash) * plotH,
    ...pt,
  }));

  const linePath = coords.map((c, i) => `${i === 0 ? 'M' : 'L'} ${c.x.toFixed(1)} ${c.y.toFixed(1)}`).join(' ');
  const areaPath = `${linePath} L ${coords[coords.length - 1].x.toFixed(1)} ${(h - padY).toFixed(1)} L ${coords[0].x.toFixed(1)} ${(h - padY).toFixed(1)} Z`;

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <span className="text-[#6F6F6B]">
          Projected Cash Curve ({horizon}-mo @ ${monthlyBurn.toLocaleString('en-US')}/mo)
        </span>
        <span className="font-mono font-semibold text-[#0A0A0A] tabular-nums">
          {hoveredIdx !== null
            ? `M+${coords[hoveredIdx].month}: $${coords[hoveredIdx].cash.toLocaleString('en-US')}`
            : `Now: $${cashOnHand.toLocaleString('en-US')}`}
        </span>
      </div>
      <svg viewBox={`0 0 ${w} ${h}`} className="w-full h-36 overflow-visible">
        <defs>
          <linearGradient id="runwayGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#0A0A0A" stopOpacity="0.2" />
            <stop offset="100%" stopColor="#0A0A0A" stopOpacity="0.02" />
          </linearGradient>
        </defs>
        {[0.25, 0.5, 0.75, 1].map((frac) => {
          const y = padY + (1 - frac) * plotH;
          return <line key={frac} x1={padX} y1={y} x2={w - padX} y2={y} stroke="rgba(10,10,10,0.12)" strokeDasharray="3 3" />;
        })}
        <path d={areaPath} fill="url(#runwayGrad)" />
        <path d={linePath} fill="none" stroke="#0A0A0A" strokeWidth="2.2" strokeLinecap="round" />
        {coords.map((c, idx) => (
          <g key={c.month} onMouseEnter={() => setHoveredIdx(idx)} onMouseLeave={() => setHoveredIdx(null)}>
            <circle
              cx={c.x}
              cy={c.y}
              r={hoveredIdx === idx ? 4.5 : 2.8}
              fill={hoveredIdx === idx ? '#0A0A0A' : '#404040'}
              className="cursor-pointer transition-all"
            />
            {idx % 3 === 0 && (
              <text x={c.x} y={h - 2} textAnchor="middle" className="fill-[#6F6F6B] text-[9px] font-mono">
                M{c.month}
              </text>
            )}
          </g>
        ))}
      </svg>
    </div>
  );
};

export const TaskDistributionChart: React.FC<{ tasks: Task[]; agents: Agent[] }> = ({ tasks, agents }) => {
  const buckets = [
    { key: 'completed', label: 'Completed', color: 'bg-emerald-700', count: tasks.filter((t) => t.status === 'completed').length },
    { key: 'in_progress', label: 'In Progress', color: 'bg-[#0A0A0A]', count: tasks.filter((t) => t.status === 'in_progress').length },
    { key: 'assigned', label: 'Assigned', color: 'bg-[#6F6F6B]', count: tasks.filter((t) => t.status === 'assigned').length },
    { key: 'blocked', label: 'Blocked', color: 'bg-rose-700', count: tasks.filter((t) => t.status === 'blocked').length },
  ];
  const total = Math.max(1, buckets.reduce((acc, b) => acc + b.count, 0));
  const maxAgentRuns = Math.max(1, ...agents.map((a) => a.total_runs));

  return (
    <div className="space-y-4">
      <div>
        <div className="flex items-center justify-between text-xs mb-2">
          <span className="text-[#6F6F6B]">Task Pipeline Distribution ({tasks.length} total)</span>
        </div>
        <div className="h-2.5 w-full rounded-full bg-[#EAE7E1] overflow-hidden flex">
          {buckets.map((b) =>
            b.count > 0 ? (
              <div
                key={b.key}
                style={{ width: `${(b.count / total) * 100}%` }}
                className={`${b.color} transition-all duration-300`}
                title={`${b.label}: ${b.count}`}
              />
            ) : null,
          )}
        </div>
        <div className="flex flex-wrap gap-3 mt-2.5 text-[11px] text-[#6F6F6B]">
          {buckets.map((b) => (
            <span key={b.key} className="inline-flex items-center gap-1.5">
              <span className={`w-2 h-2 rounded-full ${b.color}`} />
              {b.label}: <span className="text-[#0A0A0A] font-mono font-semibold tabular-nums">{b.count}</span>
            </span>
          ))}
        </div>
      </div>

      <div className="pt-2 border-t border-[rgba(10,10,10,0.12)] space-y-2">
        <div className="text-xs text-[#6F6F6B]">Agent Execution Volume</div>
        {agents.map((a) => (
          <div key={a.key} className="grid grid-cols-12 items-center gap-2 text-[11px]">
            <span className="col-span-3 text-[#0A0A0A] font-medium capitalize truncate">{a.key}</span>
            <div className="col-span-7 h-1.5 rounded-full bg-[#EAE7E1] overflow-hidden">
              <div
                className="h-full rounded-full bg-[#0A0A0A]"
                style={{ width: `${Math.max(a.total_runs > 0 ? 8 : 0, (a.total_runs / maxAgentRuns) * 100)}%` }}
              />
            </div>
            <span className="col-span-2 text-right font-mono text-[#6F6F6B] tabular-nums">{a.total_runs}</span>
          </div>
        ))}
      </div>
    </div>
  );
};
