import React, { useState } from 'react';
import { Check, Edit3, ShieldAlert, ShieldCheck, X } from 'lucide-react';
import { useApprovals, useDecideApproval, useSystemSettings } from '../api/queries';
import type { ApprovalDecision, ApprovalRequest, JsonObject } from '../types';
import { StatusBadge } from '../components/StatusBadge';
import { ConfirmModal } from '../components/ConfirmModal';
import { QueryGate } from '../components/QueryGate';
import { errorMessage, useNotify } from '../components/Notices';

/** Approval statuses still waiting on the founder. */
const AWAITING_FOUNDER: ReadonlyArray<ApprovalRequest['status']> = ['pending', 'changes_requested'];

/** Parses the payload editor's text. The result replaces the stored payload, so it must be a whole object. */
function parsePayload(text: string): JsonObject {
  const parsed: unknown = JSON.parse(text);
  if (typeof parsed !== 'object' || parsed === null || Array.isArray(parsed)) {
    throw new Error('The action payload must be a JSON object.');
  }
  return parsed as JsonObject;
}

export const ApprovalsPage: React.FC = () => {
  const approvalsQuery = useApprovals();
  return (
    <QueryGate query={approvalsQuery} what="approvals">
      {(approvals) => <ApprovalsView approvals={approvals} />}
    </QueryGate>
  );
};

const ApprovalsView: React.FC<{ approvals: ApprovalRequest[] }> = ({ approvals }) => {
  const [notes, setNotes] = useState<Record<number, string>>({});
  const [payloadEdits, setPayloadEdits] = useState<Record<number, string>>({});
  const [editingId, setEditingId] = useState<number | null>(null);
  const [rejectTarget, setRejectTarget] = useState<ApprovalRequest | null>(null);
  const decide = useDecideApproval();
  const notify = useNotify();
  const threshold = useSystemSettings().data?.execution_limits.expense_approval_threshold_usd;
  const busyId = decide.isPending ? decide.variables?.id ?? null : null;

  const pending = approvals.filter((a) => AWAITING_FOUNDER.includes(a.status));
  const history = approvals.filter((a) => !AWAITING_FOUNDER.includes(a.status));

  const handleDecide = (app: ApprovalRequest, decision: ApprovalDecision['decision']) => {
    let modified_payload: JsonObject | undefined;
    if (editingId === app.id && payloadEdits[app.id] !== undefined) {
      try {
        modified_payload = parsePayload(payloadEdits[app.id]);
      } catch (err) {
        notify.error('Invalid action payload', errorMessage(err));
        return;
      }
    }
    decide.mutate(
      { id: app.id, decision: { decision, reviewer_note: notes[app.id] || '', modified_payload } },
      {
        onSuccess: () => {
          setEditingId(null);
          setRejectTarget(null);
        },
        onError: () => setRejectTarget(null),
      },
    );
  };

  return (
    <div className="space-y-6">
      <div className="bg-[#FAF8F5]/90 border border-[rgba(10,10,10,0.14)] rounded-xl p-5 flex items-start gap-3.5">
        <div className="w-9 h-9 rounded-lg bg-amber-500/15 border border-amber-700/35 flex items-center justify-center shrink-0">
          <ShieldAlert className="w-5 h-5 text-amber-800" />
        </div>
        <div>
          <h1 className="text-lg font-black uppercase tracking-tight text-[#0A0A0A]">Approval Center</h1>
          <p className="text-xs text-[#6F6F6B] mt-0.5 leading-relaxed">
            Agent-proposed actions pause here until you sign off: expenses
            {threshold !== undefined ? ` over $${threshold.toLocaleString('en-US')}` : ' over the configured threshold'},
            payroll and billing updates, public releases, mission and OKR changes, and external API mutations.
            Approving executes the action once and verifies it.
          </p>
        </div>
      </div>

      {/* Pending Queue */}
      <div className="space-y-3">
        <h2 className="text-sm font-bold uppercase tracking-wider text-[#0A0A0A]">
          Pending Founder Review ({pending.length})
        </h2>
        {pending.length === 0 ? (
          <div className="bg-[#FAF8F5]/90 border border-[rgba(10,10,10,0.14)] rounded-xl p-10 text-center text-sm text-[#6F6F6B]">
            Approval queue is empty. Sensitive actions proposed by specialist agents will pause here before execution.
          </div>
        ) : (
          pending.map((app) => (
            <div
              key={app.id}
              className="bg-[#FAF8F5]/95 border border-amber-700/45 rounded-xl p-5 space-y-4 shadow-sm"
            >
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-xs text-[#6F6F6B]">#{app.id}</span>
                    <h3 className="text-base font-bold text-[#0A0A0A]">{app.title}</h3>
                    <StatusBadge value={app.category} />
                    <StatusBadge value={app.status} />
                  </div>
                  <p className="text-xs text-[#6F6F6B] mt-1">
                    Requested by{' '}
                    <span className="font-bold text-[#0A0A0A] capitalize">{app.requested_by_agent}</span> · Action:{' '}
                    <code className="font-mono text-[#0A0A0A] font-semibold">{app.action_type}</code>
                    {app.estimated_cost > 0 ? ` · Estimated Cost: $${app.estimated_cost.toLocaleString()}` : ''}
                  </p>
                </div>
                <span className="text-xs font-mono text-[#6F6F6B]">{new Date(app.created_at).toLocaleString()}</span>
              </div>

              <div className="grid md:grid-cols-2 gap-4 text-xs">
                <div className="bg-[#EAE7E1]/70 p-3.5 rounded-lg border border-[rgba(10,10,10,0.12)] space-y-1.5 min-w-0">
                  <div className="font-bold text-[#0A0A0A]">Proposed Action & Rationale</div>
                  <p className="text-[#0A0A0A]/80 break-words">{app.description}</p>
                  {app.recommendation && (
                    <p className="text-[#0A0A0A] pt-1">
                      <strong className="text-[#0A0A0A]">CEO Recommendation:</strong> {app.recommendation}
                    </p>
                  )}
                </div>
                <div className="bg-amber-500/10 p-3.5 rounded-lg border border-amber-700/30 space-y-2 min-w-0">
                  <div className="font-bold text-amber-950">Risk & Action Payload</div>
                  <p className="text-amber-900">{app.consequences || 'Modifies governed company state.'}</p>
                  <pre className="font-mono text-[11px] text-[#0A0A0A] bg-[#F5F3EF] p-2.5 rounded border border-[rgba(10,10,10,0.14)] whitespace-pre-wrap break-words">
                    {JSON.stringify(app.action_payload, null, 2)}
                  </pre>
                </div>
              </div>

              {editingId === app.id && (
                <div className="space-y-1.5">
                  <label className="text-xs font-bold text-[#0A0A0A]">Edit Action Payload (JSON)</label>
                  <textarea
                    rows={4}
                    value={payloadEdits[app.id] ?? JSON.stringify(app.action_payload, null, 2)}
                    onChange={(e) => setPayloadEdits((p) => ({ ...p, [app.id]: e.target.value }))}
                    className="w-full font-mono text-xs border border-[rgba(10,10,10,0.2)] bg-[#F5F3EF] text-[#0A0A0A] rounded-lg p-3"
                  />
                </div>
              )}

              <div className="flex flex-col sm:flex-row sm:items-center gap-3 pt-1">
                <input
                  value={notes[app.id] || ''}
                  onChange={(e) => setNotes((n) => ({ ...n, [app.id]: e.target.value }))}
                  placeholder="Optional reviewer note or change request..."
                  className="flex-1 text-xs border border-[rgba(10,10,10,0.2)] bg-[#F5F3EF] text-[#0A0A0A] rounded-lg px-3 py-2"
                />
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      setEditingId(editingId === app.id ? null : app.id);
                      if (!payloadEdits[app.id]) {
                        setPayloadEdits((p) => ({ ...p, [app.id]: JSON.stringify(app.action_payload, null, 2) }));
                      }
                    }}
                    className="inline-flex items-center gap-1.5 px-3 py-2 rounded-full border border-[rgba(10,10,10,0.2)] bg-[#EAE7E1]/70 text-xs font-semibold text-[#0A0A0A] hover:bg-[#EAE7E1]"
                  >
                    <Edit3 className="w-3.5 h-3.5" />
                    {editingId === app.id ? 'Close Payload Editor' : 'Modify Payload'}
                  </button>
                  <button
                    disabled={busyId === app.id}
                    onClick={() => handleDecide(app, 'changes_requested')}
                    className="px-3.5 py-2 rounded-full border border-amber-700/40 bg-amber-500/15 text-amber-950 text-xs font-semibold hover:bg-amber-500/25"
                  >
                    Request Changes
                  </button>
                  <button
                    disabled={busyId === app.id}
                    onClick={() => setRejectTarget(app)}
                    className="inline-flex items-center gap-1 px-3.5 py-2 rounded-full border border-rose-700/40 bg-rose-500/10 text-rose-900 text-xs font-semibold hover:bg-rose-500/20"
                  >
                    <X className="w-3.5 h-3.5" /> Reject
                  </button>
                  <button
                    disabled={busyId === app.id}
                    onClick={() => handleDecide(app, 'approved')}
                    className="inline-flex items-center gap-1.5 px-4 py-2 rounded-full bg-[#0A0A0A] text-[#F5F3EF] text-xs font-bold hover:bg-neutral-800 disabled:opacity-50"
                  >
                    <Check className="w-3.5 h-3.5" /> Approve & Execute
                  </button>
                </div>
              </div>
            </div>
          ))
        )}
      </div>

      {/* Decision & Verification History */}
      {history.length > 0 && (
        <div className="bg-[#FAF8F5]/90 border border-[rgba(10,10,10,0.14)] rounded-xl p-5 space-y-3">
          <h2 className="text-sm font-bold uppercase tracking-wider text-[#0A0A0A]">
            Approval Decision & Verification History
          </h2>
          <div className="divide-y divide-[rgba(10,10,10,0.12)] text-xs">
            {history.map((app) => (
              <div key={app.id} className="py-3.5 flex flex-col md:flex-row md:items-center md:justify-between gap-2">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-[#6F6F6B]">#{app.id}</span>
                    <span className="font-bold text-[#0A0A0A]">{app.title}</span>
                    <StatusBadge value={app.status} />
                    <StatusBadge value={app.execution_status} />
                    {app.verified && (
                      <span className="inline-flex items-center gap-1 text-emerald-900 font-semibold">
                        <ShieldCheck className="w-3.5 h-3.5" /> Verified
                      </span>
                    )}
                  </div>
                  {app.verification_notes && <p className="text-[#0A0A0A]/85 mt-1">{app.verification_notes}</p>}
                  {app.reviewer_note && <p className="text-[#6F6F6B] mt-0.5">Reviewer Note: {app.reviewer_note}</p>}
                </div>
                <span className="text-[#6F6F6B] font-mono shrink-0">
                  {app.decided_at ? new Date(app.decided_at).toLocaleString() : ''}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}

      <ConfirmModal
        open={rejectTarget !== null}
        title={`Reject "${rejectTarget?.title}"?`}
        description="Rejecting blocks execution permanently for this request. The agent will log the rejection without modifying governed state."
        confirmLabel="Reject Action"
        tone="danger"
        busy={busyId === rejectTarget?.id}
        onConfirm={() => rejectTarget && handleDecide(rejectTarget, 'rejected')}
        onCancel={() => setRejectTarget(null)}
      />
    </div>
  );
};
