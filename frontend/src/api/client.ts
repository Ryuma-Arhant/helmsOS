import type {
  Agent,
  AgentExecution,
  ApprovalRequest,
  CEORun,
  DashboardSummary,
  ProviderInfo,
  ProviderTestResult,
  ReadinessReport,
  ReportsPayload,
  SystemSettings,
  Task,
  Workspace,
} from '../types';

const API_BASE = '/api';

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...(init?.headers || {}) },
    ...init,
  });
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      msg = body.detail || body.message || msg;
    } catch {
      // ignore parse failure
    }
    throw new Error(msg);
  }
  return res.json();
}

export const api = {
  getHealth: () =>
    request<{
      status: string;
      product: string;
      version: string;
      env: string;
      ai_provider: string;
      ai_model: string;
      execution_mode: string;
      external_llm_configured: boolean;
    }>('/health'),

  getDashboard: () => request<DashboardSummary>('/dashboard'),
  getWorkspaces: () => request<Workspace[]>('/workspaces'),
  createWorkspace: (payload: Partial<Workspace> & { name: string }) =>
    request<Workspace>('/workspaces', { method: 'POST', body: JSON.stringify(payload) }),
  updateWorkspace: (payload: Record<string, any>) =>
    request<Workspace>('/workspaces/active', { method: 'PATCH', body: JSON.stringify(payload) }),
  runReadinessAudit: () =>
    request<ReadinessReport>('/workspaces/active/readiness', { method: 'POST' }),

  // Provider Management & System Settings
  getProviders: () => request<ProviderInfo[]>('/providers'),
  updateProvider: (
    providerKey: string,
    payload: {
      api_key?: string;
      clear_api_key?: boolean;
      model?: string;
      base_url?: string;
      is_enabled?: boolean;
      activate?: boolean;
    },
  ) => request<ProviderInfo>(`/providers/${providerKey}`, { method: 'PUT', body: JSON.stringify(payload) }),
  testProvider: (providerKey: string) =>
    request<ProviderTestResult>(`/providers/${providerKey}/test`, { method: 'POST' }),
  getSystemSettings: () => request<SystemSettings>('/settings/system'),
  updateExecutionLimits: (payload: Partial<SystemSettings['execution_limits']>) =>
    request<SystemSettings['execution_limits']>('/settings/execution', {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  // Agents
  getAgents: () => request<Agent[]>('/agents'),
  getAgentDetail: (key: string) =>
    request<{ agent: Agent; executions: AgentExecution[]; tasks: Task[] }>(`/agents/${key}`),
  updateAgent: (
    key: string,
    payload: {
      status?: 'active' | 'dormant';
      role?: string;
      description?: string;
      responsibilities?: string[];
      preferred_provider?: string;
      preferred_model?: string;
    },
  ) => request<Agent>(`/agents/${key}`, { method: 'PATCH', body: JSON.stringify(payload) }),

  // Tasks
  getTasks: (params?: { status?: string; agent?: string }) => {
    const qs = new URLSearchParams();
    if (params?.status) qs.set('status', params.status);
    if (params?.agent) qs.set('agent', params.agent);
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return request<Task[]>(`/tasks${suffix}`);
  },
  createTask: (payload: {
    title: string;
    description: string;
    assigned_agent: string;
    priority: string;
    acceptance_criteria?: string;
    due_date?: string;
    dependencies?: string[];
  }) => request<Task>('/tasks', { method: 'POST', body: JSON.stringify(payload) }),
  updateTask: (id: number, payload: Record<string, any>) =>
    request<Task>(`/tasks/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  deleteTask: (id: number) => request<{ deleted: boolean }>(`/tasks/${id}`, { method: 'DELETE' }),

  // Approvals
  getApprovals: (status?: string) =>
    request<ApprovalRequest[]>(`/approvals${status ? `?status=${status}` : ''}`),
  decideApproval: (
    id: number,
    payload: { decision: 'approved' | 'rejected' | 'changes_requested'; reviewer_note: string; modified_payload?: Record<string, any> },
  ) => request<ApprovalRequest>(`/approvals/${id}/decide`, { method: 'POST', body: JSON.stringify(payload) }),

  // CEO Runs
  getRuns: () => request<CEORun[]>('/runs'),
  getRun: (id: number) => request<CEORun>(`/runs/${id}`),
  startRun: (payload: {
    objective: string;
    mode: string;
    workflow_name: string;
    target_agents?: string[] | null;
  }) => request<CEORun>('/runs', { method: 'POST', body: JSON.stringify(payload) }),
  cancelRun: (id: number) => request<CEORun>(`/runs/${id}/cancel`, { method: 'POST' }),
  retryRunWithFallback: (id: number) => request<CEORun>(`/runs/${id}/retry-fallback`, { method: 'POST' }),

  // Reports & Vault
  getReports: () => request<ReportsPayload>('/reports'),
  readVaultFile: (path: string) =>
    request<{ path: string; content: string }>(`/vault/file?path=${encodeURIComponent(path)}`),
};
