import { useCallback, useEffect, useReducer, useRef, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { API_BASE } from '../api/client';
import { queryKeys } from '../api/queries';
import { RUN_EVENT_TYPES, initialRunStreamState, isTerminalPhase, runStreamReducer, type RunStreamState } from './runStream';

/** The slice of EventSource the hook uses, so tests can pass a fake. */
export interface EventSourceLike {
  readonly readyState: number;
  onopen: ((ev: Event) => void) | null;
  onerror: ((ev: Event) => void) | null;
  addEventListener(type: string, listener: (ev: MessageEvent<string>) => void): void;
  close(): void;
}

export type CreateEventSource = (url: string) => EventSourceLike;

const EVENT_SOURCE_CLOSED = 2;

const defaultCreateEventSource: CreateEventSource = (url) => new EventSource(url);

export interface RunStream {
  state: RunStreamState;
  /** Close the stream after the founder cancels the run. */
  cancel: () => void;
  /** Open a fresh stream for the same run (after the previous one gave up). */
  reconnect: () => void;
}

/**
 * Owns the single EventSource for `runId`. It closes on a terminal event, on unmount, on cancel, and before
 * opening a stream for another run. Transient errors are left to EventSource's own reconnect; only once the
 * source is closed for good does the hook give up and refetch the run.
 */
export function useRunStream(
  runId: number | null,
  { createEventSource = defaultCreateEventSource }: { createEventSource?: CreateEventSource } = {},
): RunStream {
  const queryClient = useQueryClient();
  const [state, dispatch] = useReducer(runStreamReducer, initialRunStreamState);
  const [attempt, setAttempt] = useState(0);
  const sourceRef = useRef<EventSourceLike | null>(null);

  useEffect(() => {
    if (runId === null) {
      dispatch({ kind: 'reset' });
      return;
    }
    dispatch({ kind: 'connect', runId });
    const source = createEventSource(`${API_BASE}/runs/${runId}/stream`);
    sourceRef.current = source;

    const onMessage = (ev: MessageEvent<string>) => dispatch({ kind: 'message', data: ev.data });
    RUN_EVENT_TYPES.forEach((type) => source.addEventListener(type, onMessage));
    source.addEventListener('message', onMessage);
    source.onopen = () => dispatch({ kind: 'open' });
    source.onerror = () => {
      if (source.readyState !== EVENT_SOURCE_CLOSED) {
        dispatch({ kind: 'reconnecting' });
        return;
      }
      dispatch({ kind: 'closed' });
      void queryClient.invalidateQueries({ queryKey: queryKeys.run(runId) });
      void queryClient.invalidateQueries({ queryKey: queryKeys.runs });
    };

    return () => {
      source.close();
      if (sourceRef.current === source) sourceRef.current = null;
    };
  }, [runId, attempt, createEventSource, queryClient]);

  // Terminal: close the source and refresh everything the run touched.
  const terminal = state.runId !== null && isTerminalPhase(state.phase);
  useEffect(() => {
    if (!terminal || state.runId === null) return;
    sourceRef.current?.close();
    sourceRef.current = null;
    for (const queryKey of [
      queryKeys.run(state.runId),
      queryKeys.runs,
      queryKeys.dashboard,
      queryKeys.tasks,
      queryKeys.approvals,
    ]) {
      void queryClient.invalidateQueries({ queryKey });
    }
  }, [terminal, state.runId, queryClient]);

  // Keep the inspector's step list current while the run is live.
  const lastType = state.events[state.events.length - 1]?.type;
  useEffect(() => {
    if (state.runId !== null && (lastType === 'agent_completed' || lastType === 'plan_created')) {
      void queryClient.invalidateQueries({ queryKey: queryKeys.run(state.runId) });
    }
  }, [lastType, state.events.length, state.runId, queryClient]);

  const cancel = useCallback(() => {
    sourceRef.current?.close();
    sourceRef.current = null;
    dispatch({ kind: 'cancel' });
  }, []);

  const reconnect = useCallback(() => setAttempt((n) => n + 1), []);

  return { state, cancel, reconnect };
}
