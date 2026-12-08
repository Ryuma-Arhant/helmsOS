import React from 'react';
import type { UseQueryResult } from '@tanstack/react-query';
import { AlertTriangle, RefreshCw } from 'lucide-react';

interface Props<T> {
  query: UseQueryResult<T, Error>;
  /** What is being loaded, e.g. "tasks". */
  what: string;
  children: (data: T) => React.ReactNode;
}

/**
 * Renders a query's data once it exists. A first-load failure shows an error with a retry button.
 * A failed background refetch keeps the data on screen and adds a banner above it.
 */
export function QueryGate<T>({ query, what, children }: Props<T>) {
  const retry = () => void query.refetch();

  if (query.data !== undefined) {
    return (
      <>
        {query.isError && (
          <div
            role="alert"
            className="mb-4 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-amber-700/35 bg-amber-500/10 px-3.5 py-2.5 text-xs text-amber-950"
          >
            <span className="flex items-center gap-2">
              <AlertTriangle className="h-4 w-4 shrink-0" />
              Could not refresh {what}: {query.error.message}. Showing the last loaded data.
            </span>
            <RetryButton onClick={retry} busy={query.isFetching} />
          </div>
        )}
        {children(query.data)}
      </>
    );
  }

  if (query.isError) {
    return (
      <div role="alert" className="space-y-3 rounded-xl border border-rose-700/30 bg-rose-500/10 p-6 text-sm text-rose-900">
        <div className="font-bold uppercase tracking-wider">Could not load {what}</div>
        <p className="font-mono text-xs">{query.error.message}</p>
        <RetryButton onClick={retry} busy={query.isFetching} />
      </div>
    );
  }

  return (
    <div className="rounded-xl border border-[rgba(10,10,10,0.14)] bg-[#F5F3EF]/90 p-10 text-center text-sm font-medium text-[#6F6F6B]">
      Loading {what}…
    </div>
  );
}

const RetryButton: React.FC<{ onClick: () => void; busy: boolean }> = ({ onClick, busy }) => (
  <button
    type="button"
    onClick={onClick}
    disabled={busy}
    className="inline-flex items-center gap-1.5 rounded-full border border-current/30 px-3 py-1 text-xs font-bold disabled:opacity-50"
  >
    <RefreshCw className={`h-3.5 w-3.5 ${busy ? 'animate-spin' : ''}`} />
    {busy ? 'Retrying…' : 'Retry'}
  </button>
);
