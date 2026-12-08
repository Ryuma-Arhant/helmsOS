import React, { useCallback, useEffect, useState } from 'react';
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
} from 'lucide-react';
import { api } from './api/client';
import type { ApprovalRequest, DashboardSummary, ProviderInfo, Task } from './types';
import { LandingPage } from './components/LandingPage';
import { OverviewPage } from './pages/OverviewPage';
import { CeoWorkspacePage } from './pages/CeoWorkspacePage';
import { AgentsPage } from './pages/AgentsPage';
import { TasksPage } from './pages/TasksPage';
import { ApprovalsPage } from './pages/ApprovalsPage';
import { MemoryPage } from './pages/MemoryPage';
import { ReportsPage } from './pages/ReportsPage';
import { SettingsPage } from './pages/SettingsPage';

const NAV_ITEMS = [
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
  const [showDashboard, setShowDashboard] = useState<boolean>(() => {
    if (typeof window !== 'undefined') {
      return window.location.hash.startsWith('#dashboard');
    }
    return false;
  });
  const [activeTab, setActiveTab] = useState('overview');
  const [dashboard, setDashboard] = useState<DashboardSummary | null>(null);
  const [allTasks, setAllTasks] = useState<Task[]>([]);
  const [allApprovals, setAllApprovals] = useState<ApprovalRequest[]>([]);
  const [providers, setProviders] = useState<ProviderInfo[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const loadAll = useCallback(async () => {
    try {
      setError('');
      const [dash, tasks, approvals, provs] = await Promise.all([
        api.getDashboard(),
        api.getTasks(),
        api.getApprovals(),
        api.getProviders(),
      ]);
      setDashboard(dash);
      setAllTasks(tasks);
      setAllApprovals(approvals);
      setProviders(provs);
    } catch (err: any) {
      setError(err.message || 'Failed to connect to HelmOS backend API');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  useEffect(() => {
    const onHashChange = () => {
      setShowDashboard(window.location.hash.startsWith('#dashboard'));
    };
    window.addEventListener('hashchange', onHashChange);
    return () => window.removeEventListener('hashchange', onHashChange);
  }, []);

  const handleGetStarted = (initialTab = 'overview') => {
    setActiveTab(initialTab);
    setShowDashboard(true);
    window.location.hash = 'dashboard';
    window.scrollTo({ top: 0, behavior: 'auto' });
  };

  const handleBackToLanding = () => {
    setShowDashboard(false);
    window.location.hash = '';
    window.scrollTo({ top: 0, behavior: 'auto' });
  };

  if (!showDashboard) {
    return <LandingPage onGetStarted={handleGetStarted} />;
  }

  const pendingCount = allApprovals.filter((a) => a.status === 'pending' || a.status === 'changes_requested').length;
  const activeProvider = providers.find((p) => p.is_active);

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
            onClick={handleBackToLanding}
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
            const active = activeTab === item.id;
            return (
              <button
                key={item.id}
                onClick={() => {
                  setActiveTab(item.id);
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

        {dashboard && (
          <div className="p-4 border-t border-[rgba(10,10,10,0.12)] text-xs space-y-2 bg-[#E3DFD7]/80">
            <div className="font-bold uppercase tracking-wider text-[#0A0A0A] truncate">{dashboard.workspace.name}</div>
            <div className="flex items-center justify-between text-[#6F6F6B]">
              <span>Runway</span>
              <span className="text-emerald-800 font-mono font-semibold tabular-nums">
                {dashboard.metrics.runway_months} mo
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
              {NAV_ITEMS.find((n) => n.id === activeTab)?.label}
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={handleBackToLanding}
              className="hidden md:inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full border border-[rgba(10,10,10,0.16)] bg-[#F5F3EF] text-[11px] font-bold uppercase tracking-wider text-[#0A0A0A]/80 hover:border-[#0A0A0A] hover:text-[#0A0A0A] transition"
            >
              <ArrowLeft className="w-3.5 h-3.5" />
              Landing
            </button>
            {activeProvider && (
              <button
                onClick={() => setActiveTab('settings')}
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
              onClick={loadAll}
              className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full border border-[rgba(10,10,10,0.2)] bg-[#F5F3EF] text-xs font-bold uppercase tracking-wider text-[#0A0A0A] hover:bg-[#0A0A0A] hover:text-[#F5F3EF] transition"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              Refresh
            </button>
          </div>
        </header>

        <main className="flex-1 p-4 lg:p-8 max-w-7xl w-full mx-auto min-w-0">
          {loading ? (
            <div className="bg-[#F5F3EF]/90 border border-[rgba(10,10,10,0.14)] rounded-xl p-12 text-center text-sm font-medium text-[#6F6F6B]">
              Initializing HelmOS runtime...
            </div>
          ) : error ? (
            <div className="bg-rose-500/10 border border-rose-700/30 rounded-xl p-6 text-sm text-rose-800 space-y-2">
              <div className="font-bold uppercase tracking-wider">Backend Connection Error</div>
              <p className="text-xs font-mono">{error}</p>
            </div>
          ) : dashboard ? (
            <>
              {activeTab === 'overview' && (
                <OverviewPage
                  dashboard={dashboard}
                  allTasks={allTasks}
                  onNavigate={setActiveTab}
                  onRefresh={loadAll}
                />
              )}
              {activeTab === 'ceo-workspace' && (
                <CeoWorkspacePage
                  agents={dashboard.agents}
                  runs={dashboard.recent_runs}
                  onRefresh={loadAll}
                  onNavigate={setActiveTab}
                />
              )}
              {activeTab === 'agents' && (
                <AgentsPage agents={dashboard.agents} providers={providers} onRefresh={loadAll} />
              )}
              {activeTab === 'tasks' && <TasksPage tasks={allTasks} onRefresh={loadAll} />}
              {activeTab === 'approvals' && <ApprovalsPage approvals={allApprovals} onRefresh={loadAll} />}
              {activeTab === 'memory' && <MemoryPage workspace={dashboard.workspace} onRefresh={loadAll} />}
              {activeTab === 'reports' && <ReportsPage />}
              {activeTab === 'settings' && <SettingsPage providers={providers} onRefresh={loadAll} />}
            </>
          ) : null}
        </main>
      </div>
    </div>
  );
}

export default App;
