import React, { useState } from 'react';
import { useIsFetching, useQueryClient } from '@tanstack/react-query';
import {
  ArrowLeft,
  BarChart3,
  Bot,
  Briefcase,
  CheckSquare,
  Compass,
  Cpu,
  Database,
  LayoutDashboard,
  Menu,
  RefreshCw,
  Settings as SettingsIcon,
  ShieldAlert,
  X,
  type LucideIcon,
} from 'lucide-react';
import { useDashboard, useProviders } from './api/queries';
import type { DashboardSummary } from './types';
import { useRoute, type Tab } from './navigation';
import { QueryGate } from './components/QueryGate';
import { LandingPage } from './components/LandingPage';
import { OverviewPage } from './pages/OverviewPage';
import { CeoWorkspacePage } from './pages/CeoWorkspacePage';
import { AgentsPage } from './pages/AgentsPage';
import { TasksPage } from './pages/TasksPage';
import { ApprovalsPage } from './pages/ApprovalsPage';
import { MemoryPage } from './pages/MemoryPage';
import { ReportsPage } from './pages/ReportsPage';
import { SettingsPage } from './pages/SettingsPage';
import { OnboardingPage } from './pages/OnboardingPage';
import { formatRunway } from './format';

const NAV_ITEMS: Array<{ id: Tab; label: string; icon: LucideIcon }> = [
  { id: 'overview', label: 'Command Center', icon: LayoutDashboard },
  { id: 'ceo-workspace', label: 'CEO Workspace', icon: Briefcase },
  { id: 'agents', label: 'Agent Management', icon: Bot },
  { id: 'tasks', label: 'Tasks & Projects', icon: CheckSquare },
  { id: 'approvals', label: 'Approval Center', icon: ShieldAlert },
  { id: 'memory', label: 'Company Memory', icon: Database },
  { id: 'reports', label: 'Reports & History', icon: BarChart3 },
  { id: 'settings', label: 'Settings & AI', icon: SettingsIcon },
];

export function App() {
  const [route, navigate] = useRoute();
  const openTab = (tab: Tab) => navigate({ view: 'dashboard', tab });

  if (route.view === 'landing') {
    return <LandingPage onGetStarted={openTab} />;
  }
  return <Dashboard tab={route.tab} onNavigate={openTab} onLeave={() => navigate({ view: 'landing' })} />;
}

const Dashboard: React.FC<{ tab: Tab; onNavigate: (tab: Tab) => void; onLeave: () => void }> = ({
  tab,
  onNavigate,
  onLeave,
}) => {
  const dashboardQuery = useDashboard();
  const providersQuery = useProviders();
  const queryClient = useQueryClient();
  const fetching = useIsFetching() > 0;
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const dashboard = dashboardQuery.data;
  const pendingCount = dashboard?.metrics.pending_approvals ?? 0;
  const activeProvider = providersQuery.data?.find((p) => p.is_active);

  return (
    <div className="relative min-h-screen flex bg-[#F5F3EF] text-[#0A0A0A] overflow-x-hidden">
      {/* Persistent SVG Grain Overlay */}
      <div className="grain-overlay" aria-hidden="true" />
      {/* Subtle Halftone Dot Texture Layer */}
      <div className="fixed inset-0 halftone-subtle pointer-events-none z-0 opacity-65" aria-hidden="true" />

      {/* Executive Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 w-64 bg-[#EAE7E1]/95 backdrop-blur-md border-r border-[rgba(10,10,10,0.14)] flex flex-col transition-transform lg:static lg:translate-x-0 ${
          mobileMenuOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        <div className="h-16 px-5 flex items-center justify-between border-b border-[rgba(10,10,10,0.12)]">
          <button
            type="button"
            onClick={onLeave}
            title="Return to Landing Page"
            className="flex items-center gap-3 text-left group"
          >
            <div className="w-8 h-8 rounded-full bg-[#0A0A0A] flex items-center justify-center text-[#F5F3EF] shadow-sm transition-transform group-hover:scale-105">
              <Compass className="w-4 h-4" />
            </div>
            <div>
              <div className="text-sm font-black uppercase tracking-[0.18em] text-[#0A0A0A]">HelmOS</div>
              <div className="text-[10px] font-bold uppercase tracking-[0.14em] text-[#6F6F6B]">
                Startup Operating System
              </div>
            </div>
          </button>
          <button onClick={() => setMobileMenuOpen(false)} className="lg:hidden text-[#6F6F6B] hover:text-[#0A0A0A]">
            <X className="w-5 h-5" />
          </button>
        </div>

        <nav className="flex-1 p-3 space-y-1 overflow-y-auto">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = tab === item.id;
            return (
              <button
                key={item.id}
                onClick={() => {
                  onNavigate(item.id);
                  setMobileMenuOpen(false);
                }}
                className={`w-full flex items-center justify-between px-3 py-2.5 rounded-lg text-xs font-bold tracking-wide transition ${
                  active
                    ? 'bg-[#0A0A0A] text-[#F5F3EF] shadow-sm'
                    : 'text-[#0A0A0A]/70 hover:text-[#0A0A0A] hover:bg-[#F5F3EF]/80 border border-transparent'
                }`}
              >
                <span className="flex items-center gap-2.5">
                  <Icon className={`w-4 h-4 ${active ? 'text-[#F5F3EF]' : 'text-[#6F6F6B]'}`} />
                  {item.label}
                </span>
                {item.id === 'approvals' && pendingCount > 0 && (
                  <span
                    className={`px-1.5 py-0.5 text-[10px] font-bold rounded-full tabular-nums ${
                      active ? 'bg-[#F5F3EF] text-[#0A0A0A]' : 'bg-[#0A0A0A] text-[#F5F3EF]'
                    }`}
                  >
                    {pendingCount}
                  </span>
                )}
              </button>
            );
          })}
        </nav>

        {dashboard?.workspace.is_configured && (
          <div className="p-4 border-t border-[rgba(10,10,10,0.12)] text-xs space-y-2 bg-[#E3DFD7]/80">
            <div className="font-bold uppercase tracking-wider text-[#0A0A0A] truncate">{dashboard.workspace.name}</div>
            <div className="flex items-center justify-between text-[#6F6F6B]">
              <span>Runway</span>
              <span className="text-emerald-800 font-mono font-semibold tabular-nums">
                {formatRunway(dashboard.metrics.runway_months)}
              </span>
            </div>
            <div className="flex items-center justify-between text-[#6F6F6B]">
              <span>AI Engine</span>
              <span className="text-[#0A0A0A] font-mono font-medium truncate max-w-[125px]">
                {activeProvider?.provider_key || dashboard.workspace.ai_provider}
              </span>
            </div>
          </div>
        )}
      </aside>

      {/* Main Content Area */}
      <div className="relative z-10 flex-1 flex flex-col min-w-0">
        <header className="h-16 bg-[#F5F3EF]/85 backdrop-blur-md border-b border-[rgba(10,10,10,0.12)] px-4 lg:px-8 flex items-center justify-between sticky top-0 z-20">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setMobileMenuOpen(true)}
              className="lg:hidden p-2 rounded-lg text-[#0A0A0A]/70 hover:bg-[#EAE7E1]"
            >
              <Menu className="w-5 h-5" />
            </button>
            <div className="text-sm font-black uppercase tracking-[0.14em] text-[#0A0A0A]">
              {NAV_ITEMS.find((n) => n.id === tab)?.label}
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={onLeave}
              className="hidden md:inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full border border-[rgba(10,10,10,0.16)] bg-[#F5F3EF] text-[11px] font-bold uppercase tracking-wider text-[#0A0A0A]/80 hover:border-[#0A0A0A] hover:text-[#0A0A0A] transition"
            >
              <ArrowLeft className="w-3.5 h-3.5" />
              Landing
            </button>
            {activeProvider && (
              <button
                onClick={() => onNavigate('settings')}
                className={`hidden sm:inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-medium border transition ${
                  activeProvider.provider_key === 'local-rule-engine'
                    ? 'bg-[#EAE7E1] text-[#0A0A0A] border-[rgba(10,10,10,0.18)] hover:border-[#0A0A0A]'
                    : 'bg-[#0A0A0A] text-[#F5F3EF] border-[#0A0A0A] hover:bg-neutral-800'
                }`}
              >
                <Cpu className="w-3.5 h-3.5" />
                <span>
                  {activeProvider.display_name} ({activeProvider.active_model})
                </span>
              </button>
            )}
            <button
              onClick={() => void queryClient.invalidateQueries()}
              className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full border border-[rgba(10,10,10,0.2)] bg-[#F5F3EF] text-xs font-bold uppercase tracking-wider text-[#0A0A0A] hover:bg-[#0A0A0A] hover:text-[#F5F3EF] transition"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${fetching ? 'animate-spin' : ''}`} />
              Refresh
            </button>
          </div>
        </header>

        <main className="flex-1 p-4 lg:p-8 max-w-7xl w-full mx-auto min-w-0">
          <QueryGate query={dashboardQuery} what="the HelmOS workspace">
            {(data) =>
              data.workspace.is_configured || tab === 'settings' ? (
                <TabContent tab={tab} dashboard={data} onNavigate={onNavigate} />
              ) : (
                <OnboardingPage key={data.workspace.id} workspace={data.workspace} onDone={() => onNavigate('overview')} />
              )
            }
          </QueryGate>
        </main>
      </div>
    </div>
  );
};

const TabContent: React.FC<{ tab: Tab; dashboard: DashboardSummary; onNavigate: (tab: Tab) => void }> = ({
  tab,
  dashboard,
  onNavigate,
}) => {
  switch (tab) {
    case 'overview':
      return <OverviewPage dashboard={dashboard} onNavigate={onNavigate} />;
    case 'ceo-workspace':
      return <CeoWorkspacePage agents={dashboard.agents} onNavigate={onNavigate} />;
    case 'agents':
      return <AgentsPage agents={dashboard.agents} />;
    case 'tasks':
      return <TasksPage />;
    case 'approvals':
      return <ApprovalsPage />;
    case 'memory':
      return <MemoryPage workspace={dashboard.workspace} runwayMonths={dashboard.metrics.runway_months} />;
    case 'reports':
      return <ReportsPage />;
    case 'settings':
      return <SettingsPage />;
  }
};

export default App;
