import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Cpu,
  FileText,
  GitBranch,
  Play,
  RefreshCw,
  RotateCcw,
  ShieldAlert,
  Square,
  Wrench,
} from 'lucide-react';
import { useCancelRun, useRetryRunWithFallback, useRun, useRuns, useStartRun, useWorkflows } from '../api/queries';
import type { Tab } from '../navigation';
import type { Agent, CEORun, RunMode } from '../types';
import { StatusBadge } from '../components/StatusBadge';
import { ConfirmModal } from '../components/ConfirmModal';
import { useRunStream } from '../runs/useRunStream';
import { classifyRunFailure } from '../runs/runStream';

interface Props {
  agents: Agent[];
  onNavigate: (tab: Tab) => void;
}

const RUN_MODES: ReadonlyArray<{ value: RunMode; label: string }> = [
  { value: 'objective', label: 'Business Objective' },
  { value: 'question', label: 'Strategic Question' },
  { value: 'strategic_analysis', label: 'Strategic Analysis' },
  { value: 'workflow', label: 'Structured Workflow' },
];

const PHASE_LABEL = {
  idle: 'Stream closed',
  connecting: 'Connecting…',
  streaming: 'Live',
  completed: 'Completed',
  failed: 'Failed',
  cancelled: 'Cancelled',
} as const;

export const CeoWorkspacePage: React.FC<Props> = ({ agents, onNavigate }) => {
  const [objective, setObjective] = useState('');
  const [mode, setMode] = useState<RunMode>('objective');
  const [workflowChoice, setWorkflowChoice] = useState<string | null>(null);
  const [selectedAgents, setSelectedAgents] = useState<string[]>([]);
  const [cancelConfirmOpen, setCancelConfirmOpen] = useState(false);
  const [activeRunId, setActiveRunId] = useState<number | null>(null);
  const [streamRunId, setStreamRunId] = useState<number | null>(null);

  const runsQuery = useRuns();
  const workflowsQuery = useWorkflows();
  const runs = runsQuery.data ?? [];
  const workflows = workflowsQuery.data ?? [];
  const workflowName = workflowChoice ?? workflows[0]?.key ?? '';
  const runQuery = useRun(activeRunId);
  const activeRun: CEORun | null = runQuery.data ?? runs.find((r) => r.id === activeRunId) ?? null;

  const startRun = useStartRun();
  const cancelRun = useCancelRun();
  const retryRun = useRetryRunWithFallback();
  const stream = useRunStream(streamRunId);
  const liveEvents = stream.state.events;

  const selectRun = (run: CEORun) => {
    setActiveRunId(run.id);
    setStreamRunId(run.status === 'running' ? run.id : null);
  };

  // First load: show the latest session, attaching to its stream if it is still running.
  useEffect(() => {
    if (activeRunId === null && runs.length > 0) selectRun(runs[0]);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [runs]);

  const toggleAgent = (key: string) => {
    setSelectedAgents((prev) => (prev.includes(key) ? prev.filter((k) => k !== key) : [...prev, key]));
  };

  const handleStart = (e: React.FormEvent) => {
    e.preventDefault();
    if (!objective.trim() || !workflowName) return;
    startRun.mutate(
      {
        objective: objective.trim(),
        mode,
        workflow_name: workflowName,
        target_agents: selectedAgents.length > 0 ? selectedAgents : null,
      },
      {
        onSuccess: (created) => {
          setObjective('');
          selectRun(created);
        },
      },
    );
  };

  const handleCancelRun = () => {
    if (!activeRun) return;
    cancelRun.mutate(activeRun.id, {
      onSuccess: () => {
        if (stream.state.runId === activeRun.id) stream.cancel();
        setCancelConfirmOpen(false);
      },
      onError: () => setCancelConfirmOpen(false),
    });
  };

  const handleRetryFallback = () => {
    if (!activeRun) return;
    retryRun.mutate(activeRun.id, { onSuccess: (rerun) => selectRun(rerun) });
  };

  const failure = activeRun?.status === 'failed' ? classifyRunFailure(activeRun) : null;
  const retryingFallback = retryRun.isPending;
  const submitting = startRun.isPending;

  return (
    <div className="space-y-6">
      {/* Executive Command Input */}
      <form onSubmit={handleStart} className="bg-[#FAF8F5]/90 border border-[rgba(10,10,10,0.14)] rounded-xl p-6 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <div>
            <h1 className="text-lg font-black uppercase tracking-tight text-[#0A0A0A]">CEO Workspace</h1>
            <p className="text-xs text-[#6F6F6B]">
              Direct the central CEO Agent. Plans are created from live company memory, delegated to specialist agents,
              verified independently, and gated on sensitive actions.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={mode}
              onChange={(e) => setMode(RUN_MODES.find((m) => m.value === e.target.value)?.value ?? mode)}
              className="text-xs border border-[rgba(10,10,10,0.2)] rounded-lg px-2.5 py-1.5 bg-[#F5F3EF] text-[#0A0A0A]"
            >
              {RUN_MODES.map((m) => (
                <option key={m.value} value={m.value}>
                  {m.label}
                </option>
              ))}
            </select>
            <select
              value={workflowName}
              onChange={(e) => setWorkflowChoice(e.target.value)}
              disabled={workflows.length === 0}
              title={workflows.find((w) => w.key === workflowName)?.description}
              className="text-xs border border-[rgba(10,10,10,0.2)] rounded-lg px-2.5 py-1.5 bg-[#F5F3EF] text-[#0A0A0A]"
            >
              {workflows.length === 0 && (
                <option value="">{workflowsQuery.isError ? 'Workflows unavailable' : 'Loading workflows…'}</option>
              )}
              {workflows.map((w) => (
                <option key={w.key} value={w.key}>
                  {w.label}
                </option>
              ))}
            </select>
          </div>
        </div>

        <textarea
          rows={3}
          value={objective}
          onChange={(e) => setObjective(e.target.value)}
          placeholder="Describe your business objective, strategic question, or workflow goal..."
          className="w-full rounded-lg border border-[rgba(10,10,10,0.2)] bg-[#F5F3EF] px-3.5 py-2.5 text-sm text-[#0A0A0A] placeholder:text-[#6F6F6B] focus:outline-none focus:ring-2 focus:ring-[#0A0A0A]/20 focus:border-[#0A0A0A]"
        />

        <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs text-[#6F6F6B] font-bold uppercase tracking-wider">Target Specialists:</span>
            {agents
              .filter((a) => a.key !== 'ceo')
              .map((ag) => {
                const active = selectedAgents.includes(ag.key);
                return (
                  <button
                    type="button"
                    key={ag.key}
                    onClick={() => toggleAgent(ag.key)}
                    className={`px-3 py-1 rounded-full text-xs font-semibold border transition ${
                      active
                        ? 'bg-[#0A0A0A] text-[#F5F3EF] border-[#0A0A0A]'
                        : 'bg-[#EAE7E1]/70 text-[#0A0A0A] border-[rgba(10,10,10,0.18)] hover:border-[#0A0A0A]'
                    }`}
                  >
                    {ag.name.replace(' Agent', '')}
                    {ag.status === 'dormant' ? ' (dormant)' : ''}
                  </button>
                );
              })}
          </div>

          <button
            type="submit"
            disabled={submitting || !objective.trim() || !workflowName}
            className="inline-flex items-center justify-center gap-2 px-5 py-2 rounded-full bg-[#0A0A0A] text-[#F5F3EF] text-xs font-bold uppercase tracking-wider hover:bg-neutral-800 transition disabled:opacity-50"
          >
            <Play className="w-3.5 h-3.5" />
            {submitting ? 'Dispatching...' : 'Execute CEO Workflow'}
          </button>
        </div>

        {workflowsQuery.isError && (
          <div role="alert" className="text-xs text-rose-900 bg-rose-500/10 border border-rose-700/35 rounded-lg p-3">
            Could not load workflows: {workflowsQuery.error.message}
          </div>
        )}
      </form>

      {/* Real-Time SSE Orchestration Console */}
      {liveEvents.length > 0 && (
        <div className="bg-[#0A0A0A] text-[#F5F3EF] border border-[#0A0A0A] rounded-xl p-4 space-y-2.5">
          <div className="flex items-center justify-between">
            <div className="text-xs font-bold uppercase tracking-wider text-[#F5F3EF] flex items-center gap-2">
              <Cpu className={`w-3.5 h-3.5 text-[#F5F3EF] ${stream.state.phase === 'streaming' ? 'animate-pulse' : ''}`} />
              Run #{stream.state.runId} Execution Stream · {PHASE_LABEL[stream.state.phase]}
            </div>
            {stream.state.phase === 'idle' && activeRun?.status === 'running' && (
              <button
                onClick={stream.reconnect}
                className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border border-[#F5F3EF]/30 text-xs hover:bg-[#F5F3EF]/10"
              >
                <RefreshCw className="w-3 h-3" /> Reconnect
              </button>
            )}
            {activeRun?.status === 'running' && activeRun.id === stream.state.runId && (
              <button
                onClick={() => setCancelConfirmOpen(true)}
                className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-rose-600/20 text-rose-200 border border-rose-400/40 text-xs hover:bg-rose-600/35"
              >
                <Square className="w-3 h-3" /> Cancel Workflow
              </button>
            )}
          </div>
          <div className="space-y-1 max-h-48 overflow-y-auto font-mono text-[11px]">
            {liveEvents.map((ev) => (
              <div key={`${ev.type}-${ev.timestamp}`} className="flex items-start gap-2.5 text-[#F5F3EF]/85">
                <span className="text-[#F5F3EF]/50 shrink-0">{new Date(ev.timestamp).toLocaleTimeString()}</span>
                <span className="text-emerald-300 shrink-0">[{ev.type}]</span>
                <span className="text-[#F5F3EF]/90 break-all">{JSON.stringify(ev.data)}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Session List + Run Inspector */}
      <div className="grid lg:grid-cols-4 gap-6">
        <div className="bg-[#FAF8F5]/90 border border-[rgba(10,10,10,0.14)] rounded-xl p-4 space-y-2.5 h-fit">
          <div className="flex items-center justify-between">
            <h2 className="text-xs font-bold uppercase tracking-wider text-[#6F6F6B]">CEO Sessions</h2>
            <span className="text-[11px] font-mono text-[#6F6F6B]">{runs.length}</span>
          </div>
          {runs.length === 0 ? (
            <p className="text-xs text-[#6F6F6B] py-3">No CEO runs recorded yet.</p>
          ) : (
            <div className="space-y-2">
              {runs.map((r) => (
                <button
                  key={r.id}
                  onClick={() => selectRun(r)}
                  className={`w-full text-left p-3 rounded-lg border text-xs transition ${
                    activeRun?.id === r.id
                      ? 'border-[#0A0A0A] bg-[#EAE7E1]'
                      : 'border-[rgba(10,10,10,0.12)] bg-[#F5F3EF] hover:border-[#0A0A0A]/50'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono font-bold text-[#0A0A0A]">Run #{r.id}</span>
                    <StatusBadge value={r.status} />
                  </div>
                  <p className="text-[#0A0A0A] mt-1.5 line-clamp-2 font-medium">{r.objective}</p>
                  <div className="flex items-center justify-between text-[11px] text-[#6F6F6B] mt-1.5 font-mono">
                    <span>{r.provider_used}</span>
                    <span>{r.duration_ms}ms</span>
                  </div>
                </button>
              ))}
            </div>
          )}
        </div>

        <div className="lg:col-span-3 space-y-6">
          {!activeRun ? (
            <div className="bg-[#FAF8F5]/90 border border-[rgba(10,10,10,0.14)] rounded-xl p-12 text-center text-sm text-[#6F6F6B]">
              Submit an objective above to orchestrate a live CEO session.
            </div>
          ) : (
            <>
              {/* Provider Error Banner (No Silent Fallback!) */}
              {failure && (
                <div role="alert" className="bg-rose-500/10 border border-rose-700/35 rounded-xl p-5 space-y-3">
                  <div className="flex items-start gap-2.5">
                    <AlertTriangle className="w-5 h-5 text-rose-800 mt-0.5 shrink-0" />
                    <div>
                      <div className="text-sm font-bold text-rose-950">
                        {failure.kind === 'provider'
                          ? `AI provider error (${activeRun.provider_used} · ${failure.errorType.replace(/_/g, ' ')})`
                          : 'CEO session failed'}
                      </div>
                      <p className="text-xs text-rose-900 mt-1 font-mono break-all">{failure.message}</p>
                    </div>
                  </div>
                  {failure.kind === 'provider' && (
                    <div className="flex flex-wrap items-center gap-2.5 pt-1">
                      <button
                        onClick={() => onNavigate('settings')}
                        className="px-3.5 py-1.5 rounded-full border border-rose-800/40 text-xs font-bold text-rose-950 hover:bg-rose-500/20"
                      >
                        Inspect AI Provider Settings
                      </button>
                      {activeRun.fallback_available && (
                        <button
                          onClick={handleRetryFallback}
                          disabled={retryingFallback}
                          className="inline-flex items-center gap-1.5 px-4 py-1.5 rounded-full bg-[#0A0A0A] text-xs font-bold text-[#F5F3EF] hover:bg-neutral-800 disabled:opacity-50"
                        >
                          <RotateCcw className="w-3.5 h-3.5" />
                          {retryingFallback ? 'Starting local engine...' : 'Retry with local engine'}
                        </button>
                      )}
                    </div>
                  )}
                </div>
              )}

              {/* Consolidated Response */}
              <div className="bg-[#FAF8F5]/90 border border-[rgba(10,10,10,0.14)] rounded-xl p-6 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[rgba(10,10,10,0.12)] pb-4">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <h2 className="text-base font-black uppercase tracking-tight text-[#0A0A0A]">
                        Session #{activeRun.id}
                      </h2>
                      <StatusBadge value={activeRun.status} />
                      <StatusBadge value={activeRun.execution_mode} />
                      <span className="text-[11px] font-mono text-[#0A0A0A] bg-[#EAE7E1] border border-[rgba(10,10,10,0.16)] px-2.5 py-0.5 rounded-full">
                        {activeRun.provider_used} · {activeRun.model_used}
                      </span>
                    </div>
                    <p className="text-xs text-[#6F6F6B] mt-1">
                      Duration: {activeRun.duration_ms}ms · Tokens:{' '}
                      {(activeRun.token_usage?.input || 0) + (activeRun.token_usage?.output || 0)} · Artifact:{' '}
                      <span className="font-mono text-[#0A0A0A]">{activeRun.artifact_path || 'N/A'}</span>
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    {activeRun.status === 'running' && (
                      <button
                        onClick={() => setCancelConfirmOpen(true)}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-rose-500/10 text-rose-900 text-xs font-bold border border-rose-700/35 hover:bg-rose-500/20"
                      >
                        <Square className="w-3.5 h-3.5" />
                        Cancel Run
                      </button>
                    )}
                    {activeRun.status === 'awaiting_approval' && (
                      <button
                        onClick={() => onNavigate('approvals')}
                        className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full bg-amber-500/20 text-amber-950 text-xs font-bold border border-amber-700/40 hover:bg-amber-500/30"
                      >
                        <ShieldAlert className="w-3.5 h-3.5" />
                        Review Queued Approvals
                      </button>
                    )}
                  </div>
                </div>

                <div className="text-sm text-[#0A0A0A]/90 whitespace-pre-wrap leading-relaxed">
                  {activeRun.consolidated_response ||
                    (activeRun.status === 'running'
                      ? 'Orchestrating specialists and verifying tool execution...'
                      : 'No executive summary produced.')}
                </div>
              </div>

              {/* Execution Plan & Specialist Delegations */}
              <div className="bg-[#FAF8F5]/90 border border-[rgba(10,10,10,0.14)] rounded-xl p-6 space-y-4">
                <div className="flex items-center gap-2">
                  <GitBranch className="w-4 h-4 text-[#0A0A0A]" />
                  <h3 className="text-sm font-bold uppercase tracking-wider text-[#0A0A0A]">
                    Execution Plan & Specialist Delegations
                  </h3>
                </div>
                {activeRun.execution_plan?.rationale && (
                  <p className="text-xs text-[#0A0A0A]/85 bg-[#EAE7E1]/65 p-3.5 rounded-lg border border-[rgba(10,10,10,0.12)]">
                    <strong className="text-[#0A0A0A]">CEO Plan Rationale:</strong> {activeRun.execution_plan.rationale}
                  </p>
                )}

                <div className="space-y-3">
                  {activeRun.executions.map((ex) => (
                    <div
                      key={ex.id}
                      className="border border-[rgba(10,10,10,0.14)] bg-[#F5F3EF] rounded-lg p-4 space-y-2.5"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-xs font-mono text-[#6F6F6B]">Step {ex.step_index}</span>
                          <span className="text-sm font-bold text-[#0A0A0A] capitalize">{ex.agent_key} Agent</span>
                          <StatusBadge value={ex.status} />
                          {ex.verified ? (
                            <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-emerald-900 bg-emerald-950/10 border border-emerald-800/30 px-2 py-0.5 rounded-full">
                              <CheckCircle2 className="w-3 h-3" /> Verified
                            </span>
                          ) : (
                            <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-rose-900 bg-rose-500/10 border border-rose-700/35 px-2 py-0.5 rounded-full">
                              Unverified
                            </span>
                          )}
                        </div>
                        <span className="text-xs font-mono text-[#6F6F6B]">{ex.duration_ms}ms</span>
                      </div>

                      <p className="text-xs text-[#0A0A0A]/85">{ex.error_message || ex.output_summary}</p>

                      {ex.tool_calls && ex.tool_calls.length > 0 && (
                        <div className="bg-[#EAE7E1]/70 border border-[rgba(10,10,10,0.12)] rounded-md p-2.5 space-y-1">
                          <div className="text-[10px] font-bold text-[#6F6F6B] uppercase tracking-wider flex items-center gap-1.5">
                            <Wrench className="w-3 h-3 text-[#0A0A0A]" /> Executed Tools
                          </div>
                          {ex.tool_calls.map((tc, idx) => (
                            <div key={idx} className="text-[11px] font-mono text-[#0A0A0A] flex items-center gap-2">
                              <span className={tc.ok ? 'text-emerald-800 font-bold' : 'text-rose-800 font-bold'}>
                                {tc.ok ? 'OK' : 'ERR'}
                              </span>
                              <span className="font-semibold text-[#0A0A0A]">{tc.tool}</span>
                              <span className="text-[#6F6F6B] truncate">{JSON.stringify(tc.output)}</span>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              </div>

              {/* Signals vs Noise + Assumption Stress Test */}
              <div className="grid md:grid-cols-2 gap-6">
                <div className="bg-[#FAF8F5]/90 border border-[rgba(10,10,10,0.14)] rounded-xl p-5 space-y-3">
                  <h3 className="text-sm font-bold uppercase tracking-wider text-[#0A0A0A]">
                    Signals vs. Noise Validation
                  </h3>
                  <div className="space-y-2">
                    {(activeRun.signals || []).map((s, i) => (
                      <div
                        key={i}
                        className="p-3 rounded-lg border border-[rgba(10,10,10,0.12)] bg-[#EAE7E1]/65 text-xs space-y-1"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-[#0A0A0A]">{s.input}</span>
                          <StatusBadge value={s.label} />
                        </div>
                        <p className="text-[#6F6F6B]">{s.rationale}</p>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="bg-[#FAF8F5]/90 border border-[rgba(10,10,10,0.14)] rounded-xl p-5 space-y-3">
                  <h3 className="text-sm font-bold uppercase tracking-wider text-[#0A0A0A]">
                    Assumption Stress-Test & Time Horizons
                  </h3>
                  {activeRun.assumption_stress_test?.assumption && (
                    <div className="text-xs space-y-1.5 bg-[#EAE7E1]/65 p-3.5 rounded-lg border border-[rgba(10,10,10,0.12)] text-[#0A0A0A]/85">
                      <div>
                        <strong className="text-[#0A0A0A]">Assumption:</strong>{' '}
                        {activeRun.assumption_stress_test.assumption}
                      </div>
                      <div>
                        <strong className="text-[#0A0A0A]">Disproving Evidence:</strong>{' '}
                        {activeRun.assumption_stress_test.disproving_evidence}
                      </div>
                      <div>
                        <strong className="text-[#0A0A0A]">Findings:</strong> {activeRun.assumption_stress_test.findings}
                      </div>
                    </div>
                  )}
                  {activeRun.time_horizon?.immediate && (
                    <div className="text-xs space-y-1.5 pt-1 text-[#0A0A0A]/85">
                      <div>
                        <strong className="text-[#0A0A0A]">Immediate:</strong> {activeRun.time_horizon.immediate}
                      </div>
                      <div>
                        <strong className="text-[#0A0A0A]">Medium (3–12m):</strong> {activeRun.time_horizon.medium}
                      </div>
                      <div>
                        <strong className="text-[#0A0A0A]">Long (2–5y):</strong> {activeRun.time_horizon.long}
                      </div>
                    </div>
                  )}
                </div>
              </div>

              {activeRun.conflict_resolutions && activeRun.conflict_resolutions.length > 0 && (
                <div className="bg-[#FAF8F5]/90 border border-[rgba(10,10,10,0.14)] rounded-xl p-5 space-y-2.5">
                  <h3 className="text-sm font-bold uppercase tracking-wider text-[#0A0A0A]">
                    Cross-Department Conflict Resolutions
                  </h3>
                  {activeRun.conflict_resolutions.map((c, i) => (
                    <div
                      key={i}
                      className="text-xs p-3 rounded-lg bg-[#EAE7E1]/65 border border-[rgba(10,10,10,0.12)]"
                    >
                      <div className="font-bold text-[#0A0A0A]">{c.conflict}</div>
                      <div className="text-[#6F6F6B] mt-1">
                        {c.resolution} (Stance: {c.winner})
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {activeRun.artifact_path && (
                <div className="flex items-center justify-between bg-[#EAE7E1]/80 border border-[rgba(10,10,10,0.14)] rounded-lg px-4 py-2.5 text-xs text-[#0A0A0A]">
                  <span className="flex items-center gap-2">
                    <FileText className="w-4 h-4 text-[#0A0A0A]" />
                    Vault Artifact: <code className="font-mono font-semibold">{activeRun.artifact_path}</code>
                  </span>
                  <button
                    onClick={() => onNavigate('reports')}
                    className="font-bold uppercase tracking-wider underline underline-offset-4 hover:opacity-70"
                  >
                    Open in Reports & Vault
                  </button>
                </div>
              )}
            </>
          )}
        </div>
      </div>

      <ConfirmModal
        open={cancelConfirmOpen}
        title="Cancel Running CEO Workflow?"
        description="This stops subsequent specialist delegations for the active session. Already completed steps remain recorded."
        confirmLabel="Cancel Workflow"
        tone="warning"
        busy={cancelRun.isPending}
        onConfirm={handleCancelRun}
        onCancel={() => setCancelConfirmOpen(false)}
      />
    </div>
  );
};
