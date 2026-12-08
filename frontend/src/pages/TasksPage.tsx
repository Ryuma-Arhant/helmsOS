import React, { useState } from 'react';
import { Edit2, GitCommit, List, Plus, Search, Trash2, X } from 'lucide-react';
import { api } from '../api/client';
import type { Task } from '../types';
import { StatusBadge } from '../components/StatusBadge';
import { ConfirmModal } from '../components/ConfirmModal';

interface Props {
  tasks: Task[];
  onRefresh: () => void;
}

export const TasksPage: React.FC<Props> = ({ tasks, onRefresh }) => {
  const [search, setSearch] = useState('');
  const [filterAgent, setFilterAgent] = useState('all');
  const [filterStatus, setFilterStatus] = useState('all');
  const [filterPriority, setFilterPriority] = useState('all');
  const [viewMode, setViewMode] = useState<'table' | 'dependencies'>('table');

  const [showModal, setShowModal] = useState(false);
  const [editingTask, setEditingTask] = useState<Task | null>(null);
  const [selectedTask, setSelectedTask] = useState<Task | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<Task | null>(null);

  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [assignedAgent, setAssignedAgent] = useState('engineering');
  const [priority, setPriority] = useState('medium');
  const [acceptanceCriteria, setAcceptanceCriteria] = useState('');
  const [dueDate, setDueDate] = useState('');
  const [deps, setDeps] = useState('');
  const [resultText, setResultText] = useState('');
  const [saving, setSaving] = useState(false);

  const filtered = tasks.filter((t) => {
    if (filterAgent !== 'all' && t.assigned_agent !== filterAgent) return false;
    if (filterStatus !== 'all' && t.status !== filterStatus) return false;
    if (filterPriority !== 'all' && t.priority !== filterPriority) return false;
    if (search.trim()) {
      const q = search.toLowerCase();
      return (
        t.code.toLowerCase().includes(q) ||
        t.title.toLowerCase().includes(q) ||
        t.description.toLowerCase().includes(q)
      );
    }
    return true;
  });

  const openCreate = () => {
    setEditingTask(null);
    setTitle('');
    setDescription('');
    setAssignedAgent('engineering');
    setPriority('medium');
    setAcceptanceCriteria('');
    setDueDate('');
    setDeps('');
    setResultText('');
    setShowModal(true);
  };

  const openEdit = (t: Task) => {
    setEditingTask(t);
    setTitle(t.title);
    setDescription(t.description);
    setAssignedAgent(t.assigned_agent);
    setPriority(t.priority);
    setAcceptanceCriteria(t.acceptance_criteria);
    setDueDate(t.due_date || '');
    setDeps(t.dependencies.join(', '));
    setResultText(t.result || '');
    setShowModal(true);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim()) return;
    setSaving(true);
    try {
      const depList = deps.split(',').map((s) => s.trim()).filter(Boolean);
      if (editingTask) {
        await api.updateTask(editingTask.id, {
          title: title.trim(),
          description: description.trim(),
          assigned_agent: assignedAgent,
          priority,
          acceptance_criteria: acceptanceCriteria.trim(),
          due_date: dueDate,
          dependencies: depList,
          result: resultText.trim(),
        });
      } else {
        await api.createTask({
          title: title.trim(),
          description: description.trim(),
          assigned_agent: assignedAgent,
          priority,
          acceptance_criteria: acceptanceCriteria.trim(),
          due_date: dueDate,
          dependencies: depList,
        });
      }
      setShowModal(false);
      onRefresh();
    } finally {
      setSaving(false);
    }
  };

  const handleStatusChange = async (t: Task, newStatus: string) => {
    await api.updateTask(t.id, { status: newStatus });
    onRefresh();
  };

  const handleDeleteConfirm = async () => {
    if (!deleteTarget) return;
    await api.deleteTask(deleteTarget.id);
    if (selectedTask?.id === deleteTarget.id) setSelectedTask(null);
    setDeleteTarget(null);
    onRefresh();
  };

  const taskByCode = Object.fromEntries(tasks.map((t) => [t.code, t]));

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-lg font-black uppercase tracking-tight text-[#0A0A0A]">Tasks & Projects</h1>
          <p className="text-xs text-[#6F6F6B]">
            Manage delegated specialist tasks, priorities, acceptance criteria, and dependency chains.
          </p>
        </div>
        <div className="flex items-center gap-2.5">
          <div className="inline-flex rounded-full border border-[rgba(10,10,10,0.18)] bg-[#FAF8F5] p-0.5 text-xs">
            <button
              onClick={() => setViewMode('table')}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full font-semibold transition ${
                viewMode === 'table' ? 'bg-[#0A0A0A] text-[#F5F3EF]' : 'text-[#6F6F6B] hover:text-[#0A0A0A]'
              }`}
            >
              <List className="w-3.5 h-3.5" /> Table
            </button>
            <button
              onClick={() => setViewMode('dependencies')}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full font-semibold transition ${
                viewMode === 'dependencies' ? 'bg-[#0A0A0A] text-[#F5F3EF]' : 'text-[#6F6F6B] hover:text-[#0A0A0A]'
              }`}
            >
              <GitCommit className="w-3.5 h-3.5" /> Dependency Graph
            </button>
          </div>
          <button
            onClick={openCreate}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-full bg-[#0A0A0A] text-[#F5F3EF] text-xs font-bold uppercase tracking-wider hover:bg-neutral-800 transition"
          >
            <Plus className="w-4 h-4" /> New Task
          </button>
        </div>
      </div>

      {/* Search & Filter Bar */}
      <div className="bg-[#FAF8F5]/90 border border-[rgba(10,10,10,0.14)] rounded-xl p-4 flex flex-wrap items-center gap-3 text-xs">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="w-3.5 h-3.5 text-[#6F6F6B] absolute left-3 top-2.5" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by code, title, or description..."
            className="w-full rounded-lg border border-[rgba(10,10,10,0.2)] bg-[#F5F3EF] pl-8 pr-3 py-1.5 text-[#0A0A0A] placeholder:text-[#6F6F6B]"
          />
        </div>
        <select
          value={filterAgent}
          onChange={(e) => setFilterAgent(e.target.value)}
          className="border border-[rgba(10,10,10,0.2)] rounded-lg px-2.5 py-1.5 bg-[#F5F3EF] text-[#0A0A0A]"
        >
          <option value="all">All Agents</option>
          <option value="ceo">CEO</option>
          <option value="product">Product</option>
          <option value="engineering">Engineering</option>
          <option value="ops">Operations</option>
          <option value="finance">Finance</option>
          <option value="growth">Growth</option>
          <option value="founder">Founder</option>
        </select>
        <select
          value={filterStatus}
          onChange={(e) => setFilterStatus(e.target.value)}
          className="border border-[rgba(10,10,10,0.2)] rounded-lg px-2.5 py-1.5 bg-[#F5F3EF] text-[#0A0A0A]"
        >
          <option value="all">All Statuses</option>
          <option value="assigned">Assigned</option>
          <option value="in_progress">In Progress</option>
          <option value="blocked">Blocked</option>
          <option value="completed">Completed</option>
          <option value="cancelled">Cancelled</option>
        </select>
        <select
          value={filterPriority}
          onChange={(e) => setFilterPriority(e.target.value)}
          className="border border-[rgba(10,10,10,0.2)] rounded-lg px-2.5 py-1.5 bg-[#F5F3EF] text-[#0A0A0A]"
        >
          <option value="all">All Priorities</option>
          <option value="critical">Critical</option>
          <option value="high">High</option>
          <option value="medium">Medium</option>
          <option value="low">Low</option>
        </select>
        <span className="text-[#6F6F6B] font-mono">{filtered.length} shown</span>
      </div>

      {viewMode === 'table' ? (
        <div className="bg-[#FAF8F5]/90 border border-[rgba(10,10,10,0.14)] rounded-xl overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-[#EAE7E1] border-b border-[rgba(10,10,10,0.14)] text-[#0A0A0A]">
                <tr>
                  <th className="py-3 px-4 font-bold uppercase tracking-wider text-[11px]">Code</th>
                  <th className="py-3 px-4 font-bold uppercase tracking-wider text-[11px]">Task & Criteria</th>
                  <th className="py-3 px-4 font-bold uppercase tracking-wider text-[11px]">Owner</th>
                  <th className="py-3 px-4 font-bold uppercase tracking-wider text-[11px]">Priority</th>
                  <th className="py-3 px-4 font-bold uppercase tracking-wider text-[11px]">Dependencies</th>
                  <th className="py-3 px-4 font-bold uppercase tracking-wider text-[11px]">Status</th>
                  <th className="py-3 px-4 font-bold uppercase tracking-wider text-[11px] text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[rgba(10,10,10,0.1)]">
                {filtered.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="py-10 text-center text-[#6F6F6B]">
                      No tasks match your search or filters.
                    </td>
                  </tr>
                ) : (
                  filtered.map((t) => (
                    <tr
                      key={t.id}
                      onClick={() => setSelectedTask(t)}
                      className="hover:bg-[#EAE7E1]/60 cursor-pointer transition"
                    >
                      <td className="py-3 px-4 font-mono font-bold text-[#0A0A0A] whitespace-nowrap">{t.code}</td>
                      <td className="py-3 px-4 max-w-md">
                        <div className="font-semibold text-[#0A0A0A]">{t.title}</div>
                        {t.description && <div className="text-[#6F6F6B] mt-0.5 line-clamp-1">{t.description}</div>}
                      </td>
                      <td className="py-3 px-4 capitalize text-[#0A0A0A]/85">{t.assigned_agent}</td>
                      <td className="py-3 px-4">
                        <StatusBadge value={t.priority} />
                      </td>
                      <td className="py-3 px-4 font-mono text-[#6F6F6B]">
                        {t.dependencies.length > 0 ? t.dependencies.join(', ') : '—'}
                      </td>
                      <td className="py-3 px-4" onClick={(e) => e.stopPropagation()}>
                        <select
                          value={t.status}
                          onChange={(e) => handleStatusChange(t, e.target.value)}
                          className="border border-[rgba(10,10,10,0.2)] rounded px-2 py-1 bg-[#F5F3EF] text-[#0A0A0A] text-xs"
                        >
                          <option value="assigned">Assigned</option>
                          <option value="in_progress">In Progress</option>
                          <option value="blocked">Blocked</option>
                          <option value="completed">Completed</option>
                          <option value="cancelled">Cancelled</option>
                        </select>
                      </td>
                      <td className="py-3 px-4 text-right whitespace-nowrap" onClick={(e) => e.stopPropagation()}>
                        <button
                          onClick={() => openEdit(t)}
                          title="Edit task"
                          className="p-1.5 text-[#6F6F6B] hover:text-[#0A0A0A] rounded"
                        >
                          <Edit2 className="w-3.5 h-3.5" />
                        </button>
                        <button
                          onClick={() => setDeleteTarget(t)}
                          title="Delete task"
                          className="p-1.5 text-[#6F6F6B] hover:text-rose-800 rounded"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      ) : (
        /* Dependency Visualization View */
        <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-4">
          {filtered.map((t) => (
            <div
              key={t.id}
              className="bg-[#FAF8F5]/90 border border-[rgba(10,10,10,0.14)] rounded-xl p-4 space-y-3 text-xs"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono font-bold text-[#0A0A0A]">{t.code}</span>
                <StatusBadge value={t.status} />
              </div>
              <div className="font-bold text-[#0A0A0A] text-sm">{t.title}</div>
              <div className="text-[#6F6F6B] capitalize">
                Owner: {t.assigned_agent} · Priority: {t.priority}
              </div>
              <div className="pt-2 border-t border-[rgba(10,10,10,0.12)] space-y-1.5">
                <div className="text-[11px] font-bold uppercase tracking-wider text-[#6F6F6B]">
                  Upstream Dependencies
                </div>
                {t.dependencies.length === 0 ? (
                  <div className="text-[#6F6F6B]">Root task (no dependencies)</div>
                ) : (
                  <div className="flex flex-wrap gap-1.5">
                    {t.dependencies.map((dep) => {
                      const upstream = taskByCode[dep];
                      return (
                        <span
                          key={dep}
                          className={`px-2 py-0.5 rounded font-mono border ${
                            upstream?.status === 'completed'
                              ? 'bg-emerald-950/10 border-emerald-800/30 text-emerald-900'
                              : 'bg-amber-500/15 border-amber-700/35 text-amber-900'
                          }`}
                        >
                          {dep} ({upstream?.status || 'unknown'})
                        </span>
                      );
                    })}
                  </div>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Task Details Drawer/Card */}
      {selectedTask && (
        <div className="bg-[#FAF8F5] border border-[#0A0A0A] rounded-xl p-5 space-y-3 text-xs shadow-sm">
          <div className="flex items-start justify-between">
            <div>
              <div className="flex items-center gap-2">
                <span className="font-mono text-[#0A0A0A] font-bold">{selectedTask.code}</span>
                <h3 className="text-sm font-bold text-[#0A0A0A]">{selectedTask.title}</h3>
                <StatusBadge value={selectedTask.status} />
                <StatusBadge value={selectedTask.priority} />
              </div>
              <p className="text-[#6F6F6B] mt-1">{selectedTask.description || 'No description provided.'}</p>
            </div>
            <button onClick={() => setSelectedTask(null)} className="text-[#6F6F6B] hover:text-[#0A0A0A]">
              <X className="w-4 h-4" />
            </button>
          </div>
          <div className="grid md:grid-cols-3 gap-3 pt-2 border-t border-[rgba(10,10,10,0.12)]">
            <div>
              <span className="text-[#6F6F6B]">Acceptance Criteria:</span>{' '}
              <span className="text-[#0A0A0A]">{selectedTask.acceptance_criteria || '—'}</span>
            </div>
            <div>
              <span className="text-[#6F6F6B]">Created:</span>{' '}
              <span className="text-[#0A0A0A] font-mono">{new Date(selectedTask.created_at).toLocaleString()}</span>
            </div>
            <div>
              <span className="text-[#6F6F6B]">Result:</span>{' '}
              <span className="text-[#0A0A0A]">{selectedTask.result || 'Pending'}</span>
            </div>
          </div>
        </div>
      )}

      {/* Create / Edit Modal */}
      {showModal && (
        <div className="fixed inset-0 z-50 bg-[#0A0A0A]/50 backdrop-blur-sm flex items-center justify-center p-4">
          <form
            onSubmit={handleSave}
            className="bg-[#F5F3EF] border border-[rgba(10,10,10,0.2)] rounded-2xl max-w-lg w-full p-6 space-y-4 shadow-2xl"
          >
            <div className="flex items-center justify-between">
              <h2 className="text-base font-black uppercase tracking-tight text-[#0A0A0A]">
                {editingTask ? `Edit Task ${editingTask.code}` : 'Create New Task'}
              </h2>
              <button
                type="button"
                onClick={() => setShowModal(false)}
                className="text-[#6F6F6B] hover:text-[#0A0A0A]"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="space-y-3 text-xs">
              <div>
                <label className="block font-bold text-[#0A0A0A] mb-1">Title</label>
                <input
                  required
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  className="w-full border border-[rgba(10,10,10,0.2)] bg-[#FAF8F5] text-[#0A0A0A] rounded-lg px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block font-bold text-[#0A0A0A] mb-1">Description</label>
                <textarea
                  rows={2}
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  className="w-full border border-[rgba(10,10,10,0.2)] bg-[#FAF8F5] text-[#0A0A0A] rounded-lg px-3 py-2 text-sm"
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-bold text-[#0A0A0A] mb-1">Assigned Agent</label>
                  <select
                    value={assignedAgent}
                    onChange={(e) => setAssignedAgent(e.target.value)}
                    className="w-full border border-[rgba(10,10,10,0.2)] bg-[#FAF8F5] text-[#0A0A0A] rounded-lg px-3 py-2 text-sm"
                  >
                    <option value="product">Product</option>
                    <option value="engineering">Engineering</option>
                    <option value="ops">Operations</option>
                    <option value="finance">Finance</option>
                    <option value="growth">Growth</option>
                    <option value="ceo">CEO</option>
                    <option value="founder">Founder</option>
                  </select>
                </div>
                <div>
                  <label className="block font-bold text-[#0A0A0A] mb-1">Priority</label>
                  <select
                    value={priority}
                    onChange={(e) => setPriority(e.target.value)}
                    className="w-full border border-[rgba(10,10,10,0.2)] bg-[#FAF8F5] text-[#0A0A0A] rounded-lg px-3 py-2 text-sm"
                  >
                    <option value="low">Low</option>
                    <option value="medium">Medium</option>
                    <option value="high">High</option>
                    <option value="critical">Critical</option>
                  </select>
                </div>
              </div>
              <div>
                <label className="block font-bold text-[#0A0A0A] mb-1">Acceptance Criteria</label>
                <input
                  value={acceptanceCriteria}
                  onChange={(e) => setAcceptanceCriteria(e.target.value)}
                  className="w-full border border-[rgba(10,10,10,0.2)] bg-[#FAF8F5] text-[#0A0A0A] rounded-lg px-3 py-2 text-sm"
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-bold text-[#0A0A0A] mb-1">Dependencies (codes)</label>
                  <input
                    value={deps}
                    onChange={(e) => setDeps(e.target.value)}
                    placeholder="PRD-001, ENG-001"
                    className="w-full border border-[rgba(10,10,10,0.2)] bg-[#FAF8F5] text-[#0A0A0A] rounded-lg px-3 py-2 text-sm font-mono"
                  />
                </div>
                <div>
                  <label className="block font-bold text-[#0A0A0A] mb-1">Due Date</label>
                  <input
                    type="date"
                    value={dueDate}
                    onChange={(e) => setDueDate(e.target.value)}
                    className="w-full border border-[rgba(10,10,10,0.2)] bg-[#FAF8F5] text-[#0A0A0A] rounded-lg px-3 py-2 text-sm"
                  />
                </div>
              </div>
              {editingTask && (
                <div>
                  <label className="block font-bold text-[#0A0A0A] mb-1">Execution Result / Notes</label>
                  <input
                    value={resultText}
                    onChange={(e) => setResultText(e.target.value)}
                    className="w-full border border-[rgba(10,10,10,0.2)] bg-[#FAF8F5] text-[#0A0A0A] rounded-lg px-3 py-2 text-sm"
                  />
                </div>
              )}
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setShowModal(false)}
                className="px-4 py-2 text-xs font-bold rounded-full border border-[rgba(10,10,10,0.2)] text-[#0A0A0A] hover:bg-[#EAE7E1]"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={saving}
                className="px-5 py-2 text-xs font-bold rounded-full bg-[#0A0A0A] text-[#F5F3EF] hover:bg-neutral-800"
              >
                {saving ? 'Saving...' : editingTask ? 'Update Task' : 'Create Task'}
              </button>
            </div>
          </form>
        </div>
      )}

      <ConfirmModal
        open={deleteTarget !== null}
        title={`Delete Task ${deleteTarget?.code}?`}
        description={`This permanently removes "${deleteTarget?.title}" from the workspace task registry.`}
        confirmLabel="Delete Task"
        tone="danger"
        onConfirm={handleDeleteConfirm}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
};
