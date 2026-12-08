import type {
  Agent,
  AgentDetail,
  ApprovalDecision,
  ApprovalRequest,
  CEORun,
  DashboardSummary,
  ExecutionLimits,
  ProviderInfo,
  ProviderKey,
  ProviderTestResult,
  ProviderUpdate,
  ReadinessReport,
  ReportsPayload,
  RunStart,
  SystemSettings,
  Task,
  TaskCreate,
  TaskUpdate,
  VaultFile,
  Workflow,
  Workspace,
  WorkspaceUpdate,
} from '../types';

export const API_BASE = '/api';

/** A non-2xx response. `message` carries the backend's `detail` when it sent one. */
export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

function detailMessage(body: unknown): string | null {
  if (typeof body !== 'object' || body === null) return null;
  const { detail, message } = body as { detail?: unknown; message?: unknown };
  if (typeof detail === 'string') return detail;
  // FastAPI validation errors: detail is a list of {msg, loc}.
  if (Array.isArray(detail)) {
    const msgs = detail
      .map((d) => (typeof d === 'object' && d !== null && 'msg' in d ? String((d as { msg: unknown }).msg) : ''))
      .filter(Boolean);
    if (msgs.length > 0) return msgs.join('; ');
  }
  if (typeof message === 'string') return message;
  return null;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...(init?.headers || {}) },
  });
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      msg = detailMessage(await res.json()) ?? msg;
    } catch {
      // Body was not JSON; keep the status message.
    }
    throw new ApiError(msg, res.status);
  }
  return res.json() as Promise<T>;
}

const json = (method: string, body: unknown): RequestInit => ({ method, body: JSON.stringify(body) });

export const api = {
  getDashboard: () => request<DashboardSummary>('/dashboard'),
  updateWorkspace: (payload: WorkspaceUpdate) => request<Workspace>('/workspaces/active', json('PATCH', payload)),
  runReadinessAudit: () => request<ReadinessReport>('/workspaces/active/readiness', { method: 'POST' }),

  // Providers & system settings
  getProviders: () => request<ProviderInfo[]>('/providers'),
  updateProvider: (providerKey: ProviderKey, payload: ProviderUpdate) =>
    request<ProviderInfo>(`/providers/${providerKey}`, json('PUT', payload)),
  testProvider: (providerKey: ProviderKey) =>
    request<ProviderTestResult>(`/providers/${providerKey}/test`, { method: 'POST' }),
  getSystemSettings: () => request<SystemSettings>('/settings/system'),
  updateExecutionLimits: (payload: Partial<ExecutionLimits>) =>
    request<ExecutionLimits>('/settings/execution', json('PATCH', payload)),

  // Agents
  getAgentDetail: (key: string) => request<AgentDetail>(`/agents/${key}`),
  updateAgent: (
    key: string,
    payload: Partial<Pick<Agent, 'status' | 'role' | 'description' | 'responsibilities' | 'preferred_provider' | 'preferred_model'>>,
  ) => request<Agent>(`/agents/${key}`, json('PATCH', payload)),

  // Tasks
  getTasks: () => request<Task[]>('/tasks'),
  createTask: (payload: TaskCreate) => request<Task>('/tasks', json('POST', payload)),
  updateTask: (id: number, payload: TaskUpdate) => request<Task>(`/tasks/${id}`, json('PATCH', payload)),
  deleteTask: (id: number) => request<{ deleted: boolean }>(`/tasks/${id}`, { method: 'DELETE' }),

  // Approvals
  getApprovals: () => request<ApprovalRequest[]>('/approvals'),
  decideApproval: (id: number, payload: ApprovalDecision) =>
    request<ApprovalRequest>(`/approvals/${id}/decide`, json('POST', payload)),

  // CEO runs
  getWorkflows: () => request<Workflow[]>('/workflows'),
  getRuns: () => request<CEORun[]>('/runs'),
  getRun: (id: number) => request<CEORun>(`/runs/${id}`),
  startRun: (payload: RunStart) => request<CEORun>('/runs', json('POST', payload)),
  cancelRun: (id: number) => request<CEORun>(`/runs/${id}/cancel`, { method: 'POST' }),
  retryRunWithFallback: (id: number) => request<CEORun>(`/runs/${id}/retry-fallback`, { method: 'POST' }),

  // Reports & vault
  getReports: () => request<ReportsPayload>('/reports'),
  readVaultFile: (path: string) => request<VaultFile>(`/vault/file?path=${encodeURIComponent(path)}`),
};

export type ApiClient = typeof api;
