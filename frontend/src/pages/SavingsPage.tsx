import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Plus, PiggyBank, Trash2, ArrowUpCircle, ArrowDownCircle } from 'lucide-react';
import { apiFetch } from '../lib/api';
import { Account, SavingsGoal } from '../lib/types';
import { formatCurrency, formatDate, formatLabel, todayISO } from '../lib/format';
import { Badge, ConfirmDialog, EmptyState, ErrorBanner, Modal, PageLoader } from '../components/ui';

export const SavingsPage: React.FC = () => {
  const qc = useQueryClient();
  const { data: goals = [], isLoading } = useQuery<SavingsGoal[]>({
    queryKey: ['savings'],
    queryFn: () => apiFetch('/savings/goals'),
  });
  const { data: accounts = [] } = useQuery<Account[]>({
    queryKey: ['accounts'],
    queryFn: () => apiFetch('/accounts'),
  });

  const [openAdd, setOpenAdd] = useState(false);
  const [entryGoal, setEntryGoal] = useState<{ goal: SavingsGoal; type: 'contribution' | 'withdrawal' } | null>(null);
  const [deleting, setDeleting] = useState<SavingsGoal | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [form, setForm] = useState({ goal_name: '', target_amount: '', current_amount: '0', target_date: '', priority: 'medium', notes: '' });
  const [entryForm, setEntryForm] = useState({ amount: '', contribution_date: todayISO(), source_account_id: '', record_transaction: false, notes: '' });

  const createMut = useMutation({
    mutationFn: () =>
      apiFetch('/savings/goals', {
        method: 'POST',
        body: JSON.stringify({
          goal_name: form.goal_name,
          target_amount: parseFloat(form.target_amount),
          current_amount: parseFloat(form.current_amount || '0'),
          target_date: form.target_date || null,
          priority: form.priority,
          notes: form.notes || null,
        }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['savings'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
      setOpenAdd(false);
      setForm({ goal_name: '', target_amount: '', current_amount: '0', target_date: '', priority: 'medium', notes: '' });
    },
    onError: (err: Error) => setError(err.message),
  });

  const entryMut = useMutation({
    mutationFn: () =>
      apiFetch(`/savings/goals/${entryGoal?.goal.id}/contributions`, {
        method: 'POST',
        body: JSON.stringify({
          entry_type: entryGoal?.type,
          amount: parseFloat(entryForm.amount),
          contribution_date: entryForm.contribution_date,
          source_account_id: entryForm.source_account_id || null,
          record_transaction: entryForm.record_transaction && !!entryForm.source_account_id,
          notes: entryForm.notes || null,
        }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['savings'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
      qc.invalidateQueries({ queryKey: ['accounts'] });
      qc.invalidateQueries({ queryKey: ['transactions'] });
      qc.invalidateQueries({ queryKey: ['notifications'] });
      setEntryGoal(null);
    },
    onError: (err: Error) => setError(err.message),
  });

  const delMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/savings/goals/${id}`, { method: 'DELETE' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['savings'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
      setDeleting(null);
    },
  });

  if (isLoading) return <PageLoader />;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Savings Goals</h1>
          <p className="text-sm text-slate-500">Goal contributions are tracked as internal savings allocations, not expenses.</p>
        </div>
        <button onClick={() => { setError(null); setOpenAdd(true); }} className="btn-primary"><Plus className="h-4 w-4" /> New Goal</button>
      </div>

      {goals.length === 0 ? (
        <EmptyState
          icon={<PiggyBank className="h-6 w-6" />}
          title="No savings goals yet"
          description="Create goals for an emergency fund, laptop, travel, education, or vehicle."
          action={<button onClick={() => setOpenAdd(true)} className="btn-primary">Create Goal</button>}
        />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {goals.map((g) => (
            <div key={g.id} className="card p-5 space-y-4">
              <div className="flex items-start justify-between">
                <div>
                  <div className="flex gap-1.5">
                    <Badge variant={g.status === 'completed' ? 'success' : 'info'}>{formatLabel(g.status)}</Badge>
                    <Badge variant={g.priority === 'high' ? 'danger' : 'default'}>{formatLabel(g.priority)} priority</Badge>
                  </div>
                  <h3 className="mt-2 text-lg font-semibold">{g.goal_name}</h3>
                  {g.target_date && <p className="text-xs text-slate-500">Target date: {formatDate(g.target_date)}</p>}
                </div>
                <button onClick={() => setDeleting(g)} className="p-1.5 text-slate-400 hover:text-rose-600"><Trash2 className="h-4 w-4" /></button>
              </div>
              <div>
                <div className="flex justify-between text-sm mb-1.5">
                  <span className="font-semibold text-emerald-600">{formatCurrency(g.current_amount)}</span>
                  <span className="text-slate-500">of {formatCurrency(g.target_amount)} ({g.progress_percent.toFixed(1)}%)</span>
                </div>
                <div className="h-2.5 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                  <div className="h-full rounded-full bg-emerald-500" style={{ width: `${g.progress_percent}%` }} />
                </div>
                {g.required_monthly_contribution && (
                  <p className="mt-2 text-xs text-slate-500">Est. required monthly saving: <strong>{formatCurrency(g.required_monthly_contribution)}</strong></p>
                )}
              </div>
              <div className="flex gap-2 pt-2 border-t border-slate-100 dark:border-slate-800">
                <button
                  onClick={() => { setError(null); setEntryForm({ amount: '', contribution_date: todayISO(), source_account_id: accounts[0]?.id || '', record_transaction: false, notes: '' }); setEntryGoal({ goal: g, type: 'contribution' }); }}
                  className="btn-primary py-1.5 text-xs flex-1"
                >
                  <ArrowUpCircle className="h-3.5 w-3.5" /> Add Contribution
                </button>
                <button
                  onClick={() => { setError(null); setEntryForm({ amount: '', contribution_date: todayISO(), source_account_id: accounts[0]?.id || '', record_transaction: false, notes: '' }); setEntryGoal({ goal: g, type: 'withdrawal' }); }}
                  className="btn-secondary py-1.5 text-xs flex-1"
                >
                  <ArrowDownCircle className="h-3.5 w-3.5" /> Withdraw
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      <Modal open={openAdd} onClose={() => setOpenAdd(false)} title="Create Savings Goal">
        <form onSubmit={(e) => { e.preventDefault(); createMut.mutate(); }} className="space-y-4">
          <ErrorBanner message={error} />
          <div><label className="label">Goal Name</label><input required className="input" placeholder="e.g. Emergency Fund" value={form.goal_name} onChange={(e) => setForm({ ...form, goal_name: e.target.value })} /></div>
          <div className="grid grid-cols-2 gap-4">
            <div><label className="label">Target Amount (₹)</label><input required type="number" step="0.01" className="input" value={form.target_amount} onChange={(e) => setForm({ ...form, target_amount: e.target.value })} /></div>
            <div><label className="label">Starting Saved (₹)</label><input type="number" step="0.01" className="input" value={form.current_amount} onChange={(e) => setForm({ ...form, current_amount: e.target.value })} /></div>
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div><label className="label">Target Date (optional)</label><input type="date" className="input" value={form.target_date} onChange={(e) => setForm({ ...form, target_date: e.target.value })} /></div>
            <div>
              <label className="label">Priority</label>
              <select className="input" value={form.priority} onChange={(e) => setForm({ ...form, priority: e.target.value })}>
                <option value="high">High</option>
                <option value="medium">Medium</option>
                <option value="low">Low</option>
              </select>
            </div>
          </div>
          <div className="flex justify-end gap-3">
            <button type="button" onClick={() => setOpenAdd(false)} className="btn-secondary">Cancel</button>
            <button type="submit" disabled={createMut.isPending} className="btn-primary">Create Goal</button>
          </div>
        </form>
      </Modal>

      <Modal open={!!entryGoal} onClose={() => setEntryGoal(null)} title={entryGoal?.type === 'contribution' ? `Contribute to ${entryGoal?.goal.goal_name}` : `Withdraw from ${entryGoal?.goal.goal_name}`}>
        <form onSubmit={(e) => { e.preventDefault(); entryMut.mutate(); }} className="space-y-4">
          <ErrorBanner message={error} />
          <div className="grid grid-cols-2 gap-4">
            <div><label className="label">Amount (₹)</label><input required type="number" step="0.01" className="input" value={entryForm.amount} onChange={(e) => setEntryForm({ ...entryForm, amount: e.target.value })} /></div>
            <div><label className="label">Date</label><input required type="date" className="input" value={entryForm.contribution_date} onChange={(e) => setEntryForm({ ...entryForm, contribution_date: e.target.value })} /></div>
          </div>
          {accounts.length > 0 && (
            <>
              <label className="flex items-center gap-2 text-sm cursor-pointer">
                <input type="checkbox" checked={entryForm.record_transaction} onChange={(e) => setEntryForm({ ...entryForm, record_transaction: e.target.checked })} />
                Also record as non-expense account transfer
              </label>
              {entryForm.record_transaction && (
                <div>
                  <label className="label">Account</label>
                  <select className="input" value={entryForm.source_account_id} onChange={(e) => setEntryForm({ ...entryForm, source_account_id: e.target.value })}>
                    {accounts.map((a) => <option key={a.id} value={a.id}>{a.account_name}</option>)}
                  </select>
                </div>
              )}
            </>
          )}
          <div className="flex justify-end gap-3">
            <button type="button" onClick={() => setEntryGoal(null)} className="btn-secondary">Cancel</button>
            <button type="submit" disabled={entryMut.isPending} className="btn-primary">Confirm</button>
          </div>
        </form>
      </Modal>

      <ConfirmDialog open={!!deleting} title="Delete Savings Goal" description={`Delete "${deleting?.goal_name}" and its contribution log?`} onConfirm={() => deleting && delMut.mutate(deleting.id)} onCancel={() => setDeleting(null)} />
    </div>
  );
};
