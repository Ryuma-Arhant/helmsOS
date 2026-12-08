import { useMutation, useQuery, useQueryClient, type QueryKey } from '@tanstack/react-query';
import { useApi } from './ApiProvider';
import type { ApiClient } from './client';
import { errorMessage, useNotify } from '../components/Notices';
import type {
  ApprovalDecision,
  ExecutionLimits,
  ProviderKey,
  ProviderUpdate,
  RunStart,
  TaskCreate,
  TaskUpdate,
  WorkspaceUpdate,
} from '../types';

/** Every server-state cache key. Mutations invalidate by these, never by ad hoc arrays. */
export const queryKeys = {
  dashboard: ['dashboard'],
  tasks: ['tasks'],
  approvals: ['approvals'],
  providers: ['providers'],
  reports: ['reports'],
  /** Prefix of every agent(key); invalidating it refreshes all agent details. */
  agents: ['agent'],
  agent: (key: string) => ['agent', key],
  systemSettings: ['systemSettings'],
  workflows: ['workflows'],
  runs: ['runs', 'list'],
  run: (id: number) => ['runs', 'detail', id],
  vaultFile: (path: string) => ['vaultFile', path],
} as const;

// ---------------------------------------------------------------------------
// Queries
// ---------------------------------------------------------------------------

export function useDashboard() {
  const api = useApi();
  return useQuery({ queryKey: queryKeys.dashboard, queryFn: () => api.getDashboard() });
}

export function useTasks() {
  const api = useApi();
  return useQuery({ queryKey: queryKeys.tasks, queryFn: () => api.getTasks() });
}

export function useApprovals() {
  const api = useApi();
  return useQuery({ queryKey: queryKeys.approvals, queryFn: () => api.getApprovals() });
}

export function useProviders() {
  const api = useApi();
  return useQuery({ queryKey: queryKeys.providers, queryFn: () => api.getProviders() });
}

export function useReports() {
  const api = useApi();
  return useQuery({ queryKey: queryKeys.reports, queryFn: () => api.getReports() });
}

export function useAgent(key: string) {
  const api = useApi();
  return useQuery({ queryKey: queryKeys.agent(key), queryFn: () => api.getAgentDetail(key) });
}

export function useSystemSettings() {
  const api = useApi();
  return useQuery({ queryKey: queryKeys.systemSettings, queryFn: () => api.getSystemSettings() });
}

export function useWorkflows() {
  const api = useApi();
  return useQuery({ queryKey: queryKeys.workflows, queryFn: () => api.getWorkflows(), staleTime: Infinity });
}

export function useRuns() {
  const api = useApi();
  return useQuery({ queryKey: queryKeys.runs, queryFn: () => api.getRuns() });
}

export function useRun(id: number | null) {
  const api = useApi();
  return useQuery({
    queryKey: queryKeys.run(id ?? -1),
    queryFn: () => api.getRun(id as number),
    enabled: id !== null,
  });
}

export function useVaultFile(path: string | null) {
  const api = useApi();
  return useQuery({
    queryKey: queryKeys.vaultFile(path ?? ''),
    queryFn: () => api.readVaultFile(path as string),
    enabled: path !== null,
  });
}

// ---------------------------------------------------------------------------
// Mutations
// ---------------------------------------------------------------------------

interface ApiMutationSpec<TVars, TData> {
  /** Names the action in the error notice: "<action> failed". */
  action: string;
  run: (api: ApiClient, vars: TVars) => Promise<TData>;
  invalidates: readonly QueryKey[] | ((vars: TVars, data: TData) => readonly QueryKey[]);
  success?: (data: TData, vars: TVars) => string;
}

function useApiMutation<TVars, TData>(spec: ApiMutationSpec<TVars, TData>) {
  const api = useApi();
  const queryClient = useQueryClient();
  const notify = useNotify();
  return useMutation<TData, Error, TVars>({
    mutationFn: (vars) => spec.run(api, vars),
    onSuccess: async (data, vars) => {
      const keys = typeof spec.invalidates === 'function' ? spec.invalidates(vars, data) : spec.invalidates;
      await Promise.all(keys.map((queryKey) => queryClient.invalidateQueries({ queryKey })));
      if (spec.success) notify.success(spec.success(data, vars));
    },
    onError: (err) => notify.error(`${spec.action} failed`, errorMessage(err)),
  });
}

export const useUpdateWorkspace = () =>
  useApiMutation({
    action: 'Save company memory',
    run: (api, payload: WorkspaceUpdate) => api.updateWorkspace(payload),
    invalidates: [queryKeys.dashboard, queryKeys.reports],
  });

export const useRunReadinessAudit = () =>
  useApiMutation({
    action: 'Readiness audit',
    run: (api, _: void) => api.runReadinessAudit(),
    invalidates: [queryKeys.dashboard],
  });

export const useUpdateProvider = () =>
  useApiMutation({
    action: 'Save provider',
    run: (api, { key, payload }: { key: ProviderKey; payload: ProviderUpdate }) => api.updateProvider(key, payload),
    invalidates: [queryKeys.providers, queryKeys.systemSettings, queryKeys.dashboard],
  });

export const useTestProvider = () =>
  useApiMutation({
    action: 'Connection test',
    run: (api, key: ProviderKey) => api.testProvider(key),
    invalidates: [queryKeys.providers],
  });

export const useUpdateExecutionLimits = () =>
  useApiMutation({
    action: 'Save guardrails',
    run: (api, limits: ExecutionLimits) => api.updateExecutionLimits(limits),
    invalidates: [queryKeys.systemSettings],
    success: () => 'Updated orchestration execution guardrails.',
  });

export const useUpdateAgent = () =>
  useApiMutation({
    action: 'Update agent',
    run: (api, { key, payload }: { key: string; payload: Parameters<ApiClient['updateAgent']>[1] }) =>
      api.updateAgent(key, payload),
    invalidates: ({ key }) => [queryKeys.dashboard, queryKeys.agent(key)],
  });

const taskKeys = [queryKeys.tasks, queryKeys.dashboard, queryKeys.agents];

export const useCreateTask = () =>
  useApiMutation({
    action: 'Create task',
    run: (api, payload: TaskCreate) => api.createTask(payload),
    invalidates: taskKeys,
  });

export const useUpdateTask = () =>
  useApiMutation({
    action: 'Update task',
    run: (api, { id, payload }: { id: number; payload: TaskUpdate }) => api.updateTask(id, payload),
    invalidates: taskKeys,
  });

export const useDeleteTask = () =>
  useApiMutation({
    action: 'Delete task',
    run: (api, id: number) => api.deleteTask(id),
    invalidates: taskKeys,
  });

export const useDecideApproval = () =>
  useApiMutation({
    action: 'Approval decision',
    run: (api, { id, decision }: { id: number; decision: ApprovalDecision }) => api.decideApproval(id, decision),
    // Approving executes the action, which can touch workspace money, tasks and agents.
    invalidates: [queryKeys.approvals, queryKeys.dashboard, queryKeys.tasks, queryKeys.reports, queryKeys.agents],
  });

export const useStartRun = () =>
  useApiMutation({
    action: 'Start CEO session',
    run: (api, payload: RunStart) => api.startRun(payload),
    invalidates: [queryKeys.runs, queryKeys.dashboard],
  });

export const useCancelRun = () =>
  useApiMutation({
    action: 'Cancel run',
    run: (api, id: number) => api.cancelRun(id),
    invalidates: (id) => [queryKeys.run(id), queryKeys.runs, queryKeys.dashboard],
  });

export const useRetryRunWithFallback = () =>
  useApiMutation({
    action: 'Retry with local engine',
    run: (api, id: number) => api.retryRunWithFallback(id),
    invalidates: [queryKeys.runs, queryKeys.dashboard],
  });
