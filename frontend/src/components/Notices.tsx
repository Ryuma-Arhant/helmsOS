import React, { createContext, useCallback, useContext, useMemo, useState } from 'react';
import { AlertCircle, CheckCircle2, X } from 'lucide-react';

type Tone = 'error' | 'success';

interface Notice {
  id: number;
  tone: Tone;
  title: string;
  message: string;
}

interface Notify {
  error: (title: string, message: string) => void;
  success: (message: string) => void;
}

const SUCCESS_TTL_MS = 4000;

const NoticeContext = createContext<Notify | null>(null);

export function errorMessage(err: unknown): string {
  return err instanceof Error ? err.message : String(err);
}

/** The one place mutation failures and confirmations reach the user. Errors stay until dismissed. */
export const NoticeProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [notices, setNotices] = useState<Notice[]>([]);

  const dismiss = useCallback((id: number) => setNotices((all) => all.filter((n) => n.id !== id)), []);

  const push = useCallback(
    (tone: Tone, title: string, message: string) => {
      const id = Date.now() + Math.random();
      setNotices((all) => [...all, { id, tone, title, message }]);
      if (tone === 'success') setTimeout(() => dismiss(id), SUCCESS_TTL_MS);
    },
    [dismiss],
  );

  const notify = useMemo<Notify>(
    () => ({
      error: (title, message) => push('error', title, message),
      success: (message) => push('success', '', message),
    }),
    [push],
  );

  return (
    <NoticeContext.Provider value={notify}>
      {children}
      <div className="fixed bottom-4 right-4 z-[60] flex w-[min(24rem,calc(100vw-2rem))] flex-col gap-2" aria-live="polite">
        {notices.map((n) => (
          <div
            key={n.id}
            role={n.tone === 'error' ? 'alert' : 'status'}
            className={`flex items-start gap-2.5 rounded-xl border p-3.5 text-xs shadow-lg ${
              n.tone === 'error'
                ? 'border-rose-700/40 bg-[#FBEFEF] text-rose-950'
                : 'border-emerald-800/30 bg-[#EFF6F1] text-emerald-950'
            }`}
          >
            {n.tone === 'error' ? (
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            ) : (
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
            )}
            <div className="min-w-0 flex-1 space-y-0.5">
              {n.title && <div className="font-bold">{n.title}</div>}
              <div className="break-words">{n.message}</div>
            </div>
            <button
              type="button"
              onClick={() => dismiss(n.id)}
              aria-label="Dismiss"
              className="shrink-0 opacity-60 hover:opacity-100"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        ))}
      </div>
    </NoticeContext.Provider>
  );
};

export function useNotify(): Notify {
  const ctx = useContext(NoticeContext);
  if (!ctx) throw new Error('useNotify must be used inside <NoticeProvider>');
  return ctx;
}
