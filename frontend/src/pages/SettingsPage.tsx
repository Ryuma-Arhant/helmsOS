import React, { useState } from 'react';
import { Activity, Cpu, KeyRound, Lock, Save, Server, ShieldCheck, Trash2, Zap } from 'lucide-react';
import {
  useProviders,
  useSystemSettings,
  useTestProvider,
  useUpdateExecutionLimits,
  useUpdateProvider,
} from '../api/queries';
import type { ExecutionLimits, ProviderInfo, ProviderKey, ProviderUpdate, SystemSettings } from '../types';
import { ConfirmModal } from '../components/ConfirmModal';
import { QueryGate } from '../components/QueryGate';
import { useNotify } from '../components/Notices';

/** Display order; Bedrock (the default, Haiku-class only) comes first. */
const PROVIDER_ORDER: ProviderKey[] = ['bedrock', 'anthropic', 'openai', 'gemini', 'local-rule-engine'];
const PROVIDER_TITLES: Partial<Record<ProviderKey, string>> = { bedrock: 'AWS Bedrock (Haiku-class)' };

const byOrder = (a: ProviderInfo, b: ProviderInfo) =>
  PROVIDER_ORDER.indexOf(a.provider_key) - PROVIDER_ORDER.indexOf(b.provider_key);

export const SettingsPage: React.FC = () => {
  const providersQuery = useProviders();
  const systemQuery = useSystemSettings();
  const sysSettings = systemQuery.data;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-lg font-black uppercase tracking-tight text-[#0A0A0A]">Settings & AI Providers</h1>
          <p className="text-xs text-[#6F6F6B]">
            Configure AWS Bedrock (Haiku-class models), Anthropic, OpenAI, Google Gemini, or the local rule engine.
            Stored API keys are encrypted at rest with Fernet and never returned to browser JavaScript.
          </p>
        </div>
        {sysSettings && (
          <div className="text-xs bg-[#FAF8F5] border border-[rgba(10,10,10,0.16)] rounded-full px-4 py-2 flex items-center gap-2 whitespace-nowrap shrink-0">
            <Cpu className="w-4 h-4 text-[#0A0A0A] shrink-0" />
            <span className="text-[#6F6F6B]">Active:</span>
            <span className="font-mono font-bold text-[#0A0A0A]">{sysSettings.active_provider.resolved_provider}</span>
            <span className="text-[#6F6F6B]">/</span>
            <span className="font-mono font-bold text-[#0A0A0A]">{sysSettings.active_provider.resolved_model}</span>
          </div>
        )}
      </div>

      <QueryGate query={providersQuery} what="AI providers">
        {(providers) => (
          <div className="grid lg:grid-cols-2 gap-6">
            {[...providers].sort(byOrder).map((p) => (
              <ProviderCard key={p.provider_key} provider={p} />
            ))}
          </div>
        )}
      </QueryGate>

      <QueryGate query={systemQuery} what="system settings">
        {(settings) => (
          <div className="grid lg:grid-cols-2 gap-6">
            <LimitsForm key={JSON.stringify(settings.execution_limits)} limits={settings.execution_limits} />
            <SecurityPosture settings={settings} />
          </div>
        )}
      </QueryGate>
    </div>
  );
};

interface ProviderDraft {
  apiKey: string;
  model: string;
  baseUrl: string;
  region: string;
}

const draftFrom = (p: ProviderInfo): ProviderDraft => ({
  apiKey: '',
  model: p.active_model,
  baseUrl: p.base_url || '',
  region: p.region ?? '',
});

/** Draft starts from the provider on mount and after a successful save only, so refetches keep unsaved edits. */
const ProviderCard: React.FC<{ provider: ProviderInfo }> = ({ provider: p }) => {
  const [draft, setDraft] = useState(() => draftFrom(p));
  const [confirmClear, setConfirmClear] = useState(false);
  const updateProvider = useUpdateProvider();
  const testProvider = useTestProvider();
  const notify = useNotify();

  const isLocal = p.provider_key === 'local-rule-engine';
  const isBedrock = p.provider_key === 'bedrock';
  const title = PROVIDER_TITLES[p.provider_key] ?? p.display_name;
  const testRes = testProvider.data;
  const busy = updateProvider.isPending;

  const save = (activate: boolean) => {
    const payload: ProviderUpdate = { model: draft.model, activate };
    if (p.provider_key === 'openai') payload.base_url = draft.baseUrl;
    if (isBedrock) payload.region = draft.region.trim();
    if (draft.apiKey.trim()) payload.api_key = draft.apiKey.trim();
    updateProvider.mutate(
      { key: p.provider_key, payload },
      {
        onSuccess: (saved) => {
          setDraft(draftFrom(saved));
          notify.success(
            activate
              ? `Saved and activated ${title}. New CEO sessions will use this provider.`
              : `Saved ${title} configuration.`,
          );
        },
      },
    );
  };

  const clearKey = () =>
    updateProvider.mutate(
      { key: p.provider_key, payload: { clear_api_key: true } },
      {
        onSuccess: () => {
          setConfirmClear(false);
          notify.success(`Cleared stored credential for ${title}.`);
        },
        onError: () => setConfirmClear(false),
      },
    );

  const inputClass = 'w-full rounded-lg border border-[rgba(10,10,10,0.2)] bg-[#F5F3EF] px-2.5 py-2 text-[#0A0A0A]';

  return (
    <div
      className={`rounded-xl border p-5 space-y-4 transition ${
        p.is_active ? 'bg-[#FAF8F5] border-[#0A0A0A] shadow-sm' : 'bg-[#FAF8F5]/90 border-[rgba(10,10,10,0.14)]'
      }`}
    >
      <div className="flex items-start justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <h2 className="text-base font-bold text-[#0A0A0A]">{title}</h2>
            {p.is_active && (
              <span className="px-2.5 py-0.5 rounded-full text-[10px] font-bold uppercase tracking-wider bg-[#0A0A0A] text-[#F5F3EF]">
                Active
              </span>
            )}
          </div>
          <p className="text-xs text-[#6F6F6B] mt-1">{p.description}</p>
        </div>
        <span
          className={`px-2.5 py-0.5 rounded-full text-[11px] font-mono border shrink-0 ${
            p.has_credentials
              ? 'bg-emerald-950/10 text-emerald-900 border-emerald-800/30'
              : 'bg-[#EAE7E1] text-[#6F6F6B] border-[rgba(10,10,10,0.14)]'
          }`}
        >
          {p.has_credentials ? `creds: ${p.credential_source}` : 'no credentials'}
        </span>
      </div>

      {!isLocal && (
        <div className="grid sm:grid-cols-2 gap-3 text-xs">
          <div>
            <label className="block text-[#6F6F6B] font-semibold mb-1">Model</label>
            {(p.allowed_models ?? []).length > 0 ? (
              <select
                value={draft.model}
                onChange={(e) => setDraft({ ...draft, model: e.target.value })}
                className={inputClass}
              >
                {!(p.allowed_models ?? []).includes(draft.model) && (
                  <option value={draft.model}>{draft.model || 'Select a model'} (not allowed)</option>
                )}
                {(p.allowed_models ?? []).map((m) => (
                  <option key={m} value={m}>
                    {m}
                  </option>
                ))}
              </select>
            ) : (
              <>
                <input
                  value={draft.model}
                  list={`models-${p.provider_key}`}
                  onChange={(e) => setDraft({ ...draft, model: e.target.value })}
                  className={`${inputClass} font-mono`}
                />
                <datalist id={`models-${p.provider_key}`}>
                  {p.supported_models.map((m) => (
                    <option key={m} value={m} />
                  ))}
                </datalist>
              </>
            )}
          </div>
          <div>
            <label className="block text-[#6F6F6B] font-semibold mb-1">
              API Key {p.masked_api_key ? `(${p.masked_api_key})` : ''}
            </label>
            <div className="flex items-center gap-1.5">
              <input
                type="password"
                autoComplete="off"
                value={draft.apiKey}
                onChange={(e) => setDraft({ ...draft, apiKey: e.target.value })}
                placeholder={p.has_credentials ? 'Enter new key to rotate' : 'Paste API key'}
                className={`${inputClass} font-mono`}
              />
              {p.credential_source === 'database' && (
                <button
                  type="button"
                  onClick={() => setConfirmClear(true)}
                  title="Clear stored credential"
                  className="p-2 rounded-lg border border-[rgba(10,10,10,0.2)] bg-[#F5F3EF] text-[#6F6F6B] hover:text-rose-800"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              )}
            </div>
          </div>
        </div>
      )}

      {isBedrock && (
        <div className="text-xs">
          <label className="block text-[#6F6F6B] font-semibold mb-1">AWS Region</label>
          <input
            value={draft.region}
            onChange={(e) => setDraft({ ...draft, region: e.target.value })}
            placeholder="AWS region code"
            className={`${inputClass} font-mono py-1.5`}
          />
        </div>
      )}

      {p.provider_key === 'openai' && (
        <div className="text-xs">
          <label className="block text-[#6F6F6B] font-semibold mb-1">Compatible Base URL (Optional)</label>
          <input
            value={draft.baseUrl}
            onChange={(e) => setDraft({ ...draft, baseUrl: e.target.value })}
            placeholder="https://api.openai.com/v1 or local compatible endpoint"
            className={`${inputClass} font-mono py-1.5`}
          />
        </div>
      )}

      {/* Connection Status & Last Tested */}
      <div className="bg-[#EAE7E1]/65 border border-[rgba(10,10,10,0.12)] rounded-lg p-3 text-xs space-y-1">
        <div className="flex items-center justify-between">
          <span className="text-[#6F6F6B] flex items-center gap-1.5 font-medium">
            <Activity className="w-3.5 h-3.5 text-[#0A0A0A]" />
            Last Connectivity Check
          </span>
          <span className="font-mono text-[#6F6F6B]">
            {p.last_tested_at ? new Date(p.last_tested_at).toLocaleString() : 'Never tested'}
          </span>
        </div>
        {testRes ? (
          <div className={testRes.ok ? 'text-emerald-900 font-medium' : 'text-rose-900 font-medium'}>{testRes.message}</div>
        ) : p.last_test_ok === true ? (
          <div className="text-emerald-900 font-medium">Last live test succeeded.</div>
        ) : p.last_error ? (
          <div className="text-rose-900 font-mono break-all">{p.last_error}</div>
        ) : (
          <div className="text-[#6F6F6B]">Run "Test Connection" to perform a live API handshake.</div>
        )}
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
        <button
          type="button"
          onClick={() => testProvider.mutate(p.provider_key)}
          disabled={testProvider.isPending}
          className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full border border-[rgba(10,10,10,0.2)] bg-[#EAE7E1]/70 text-xs font-bold text-[#0A0A0A] hover:bg-[#EAE7E1] disabled:opacity-50"
        >
          <Zap className="w-3.5 h-3.5 text-amber-700" />
          {testProvider.isPending ? 'Testing...' : 'Test Connection'}
        </button>

        <div className="flex items-center gap-2">
          {!isLocal && (
            <button
              type="button"
              onClick={() => save(false)}
              disabled={busy}
              className="px-3.5 py-1.5 rounded-full border border-[rgba(10,10,10,0.2)] text-xs font-bold text-[#0A0A0A] hover:bg-[#EAE7E1] disabled:opacity-50"
            >
              Save Key/Model
            </button>
          )}
          <button
            type="button"
            onClick={() => save(true)}
            disabled={busy}
            className="px-4 py-1.5 rounded-full bg-[#0A0A0A] text-[#F5F3EF] text-xs font-bold hover:bg-neutral-800 disabled:opacity-50"
          >
            {p.is_active ? 'Active Provider' : 'Activate Provider'}
          </button>
        </div>
      </div>

      <ConfirmModal
        open={confirmClear}
        title={`Clear Stored ${title} API Key?`}
        description="This removes the encrypted API key from the workspace database. Environment variables in backend/.env (if set) will still apply."
        confirmLabel="Clear Key"
        tone="danger"
        busy={busy}
        onConfirm={clearKey}
        onCancel={() => setConfirmClear(false)}
      />
    </div>
  );
};

/** Keyed by the saved limits, so it re-initializes after a save but not on an identical refetch. */
const LimitsForm: React.FC<{ limits: ExecutionLimits }> = ({ limits: saved }) => {
  const [limits, setLimits] = useState(saved);
  const updateLimits = useUpdateExecutionLimits();

  const handleSave = (e: React.FormEvent) => {
    e.preventDefault();
    updateLimits.mutate(limits);
  };

  return (
    <form onSubmit={handleSave} className="bg-[#FAF8F5]/90 border border-[rgba(10,10,10,0.14)] rounded-xl p-6 space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-bold uppercase tracking-wider text-[#0A0A0A] flex items-center gap-2">
          <Server className="w-4 h-4 text-[#0A0A0A]" /> Execution Guardrails & Thresholds
        </h2>
        <button
          type="submit"
          disabled={updateLimits.isPending}
          className="inline-flex items-center gap-1.5 px-4 py-1.5 rounded-full bg-[#0A0A0A] text-[#F5F3EF] text-xs font-bold hover:bg-neutral-800 disabled:opacity-50"
        >
          <Save className="w-3.5 h-3.5" />
          {updateLimits.isPending ? 'Saving...' : 'Save Guardrails'}
        </button>
      </div>
      <div className="grid grid-cols-2 gap-4 text-xs">
        <LimitInput
          label="Max Agent Calls / Run"
          value={limits.max_agent_calls_per_run}
          onChange={(v) => setLimits({ ...limits, max_agent_calls_per_run: v })}
        />
        <LimitInput
          label="Max Recursion Depth"
          value={limits.max_recursion_depth}
          onChange={(v) => setLimits({ ...limits, max_recursion_depth: v })}
        />
        <LimitInput
          label="Max Run Duration (sec)"
          value={limits.max_run_duration_seconds}
          onChange={(v) => setLimits({ ...limits, max_run_duration_seconds: v })}
        />
        <LimitInput
          label="Max Retries / Agent"
          value={limits.max_retries_per_agent}
          onChange={(v) => setLimits({ ...limits, max_retries_per_agent: v })}
        />
        <LimitInput
          label="Token Budget / Run"
          value={limits.max_token_budget_per_run}
          onChange={(v) => setLimits({ ...limits, max_token_budget_per_run: v })}
        />
        <LimitInput
          label="Expense Approval Gate ($)"
          value={limits.expense_approval_threshold_usd}
          onChange={(v) => setLimits({ ...limits, expense_approval_threshold_usd: v })}
        />
      </div>
    </form>
  );
};

const SecurityPosture: React.FC<{ settings: SystemSettings }> = ({ settings }) => (
  <div className="bg-[#FAF8F5]/90 border border-[rgba(10,10,10,0.14)] rounded-xl p-6 space-y-4">
    <h2 className="text-sm font-bold uppercase tracking-wider text-[#0A0A0A] flex items-center gap-2">
      <ShieldCheck className="w-4 h-4 text-emerald-800" /> Application & Security Posture
    </h2>
    <div className="grid grid-cols-2 gap-3 text-xs">
      <div className="bg-[#EAE7E1]/65 border border-[rgba(10,10,10,0.12)] rounded-lg p-3">
        <div className="text-[#6F6F6B]">Environment</div>
        <div className="font-mono font-bold text-[#0A0A0A] mt-1">
          {settings.application.app_env} ({settings.application.host}:{settings.application.port})
        </div>
      </div>
      <div className="bg-[#EAE7E1]/65 border border-[rgba(10,10,10,0.12)] rounded-lg p-3">
        <div className="text-[#6F6F6B]">backend/.env Loaded</div>
        <div className="font-mono font-bold text-emerald-900 mt-1">
          {settings.security.backend_env_present ? 'Present' : 'Missing'}
        </div>
      </div>
      <div className="bg-[#EAE7E1]/65 border border-[rgba(10,10,10,0.12)] rounded-lg p-3">
        <div className="text-[#6F6F6B] flex items-center gap-1">
          <Lock className="w-3 h-3 text-[#0A0A0A]" /> At-Rest Encryption
        </div>
        <div className="font-mono font-bold text-[#0A0A0A] mt-1">{settings.security.credential_encryption}</div>
      </div>
      <div className="bg-[#EAE7E1]/65 border border-[rgba(10,10,10,0.12)] rounded-lg p-3">
        <div className="text-[#6F6F6B] flex items-center gap-1">
          <KeyRound className="w-3 h-3 text-emerald-800" /> Key Isolation
        </div>
        <div className="font-mono font-bold text-emerald-900 mt-1">
          {settings.security.secrets_exposed_to_browser ? 'Exposed' : 'Backend-only (masked)'}
        </div>
      </div>
    </div>
    <div className="text-[11px] text-[#6F6F6B]">
      Allowed CORS Origins: <span className="font-mono text-[#0A0A0A]">{settings.security.cors_origins.join(', ')}</span>
    </div>
  </div>
);

const LimitInput: React.FC<{ label: string; value: number; onChange: (n: number) => void }> = ({
  label,
  value,
  onChange,
}) => (
  <div>
    <label className="block text-[#6F6F6B] font-semibold mb-1">{label}</label>
    <input
      type="number"
      value={value}
      onChange={(e) => onChange(Number(e.target.value))}
      className="w-full rounded-lg border border-[rgba(10,10,10,0.2)] bg-[#F5F3EF] px-3 py-2 text-[#0A0A0A] font-mono"
    />
  </div>
);
