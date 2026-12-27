import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Plus, TrendingUp, Trash2, CheckCircle2, Loader2 } from 'lucide-react';
import { apiFetch } from '../lib/api';
import { Account, IncomeSource } from '../lib/types';
import { formatCurrency, formatDate, formatLabel, todayISO } from '../lib/format';
import { Badge, ConfirmDialog, EmptyState, ErrorBanner, Modal, PageLoader } from '../components/ui';

export const IncomePage: React.FC = () => {
  const qc = useQueryClient();
  const { data: sources = [], isLoading } = useQuery<IncomeSource[]>({
    queryKey: ['income'],
    queryFn: () => apiFetch('/income'),
  });
  const { data: summary } = useQuery({
    queryKey: ['income', 'summary'],
    queryFn: () => apiFetch('/income/summary'),
  });
  const { data: accounts = [] } = useQuery<Account[]>({
    queryKey: ['accounts'],
    queryFn: () => apiFetch('/accounts'),
  });

  const [openAdd, setOpenAdd] = useState(false);
  const [receiving, setReceiving] = useState<IncomeSource | null>(null);
  const [deleting, setDeleting] = useState<IncomeSource | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [form, setForm] = useState({
    name: '',
    income_type: 'salary',
    expected_amount: '',
    frequency: 'monthly',
    expected_day: '1',
    notes: '',
  });
  const [recForm, setRecForm] = useState({ account_id: '', amount: '', received_date: todayISO(), notes: '' });

  const createMut = useMutation({
    mutationFn: () =>
      apiFetch('/income', {
        method: 'POST',
        body: JSON.stringify({
          name: form.name,
          income_type: form.income_type,
          expected_amount: parseFloat(form.expected_amount),
          frequency: form.frequency,
          expected_day: form.expected_day ? parseInt(form.expected_day, 10) : null,
          notes: form.notes || null,
        }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['income'] });
      setOpenAdd(false);
      setForm({ name: '', income_type: 'salary', expected_amount: '', frequency: 'monthly', expected_day: '1', notes: '' });
    },
    onError: (err: Error) => setError(err.message),
  });

  const receiveMut = useMutation({
    mutationFn: () =>
      apiFetch(`/income/${receiving?.id}/receive`, {
        method: 'POST',
        body: JSON.stringify({
          account_id: recForm.account_id || accounts[0]?.id,
          amount: parseFloat(recForm.amount),
          received_date: recForm.received_date,
          notes: recForm.notes || null,
        }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['income'] });
      qc.invalidateQueries({ queryKey: ['transactions'] });
      qc.invalidateQueries({ queryKey: ['accounts'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
      setReceiving(null);
    },
    onError: (err: Error) => setError(err.message),
  });

  const delMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/income/${id}`, { method: 'DELETE' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['income'] });
      setDeleting(null);
    },
  });

  if (isLoading) return <PageLoader />;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Income Management</h1>
          <p className="text-sm text-slate-500">Expected schedules are tracked separately until confirmed received.</p>
        </div>
        <button onClick={() => { setError(null); setOpenAdd(true); }} className="btn-primary"><Plus className="h-4 w-4" /> Add Income Source</button>
      </div>

      {summary && (
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <div className="card p-5">
            <span className="text-xs font-semibold uppercase text-slate-500">Expected Monthly</span>
            <p className="mt-2 text-2xl font-bold">{formatCurrency(summary.expected_monthly_income)}</p>
          </div>
          <div className="card p-5">
            <span className="text-xs font-semibold uppercase text-emerald-600">Actual Received ({summary.month})</span>
            <p className="mt-2 text-2xl font-bold text-emerald-600">{formatCurrency(summary.actual_received_income)}</p>
          </div>
          <div className="card p-5">
            <span className="text-xs font-semibold uppercase text-amber-600">Pending Expected</span>
            <p className="mt-2 text-2xl font-bold text-amber-600">{formatCurrency(summary.pending_expected_income)}</p>
          </div>
        </div>
      )}

      {sources.length === 0 ? (
        <EmptyState
          icon={<TrendingUp className="h-6 w-6" />}
          title="No income sources configured"
          description="Add your salary, freelance retainers, or business income to compare expected vs received earnings."
          action={<button onClick={() => setOpenAdd(true)} className="btn-primary">Add Income Source</button>}
        />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {sources.map((s) => (
            <div key={s.id} className="card p-5 space-y-3">
              <div className="flex items-start justify-between">
                <div>
                  <Badge variant="info">{formatLabel(s.income_type)}</Badge>
                  <h3 className="mt-2 text-base font-semibold">{s.name}</h3>
                  <p className="text-xs text-slate-500">
                    {formatLabel(s.frequency)} {s.expected_day ? `• Expected day ${s.expected_day}` : ''}
                  </p>
                </div>
                <button onClick={() => setDeleting(s)} className="p-1.5 text-slate-400 hover:text-rose-600"><Trash2 className="h-4 w-4" /></button>
              </div>
              <div className="flex items-center justify-between pt-2 border-t border-slate-100 dark:border-slate-800">
                <span className="text-xl font-bold">{formatCurrency(s.expected_amount)}</span>
                <button
                  onClick={() => {
                    setError(null);
                    setRecForm({ account_id: accounts[0]?.id || '', amount: String(s.expected_amount), received_date: todayISO(), notes: '' });
                    setReceiving(s);
                  }}
                  className="btn-secondary py-1.5 text-xs"
                >
                  <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" /> Record Receipt
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {summary?.received_transactions?.length > 0 && (
        <div className="card p-5">
          <h3 className="text-sm font-semibold mb-3">Received This Month</h3>
          <div className="divide-y divide-slate-100 dark:divide-slate-800">
            {summary.received_transactions.map((t: any) => (
              <div key={t.id} className="py-2.5 flex justify-between text-sm">
                <div>
                  <span className="font-medium">{t.description}</span>
                  <span className="ml-2 text-xs text-slate-500">{formatDate(t.date)}</span>
                </div>
                <span className="font-semibold text-emerald-600">+{formatCurrency(t.amount)}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      <Modal open={openAdd} onClose={() => setOpenAdd(false)} title="Add Income Source">
        <form onSubmit={(e) => { e.preventDefault(); createMut.mutate(); }} className="space-y-4">
          <ErrorBanner message={error} />
          <div><label className="label">Source Name</label><input required className="input" placeholder="e.g. Monthly Salary" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="label">Type</label>
              <select className="input" value={form.income_type} onChange={(e) => setForm({ ...form, income_type: e.target.value })}>
                <option value="salary">Salary</option>
                <option value="freelance">Freelance</option>
                <option value="business">Business</option>
                <option value="interest">Interest</option>
                <option value="other">Other</option>
              </select>
            </div>
            <div>
              <label className="label">Frequency</label>
              <select className="input" value={form.frequency} onChange={(e) => setForm({ ...form, frequency: e.target.value })}>
                <option value="monthly">Monthly</option>
                <option value="biweekly">Bi-weekly</option>
                <option value="weekly">Weekly</option>
                <option value="irregular">Irregular</option>
              </select>
            </div>
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div><label className="label">Expected Amount (₹)</label><input required type="number" step="0.01" min="0.01" className="input" value={form.expected_amount} onChange={(e) => setForm({ ...form, expected_amount: e.target.value })} /></div>
            <div><label className="label">Expected Day (1-31)</label><input type="number" min="1" max="31" className="input" value={form.expected_day} onChange={(e) => setForm({ ...form, expected_day: e.target.value })} /></div>
          </div>
          <div className="flex justify-end gap-3">
            <button type="button" onClick={() => setOpenAdd(false)} className="btn-secondary">Cancel</button>
            <button type="submit" disabled={createMut.isPending} className="btn-primary">{createMut.isPending && <Loader2 className="h-4 w-4 animate-spin" />}Save Source</button>
          </div>
        </form>
      </Modal>

      <Modal open={!!receiving} onClose={() => setReceiving(null)} title={`Record Receipt: ${receiving?.name}`}>
        <form onSubmit={(e) => { e.preventDefault(); receiveMut.mutate(); }} className="space-y-4">
          <ErrorBanner message={error} />
          <div>
            <label className="label">Deposit Into Account</label>
            <select required className="input" value={recForm.account_id} onChange={(e) => setRecForm({ ...recForm, account_id: e.target.value })}>
              {accounts.map((a) => <option key={a.id} value={a.id}>{a.account_name}</option>)}
            </select>
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div><label className="label">Amount Received (₹)</label><input required type="number" step="0.01" className="input" value={recForm.amount} onChange={(e) => setRecForm({ ...recForm, amount: e.target.value })} /></div>
            <div><label className="label">Date Received</label><input required type="date" className="input" value={recForm.received_date} onChange={(e) => setRecForm({ ...recForm, received_date: e.target.value })} /></div>
          </div>
          <div className="flex justify-end gap-3">
            <button type="button" onClick={() => setReceiving(null)} className="btn-secondary">Cancel</button>
            <button type="submit" disabled={receiveMut.isPending || accounts.length === 0} className="btn-primary">Confirm Received</button>
          </div>
        </form>
      </Modal>

      <ConfirmDialog
        open={!!deleting}
        title="Delete Income Source"
        description={`Remove "${deleting?.name}"? Existing received transactions will remain untouched.`}
        onConfirm={() => deleting && delMut.mutate(deleting.id)}
        onCancel={() => setDeleting(null)}
      />
    </div>
  );
};
