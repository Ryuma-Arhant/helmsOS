import type { CEORun, JsonObject } from '../types';

/** Terminal SSE types and the stream phase each one ends in. The one definition of the terminal set. */
export const TERMINAL_PHASE = {
  run_completed: 'completed',
  run_failed: 'failed',
  run_cancelled: 'cancelled',
} as const;

export type TerminalEventType = keyof typeof TERMINAL_PHASE;

const PROGRESS_EVENT_TYPES = [
  'run_started',
  'context_loaded',
  'plan_created',
  'agent_started',
  'tool_executed',
  'agent_verified',
  'agent_completed',
  'conflict_resolved',
] as const;

export const RUN_EVENT_TYPES = [
  ...PROGRESS_EVENT_TYPES,
  ...(Object.keys(TERMINAL_PHASE) as TerminalEventType[]),
  'heartbeat',
] as const;

export type RunEventType = (typeof RUN_EVENT_TYPES)[number];

/** One SSE message: `{type, run_id, timestamp, data}`, discriminated by `type`. */
export type RunEvent = {
  [T in RunEventType]: { type: T; run_id: number; timestamp: string; data: JsonObject };
}[RunEventType];

export type RunPhase = 'idle' | 'connecting' | 'streaming' | 'completed' | 'failed' | 'cancelled';

export interface RunStreamState {
  runId: number | null;
  phase: RunPhase;
  /** Displayable events in arrival order. Heartbeats never land here. */
  events: RunEvent[];
}

export type RunStreamAction =
  | { kind: 'connect'; runId: number }
  | { kind: 'reset' }
  /** Transport opened (also after an automatic reconnect). */
  | { kind: 'open' }
  /** Transient transport error; EventSource is reconnecting on its own. */
  | { kind: 'reconnecting' }
  /** The transport closed for good without a terminal event. */
  | { kind: 'closed' }
  /** The founder cancelled the run. */
  | { kind: 'cancel' }
  /** Raw SSE `data` string, parsed here. */
  | { kind: 'message'; data: string };

export const initialRunStreamState: RunStreamState = { runId: null, phase: 'idle', events: [] };

const isTerminalType = (type: RunEventType): type is TerminalEventType => type in TERMINAL_PHASE;

export const isTerminalPhase = (phase: RunPhase): boolean => phase === 'completed' || phase === 'failed' || phase === 'cancelled';

const isLive = (phase: RunPhase) => phase === 'connecting' || phase === 'streaming';

/** Parses one SSE `data` payload. Returns null for anything not matching the contract. */
export function parseRunEvent(raw: string): RunEvent | null {
  let value: unknown;
  try {
    value = JSON.parse(raw);
  } catch {
    return null;
  }
  if (typeof value !== 'object' || value === null) return null;
  const { type, run_id, timestamp, data } = value as Record<string, unknown>;
  if (typeof type !== 'string' || !(RUN_EVENT_TYPES as readonly string[]).includes(type)) return null;
  if (typeof run_id !== 'number' || typeof timestamp !== 'string') return null;
  if (typeof data !== 'object' || data === null || Array.isArray(data)) return null;
  return { type, run_id, timestamp, data } as RunEvent;
}

export function runStreamReducer(state: RunStreamState, action: RunStreamAction): RunStreamState {
  switch (action.kind) {
    case 'connect':
      return { runId: action.runId, phase: 'connecting', events: [] };
    case 'reset':
      return initialRunStreamState;
    case 'open':
      return state.phase === 'connecting' ? { ...state, phase: 'streaming' } : state;
    case 'reconnecting':
      return state.phase === 'streaming' ? { ...state, phase: 'connecting' } : state;
    case 'closed':
      return isLive(state.phase) ? { ...state, phase: 'idle' } : state;
    case 'cancel':
      return isLive(state.phase) ? { ...state, phase: 'cancelled' } : state;
    case 'message': {
      if (!isLive(state.phase)) return state;
      const event = parseRunEvent(action.data);
      if (!event || event.run_id !== state.runId) return state;
      // Heartbeat is liveness only: it proves the stream is up but adds nothing to show.
      if (event.type === 'heartbeat') return state.phase === 'connecting' ? { ...state, phase: 'streaming' } : state;
      // A reconnect replays history from the start; drop what we already have.
      if (state.events.some((e) => e.type === event.type && e.timestamp === event.timestamp)) return state;
      const phase = isTerminalType(event.type) ? TERMINAL_PHASE[event.type] : 'streaming';
      return { ...state, phase, events: [...state.events, event] };
    }
  }
}

/** Provider error types the backend writes as `[type] message` into `CEORun.error_message`. */
const PROVIDER_ERROR_TYPES = new Set([
  'provider_error',
  'configuration_error',
  'authentication_error',
  'rate_limit_error',
  'invalid_model_error',
  'timeout_error',
  'network_error',
  'response_parse_error',
  'service_unavailable_error',
]);

export type RunFailure =
  | { kind: 'provider'; errorType: string; message: string }
  | { kind: 'other'; message: string };

/** Splits a failed run into provider/configuration errors (retryable on the local engine) and everything else. */
export function classifyRunFailure(run: Pick<CEORun, 'error_message' | 'execution_mode'>): RunFailure {
  const match = /^\[([a-z_]+)\]\s*([\s\S]*)$/.exec(run.error_message);
  if (match && PROVIDER_ERROR_TYPES.has(match[1]) && run.execution_mode !== 'local_fallback') {
    return { kind: 'provider', errorType: match[1], message: match[2] };
  }
  return { kind: 'other', message: run.error_message || 'The run failed without an error message.' };
}
