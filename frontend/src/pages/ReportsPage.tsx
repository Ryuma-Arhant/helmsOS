import React, { useState } from 'react';
import { AlertTriangle, CheckCircle2, FileCode2, FileText, Search } from 'lucide-react';
import { useReports, useVaultFile } from '../api/queries';
import type { ReportsPayload } from '../types';
import { StatusBadge } from '../components/StatusBadge';
import { QueryGate } from '../components/QueryGate';

type ReportTab = 'runs' | 'executions' | 'decisions' | 'approvals' | 'failures' | 'verified' | 'vault';

export const ReportsPage: React.FC = () => {
  const reportsQuery = useReports();
  return (
    <QueryGate query={reportsQuery} what="execution reports">
      {(data) => <ReportsView data={data} />}
    </QueryGate>
  );
};

const ReportsView: React.FC<{ data: ReportsPayload }> = ({ data }) => {
  const [tab, setTab] = useState<ReportTab>('runs');
  const [search, setSearch] = useState('');
  const [vaultPath, setVaultPath] = useState<string | null>(null);
  const vaultQuery = useVaultFile(vaultPath);
  const vaultContent = vaultQuery.data ?? null;
  const openVaultFile = (path: string) => setVaultPath(path);

  const q = search.trim().toLowerCase();
  const verifiedExecs = data.agent_executions.filter((e) => e.verified && e.status === 'completed');

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-lg font-black uppercase tracking-tight text-[#0A0A0A]">Reports & History</h1>
          <p className="text-xs text-[#6F6F6B]">
            Auditable records of CEO reports, agent runs, verified actions, failures, approvals, and Markdown vault artifacts.
          </p>
        </div>
        <div className="relative min-w-[240px]">
          <Search className="w-3.5 h-3.5 text-[#6F6F6B] absolute left-3 top-2.5" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Filter records..."
            className="w-full rounded-full border border-[rgba(10,10,10,0.2)] bg-[#FAF8F5] pl-8 pr-3 py-1.5 text-xs text-[#0A0A0A] placeholder:text-[#6F6F6B]"
          />
        </div>
      </div>

      {/* Tabs */}
      <div className="flex flex-wrap gap-2 border-b border-[rgba(10,10,10,0.14)] pb-3 text-xs font-semibold">
        {([
          { id: 'runs', label: `CEO Reports (${data.ceo_runs.length})` },
          { id: 'executions', label: `Agent Executions (${data.agent_executions.length})` },
          { id: 'verified', label: `Verified Actions (${verifiedExecs.length})` },
          { id: 'failures', label: `Failed Runs (${data.failed_or_unverified.length})` },
          { id: 'decisions', label: `Decisions (${data.decisions.length})` },
          { id: 'approvals', label: `Approval History (${data.approval_history.length})` },
          { id: 'vault', label: `Markdown Vault (${data.vault_files.length})` },
        ] satisfies Array<{ id: ReportTab; label: string }>).map((item) => (
          <button
            key={item.id}
            onClick={() => setTab(item.id)}
            className={`px-3.5 py-1.5 rounded-full border transition ${
              tab === item.id
                ? 'bg-[#0A0A0A] text-[#F5F3EF] border-[#0A0A0A]'
                : 'bg-[#FAF8F5] text-[#6F6F6B] border-[rgba(10,10,10,0.14)] hover:text-[#0A0A0A] hover:border-[#0A0A0A]'
            }`}
          >
            {item.label}
          </button>
        ))}
      </div>

      {tab === 'runs' && (
        <div className="space-y-3">
          {data.ceo_runs
            .filter((r) => !q || r.objective.toLowerCase().includes(q) || r.provider_used.toLowerCase().includes(q))
            .map((r) => (
              <div
                key={r.id}
                className="bg-[#FAF8F5]/90 border border-[rgba(10,10,10,0.14)] rounded-xl p-4 space-y-2 text-xs"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono font-bold text-[#0A0A0A]">Run #{r.id}</span>
                    <StatusBadge value={r.status} />
                    <StatusBadge value={r.execution_mode} />
                    <span className="font-mono text-[#6F6F6B]">{r.provider_used}</span>
                  </div>
                  <span className="text-[#6F6F6B] font-mono">
                    {new Date(r.created_at).toLocaleString()} · {r.duration_ms}ms
                  </span>
                </div>
                <p className="font-bold text-[#0A0A0A] text-sm">{r.objective}</p>
                <p className="text-[#6F6F6B] line-clamp-3">{r.error_message || r.consolidated_response}</p>
              </div>
            ))}
        </div>
      )}

      {(tab === 'executions' || tab === 'verified') && (
        <div className="bg-[#FAF8F5]/90 border border-[rgba(10,10,10,0.14)] rounded-xl overflow-hidden">
          <table className="w-full text-left text-xs">
            <thead className="bg-[#EAE7E1] border-b border-[rgba(10,10,10,0.14)] text-[#0A0A0A]">
              <tr>
                <th className="py-2.5 px-4 font-bold uppercase tracking-wider text-[11px]">ID</th>
                <th className="py-2.5 px-4 font-bold uppercase tracking-wider text-[11px]">Agent</th>
                <th className="py-2.5 px-4 font-bold uppercase tracking-wider text-[11px]">Status</th>
                <th className="py-2.5 px-4 font-bold uppercase tracking-wider text-[11px]">Verification</th>
                <th className="py-2.5 px-4 font-bold uppercase tracking-wider text-[11px]">Output Summary</th>
                <th className="py-2.5 px-4 font-bold uppercase tracking-wider text-[11px]">Duration</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[rgba(10,10,10,0.1)]">
              {(tab === 'verified' ? verifiedExecs : data.agent_executions)
                .filter((e) => !q || e.agent_key.toLowerCase().includes(q) || e.output_summary.toLowerCase().includes(q))
                .map((e) => (
                  <tr key={e.id} className="hover:bg-[#EAE7E1]/60">
                    <td className="py-2.5 px-4 font-mono text-[#6F6F6B]">#{e.id}</td>
                    <td className="py-2.5 px-4 capitalize font-bold text-[#0A0A0A]">{e.agent_key}</td>
                    <td className="py-2.5 px-4">
                      <StatusBadge value={e.status} />
                    </td>
                    <td className="py-2.5 px-4">
                      {e.verified ? (
                        <span className="inline-flex items-center gap-1 text-emerald-900 font-semibold">
                          <CheckCircle2 className="w-3.5 h-3.5" /> Verified
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 text-rose-900 font-semibold">
                          <AlertTriangle className="w-3.5 h-3.5" /> Unverified
                        </span>
                      )}
                    </td>
                    <td className="py-2.5 px-4 text-[#0A0A0A]/85 max-w-md">{e.error_message || e.output_summary}</td>
                    <td className="py-2.5 px-4 text-[#6F6F6B] font-mono">{e.duration_ms}ms</td>
                  </tr>
                ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === 'failures' && (
        <div className="bg-[#FAF8F5]/90 border border-[rgba(10,10,10,0.14)] rounded-xl p-5 text-xs space-y-3">
          {data.failed_or_unverified.length === 0 ? (
            <p className="text-[#6F6F6B]">Zero failed or unverified executions recorded.</p>
          ) : (
            data.failed_or_unverified.map((f) => (
              <div key={f.id} className="p-3.5 rounded-lg border border-rose-700/35 bg-rose-500/10">
                <div className="font-bold text-rose-950">
                  Exec #{f.id} ({f.agent_key}) — {f.status}
                </div>
                <p className="text-rose-900 mt-1 font-mono">{f.error_message || f.output_summary}</p>
              </div>
            ))
          )}
        </div>
      )}

      {tab === 'decisions' && (
        <div className="bg-[#FAF8F5]/90 border border-[rgba(10,10,10,0.14)] rounded-xl divide-y divide-[rgba(10,10,10,0.12)]">
          {data.decisions
            .filter((d) => !q || d.title.toLowerCase().includes(q) || d.rationale.toLowerCase().includes(q))
            .map((d) => (
              <div key={d.id} className="p-4 text-xs flex items-start justify-between gap-4">
                <div>
                  <div className="flex items-center gap-2">
                    <StatusBadge value={d.decision_type} />
                    <span className="font-bold text-[#0A0A0A] text-sm">{d.title}</span>
                  </div>
                  <p className="text-[#6F6F6B] mt-1">{d.rationale}</p>
                </div>
                <div className="text-right text-[#6F6F6B] shrink-0 font-mono">
                  <div>{d.owner}</div>
                  <div>{d.cost_impact}</div>
                </div>
              </div>
            ))}
        </div>
      )}

      {tab === 'approvals' && (
        <div className="bg-[#FAF8F5]/90 border border-[rgba(10,10,10,0.14)] rounded-xl divide-y divide-[rgba(10,10,10,0.12)] text-xs">
          {data.approval_history.length === 0 ? (
            <div className="p-6 text-[#6F6F6B]">No approval records yet.</div>
          ) : (
            data.approval_history.map((a) => (
              <div key={a.id} className="p-4 flex items-center justify-between gap-4">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-bold text-[#0A0A0A]">{a.title}</span>
                    <StatusBadge value={a.category} />
                    <StatusBadge value={a.status} />
                    <StatusBadge value={a.execution_status} />
                  </div>
                  <p className="text-[#6F6F6B] mt-1">{a.verification_notes || a.description}</p>
                </div>
                <span className="text-[#6F6F6B] font-mono shrink-0">{new Date(a.created_at).toLocaleString()}</span>
              </div>
            ))
          )}
        </div>
      )}

      {tab === 'vault' && (
        <div className="grid lg:grid-cols-3 gap-6">
          <div className="bg-[#FAF8F5]/90 border border-[rgba(10,10,10,0.14)] rounded-xl p-4 space-y-2 h-fit">
            <h2 className="text-xs font-bold uppercase tracking-wider text-[#6F6F6B]">Generated Vault Artifacts</h2>
            {data.vault_files.map((vf) => (
              <button
                key={vf.path}
                onClick={() => openVaultFile(vf.path)}
                className={`w-full text-left px-3 py-2 rounded-lg border text-xs flex items-center justify-between transition ${
                  vaultContent?.path === vf.path
                    ? 'border-[#0A0A0A] bg-[#0A0A0A] text-[#F5F3EF]'
                    : 'border-[rgba(10,10,10,0.12)] bg-[#F5F3EF] text-[#0A0A0A] hover:border-[#0A0A0A]'
                }`}
              >
                <span className="flex items-center gap-2 font-mono truncate">
                  <FileText
                    className={`w-3.5 h-3.5 shrink-0 ${
                      vaultContent?.path === vf.path ? 'text-[#F5F3EF]' : 'text-[#0A0A0A]'
                    }`}
                  />
                  <span className="truncate">{vf.path}</span>
                </span>
                <span
                  className={`font-mono shrink-0 ml-2 ${
                    vaultContent?.path === vf.path ? 'text-[#F5F3EF]/75' : 'text-[#6F6F6B]'
                  }`}
                >
                  {vf.size}B
                </span>
              </button>
            ))}
          </div>
          <div className="lg:col-span-2 bg-[#FAF8F5]/90 border border-[rgba(10,10,10,0.14)] rounded-xl p-5">
            {vaultQuery.isError ? (
              <div role="alert" className="text-xs text-rose-900">
                Could not open vault/{vaultPath}: {vaultQuery.error.message}
              </div>
            ) : !vaultContent ? (
              <div className="text-xs text-[#6F6F6B] flex items-center gap-2">
                <FileCode2 className="w-4 h-4 text-[#0A0A0A]" /> Select a Markdown file on the left to inspect its contents.
              </div>
            ) : (
              <div className="space-y-3">
                <div className="text-xs font-mono font-bold text-[#0A0A0A] border-b border-[rgba(10,10,10,0.14)] pb-2">
                  vault/{vaultContent.path}
                </div>
                <pre className="text-xs font-mono text-[#0A0A0A]/90 whitespace-pre-wrap overflow-x-auto leading-relaxed">
                  {vaultContent.content}
                </pre>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
