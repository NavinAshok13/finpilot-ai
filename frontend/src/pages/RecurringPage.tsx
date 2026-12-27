import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Plus, Repeat, Sparkles, Check, X, Trash2, CheckCircle2, Loader2 } from 'lucide-react';
import { apiFetch } from '../lib/api';
import { RecurringPayment } from '../lib/types';
import { formatCurrency, formatDate, formatLabel, todayISO } from '../lib/format';
import { Badge, ConfirmDialog, EmptyState, ErrorBanner, Modal, PageLoader } from '../components/ui';

export const RecurringPage: React.FC = () => {
  const qc = useQueryClient();
  const { data: items = [], isLoading } = useQuery<RecurringPayment[]>({
    queryKey: ['recurring'],
    queryFn: () => apiFetch('/recurring'),
  });
  const [openAdd, setOpenAdd] = useState(false);
  const [deleting, setDeleting] = useState<RecurringPayment | null>(null);
  const [detectMsg, setDetectMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [form, setForm] = useState({
    merchant: '',
    expected_amount: '',
    frequency: 'monthly',
    next_due_date: todayISO(),
    notes: '',
  });

  const createMut = useMutation({
    mutationFn: () =>
      apiFetch('/recurring', {
        method: 'POST',
        body: JSON.stringify({
          merchant: form.merchant,
          expected_amount: parseFloat(form.expected_amount),
          frequency: form.frequency,
          next_due_date: form.next_due_date,
          notes: form.notes || null,
        }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['recurring'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
      setOpenAdd(false);
      setForm({ merchant: '', expected_amount: '', frequency: 'monthly', next_due_date: todayISO(), notes: '' });
    },
    onError: (err: Error) => setError(err.message),
  });

  const detectMut = useMutation({
    mutationFn: () => apiFetch<RecurringPayment[]>('/recurring/detect', { method: 'POST' }),
    onSuccess: (created) => {
      qc.invalidateQueries({ queryKey: ['recurring'] });
      setDetectMsg(created.length > 0 ? `Found ${created.length} new recurring suggestion(s) for review.` : 'No new recurring patterns detected yet (requires ≥ 2 matching transactions).');
    },
  });

  const statusMut = useMutation({
    mutationFn: ({ id, status, confirmed }: { id: string; status: string; confirmed: boolean }) =>
      apiFetch(`/recurring/${id}`, { method: 'PUT', body: JSON.stringify({ status, confirmed_by_user: confirmed }) }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['recurring'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
    },
  });

  const paidMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/recurring/${id}/mark-paid`, { method: 'POST' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['recurring'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
    },
  });

  const delMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/recurring/${id}`, { method: 'DELETE' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['recurring'] });
      setDeleting(null);
    },
  });

  if (isLoading) return <PageLoader />;

  const suggested = items.filter((i) => i.status === 'suggested');
  const active = items.filter((i) => i.status === 'active' || i.status === 'paused');

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Recurring Payments & Subscriptions</h1>
          <p className="text-sm text-slate-500">Auto-suggested subscriptions always require your confirmation.</p>
        </div>
        <div className="flex gap-2">
          <button onClick={() => detectMut.mutate()} disabled={detectMut.isPending} className="btn-secondary">
            {detectMut.isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4 text-brand-500" />}
            Detect from History
          </button>
          <button onClick={() => { setError(null); setOpenAdd(true); }} className="btn-primary"><Plus className="h-4 w-4" /> Add Recurring</button>
        </div>
      </div>

      {detectMsg && <div className="rounded-xl bg-indigo-50 dark:bg-indigo-950/40 px-4 py-3 text-sm text-indigo-800 dark:text-indigo-200">{detectMsg}</div>}

      {suggested.length > 0 && (
        <div className="card p-5 border-amber-200 dark:border-amber-900">
          <h3 className="text-sm font-semibold text-amber-800 dark:text-amber-200 mb-3">Suggestions Awaiting Confirmation</h3>
          <div className="space-y-3">
            {suggested.map((s) => (
              <div key={s.id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl bg-amber-50/60 dark:bg-amber-950/20 p-3">
                <div>
                  <p className="font-semibold text-sm">{s.merchant} — {formatCurrency(s.expected_amount)} ({formatLabel(s.frequency)})</p>
                  <p className="text-xs text-slate-500">{s.notes}</p>
                </div>
                <div className="flex gap-2">
                  <button onClick={() => statusMut.mutate({ id: s.id, status: 'active', confirmed: true })} className="btn-primary py-1.5 text-xs"><Check className="h-3.5 w-3.5" /> Confirm</button>
                  <button onClick={() => statusMut.mutate({ id: s.id, status: 'rejected', confirmed: false })} className="btn-secondary py-1.5 text-xs"><X className="h-3.5 w-3.5" /> Reject</button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {active.length === 0 ? (
        <EmptyState
          icon={<Repeat className="h-6 w-6" />}
          title="No recurring payments yet"
          description="Track Netflix, rent, mobile recharge, gym memberships, or click Detect from History."
          action={<button onClick={() => setOpenAdd(true)} className="btn-primary">Add Recurring Payment</button>}
        />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {active.map((r) => (
            <div key={r.id} className="card p-5 space-y-3">
              <div className="flex items-start justify-between">
                <div>
                  <div className="flex gap-1.5">
                    <Badge variant={r.status === 'active' ? 'success' : 'warning'}>{formatLabel(r.status)}</Badge>
                    {r.possibly_unused && <Badge variant="danger">Possibly unused</Badge>}
                  </div>
                  <h3 className="mt-2 font-semibold text-base">{r.merchant}</h3>
                  <p className="text-xs text-slate-500">{formatLabel(r.frequency)} • Due {formatDate(r.next_due_date)}</p>
                </div>
                <button onClick={() => setDeleting(r)} className="p-1.5 text-slate-400 hover:text-rose-600"><Trash2 className="h-4 w-4" /></button>
              </div>
              <div className="flex items-center justify-between pt-2 border-t border-slate-100 dark:border-slate-800">
                <span className="text-lg font-bold">{formatCurrency(r.expected_amount)}</span>
                <button onClick={() => paidMut.mutate(r.id)} className="btn-secondary py-1.5 text-xs">
                  <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" /> Mark Paid
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      <Modal open={openAdd} onClose={() => setOpenAdd(false)} title="Add Recurring Payment">
        <form onSubmit={(e) => { e.preventDefault(); createMut.mutate(); }} className="space-y-4">
          <ErrorBanner message={error} />
          <div><label className="label">Merchant / Bill Name</label><input required className="input" placeholder="e.g. Netflix, Rent, Broadband" value={form.merchant} onChange={(e) => setForm({ ...form, merchant: e.target.value })} /></div>
          <div className="grid grid-cols-2 gap-4">
            <div><label className="label">Expected Amount (₹)</label><input required type="number" step="0.01" className="input" value={form.expected_amount} onChange={(e) => setForm({ ...form, expected_amount: e.target.value })} /></div>
            <div>
              <label className="label">Frequency</label>
              <select className="input" value={form.frequency} onChange={(e) => setForm({ ...form, frequency: e.target.value })}>
                <option value="weekly">Weekly</option>
                <option value="monthly">Monthly</option>
                <option value="quarterly">Quarterly</option>
                <option value="yearly">Yearly</option>
              </select>
            </div>
          </div>
          <div><label className="label">Next Due Date</label><input required type="date" className="input" value={form.next_due_date} onChange={(e) => setForm({ ...form, next_due_date: e.target.value })} /></div>
          <div className="flex justify-end gap-3">
            <button type="button" onClick={() => setOpenAdd(false)} className="btn-secondary">Cancel</button>
            <button type="submit" disabled={createMut.isPending} className="btn-primary">Save</button>
          </div>
        </form>
      </Modal>

      <ConfirmDialog
        open={!!deleting}
        title="Delete Recurring Payment"
        description={`Remove "${deleting?.merchant}"? This will not cancel any real subscription.`}
        onConfirm={() => deleting && delMut.mutate(deleting.id)}
        onCancel={() => setDeleting(null)}
      />
    </div>
  );
};
