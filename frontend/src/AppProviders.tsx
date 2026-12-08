import React, { useState } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ApiProvider } from './api/ApiProvider';
import type { ApiClient } from './api/client';
import { NoticeProvider } from './components/Notices';

export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: { retry: 1, staleTime: 5_000 },
    },
  });
}

/** Everything a page needs to read and write server state. Tests pass a fake `api`. */
export const AppProviders: React.FC<{ api?: ApiClient; queryClient?: QueryClient; children: React.ReactNode }> = ({
  api,
  queryClient,
  children,
}) => {
  const [client] = useState(() => queryClient ?? createQueryClient());
  return (
    <QueryClientProvider client={client}>
      <ApiProvider api={api}>
        <NoticeProvider>{children}</NoticeProvider>
      </ApiProvider>
    </QueryClientProvider>
  );
};
