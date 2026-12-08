export interface TeamMember {
  name: string;
  role: string;
  responsibilities: string;
  contact: string;
  is_operator: boolean;
}

export interface DepartmentInfo {
  key: string;
  name: string;
  lead_agent: string;
  status: string;
  focus: string;
}

export interface KeyResult {
  id?: number;
  workspace_id?: number;
  code: string;
  title: string;
  target: string;
  current: string;
  status: 'on-track' | 'at-risk' | 'done' | 'blocked';
  due_date: string;
}

export interface Workspace {
  id: number;
  name: string;
  mission: string;
  vision: string;
  industry: string;
  stage: 'pre-mvp' | 'mvp' | 'growth' | 'scale';
  tech_stack: string;
  current_objective: string;
  budget_total: number;
  budget_spent: number;
  monthly_burn: number;
  cash_on_hand: number;
  runway_months: number;
  next_payroll_date: string;
  team: TeamMember[];
  departments: DepartmentInfo[];
  priorities: string[];
  constraints: string[];
  assumptions: string[];
  local_repo_path: string;
  remote_repo_url: string;
  connectors: Record<string, any>;
  ai_provider: string;
  ai_model: string;
  ai_base_url: string;
  has_api_key: boolean;
  notes: string;
  key_results: KeyResult[];
  created_at: string;
  updated_at: string;
}

export interface ProviderInfo {
  provider_key: 'gemini' | 'openai' | 'anthropic' | 'local-rule-engine';
  display_name: string;
  description: string;
  supported_models: string[];
  active_model: string;
  base_url: string;
  has_credentials: boolean;
  credential_source: 'database' | 'environment' | 'none';
  masked_api_key: string;
  is_active: boolean;
  is_enabled: boolean;
  last_tested_at: string | null;
  last_test_ok: boolean | null;
  last_error: string;
}

export interface ProviderTestResult {
  ok: boolean;
  provider: string;
  model: string;
  latency_ms: number;
  message: string;
  error_type: string;
  tested_at: string;
}

export interface SystemSettings {
  application: {
    app_name: string;
    app_version: string;
    app_env: string;
    debug: boolean;
    host: string;
    port: number;
    database_backend: string;
  };
  active_provider: {
    configured_preference: string;
    resolved_provider: string;
    resolved_model: string;
    execution_mode: string;
    credential_source: string;
  };
  execution_limits: {
    max_agent_calls_per_run: number;
    max_recursion_depth: number;
    max_run_duration_seconds: number;
    max_retries_per_agent: number;
    max_token_budget_per_run: number;
    expense_approval_threshold_usd: number;
  };
  security: {
    backend_env_present: boolean;
    credential_encryption: string;
    secret_key_configured: boolean;
    secrets_exposed_to_browser: boolean;
    cors_origins: string[];
  };
}

export interface Agent {
  id: number;
  workspace_id: number;
  key: 'ceo' | 'product' | 'engineering' | 'ops' | 'growth' | 'finance';
  name: string;
  role: string;
  description: string;
  responsibilities: string[];
  permissions: string[];
  status: 'active' | 'dormant' | 'busy' | 'error';
  current_assignment: string;
  preferred_provider: string;
  preferred_model: string;
  last_active_at: string | null;
  total_runs: number;
}

export interface Task {
  id: number;
  workspace_id: number;
  code: string;
  title: string;
  description: string;
  assigned_agent: string;
  priority: 'low' | 'medium' | 'high' | 'critical';
  status: 'assigned' | 'in_progress' | 'blocked' | 'completed' | 'cancelled';
  dependencies: string[];
  acceptance_criteria: string;
  due_date: string;
  spec_path: string;
  result: string;
  ceo_run_id: number | null;
  created_at: string;
  completed_at: string | null;
}

export interface ApprovalRequest {
  id: number;
  workspace_id: number;
  ceo_run_id: number | null;
  task_id: number | null;
  requested_by_agent: string;
  title: string;
  category: string;
  description: string;
  consequences: string;
  options: string[];
  recommendation: string;
  action_type: string;
  action_payload: Record<string, any>;
  estimated_cost: number;
  status: 'pending' | 'approved' | 'rejected' | 'changes_requested';
  reviewer_note: string;
  execution_status: 'not_executed' | 'executed' | 'failed';
  execution_result: Record<string, any>;
  verified: boolean;
  verification_notes: string;
  created_at: string;
  decided_at: string | null;
  executed_at: string | null;
}

export interface AgentExecution {
  id: number;
  workspace_id: number;
  ceo_run_id: number | null;
  agent_key: string;
  step_index: number;
  task_id: number | null;
  input_summary: string;
  output_summary: string;
  structured_output: {
    findings?: string[];
    recommendations?: string[];
    risks?: string[];
    summary?: string;
    status_note?: string;
  };
  tool_calls: Array<{ tool: string; ok: boolean; output: Record<string, any> }>;
  status: string;
  verified: boolean;
  verification_report: {
    passed?: boolean;
    checks?: Array<{ name: string; passed: boolean; detail: string }>;
  };
  retries: number;
  duration_ms: number;
  token_usage: Record<string, number>;
  error_message: string;
  created_at: string;
  completed_at: string | null;
}

export interface CEORun {
  id: number;
  workspace_id: number;
  objective: string;
  mode: string;
  workflow_name: string;
  status: 'running' | 'completed' | 'failed' | 'awaiting_approval' | 'cancelled';
  provider_used: string;
  model_used: string;
  execution_mode: 'external_ai' | 'local_fallback' | 'pending';
  fallback_available: boolean;
  elapsed_since_last_sec: number | null;
  execution_plan: {
    rationale?: string;
    selected_agents?: string[];
    steps?: Array<{ step: number; agent: string; goal: string; dormant?: boolean }>;
    guardrails?: Record<string, any>;
  };
  reality_summary: {
    working_well?: string[];
    blocked?: string[];
    attention_ranked?: string[];
    unfinished_prior?: string[];
  };
  signals: Array<{ input: string; label: string; rationale: string }>;
  assumption_stress_test: {
    assumption?: string;
    disproving_evidence?: string;
    findings?: string;
  };
  time_horizon: {
    immediate?: string;
    medium?: string;
    long?: string;
    mission_alignment?: string;
  };
  okr_assessment: Array<{ code: string; status: string; note: string }>;
  conflict_resolutions: Array<{ conflict: string; resolution: string; winner: string }>;
  external_narrative: string;
  consolidated_response: string;
  proactive_suggestions: string[];
  next_session_focus: string[];
  artifact_path: string;
  token_usage: Record<string, number>;
  duration_ms: number;
  error_message: string;
  created_at: string;
  completed_at: string | null;
  executions: AgentExecution[];
}

export interface Decision {
  id: number;
  workspace_id: number;
  ceo_run_id: number | null;
  title: string;
  decision_type: 'made' | 'deferred';
  rationale: string;
  owner: string;
  cost_impact: string;
  status: string;
  created_at: string;
}

export interface ActivityLog {
  id: number;
  workspace_id: number;
  event_type: string;
  actor: string;
  summary: string;
  details: Record<string, any>;
  created_at: string;
}

export interface ReadinessReport {
  score: number;
  status: 'ready' | 'warnings' | 'critical';
  critical_issues: Array<{ area: string; detail: string }>;
  warnings: Array<{ area: string; detail: string }>;
  passed_checks: string[];
  recommendations: string[];
  financial_metrics: Record<string, any>;
  connector_status: Array<{ name: string; enabled: boolean; status: string }>;
  checked_at: string;
}

export interface DashboardSummary {
  workspace: Workspace;
  metrics: {
    active_agents: number;
    total_agents: number;
    running_workflows: number;
    pending_approvals: number;
    open_tasks: number;
    completed_tasks: number;
    runway_months: number;
    monthly_burn: number;
    total_runs: number;
  };
  agents: Agent[];
  recent_decisions: Decision[];
  recent_activity: ActivityLog[];
  pending_approvals: ApprovalRequest[];
  recent_runs: CEORun[];
  open_tasks: Task[];
}

export interface ReportsPayload {
  ceo_runs: CEORun[];
  agent_executions: AgentExecution[];
  failed_or_unverified: AgentExecution[];
  decisions: Decision[];
  task_history: Task[];
  approval_history: ApprovalRequest[];
  vault_files: Array<{ path: string; size: number; modified_at: string }>;
}
