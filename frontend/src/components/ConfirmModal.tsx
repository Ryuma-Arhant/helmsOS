import React from 'react';
import { AlertTriangle, X } from 'lucide-react';

interface ConfirmModalProps {
  open: boolean;
  title: string;
  description: string;
  confirmLabel?: string;
  tone?: 'danger' | 'warning';
  busy?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}

export const ConfirmModal: React.FC<ConfirmModalProps> = ({
  open,
  title,
  description,
  confirmLabel = 'Confirm',
  tone = 'danger',
  busy = false,
  onConfirm,
  onCancel,
}) => {
  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 bg-[#0A0A0A]/50 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="bg-[#F5F3EF] border border-[rgba(10,10,10,0.2)] rounded-2xl max-w-md w-full p-6 shadow-2xl space-y-4">
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div
              className={`w-9 h-9 rounded-lg flex items-center justify-center border ${
                tone === 'danger'
                  ? 'bg-rose-500/10 border-rose-700/30 text-rose-800'
                  : 'bg-amber-500/15 border-amber-700/30 text-amber-800'
              }`}
            >
              <AlertTriangle className="w-4 h-4" />
            </div>
            <h3 className="text-sm font-bold text-[#0A0A0A]">{title}</h3>
          </div>
          <button onClick={onCancel} className="text-[#6F6F6B] hover:text-[#0A0A0A]">
            <X className="w-4 h-4" />
          </button>
        </div>
        <p className="text-xs text-[#6F6F6B] leading-relaxed">{description}</p>
        <div className="flex items-center justify-end gap-2.5 pt-2">
          <button
            type="button"
            onClick={onCancel}
            disabled={busy}
            className="px-4 py-2 rounded-full border border-[rgba(10,10,10,0.2)] text-xs font-bold text-[#0A0A0A] hover:bg-[#EAE7E1] transition"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={onConfirm}
            disabled={busy}
            className={`px-5 py-2 rounded-full text-xs font-bold text-[#F5F3EF] transition disabled:opacity-50 ${
              tone === 'danger' ? 'bg-rose-700 hover:bg-rose-800' : 'bg-[#0A0A0A] hover:bg-neutral-800'
            }`}
          >
            {busy ? 'Processing...' : confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
};
