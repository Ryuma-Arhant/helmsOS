import React, { useEffect, useState } from 'react';
import { Building2, CheckCircle2, Database, GitBranch, Plus, Save, Trash2, Users } from 'lucide-react';
import { api } from '../api/client';
import type { DepartmentInfo, KeyResult, TeamMember, Workspace } from '../types';

interface Props {
  workspace: Workspace;
  onRefresh: () => void;
}

export const MemoryPage: React.FC<Props> = ({ workspace, onRefresh }) => {
  const [form, setForm] = useState({
    name: workspace.name,
    mission: workspace.mission,
    vision: workspace.vision,
    industry: workspace.industry,
    stage: workspace.stage,
    tech_stack: workspace.tech_stack,
    current_objective: workspace.current_objective,
    budget_total: workspace.budget_total,
    budget_spent: workspace.budget_spent,
    monthly_burn: workspace.monthly_burn,
    cash_on_hand: workspace.cash_on_hand,
    next_payroll_date: workspace.next_payroll_date,
    local_repo_path: workspace.local_repo_path,
    remote_repo_url: workspace.remote_repo_url,
    notes: workspace.notes,
  });

  const [team, setTeam] = useState<TeamMember[]>(workspace.team);
  const [departments, setDepartments] = useState<DepartmentInfo[]>(workspace.departments);
  const [krs, setKrs] = useState<KeyResult[]>(workspace.key_results);
  const [prioritiesText, setPrioritiesText] = useState(workspace.priorities.join('\n'));
  const [constraintsText, setConstraintsText] = useState(workspace.constraints.join('\n'));
  const [assumptionsText, setAssumptionsText] = useState(workspace.assumptions.join('\n'));
  const [saving, setSaving] = useState(false);
  const [savedMsg, setSavedMsg] = useState('');

  useEffect(() => {
    setForm({
      name: workspace.name,
      mission: workspace.mission,
      vision: workspace.vision,
      industry: workspace.industry,
      stage: workspace.stage,
      tech_stack: workspace.tech_stack,
      current_objective: workspace.current_objective,
      budget_total: workspace.budget_total,
      budget_spent: workspace.budget_spent,
      monthly_burn: workspace.monthly_burn,
      cash_on_hand: workspace.cash_on_hand,
      next_payroll_date: workspace.next_payroll_date,
      local_repo_path: workspace.local_repo_path,
      remote_repo_url: workspace.remote_repo_url,
      notes: workspace.notes,
    });
    setTeam(workspace.team);
    setDepartments(workspace.departments);
    setKrs(workspace.key_results);
    setPrioritiesText(workspace.priorities.join('\n'));
    setConstraintsText(workspace.constraints.join('\n'));
    setAssumptionsText(workspace.assumptions.join('\n'));
  }, [workspace]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setSavedMsg('');
    try {
      await api.updateWorkspace({
        ...form,
        team,
        departments,
        key_results: krs,
        priorities: prioritiesText.split('\n').map((s) => s.trim()).filter(Boolean),
        constraints: constraintsText.split('\n').map((s) => s.trim()).filter(Boolean),
        assumptions: assumptionsText.split('\n').map((s) => s.trim()).filter(Boolean),
      });
      setSavedMsg('Company Memory persisted to SQLite and synchronized to vault/COMPANY_STATE.md.');
      onRefresh();
    } finally {
      setSaving(false);
    }
  };

  const runway = form.monthly_burn > 0 ? (form.cash_on_hand / form.monthly_burn).toFixed(1) : '∞';

  return (
    <form onSubmit={handleSave} className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-lg font-black uppercase tracking-tight text-[#0A0A0A]">Company Memory</h1>
          <p className="text-xs text-[#6F6F6B]">
            Canonical startup context available to the CEO Agent and every specialist department.
          </p>
        </div>
        <button
          type="submit"
          disabled={saving}
          className="inline-flex items-center gap-2 px-5 py-2 rounded-full bg-[#0A0A0A] text-[#F5F3EF] text-xs font-bold uppercase tracking-wider hover:bg-neutral-800 transition disabled:opacity-50"
        >
          <Save className="w-4 h-4" />
          {saving ? 'Saving...' : 'Save Company Memory'}
        </button>
      </div>

      {savedMsg && (
        <div className="bg-emerald-950/10 border border-emerald-800/30 text-emerald-900 text-xs rounded-lg p-3 flex items-center gap-2 font-medium">
          <CheckCircle2 className="w-4 h-4 shrink-0" /> {savedMsg}
        </div>
      )}

      {/* Identity & Mission */}
      <div className="bg-[#FAF8F5]/90 border border-[rgba(10,10,10,0.14)] rounded-xl p-6 space-y-4">
        <h2 className="text-sm font-bold uppercase tracking-wider text-[#0A0A0A] flex items-center gap-2">
          <Database className="w-4 h-4 text-[#0A0A0A]" /> Startup Identity & Mission
        </h2>
        <div className="grid md:grid-cols-3 gap-4 text-xs">
          <Field label="Startup Name">
            <input
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              className="w-full border border-[rgba(10,10,10,0.2)] bg-[#F5F3EF] text-[#0A0A0A] rounded-lg px-3 py-2 text-sm"
            />
          </Field>
          <Field label="Industry">
            <input
              value={form.industry}
              onChange={(e) => setForm({ ...form, industry: e.target.value })}
              className="w-full border border-[rgba(10,10,10,0.2)] bg-[#F5F3EF] text-[#0A0A0A] rounded-lg px-3 py-2 text-sm"
            />
          </Field>
          <Field label="Stage">
            <select
              value={form.stage}
              onChange={(e) => setForm({ ...form, stage: e.target.value as any })}
              className="w-full border border-[rgba(10,10,10,0.2)] bg-[#F5F3EF] text-[#0A0A0A] rounded-lg px-3 py-2 text-sm"
            >
              <option value="pre-mvp">Pre-MVP</option>
              <option value="mvp">MVP</option>
              <option value="growth">Growth</option>
              <option value="scale">Scale</option>
            </select>
          </Field>
        </div>
        <div className="grid md:grid-cols-2 gap-4 text-xs">
          <Field label="Company Mission">
            <textarea
              rows={2}
              value={form.mission}
              onChange={(e) => setForm({ ...form, mission: e.target.value })}
              className="w-full border border-[rgba(10,10,10,0.2)] bg-[#F5F3EF] text-[#0A0A0A] rounded-lg px-3 py-2 text-sm"
            />
          </Field>
          <Field label="12-Month Vision">
            <textarea
              rows={2}
              value={form.vision}
              onChange={(e) => setForm({ ...form, vision: e.target.value })}
              className="w-full border border-[rgba(10,10,10,0.2)] bg-[#F5F3EF] text-[#0A0A0A] rounded-lg px-3 py-2 text-sm"
            />
          </Field>
        </div>
        <div className="grid md:grid-cols-2 gap-4 text-xs">
          <Field label="Current Quarterly Objective">
            <input
              value={form.current_objective}
              onChange={(e) => setForm({ ...form, current_objective: e.target.value })}
              className="w-full border border-[rgba(10,10,10,0.2)] bg-[#F5F3EF] text-[#0A0A0A] rounded-lg px-3 py-2 text-sm"
            />
          </Field>
          <Field label="Tech Stack">
            <input
              value={form.tech_stack}
              onChange={(e) => setForm({ ...form, tech_stack: e.target.value })}
              className="w-full border border-[rgba(10,10,10,0.2)] bg-[#F5F3EF] text-[#0A0A0A] rounded-lg px-3 py-2 text-sm"
            />
          </Field>
        </div>
      </div>

      {/* Budget & Runway */}
      <div className="bg-[#FAF8F5]/90 border border-[rgba(10,10,10,0.14)] rounded-xl p-6 space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-bold uppercase tracking-wider text-[#0A0A0A]">Financials & Runway</h2>
          <span className="text-xs font-mono font-bold bg-emerald-950/10 border border-emerald-800/30 px-2.5 py-1 rounded-full text-emerald-900">
            Runway: {runway} months
          </span>
        </div>
        <div className="grid grid-cols-2 md:grid-cols-5 gap-4 text-xs">
          <Field label="Total Budget ($)">
            <input
              type="number"
              value={form.budget_total}
              onChange={(e) => setForm({ ...form, budget_total: Number(e.target.value) })}
              className="w-full border border-[rgba(10,10,10,0.2)] bg-[#F5F3EF] text-[#0A0A0A] rounded-lg px-3 py-2 font-mono text-sm"
            />
          </Field>
          <Field label="Budget Spent ($)">
            <input
              type="number"
              value={form.budget_spent}
              onChange={(e) => setForm({ ...form, budget_spent: Number(e.target.value) })}
              className="w-full border border-[rgba(10,10,10,0.2)] bg-[#F5F3EF] text-[#0A0A0A] rounded-lg px-3 py-2 font-mono text-sm"
            />
          </Field>
          <Field label="Cash on Hand ($)">
            <input
              type="number"
              value={form.cash_on_hand}
              onChange={(e) => setForm({ ...form, cash_on_hand: Number(e.target.value) })}
              className="w-full border border-[rgba(10,10,10,0.2)] bg-[#F5F3EF] text-[#0A0A0A] rounded-lg px-3 py-2 font-mono text-sm"
            />
          </Field>
          <Field label="Monthly Burn ($)">
            <input
              type="number"
              value={form.monthly_burn}
              onChange={(e) => setForm({ ...form, monthly_burn: Number(e.target.value) })}
              className="w-full border border-[rgba(10,10,10,0.2)] bg-[#F5F3EF] text-[#0A0A0A] rounded-lg px-3 py-2 font-mono text-sm"
            />
          </Field>
          <Field label="Next Payroll Date">
            <input
              type="date"
              value={form.next_payroll_date}
              onChange={(e) => setForm({ ...form, next_payroll_date: e.target.value })}
              className="w-full border border-[rgba(10,10,10,0.2)] bg-[#F5F3EF] text-[#0A0A0A] rounded-lg px-3 py-2 font-mono text-sm"
            />
          </Field>
        </div>
      </div>

      {/* Key Results */}
      <div className="bg-[#FAF8F5]/90 border border-[rgba(10,10,10,0.14)] rounded-xl p-6 space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-bold uppercase tracking-wider text-[#0A0A0A]">Quarterly Key Results (OKRs)</h2>
          <button
            type="button"
            onClick={() =>
              setKrs([
                ...krs,
                { code: `KR${krs.length + 1}`, title: '', target: '', current: '', status: 'on-track', due_date: '' },
              ])
            }
            className="inline-flex items-center gap-1 text-xs font-bold uppercase tracking-wider text-[#0A0A0A] underline underline-offset-4 hover:opacity-70"
          >
            <Plus className="w-3.5 h-3.5" /> Add Key Result
          </button>
        </div>
        <div className="space-y-2.5">
          {krs.map((kr, idx) => (
            <div key={idx} className="grid grid-cols-12 gap-2 items-center text-xs">
              <input
                value={kr.code}
                onChange={(e) => {
                  const copy = [...krs];
                  copy[idx] = { ...kr, code: e.target.value };
                  setKrs(copy);
                }}
                className="col-span-2 md:col-span-1 border border-[rgba(10,10,10,0.2)] bg-[#EAE7E1] text-[#0A0A0A] font-bold rounded px-2 py-1.5 font-mono"
              />
              <input
                value={kr.title}
                placeholder="Key Result title"
                onChange={(e) => {
                  const copy = [...krs];
                  copy[idx] = { ...kr, title: e.target.value };
                  setKrs(copy);
                }}
                className="col-span-10 md:col-span-4 border border-[rgba(10,10,10,0.2)] bg-[#F5F3EF] text-[#0A0A0A] rounded px-2.5 py-1.5"
              />
              <input
                value={kr.current}
                placeholder="Current"
                onChange={(e) => {
                  const copy = [...krs];
                  copy[idx] = { ...kr, current: e.target.value };
                  setKrs(copy);
                }}
                className="col-span-4 md:col-span-2 border border-[rgba(10,10,10,0.2)] bg-[#F5F3EF] text-[#0A0A0A] rounded px-2 py-1.5"
              />
              <input
                value={kr.target}
                placeholder="Target"
                onChange={(e) => {
                  const copy = [...krs];
                  copy[idx] = { ...kr, target: e.target.value };
                  setKrs(copy);
                }}
                className="col-span-4 md:col-span-2 border border-[rgba(10,10,10,0.2)] bg-[#F5F3EF] text-[#0A0A0A] rounded px-2 py-1.5"
              />
              <select
                value={kr.status}
                onChange={(e) => {
                  const copy = [...krs];
                  copy[idx] = { ...kr, status: e.target.value as any };
                  setKrs(copy);
                }}
                className="col-span-3 md:col-span-2 border border-[rgba(10,10,10,0.2)] bg-[#F5F3EF] text-[#0A0A0A] rounded px-2 py-1.5"
              >
                <option value="on-track">on-track</option>
                <option value="at-risk">at-risk</option>
                <option value="done">done</option>
                <option value="blocked">blocked</option>
              </select>
              <button
                type="button"
                onClick={() => setKrs(krs.filter((_, i) => i !== idx))}
                className="col-span-1 text-[#6F6F6B] hover:text-rose-800 flex justify-center"
              >
                <Trash2 className="w-3.5 h-3.5" />
              </button>
            </div>
          ))}
        </div>
      </div>

      {/* Priorities, Constraints & Policies, Assumptions */}
      <div className="grid md:grid-cols-3 gap-6">
        <div className="bg-[#FAF8F5]/90 border border-[rgba(10,10,10,0.14)] rounded-xl p-5 space-y-2 text-xs">
          <label className="block text-sm font-bold uppercase tracking-wider text-[#0A0A0A]">Strategic Priorities</label>
          <p className="text-[#6F6F6B]">One priority per line.</p>
          <textarea
            rows={4}
            value={prioritiesText}
            onChange={(e) => setPrioritiesText(e.target.value)}
            className="w-full border border-[rgba(10,10,10,0.2)] bg-[#F5F3EF] text-[#0A0A0A] rounded-lg p-2.5 text-xs"
          />
        </div>
        <div className="bg-[#FAF8F5]/90 border border-[rgba(10,10,10,0.14)] rounded-xl p-5 space-y-2 text-xs">
          <label className="block text-sm font-bold uppercase tracking-wider text-[#0A0A0A]">
            Constraints & Policies
          </label>
          <p className="text-[#6F6F6B]">Governing rules enforced across agents.</p>
          <textarea
            rows={4}
            value={constraintsText}
            onChange={(e) => setConstraintsText(e.target.value)}
            className="w-full border border-[rgba(10,10,10,0.2)] bg-[#F5F3EF] text-[#0A0A0A] rounded-lg p-2.5 text-xs"
          />
        </div>
        <div className="bg-[#FAF8F5]/90 border border-[rgba(10,10,10,0.14)] rounded-xl p-5 space-y-2 text-xs">
          <label className="block text-sm font-bold uppercase tracking-wider text-[#0A0A0A]">
            Strategic Assumptions
          </label>
          <p className="text-[#6F6F6B]">Stress-tested during CEO sessions.</p>
          <textarea
            rows={4}
            value={assumptionsText}
            onChange={(e) => setAssumptionsText(e.target.value)}
            className="w-full border border-[rgba(10,10,10,0.2)] bg-[#F5F3EF] text-[#0A0A0A] rounded-lg p-2.5 text-xs"
          />
        </div>
      </div>

      {/* Departments & Human Team */}
      <div className="grid lg:grid-cols-2 gap-6">
        <div className="bg-[#FAF8F5]/90 border border-[rgba(10,10,10,0.14)] rounded-xl p-6 space-y-3">
          <h2 className="text-sm font-bold uppercase tracking-wider text-[#0A0A0A] flex items-center gap-2">
            <Building2 className="w-4 h-4 text-[#0A0A0A]" /> Department Focus
          </h2>
          <div className="space-y-2.5">
            {departments.map((d, idx) => (
              <div key={d.key} className="grid grid-cols-12 gap-2 items-center text-xs">
                <span className="col-span-3 font-bold text-[#0A0A0A]">{d.name}</span>
                <input
                  value={d.focus}
                  onChange={(e) => {
                    const copy = [...departments];
                    copy[idx] = { ...d, focus: e.target.value };
                    setDepartments(copy);
                  }}
                  className="col-span-9 border border-[rgba(10,10,10,0.2)] bg-[#F5F3EF] text-[#0A0A0A] rounded px-2.5 py-1.5"
                />
              </div>
            ))}
          </div>
        </div>

        <div className="bg-[#FAF8F5]/90 border border-[rgba(10,10,10,0.14)] rounded-xl p-6 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-bold uppercase tracking-wider text-[#0A0A0A] flex items-center gap-2">
              <Users className="w-4 h-4 text-[#0A0A0A]" /> Human Team
            </h2>
            <button
              type="button"
              onClick={() =>
                setTeam([...team, { name: '', role: '', responsibilities: '', contact: '', is_operator: false }])
              }
              className="inline-flex items-center gap-1 text-xs font-bold uppercase tracking-wider text-[#0A0A0A] underline underline-offset-4 hover:opacity-70"
            >
              <Plus className="w-3.5 h-3.5" /> Add Member
            </button>
          </div>
          <div className="space-y-2">
            {team.map((m, idx) => (
              <div key={idx} className="grid grid-cols-12 gap-2 items-center text-xs">
                <input
                  value={m.name}
                  placeholder="Name"
                  onChange={(e) => {
                    const copy = [...team];
                    copy[idx] = { ...m, name: e.target.value };
                    setTeam(copy);
                  }}
                  className="col-span-4 border border-[rgba(10,10,10,0.2)] bg-[#F5F3EF] text-[#0A0A0A] rounded px-2 py-1.5"
                />
                <input
                  value={m.role}
                  placeholder="Role"
                  onChange={(e) => {
                    const copy = [...team];
                    copy[idx] = { ...m, role: e.target.value };
                    setTeam(copy);
                  }}
                  className="col-span-4 border border-[rgba(10,10,10,0.2)] bg-[#F5F3EF] text-[#0A0A0A] rounded px-2 py-1.5"
                />
                <input
                  value={m.contact}
                  placeholder="Email"
                  onChange={(e) => {
                    const copy = [...team];
                    copy[idx] = { ...m, contact: e.target.value };
                    setTeam(copy);
                  }}
                  className="col-span-3 border border-[rgba(10,10,10,0.2)] bg-[#F5F3EF] text-[#0A0A0A] rounded px-2 py-1.5"
                />
                <button
                  type="button"
                  onClick={() => setTeam(team.filter((_, i) => i !== idx))}
                  className="col-span-1 text-[#6F6F6B] hover:text-rose-800 flex justify-center"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Repository & Executive Notes */}
      <div className="bg-[#FAF8F5]/90 border border-[rgba(10,10,10,0.14)] rounded-xl p-6 space-y-4">
        <h2 className="text-sm font-bold uppercase tracking-wider text-[#0A0A0A] flex items-center gap-2">
          <GitBranch className="w-4 h-4 text-[#0A0A0A]" /> Product Repositories & Context Notes
        </h2>
        <div className="grid md:grid-cols-2 gap-4 text-xs">
          <Field label="Local Repository Path (Read-Only Engineering Tool)">
            <input
              value={form.local_repo_path}
              onChange={(e) => setForm({ ...form, local_repo_path: e.target.value })}
              placeholder="e.g. D:\Projects\my-app"
              className="w-full border border-[rgba(10,10,10,0.2)] bg-[#F5F3EF] text-[#0A0A0A] rounded-lg px-3 py-2 font-mono text-xs"
            />
          </Field>
          <Field label="Remote Repository URL">
            <input
              value={form.remote_repo_url}
              onChange={(e) => setForm({ ...form, remote_repo_url: e.target.value })}
              placeholder="https://github.com/org/repo"
              className="w-full border border-[rgba(10,10,10,0.2)] bg-[#F5F3EF] text-[#0A0A0A] rounded-lg px-3 py-2 font-mono text-xs"
            />
          </Field>
        </div>
        <Field label="Operator Notes">
          <textarea
            rows={2}
            value={form.notes}
            onChange={(e) => setForm({ ...form, notes: e.target.value })}
            className="w-full border border-[rgba(10,10,10,0.2)] bg-[#F5F3EF] text-[#0A0A0A] rounded-lg px-3 py-2 text-xs"
          />
        </Field>
      </div>
    </form>
  );
};

const Field: React.FC<{ label: string; children: React.ReactNode }> = ({ label, children }) => (
  <div>
    <label className="block font-bold text-[#6F6F6B] mb-1 text-xs">{label}</label>
    {children}
  </div>
);
