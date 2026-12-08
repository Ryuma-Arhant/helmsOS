import React, { useEffect, useState } from 'react';
import {
  Activity,
  AlertCircle,
  CheckCircle2,
  Cpu,
  KeyRound,
  Lock,
  Save,
  Server,
  ShieldCheck,
  Trash2,
  Zap,
} from 'lucide-react';
import { api } from '../api/client';
import type { ProviderInfo, ProviderTestResult, SystemSettings } from '../types';
import { ConfirmModal } from '../components/ConfirmModal';

interface Props {
  providers: ProviderInfo[];
  onRefresh: () => void;
}

export const SettingsPage: React.FC<Props> = ({ providers, onRefresh }) => {
  const [sysSettings, setSysSettings] = useState<SystemSettings | null>(null);
  const [apiKeys, setApiKeys] = useState<Record<string, string>>({});
  const [models, setModels] = useState<Record<string, string>>({});
  const [baseUrls, setBaseUrls] = useState<Record<string, string>>({});
  const [testResults, setTestResults] = useState<Record<string, ProviderTestResult>>({});
  const [busyProvider, setBusyProvider] = useState<string | null>(null);
  const [testingProvider, setTestingProvider] = useState<string | null>(null);
  const [clearTarget, setClearTarget] = useState<string | null>(null);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');

  const [limits, setLimits] = useState({
    max_agent_calls_per_run: 6,
    max_recursion_depth: 1,
    max_run_duration_seconds: 120,
    max_retries_per_agent: 2,
    max_token_budget_per_run: 24000,
    expense_approval_threshold_usd: 500,
  });
  const [savingLimits, setSavingLimits] = useState(false);

  const loadSystem = async () => {
    const s = await api.getSystemSettings();
    setSysSettings(s);
    setLimits(s.execution_limits);
  };

  useEffect(() => {
    loadSystem();
    const m: Record<string, string> = {};
    const b: Record<string, string> = {};
    providers.forEach((p) => {
      m[p.provider_key] = p.active_model;
      b[p.provider_key] = p.base_url || '';
    });
    setModels(m);
    setBaseUrls(b);
  }, [providers]);

  const handleSaveProvider = async (providerKey: string, activate: boolean) => {
    setError('');
    setNotice('');
    setBusyProvider(providerKey);
    try {
      const payload: Record<string, any> = {
        model: models[providerKey],
        base_url: baseUrls[providerKey] ?? '',
        activate,
      };
      if (apiKeys[providerKey]?.trim()) {
        payload.api_key = apiKeys[providerKey].trim();
      }
      await api.updateProvider(providerKey, payload);
      setApiKeys((prev) => ({ ...prev, [providerKey]: '' }));
      setNotice(
        activate
          ? `Saved and activated ${providerKey}. All new CEO sessions will use this provider.`
          : `Saved ${providerKey} configuration securely in encrypted storage.`,
      );
      await onRefresh();
      await loadSystem();
    } catch (err: any) {
      setError(err.message || 'Failed to update provider');
    } finally {
      setBusyProvider(null);
    }
  };

  const handleTest = async (providerKey: string) => {
    setError('');
    setTestingProvider(providerKey);
    try {
      const res = await api.testProvider(providerKey);
      setTestResults((prev) => ({ ...prev, [providerKey]: res }));
      await onRefresh();
    } catch (err: any) {
      setError(err.message || 'Connectivity test failed');
    } finally {
      setTestingProvider(null);
    }
  };

  const handleClearKey = async () => {
    if (!clearTarget) return;
    setBusyProvider(clearTarget);
    try {
      await api.updateProvider(clearTarget, { clear_api_key: true });
      setClearTarget(null);
      setNotice(`Cleared stored credential for ${clearTarget}.`);
      await onRefresh();
      await loadSystem();
    } finally {
      setBusyProvider(null);
    }
  };

  const handleSaveLimits = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingLimits(true);
    setNotice('');
    try {
      await api.updateExecutionLimits(limits);
      setNotice('Updated orchestration execution guardrails.');
      await loadSystem();
    } finally {
      setSavingLimits(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-lg font-black uppercase tracking-tight text-[#0A0A0A]">Settings & AI Providers</h1>
          <p className="text-xs text-[#6F6F6B]">
            Configure Google Gemini, OpenAI, Anthropic Claude, or Local Fallback. Stored API keys are encrypted at rest
            with Fernet and never returned to browser JavaScript.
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

      {notice && (
        <div className="bg-emerald-950/10 border border-emerald-800/30 text-emerald-900 text-xs rounded-lg p-3 flex items-center gap-2 font-medium">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{notice}</span>
        </div>
      )}
      {error && (
        <div className="bg-rose-500/10 border border-rose-700/35 text-rose-900 text-xs rounded-lg p-3 flex items-center gap-2 font-medium">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Provider Cards */}
      <div className="grid lg:grid-cols-2 gap-6">
        {providers.map((p) => {
          const testRes = testResults[p.provider_key];
          const isLocal = p.provider_key === 'local-rule-engine';
          return (
            <div
              key={p.provider_key}
              className={`rounded-xl border p-5 space-y-4 transition ${
                p.is_active
                  ? 'bg-[#FAF8F5] border-[#0A0A0A] shadow-sm'
                  : 'bg-[#FAF8F5]/90 border-[rgba(10,10,10,0.14)]'
              }`}
            >
              <div className="flex items-start justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2">
                    <h2 className="text-base font-bold text-[#0A0A0A]">{p.display_name}</h2>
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
                    <select
                      value={models[p.provider_key] || p.active_model}
                      onChange={(e) => setModels((m) => ({ ...m, [p.provider_key]: e.target.value }))}
                      className="w-full rounded-lg border border-[rgba(10,10,10,0.2)] bg-[#F5F3EF] px-2.5 py-2 text-[#0A0A0A]"
                    >
                      {p.supported_models.map((m) => (
                        <option key={m} value={m}>
                          {m}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="block text-[#6F6F6B] font-semibold mb-1">
                      API Key {p.masked_api_key ? `(${p.masked_api_key})` : ''}
                    </label>
                    <div className="flex items-center gap-1.5">
                      <input
                        type="password"
                        value={apiKeys[p.provider_key] || ''}
                        onChange={(e) => setApiKeys((k) => ({ ...k, [p.provider_key]: e.target.value }))}
                        placeholder={p.has_credentials ? 'Enter new key to rotate' : 'Paste API key'}
                        className="w-full rounded-lg border border-[rgba(10,10,10,0.2)] bg-[#F5F3EF] px-2.5 py-2 text-[#0A0A0A] font-mono"
                      />
                      {p.credential_source === 'database' && (
                        <button
                          type="button"
                          onClick={() => setClearTarget(p.provider_key)}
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

              {p.provider_key === 'openai' && (
                <div className="text-xs">
                  <label className="block text-[#6F6F6B] font-semibold mb-1">Compatible Base URL (Optional)</label>
                  <input
                    value={baseUrls.openai || ''}
                    onChange={(e) => setBaseUrls((b) => ({ ...b, openai: e.target.value }))}
                    placeholder="https://api.openai.com/v1 or local compatible endpoint"
                    className="w-full rounded-lg border border-[rgba(10,10,10,0.2)] bg-[#F5F3EF] px-2.5 py-1.5 text-[#0A0A0A] font-mono"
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
                  <div className={testRes.ok ? 'text-emerald-900 font-medium' : 'text-rose-900 font-medium'}>
                    {testRes.message}
                  </div>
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
                  onClick={() => handleTest(p.provider_key)}
                  disabled={testingProvider === p.provider_key}
                  className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full border border-[rgba(10,10,10,0.2)] bg-[#EAE7E1]/70 text-xs font-bold text-[#0A0A0A] hover:bg-[#EAE7E1] disabled:opacity-50"
                >
                  <Zap className="w-3.5 h-3.5 text-amber-700" />
                  {testingProvider === p.provider_key ? 'Testing...' : 'Test Connection'}
                </button>

                <div className="flex items-center gap-2">
                  {!isLocal && (
                    <button
                      type="button"
                      onClick={() => handleSaveProvider(p.provider_key, false)}
                      disabled={busyProvider === p.provider_key}
                      className="px-3.5 py-1.5 rounded-full border border-[rgba(10,10,10,0.2)] text-xs font-bold text-[#0A0A0A] hover:bg-[#EAE7E1]"
                    >
                      Save Key/Model
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => handleSaveProvider(p.provider_key, true)}
                    disabled={busyProvider === p.provider_key}
                    className="px-4 py-1.5 rounded-full bg-[#0A0A0A] text-[#F5F3EF] text-xs font-bold hover:bg-neutral-800 disabled:opacity-50"
                  >
                    {p.is_active ? 'Active Provider' : 'Activate Provider'}
                  </button>
                </div>
              </div>
            </div>
          );
        })}
      </div>

      {/* Execution Limits + Application & Security Settings */}
      <div className="grid lg:grid-cols-2 gap-6">
        <form
          onSubmit={handleSaveLimits}
          className="bg-[#FAF8F5]/90 border border-[rgba(10,10,10,0.14)] rounded-xl p-6 space-y-4"
        >
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-bold uppercase tracking-wider text-[#0A0A0A] flex items-center gap-2">
              <Server className="w-4 h-4 text-[#0A0A0A]" /> Execution Guardrails & Thresholds
            </h2>
            <button
              type="submit"
              disabled={savingLimits}
              className="inline-flex items-center gap-1.5 px-4 py-1.5 rounded-full bg-[#0A0A0A] text-[#F5F3EF] text-xs font-bold hover:bg-neutral-800"
            >
              <Save className="w-3.5 h-3.5" />
              {savingLimits ? 'Saving...' : 'Save Guardrails'}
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

        {sysSettings && (
          <div className="bg-[#FAF8F5]/90 border border-[rgba(10,10,10,0.14)] rounded-xl p-6 space-y-4">
            <h2 className="text-sm font-bold uppercase tracking-wider text-[#0A0A0A] flex items-center gap-2">
              <ShieldCheck className="w-4 h-4 text-emerald-800" /> Application & Security Posture
            </h2>
            <div className="grid grid-cols-2 gap-3 text-xs">
              <div className="bg-[#EAE7E1]/65 border border-[rgba(10,10,10,0.12)] rounded-lg p-3">
                <div className="text-[#6F6F6B]">Environment</div>
                <div className="font-mono font-bold text-[#0A0A0A] mt-1">
                  {sysSettings.application.app_env} ({sysSettings.application.host}:{sysSettings.application.port})
                </div>
              </div>
              <div className="bg-[#EAE7E1]/65 border border-[rgba(10,10,10,0.12)] rounded-lg p-3">
                <div className="text-[#6F6F6B]">backend/.env Loaded</div>
                <div className="font-mono font-bold text-emerald-900 mt-1">
                  {sysSettings.security.backend_env_present ? 'Present' : 'Missing'}
                </div>
              </div>
              <div className="bg-[#EAE7E1]/65 border border-[rgba(10,10,10,0.12)] rounded-lg p-3">
                <div className="text-[#6F6F6B] flex items-center gap-1">
                  <Lock className="w-3 h-3 text-[#0A0A0A]" /> At-Rest Encryption
                </div>
                <div className="font-mono font-bold text-[#0A0A0A] mt-1">
                  {sysSettings.security.credential_encryption}
                </div>
              </div>
              <div className="bg-[#EAE7E1]/65 border border-[rgba(10,10,10,0.12)] rounded-lg p-3">
                <div className="text-[#6F6F6B] flex items-center gap-1">
                  <KeyRound className="w-3 h-3 text-emerald-800" /> Key Isolation
                </div>
                <div className="font-mono font-bold text-emerald-900 mt-1">
                  {sysSettings.security.secrets_exposed_to_browser ? 'Exposed' : 'Backend-only (masked)'}
                </div>
              </div>
            </div>
            <div className="text-[11px] text-[#6F6F6B]">
              Allowed CORS Origins:{' '}
              <span className="font-mono text-[#0A0A0A]">{sysSettings.security.cors_origins.join(', ')}</span>
            </div>
          </div>
        )}
      </div>

      <ConfirmModal
        open={clearTarget !== null}
        title={`Clear Stored ${clearTarget} API Key?`}
        description="This removes the encrypted API key from the workspace database. Environment variables in backend/.env (if set) will still apply."
        confirmLabel="Clear Key"
        tone="danger"
        onConfirm={handleClearKey}
        onCancel={() => setClearTarget(null)}
      />
    </div>
  );
};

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
