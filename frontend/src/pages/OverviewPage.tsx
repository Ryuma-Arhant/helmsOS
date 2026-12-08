import React from 'react';
import {
  Activity,
  ArrowUpRight,
  Bot,
  CheckCircle2,
  ClipboardList,
  Clock,
  FileText,
  ShieldAlert,
  ShieldCheck,
  TrendingUp,
} from 'lucide-react';
import { useRunReadinessAudit, useTasks } from '../api/queries';
import type { DashboardSummary } from '../types';
import type { Tab } from '../navigation';
import { StatusBadge } from '../components/StatusBadge';
import { QueryGate } from '../components/QueryGate';
import { formatRunway } from '../format';
import { RunwayProjectionChart, TaskDistributionChart } from '../components/Charts';

interface Props {
  dashboard: DashboardSummary;
  onNavigate: (tab: Tab) => void;
}

export const OverviewPage: React.FC<Props> = ({ dashboard, onNavigate }) => {
  const { workspace, metrics, agents, recent_decisions, recent_activity, pending_approvals, recent_runs } = dashboard;
  const tasksQuery = useTasks();
  const auditMutation = useRunReadinessAudit();
  const audit = auditMutation.data;
  const auditing = auditMutation.isPending;
  const handleAudit = () => auditMutation.mutate();

  return (
    <div className="space-y-6">
      {/* Executive Header */}
      <div className="bg-[#FAF8F5]/90 border border-[rgba(10,10,10,0.14)] rounded-xl p-6 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-5">
        <div className="space-y-2">
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="text-xl font-black uppercase tracking-tight text-[#0A0A0A]">{workspace.name}</h1>
            <StatusBadge value={workspace.stage} />
            <span className="text-[11px] font-mono px-2.5 py-0.5 rounded-full bg-[#EAE7E1] border border-[rgba(10,10,10,0.18)] text-[#0A0A0A]">
              AI: {workspace.ai_provider}
            </span>
          </div>
          <p className="text-sm text-[#0A0A0A]/80 max-w-3xl leading-relaxed">{workspace.mission}</p>
          {workspace.current_objective && (
            <p className="text-xs text-[#6F6F6B]">
              <span className="font-bold text-[#0A0A0A]">Quarterly Objective:</span> {workspace.current_objective}
            </p>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-2.5 shrink-0">
          <button
            onClick={handleAudit}
            disabled={auditing}
            className="inline-flex items-center gap-2 px-4 py-2 text-xs font-bold uppercase tracking-wider rounded-full border border-[rgba(10,10,10,0.2)] bg-[#F5F3EF] text-[#0A0A0A] hover:bg-[#EAE7E1] hover:border-[#0A0A0A] transition disabled:opacity-50"
          >
            <ShieldCheck className="w-4 h-4 text-[#0A0A0A]" />
            {auditing ? 'Auditing...' : 'Run Readiness Audit'}
          </button>
          <button
            onClick={() => onNavigate('ceo-workspace')}
            className="inline-flex items-center gap-2 px-5 py-2 text-xs font-bold uppercase tracking-wider rounded-full bg-[#0A0A0A] text-[#F5F3EF] hover:bg-neutral-800 transition shadow-sm"
          >
            Launch CEO Session
            <ArrowUpRight className="w-4 h-4" />
          </button>
        </div>
      </div>

      {/* KPI Strip */}
      <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-4">
        <MetricCard
          label="Active Agents"
          value={`${metrics.active_agents}/${metrics.total_agents}`}
          sub="Department roster"
          icon={<Bot className="w-4 h-4 text-[#0A0A0A]" />}
          onClick={() => onNavigate('agents')}
        />
        <MetricCard
          label="Active Runs"
          value={String(metrics.running_workflows)}
          sub={`${metrics.total_runs} total sessions`}
          icon={<Activity className="w-4 h-4 text-[#0A0A0A]" />}
          onClick={() => onNavigate('ceo-workspace')}
        />
        <MetricCard
          label="Pending Approvals"
          value={String(metrics.pending_approvals)}
          sub={metrics.pending_approvals > 0 ? 'Requires founder sign-off' : 'Policy queue clear'}
          tone={metrics.pending_approvals > 0 ? 'amber' : undefined}
          icon={<ShieldAlert className="w-4 h-4 text-amber-800" />}
          onClick={() => onNavigate('approvals')}
        />
        <MetricCard
          label="Open Tasks"
          value={String(metrics.open_tasks)}
          sub="Open (assigned, in progress, blocked)"
          icon={<ClipboardList className="w-4 h-4 text-[#6F6F6B]" />}
          onClick={() => onNavigate('tasks')}
        />
        <MetricCard
          label="Completed Tasks"
          value={String(metrics.completed_tasks)}
          sub="Verified outputs"
          icon={<CheckCircle2 className="w-4 h-4 text-emerald-800" />}
          onClick={() => onNavigate('tasks')}
        />
        <MetricCard
          label="Cash Runway"
          value={formatRunway(metrics.runway_months)}
          sub={`$${workspace.monthly_burn.toLocaleString('en-US')}/mo burn`}
          icon={<TrendingUp className="w-4 h-4 text-emerald-800" />}
          onClick={() => onNavigate('memory')}
        />
      </div>

      {/* Interactive Real-Data Charts */}
      <div className="grid lg:grid-cols-2 gap-6">
        <div className="bg-[#FAF8F5]/90 border border-[rgba(10,10,10,0.14)] rounded-xl p-5 min-w-0">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-bold uppercase tracking-wider text-[#0A0A0A]">Cash & Runway Trajectory</h2>
            <span className="text-xs font-mono font-semibold text-emerald-800 tabular-nums">
              ${workspace.cash_on_hand.toLocaleString('en-US')} cash
            </span>
          </div>
          <RunwayProjectionChart
            cashOnHand={workspace.cash_on_hand}
            monthlyBurn={workspace.monthly_burn}
            runwayMonths={metrics.runway_months}
          />
        </div>
        <div className="bg-[#FAF8F5]/90 border border-[rgba(10,10,10,0.14)] rounded-xl p-5 min-w-0">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-bold uppercase tracking-wider text-[#0A0A0A]">
              Operational Throughput & Workload
            </h2>
            <button
              onClick={() => onNavigate('tasks')}
              className="text-xs font-bold uppercase tracking-wider text-[#0A0A0A] underline underline-offset-4 hover:opacity-70"
            >
              Inspect Tasks
            </button>
          </div>
          <QueryGate query={tasksQuery} what="tasks">
            {(tasks) => <TaskDistributionChart tasks={tasks} agents={agents} />}
          </QueryGate>
        </div>
      </div>

      {/* Inline Readiness Report */}
      {audit && (
        <div className="bg-[#FAF8F5]/90 border border-[rgba(10,10,10,0.14)] rounded-xl p-5 space-y-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <ShieldCheck className="w-5 h-5 text-[#0A0A0A]" />
              <h2 className="text-sm font-bold uppercase tracking-wider text-[#0A0A0A]">
                Workspace Readiness & Coherence Audit
              </h2>
              <StatusBadge value={audit.status} />
            </div>
            <span className="text-lg font-black font-mono text-[#0A0A0A] tabular-nums">{audit.score}/100</span>
          </div>
          <div className="grid md:grid-cols-3 gap-4 text-xs">
            <div className="space-y-2 bg-[#EAE7E1]/65 p-3.5 rounded-lg border border-[rgba(10,10,10,0.12)]">
              <div className="font-bold text-rose-800">Critical Issues ({audit.critical_issues.length})</div>
              {audit.critical_issues.length === 0 ? (
                <p className="text-[#6F6F6B]">Zero critical issues detected.</p>
              ) : (
                audit.critical_issues.map((c, i) => (
                  <p key={i} className="text-rose-900">
                    <strong>{c.area}:</strong> {c.detail}
                  </p>
                ))
              )}
            </div>
            <div className="space-y-2 bg-[#EAE7E1]/65 p-3.5 rounded-lg border border-[rgba(10,10,10,0.12)]">
              <div className="font-bold text-amber-800">Warnings ({audit.warnings.length})</div>
              {audit.warnings.length === 0 ? (
                <p className="text-[#6F6F6B]">Zero warnings.</p>
              ) : (
                audit.warnings.map((w, i) => (
                  <p key={i} className="text-amber-900">
                    <strong>{w.area}:</strong> {w.detail}
                  </p>
                ))
              )}
            </div>
            <div className="space-y-2 bg-[#EAE7E1]/65 p-3.5 rounded-lg border border-[rgba(10,10,10,0.12)]">
              <div className="font-bold text-emerald-800">Passed Checks ({audit.passed_checks.length})</div>
              <ul className="space-y-1 text-[#0A0A0A]/85">
                {audit.passed_checks.slice(0, 5).map((p, i) => (
                  <li key={i} className="flex items-start gap-1.5">
                    <CheckCircle2 className="w-3.5 h-3.5 text-emerald-800 mt-0.5 shrink-0" />
                    <span>{p}</span>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </div>
      )}

      {/* Lower Executive Grid */}
      <div className="grid lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-6 min-w-0">
          {/* Key Results & Priorities */}
          <div className="bg-[#FAF8F5]/90 border border-[rgba(10,10,10,0.14)] rounded-xl p-5 space-y-4 min-w-0">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-bold uppercase tracking-wider text-[#0A0A0A]">
                Quarterly Objectives & Key Results
              </h2>
              <button
                onClick={() => onNavigate('memory')}
                className="text-xs font-bold uppercase tracking-wider text-[#0A0A0A] underline underline-offset-4 hover:opacity-70"
              >
                Edit Memory
              </button>
            </div>
            <div className="divide-y divide-[rgba(10,10,10,0.12)]">
              {workspace.key_results.map((kr) => (
                <div key={kr.code} className="py-3 flex items-center justify-between gap-4">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-xs font-bold text-[#0A0A0A]">{kr.code}</span>
                      <span className="text-sm font-semibold text-[#0A0A0A]">{kr.title}</span>
                    </div>
                    <p className="text-xs text-[#6F6F6B] mt-0.5">
                      Current: <span className="text-[#0A0A0A] font-medium">{kr.current}</span> · Target:{' '}
                      <span className="text-[#0A0A0A] font-medium">{kr.target}</span>
                    </p>
                  </div>
                  <StatusBadge value={kr.status} />
                </div>
              ))}
            </div>
            {workspace.priorities.length > 0 && (
              <div className="pt-3 border-t border-[rgba(10,10,10,0.12)]">
                <div className="text-[11px] font-bold uppercase tracking-wider text-[#6F6F6B] mb-2">
                  Strategic Priorities
                </div>
                <ul className="space-y-1.5">
                  {workspace.priorities.map((p, idx) => (
                    <li key={idx} className="text-xs text-[#0A0A0A]/85 flex items-start gap-2">
                      <span className="font-mono font-bold text-[#0A0A0A]">0{idx + 1}</span>
                      <span>{p}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>

          {/* Recent CEO Reports & Decisions */}
          <div className="grid md:grid-cols-2 gap-6">
            <div className="bg-[#FAF8F5]/90 border border-[rgba(10,10,10,0.14)] rounded-xl p-5 space-y-3 min-w-0">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-bold uppercase tracking-wider text-[#0A0A0A]">Recent Decisions</h2>
                <button
                  onClick={() => onNavigate('reports')}
                  className="text-xs font-bold uppercase tracking-wider text-[#0A0A0A] underline underline-offset-4 hover:opacity-70"
                >
                  All Decisions
                </button>
              </div>
              {recent_decisions.length === 0 ? (
                <p className="text-xs text-[#6F6F6B] py-3">No executive decisions recorded yet.</p>
              ) : (
                <div className="space-y-2.5">
                  {recent_decisions.slice(0, 4).map((d) => (
                    <div key={d.id} className="p-3 rounded-lg bg-[#EAE7E1]/65 border border-[rgba(10,10,10,0.12)] space-y-1">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-semibold text-[#0A0A0A] truncate">{d.title}</span>
                        <StatusBadge value={d.decision_type} />
                      </div>
                      <p className="text-[11px] text-[#6F6F6B] line-clamp-2">{d.rationale}</p>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="bg-[#FAF8F5]/90 border border-[rgba(10,10,10,0.14)] rounded-xl p-5 space-y-3 min-w-0">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-bold uppercase tracking-wider text-[#0A0A0A]">Recent CEO Reports</h2>
                <button
                  onClick={() => onNavigate('reports')}
                  className="text-xs font-bold uppercase tracking-wider text-[#0A0A0A] underline underline-offset-4 hover:opacity-70"
                >
                  Reports
                </button>
              </div>
              {recent_runs.length === 0 ? (
                <p className="text-xs text-[#6F6F6B] py-3">No CEO sessions executed yet.</p>
              ) : (
                <div className="space-y-2.5">
                  {recent_runs.slice(0, 4).map((r) => (
                    <button
                      key={r.id}
                      onClick={() => onNavigate('ceo-workspace')}
                      className="w-full min-w-0 overflow-hidden text-left p-3 rounded-lg bg-[#EAE7E1]/65 border border-[rgba(10,10,10,0.12)] hover:border-[#0A0A0A] transition space-y-1"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-mono font-semibold text-[#0A0A0A] flex items-center gap-1.5">
                          <FileText className="w-3.5 h-3.5 text-[#0A0A0A]" />
                          Run #{r.id}
                        </span>
                        <StatusBadge value={r.status} />
                      </div>
                      <p className="text-xs text-[#0A0A0A] truncate">{r.objective}</p>
                      <p className="text-[11px] text-[#6F6F6B] font-mono">
                        {r.provider_used} · {r.duration_ms}ms
                      </p>
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>

        {/* Right Sidebar Feed: Approvals + Activity */}
        <div className="space-y-6 min-w-0">
          <div className="bg-[#FAF8F5]/90 border border-[rgba(10,10,10,0.14)] rounded-xl p-5 space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-bold uppercase tracking-wider text-[#0A0A0A]">Pending Approvals</h2>
              <button
                onClick={() => onNavigate('approvals')}
                className="text-xs font-bold uppercase tracking-wider text-[#0A0A0A] underline underline-offset-4 hover:opacity-70"
              >
                Open Queue
              </button>
            </div>
            {pending_approvals.length === 0 ? (
              <p className="text-xs text-[#6F6F6B] py-2">No pending approvals. Sensitive operations pause here.</p>
            ) : (
              <div className="space-y-2.5">
                {pending_approvals.slice(0, 4).map((app) => (
                  <button
                    key={app.id}
                    onClick={() => onNavigate('approvals')}
                    className="w-full text-left p-3 rounded-lg border border-amber-700/35 bg-amber-500/10 hover:bg-amber-500/20 transition space-y-1"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-bold text-amber-950 truncate">{app.title}</span>
                      <StatusBadge value={app.category} />
                    </div>
                    <p className="text-[11px] text-amber-900 line-clamp-2">{app.description}</p>
                  </button>
                ))}
              </div>
            )}
          </div>

          <div className="bg-[#FAF8F5]/90 border border-[rgba(10,10,10,0.14)] rounded-xl p-5 space-y-3">
            <h2 className="text-sm font-bold uppercase tracking-wider text-[#0A0A0A]">Execution Activity Log</h2>
            {recent_activity.length === 0 ? (
              <p className="text-xs text-[#6F6F6B]">No execution events yet.</p>
            ) : (
              <div className="space-y-2.5 max-h-72 overflow-y-auto pr-1">
                {recent_activity.slice(0, 10).map((act) => (
                  <div key={act.id} className="text-xs border-l-2 border-[#0A0A0A]/30 pl-3 py-0.5">
                    <div className="text-[#0A0A0A] leading-snug">{act.summary}</div>
                    <div className="text-[11px] text-[#6F6F6B] flex items-center gap-1.5 mt-0.5 font-mono">
                      <Clock className="w-3 h-3" />
                      <span>{act.actor}</span>
                      <span>·</span>
                      <span>{new Date(act.created_at).toLocaleTimeString()}</span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};

const MetricCard: React.FC<{
  label: string;
  value: string;
  sub?: string;
  tone?: 'amber';
  icon: React.ReactNode;
  onClick?: () => void;
}> = ({ label, value, sub, tone, icon, onClick }) => (
  <button
    onClick={onClick}
    className={`text-left rounded-xl p-4 border transition hover:border-[#0A0A0A] ${
      tone === 'amber'
        ? 'bg-amber-500/10 border-amber-700/35 hover:border-amber-800'
        : 'bg-[#FAF8F5]/90 border-[rgba(10,10,10,0.14)]'
    }`}
  >
    <div className="flex items-center justify-between text-[11px] uppercase tracking-wider text-[#6F6F6B] font-bold">
      <span>{label}</span>
      {icon}
    </div>
    <div className="mt-2 text-2xl font-black text-[#0A0A0A] tracking-tight tabular-nums">{value}</div>
    {sub && <div className="mt-0.5 text-[11px] text-[#6F6F6B] truncate">{sub}</div>}
  </button>
);
