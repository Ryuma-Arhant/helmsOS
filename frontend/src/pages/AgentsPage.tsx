import React, { useEffect, useState } from 'react';
import { Bot, CheckCircle2, KeyRound, Play, Save, Shield, Terminal } from 'lucide-react';
import { api } from '../api/client';
import type { Agent, AgentExecution, ProviderInfo, Task } from '../types';
import { StatusBadge } from '../components/StatusBadge';

interface Props {
  agents: Agent[];
  providers: ProviderInfo[];
  onRefresh: () => void;
}

export const AgentsPage: React.FC<Props> = ({ agents, providers, onRefresh }) => {
  const [selectedKey, setSelectedKey] = useState<string>(agents[0]?.key || 'ceo');
  const [detail, setDetail] = useState<{ agent: Agent; executions: AgentExecution[]; tasks: Task[] } | null>(null);
  const [loading, setLoading] = useState(false);

  const [roleEdit, setRoleEdit] = useState('');
  const [descEdit, setDescEdit] = useState('');
  const [prefProvider, setPrefProvider] = useState('');
  const [prefModel, setPrefModel] = useState('');
  const [saving, setSaving] = useState(false);
  const [savedNotice, setSavedNotice] = useState('');

  const loadDetail = async (key: string) => {
    setLoading(true);
    try {
      const res = await api.getAgentDetail(key);
      setDetail(res);
      setRoleEdit(res.agent.role);
      setDescEdit(res.agent.description);
      setPrefProvider(res.agent.preferred_provider || '');
      setPrefModel(res.agent.preferred_model || '');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (selectedKey) loadDetail(selectedKey);
  }, [selectedKey, agents]);

  const handleToggleDormant = async (ag: Agent) => {
    const next = ag.status === 'dormant' ? 'active' : 'dormant';
    await api.updateAgent(ag.key, { status: next });
    onRefresh();
    loadDetail(ag.key);
  };

  const handleSaveConfig = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeAgent) return;
    setSaving(true);
    setSavedNotice('');
    try {
      await api.updateAgent(activeAgent.key, {
        role: roleEdit,
        description: descEdit,
        preferred_provider: prefProvider,
        preferred_model: prefModel,
      });
      setSavedNotice('Agent configuration saved.');
      onRefresh();
      loadDetail(activeAgent.key);
    } finally {
      setSaving(false);
    }
  };

  const activeAgent = detail?.agent || agents.find((a) => a.key === selectedKey);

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

            {/* Safe Configuration Form */}
            <form onSubmit={handleSaveConfig} className="space-y-3 pt-2 border-t border-[rgba(10,10,10,0.12)] text-xs">
              <div className="text-xs font-bold uppercase tracking-wider text-[#0A0A0A]">Safe Agent Configuration</div>
              <div>
                <label className="block text-[#6F6F6B] mb-1">Role Title</label>
                <input
                  value={roleEdit}
                  onChange={(e) => setRoleEdit(e.target.value)}
                  className="w-full rounded-lg border border-[rgba(10,10,10,0.2)] bg-[#F5F3EF] px-2.5 py-1.5 text-[#0A0A0A]"
                />
              </div>
              <div>
                <label className="block text-[#6F6F6B] mb-1">Description</label>
                <textarea
                  rows={2}
                  value={descEdit}
                  onChange={(e) => setDescEdit(e.target.value)}
                  className="w-full rounded-lg border border-[rgba(10,10,10,0.2)] bg-[#F5F3EF] px-2.5 py-1.5 text-[#0A0A0A]"
                />
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="block text-[#6F6F6B] mb-1">Provider Override</label>
                  <select
                    value={prefProvider}
                    onChange={(e) => setPrefProvider(e.target.value)}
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
                    value={prefModel}
                    onChange={(e) => setPrefModel(e.target.value)}
                    placeholder="Default"
                    className="w-full rounded-lg border border-[rgba(10,10,10,0.2)] bg-[#F5F3EF] px-2.5 py-1.5 text-[#0A0A0A]"
                  />
                </div>
              </div>
              <button
                type="submit"
                disabled={saving}
                className="w-full py-2 px-4 rounded-full bg-[#0A0A0A] text-[#F5F3EF] font-bold uppercase tracking-wider hover:bg-neutral-800 flex items-center justify-center gap-1.5 transition"
              >
                <Save className="w-3.5 h-3.5" />
                {saving ? 'Saving...' : 'Save Agent Settings'}
              </button>
              {savedNotice && <div className="text-emerald-800 font-medium text-[11px]">{savedNotice}</div>}
            </form>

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
          <div className="lg:col-span-2 space-y-6">
            <div className="bg-[#FAF8F5]/90 border border-[rgba(10,10,10,0.14)] rounded-xl p-5 space-y-3">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-bold uppercase tracking-wider text-[#0A0A0A] flex items-center gap-2">
                  <Terminal className="w-4 h-4 text-[#0A0A0A]" />
                  Recent Outputs & Execution History
                </h3>
                {loading && <span className="text-xs text-[#6F6F6B]">Refreshing...</span>}
              </div>

              {!detail || detail.executions.length === 0 ? (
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
                Assigned Tasks ({detail?.tasks.length || 0})
              </h3>
              {!detail || detail.tasks.length === 0 ? (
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
        </div>
      )}
    </div>
  );
};
