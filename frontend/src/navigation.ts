import { useCallback, useEffect, useState } from 'react';

export const TABS = [
  'overview',
  'ceo-workspace',
  'agents',
  'tasks',
  'approvals',
  'memory',
  'reports',
  'settings',
] as const;

export type Tab = (typeof TABS)[number];

export type Route = { view: 'landing' } | { view: 'dashboard'; tab: Tab };

const isTab = (value: string | undefined): value is Tab => TABS.includes(value as Tab);

/** `#dashboard/approvals` → approvals tab; `#dashboard` → overview; anything else → landing. */
export function parseHash(hash: string): Route {
  const [head, tab] = hash.replace(/^#/, '').split('/');
  if (head !== 'dashboard') return { view: 'landing' };
  return { view: 'dashboard', tab: isTab(tab) ? tab : 'overview' };
}

export function routeHash(route: Route): string {
  return route.view === 'landing' ? '' : `dashboard/${route.tab}`;
}

/** The current route, kept in the URL hash so reload and the back button work. */
export function useRoute(): [Route, (route: Route) => void] {
  const [route, setRoute] = useState<Route>(() => parseHash(window.location.hash));

  useEffect(() => {
    const onHashChange = () => setRoute(parseHash(window.location.hash));
    window.addEventListener('hashchange', onHashChange);
    return () => window.removeEventListener('hashchange', onHashChange);
  }, []);

  const navigate = useCallback((next: Route) => {
    window.location.hash = routeHash(next);
    window.scrollTo({ top: 0, behavior: 'auto' });
  }, []);

  return [route, navigate];
}
