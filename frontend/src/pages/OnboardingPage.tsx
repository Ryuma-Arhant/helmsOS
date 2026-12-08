import React, { useState } from 'react';
import { Compass, Save } from 'lucide-react';
import { useUpdateWorkspace } from '../api/queries';
import type { Workspace } from '../types';

const STAGES: ReadonlyArray<{ value: Workspace['stage']; label: string }> = [
  { value: 'pre-mvp', label: 'Pre-MVP' },
  { value: 'mvp', label: 'MVP' },
  { value: 'growth', label: 'Growth' },
  { value: 'scale', label: 'Scale' },
];

/** Money fields stay strings while typing so an empty field is not silently 0. */
interface OnboardingDraft {
  name: string;
  mission: string;
  stage: Workspace['stage'];
  current_objective: string;
  cash_on_hand: string;
  monthly_burn: string;
  budget_total: string;
}

const toAmount = (raw: string) => (raw.trim() === '' ? 0 : Number(raw));

/** Shown while the workspace is unconfigured. Saving PATCHes the workspace; the dashboard then shows Overview. */
export const OnboardingPage: React.FC<{ workspace: Workspace; onDone: () => void }> = ({ workspace, onDone }) => {
  const [draft, setDraft] = useState<OnboardingDraft>(() => ({
    name: workspace.name,
    mission: workspace.mission,
    stage: workspace.stage,
    current_objective: workspace.current_objective,
    cash_on_hand: '',
    monthly_burn: '',
    budget_total: '',
  }));
  const updateWorkspace = useUpdateWorkspace();

  const amounts = [draft.cash_on_hand, draft.monthly_burn, draft.budget_total].map(toAmount);
  const amountsValid = amounts.every((n) => Number.isFinite(n) && n >= 0);
  const canSave = draft.name.trim() !== '' && draft.mission.trim() !== '' && amountsValid;

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!canSave) return;
    const [cash_on_hand, monthly_burn, budget_total] = amounts;
    updateWorkspace.mutate(
      {
        name: draft.name.trim(),
        mission: draft.mission.trim(),
        stage: draft.stage,
        current_objective: draft.current_objective.trim(),
        cash_on_hand,
        monthly_burn,
        budget_total,
      },
      { onSuccess: onDone },
    );
  };

  const field = 'w-full border border-[rgba(10,10,10,0.2)] bg-[#F5F3EF] text-[#0A0A0A] rounded-lg px-3 py-2 text-sm';
  const set = <K extends keyof OnboardingDraft>(key: K, value: OnboardingDraft[K]) => setDraft({ ...draft, [key]: value });

  return (
    <form
      onSubmit={handleSubmit}
      className="max-w-2xl mx-auto bg-[#FAF8F5]/95 border border-[rgba(10,10,10,0.14)] rounded-xl p-6 space-y-5"
    >
      <div className="flex items-start gap-3">
        <div className="w-9 h-9 rounded-full bg-[#0A0A0A] flex items-center justify-center text-[#F5F3EF] shrink-0">
          <Compass className="w-4 h-4" />
        </div>
        <div>
          <h1 className="text-lg font-black uppercase tracking-tight text-[#0A0A0A]">Set up your company</h1>
          <p className="text-xs text-[#6F6F6B] mt-0.5">
            HelmOS runs on your real company data. The CEO agent and every specialist read this context, so start
            with the essentials. You can refine everything later in Company Memory.
          </p>
        </div>
      </div>

      <div className="grid md:grid-cols-2 gap-4 text-xs">
        <Label text="Company name *">
          <input required value={draft.name} onChange={(e) => set('name', e.target.value)} className={field} />
        </Label>
        <Label text="Stage">
          <select
            value={draft.stage}
            onChange={(e) => set('stage', STAGES.find((s) => s.value === e.target.value)?.value ?? draft.stage)}
            className={field}
          >
            {STAGES.map((s) => (
              <option key={s.value} value={s.value}>
                {s.label}
              </option>
            ))}
          </select>
        </Label>
      </div>
      <Label text="Mission *">
        <textarea
          required
          rows={2}
          value={draft.mission}
          onChange={(e) => set('mission', e.target.value)}
          className={field}
        />
      </Label>
      <Label text="Current objective">
        <input value={draft.current_objective} onChange={(e) => set('current_objective', e.target.value)} className={field} />
      </Label>
      <div className="grid md:grid-cols-3 gap-4 text-xs">
        <Label text="Cash on hand ($)">
          <input
            type="number"
            min={0}
            value={draft.cash_on_hand}
            onChange={(e) => set('cash_on_hand', e.target.value)}
            className={`${field} font-mono`}
          />
        </Label>
        <Label text="Monthly burn ($)">
          <input
            type="number"
            min={0}
            value={draft.monthly_burn}
            onChange={(e) => set('monthly_burn', e.target.value)}
            className={`${field} font-mono`}
          />
        </Label>
        <Label text="Budget total ($)">
          <input
            type="number"
            min={0}
            value={draft.budget_total}
            onChange={(e) => set('budget_total', e.target.value)}
            className={`${field} font-mono`}
          />
        </Label>
      </div>

      <div className="flex justify-end">
        <button
          type="submit"
          disabled={!canSave || updateWorkspace.isPending}
          className="inline-flex items-center gap-2 px-5 py-2 rounded-full bg-[#0A0A0A] text-[#F5F3EF] text-xs font-bold uppercase tracking-wider hover:bg-neutral-800 transition disabled:opacity-50"
        >
          <Save className="w-4 h-4" />
          {updateWorkspace.isPending ? 'Saving...' : 'Save and open Command Center'}
        </button>
      </div>
    </form>
  );
};

const Label: React.FC<{ text: string; children: React.ReactNode }> = ({ text, children }) => (
  <label className="block text-xs">
    <span className="block font-bold text-[#6F6F6B] mb-1">{text}</span>
    {children}
  </label>
);
