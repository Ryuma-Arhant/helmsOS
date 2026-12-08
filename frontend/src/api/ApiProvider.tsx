import React, { createContext, useContext } from 'react';
import { api as httpApi, type ApiClient } from './client';

const ApiContext = createContext<ApiClient>(httpApi);

/** Supplies the API client. Defaults to the HTTP client; tests pass a fake. */
export const ApiProvider: React.FC<{ api?: ApiClient; children: React.ReactNode }> = ({ api = httpApi, children }) => (
  <ApiContext.Provider value={api}>{children}</ApiContext.Provider>
);

export const useApi = (): ApiClient => useContext(ApiContext);
