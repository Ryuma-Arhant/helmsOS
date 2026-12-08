import React, { useState } from 'react';
import { Bot, CheckCircle2, KeyRound, Play, Save, Shield, Terminal } from 'lucide-react';
import { useAgent, useProviders, useUpdateAgent } from '../api/queries';
import type { Agent, ProviderInfo } from '../types';
import { StatusBadge } from '../components/StatusBadge';
import { QueryGate } from '../components/QueryGate';
import { useNotify } from '../components/Notices';

interface Props {
  agents: Agent[];
}

export const AgentsPage: React.FC<Props> = ({ agents }) => {
  const [selectedKey, setSelectedKey] = useState<string>(agents[0]?.key ?? 'ceo');
  const detailQuery = useAgent(selectedKey);
  const providersQuery = useProviders();
  const updateAgent = useUpdateAgent();

  const handleToggleDormant = (ag: Agent) => {
    updateAgent.mutate({ key: ag.key, payload: { status: ag.status === 'dormant' ? 'active' : 'dormant' } });
  };

  const activeAgent = agents.find((a) => a.key === selectedKey) ?? detailQuery.data?.agent;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-lg font-black uppercase tracking-tight text-[#0A0A0A]">Agent Management</h1>
        <p className="text-xs text-[#6F6F6B]">
          Inspect responsibilities, permissions, assignments, provider overrides, and verified execution history for all 6 startup agents.
        </p>
      </div>

      {/* 6-Agent Selector Strip */}
      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
        {agents.map((ag) => {
          const selected = selectedKey === ag.key;
          return (
            <button
              key={ag.key}
              onClick={() => setSelectedKey(ag.key)}
              className={`text-left p-3.5 rounded-xl border transition ${
                selected
                  ? 'bg-[#0A0A0A] border-[#0A0A0A] text-[#F5F3EF] shadow-md'
                  : 'bg-[#FAF8F5]/90 border-[rgba(10,10,10,0.14)] text-[#0A0A0A] hover:border-[#0A0A0A]'
              }`}
            >
              <div className="flex items-center justify-between gap-1">
                <Bot className={`w-4 h-4 ${selected ? 'text-[#F5F3EF]' : 'text-[#6F6F6B]'}`} />
                <StatusBadge
                  value={ag.status}
                  className={selected ? '!bg-[#F5F3EF]/15 !text-[#F5F3EF] !border-[#F5F3EF]/30' : ''}
                />
              </div>
              <div className={`mt-2.5 font-bold text-sm ${selected ? 'text-[#F5F3EF]' : 'text-[#0A0A0A]'}`}>
                {ag.name}
              </div>
              <div className={`text-[11px] font-mono mt-0.5 ${selected ? 'text-[#F5F3EF]/75' : 'text-[#6F6F6B]'}`}>
                {ag.total_runs} runs · {ag.preferred_provider || 'workspace default'}
              </div>
            </button>
          );
        })}
      </div>

      {activeAgent && (
        <div className="grid lg:grid-cols-3 gap-6">
          {/* Profile, Safe Config Editor & Permissions */}
          <div className="bg-[#FAF8F5]/90 border border-[rgba(10,10,10,0.14)] rounded-xl p-5 space-y-5">
            <div className="flex items-start justify-between gap-2">
              <div>
                <h2 className="text-base font-black uppercase tracking-tight text-[#0A0A0A]">{activeAgent.name}</h2>
                <p className="text-xs text-[#6F6F6B]">{activeAgent.role}</p>
              </div>
              <StatusBadge value={activeAgent.status} />
            </div>

            {activeAgent.key !== 'ceo' && (
              <button
                onClick={() => handleToggleDormant(activeAgent)}
                disabled={updateAgent.isPending}
                className="w-full py-2 px-3 rounded-full border border-[rgba(10,10,10,0.2)] bg-[#EAE7E1]/70 text-xs font-bold uppercase tracking-wider text-[#0A0A0A] hover:bg-[#EAE7E1] hover:border-[#0A0A0A] flex items-center justify-center gap-1.5 transition"
              >
                <Play className="w-3.5 h-3.5 text-[#0A0A0A]" />
                {activeAgent.status === 'dormant' ? 'Activate Specialist Agent' : 'Set Specialist Dormant'}
              </button>
            )}

            <div className="space-y-1.5">
              <div className="text-xs font-bold uppercase tracking-wider text-[#0A0A0A]">Current Assignment</div>
              <p className="text-xs text-[#0A0A0A]/80 bg-[#EAE7E1]/65 p-3 rounded-lg border border-[rgba(10,10,10,0.12)]">
                {activeAgent.current_assignment || 'Idle — ready for CEO delegation'}
              </p>
            </div>

            {/* Safe Configuration Form: keyed so a refetch never resets unsaved edits */}
            <AgentConfigForm key={activeAgent.key} agent={activeAgent} providers={providersQuery.data ?? []} />

            <div className="space-y-2 pt-2 border-t border-[rgba(10,10,10,0.12)]">
              <div className="text-xs font-bold uppercase tracking-wider text-[#0A0A0A] flex items-center gap-1.5">
                <Shield className="w-3.5 h-3.5 text-[#0A0A0A]" /> Responsibilities
              </div>
              <ul className="space-y-1 text-xs text-[#6F6F6B]">
                {activeAgent.responsibilities.map((r, i) => (
                  <li key={i} className="flex items-start gap-1.5">
                    <span className="text-[#0A0A0A]">•</span>
                    <span>{r}</span>
                  </li>
                ))}
              </ul>
            </div>

            <div className="space-y-2">
              <div className="text-xs font-bold uppercase tracking-wider text-[#0A0A0A] flex items-center gap-1.5">
                <KeyRound className="w-3.5 h-3.5 text-[#0A0A0A]" /> Backend Policy Permissions
              </div>
              <div className="flex flex-wrap gap-1.5">
                {activeAgent.permissions.map((p) => (
                  <span
                    key={p}
                    className="text-[11px] font-mono bg-[#EAE7E1] text-[#0A0A0A] px-2 py-0.5 rounded border border-[rgba(10,10,10,0.16)]"
                  >
                    {p}
                  </span>
                ))}
              </div>
            </div>
          </div>

          {/* Executions & Assigned Tasks */}
          <div className="lg:col-span-2">
            <QueryGate query={detailQuery} what={`${activeAgent.name} history`}>
              {(detail) => (
          <div className="space-y-6">
            <div className="bg-[#FAF8F5]/90 border border-[rgba(10,10,10,0.14)] rounded-xl p-5 space-y-3">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-bold uppercase tracking-wider text-[#0A0A0A] flex items-center gap-2">
                  <Terminal className="w-4 h-4 text-[#0A0A0A]" />
                  Recent Outputs & Execution History
                </h3>
                {detailQuery.isFetching && <span className="text-xs text-[#6F6F6B]">Refreshing...</span>}
              </div>

              {detail.executions.length === 0 ? (
                <p className="text-xs text-[#6F6F6B] py-4">
                  No execution history yet for {activeAgent.name}. Run a CEO workflow to delegate tasks.
                </p>
              ) : (
                <div className="space-y-3">
                  {detail.executions.map((ex) => (
                    <div
                      key={ex.id}
                      className="border border-[rgba(10,10,10,0.12)] bg-[#EAE7E1]/55 rounded-lg p-3.5 space-y-2 text-xs"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <span className="font-mono font-bold text-[#0A0A0A]">Exec #{ex.id}</span>
                          {ex.ceo_run_id && <span className="text-[#6F6F6B] font-mono">Run #{ex.ceo_run_id}</span>}
                          <StatusBadge value={ex.status} />
                          {ex.verified && (
                            <span className="inline-flex items-center gap-1 text-emerald-900 bg-emerald-950/10 border border-emerald-800/30 px-2 py-0.5 rounded-full font-semibold">
                              <CheckCircle2 className="w-3 h-3" /> Verified
                            </span>
                          )}
                        </div>
                        <span className="text-[#6F6F6B] font-mono">{new Date(ex.created_at).toLocaleString()}</span>
                      </div>
                      <p className="text-[#0A0A0A] font-medium">{ex.error_message || ex.output_summary}</p>
                      {ex.structured_output?.findings && (
                        <ul className="space-y-0.5 text-[#6F6F6B] pl-4 list-disc">
                          {ex.structured_output.findings.map((f, idx) => (
                            <li key={idx}>{f}</li>
                          ))}
                        </ul>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="bg-[#FAF8F5]/90 border border-[rgba(10,10,10,0.14)] rounded-xl p-5 space-y-3">
              <h3 className="text-sm font-bold uppercase tracking-wider text-[#0A0A0A]">
                Assigned Tasks ({detail.tasks.length})
              </h3>
              {detail.tasks.length === 0 ? (
                <p className="text-xs text-[#6F6F6B] py-2">No tasks assigned to {activeAgent.name}.</p>
              ) : (
                <div className="divide-y divide-[rgba(10,10,10,0.12)]">
                  {detail.tasks.map((t) => (
                    <div key={t.id} className="py-2.5 flex items-center justify-between gap-3 text-xs">
                      <div>
                        <span className="font-mono font-bold text-[#0A0A0A] mr-2">{t.code}</span>
                        <span className="font-medium text-[#0A0A0A]">{t.title}</span>
                      </div>
                      <div className="flex items-center gap-2 shrink-0">
                        <StatusBadge value={t.priority} />
                        <StatusBadge value={t.status} />
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
              )}
            </QueryGate>
          </div>
        </div>
      )}
    </div>
  );
};

type AgentDraft = Pick<Agent, 'role' | 'description' | 'preferred_provider' | 'preferred_model'>;

const draftFrom = (agent: Agent): AgentDraft => ({
  role: agent.role,
  description: agent.description,
  preferred_provider: agent.preferred_provider || '',
  preferred_model: agent.preferred_model || '',
});

/** Draft starts from the agent on mount (the parent keys it by agent) and after a successful save only. */
const AgentConfigForm: React.FC<{ agent: Agent; providers: ProviderInfo[] }> = ({ agent, providers }) => {
  const [draft, setDraft] = useState(() => draftFrom(agent));
  const updateAgent = useUpdateAgent();
  const notify = useNotify();

  const handleSave = (e: React.FormEvent) => {
    e.preventDefault();
    updateAgent.mutate(
      { key: agent.key, payload: draft },
      {
        onSuccess: (saved) => {
          setDraft(draftFrom(saved));
          notify.success(`Saved ${saved.name} configuration.`);
        },
      },
    );
  };

  return (
    <form onSubmit={handleSave} className="space-y-3 pt-2 border-t border-[rgba(10,10,10,0.12)] text-xs">
      <div className="text-xs font-bold uppercase tracking-wider text-[#0A0A0A]">Safe Agent Configuration</div>
      <div>
        <label className="block text-[#6F6F6B] mb-1">Role Title</label>
        <input
          value={draft.role}
          onChange={(e) => setDraft({ ...draft, role: e.target.value })}
          className="w-full rounded-lg border border-[rgba(10,10,10,0.2)] bg-[#F5F3EF] px-2.5 py-1.5 text-[#0A0A0A]"
        />
      </div>
      <div>
        <label className="block text-[#6F6F6B] mb-1">Description</label>
        <textarea
          rows={2}
          value={draft.description}
          onChange={(e) => setDraft({ ...draft, description: e.target.value })}
          className="w-full rounded-lg border border-[rgba(10,10,10,0.2)] bg-[#F5F3EF] px-2.5 py-1.5 text-[#0A0A0A]"
        />
      </div>
      <div className="grid grid-cols-2 gap-2">
        <div>
          <label className="block text-[#6F6F6B] mb-1">Provider Override</label>
          <select
            value={draft.preferred_provider}
            onChange={(e) => setDraft({ ...draft, preferred_provider: e.target.value })}
            className="w-full rounded-lg border border-[rgba(10,10,10,0.2)] bg-[#F5F3EF] px-2 py-1.5 text-[#0A0A0A]"
          >
            <option value="">Workspace Default</option>
            {providers.map((p) => (
              <option key={p.provider_key} value={p.provider_key}>
                {p.display_name}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className="block text-[#6F6F6B] mb-1">Model Override</label>
          <input
            value={draft.preferred_model}
            onChange={(e) => setDraft({ ...draft, preferred_model: e.target.value })}
            placeholder="Default"
            className="w-full rounded-lg border border-[rgba(10,10,10,0.2)] bg-[#F5F3EF] px-2.5 py-1.5 text-[#0A0A0A]"
          />
        </div>
      </div>
      <button
        type="submit"
        disabled={updateAgent.isPending}
        className="w-full py-2 px-4 rounded-full bg-[#0A0A0A] text-[#F5F3EF] font-bold uppercase tracking-wider hover:bg-neutral-800 flex items-center justify-center gap-1.5 transition"
      >
        <Save className="w-3.5 h-3.5" />
        {updateAgent.isPending ? 'Saving...' : 'Save Agent Settings'}
      </button>
    </form>
  );
};
