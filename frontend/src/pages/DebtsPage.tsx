import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Plus, CreditCard, Trash2, CheckCircle2 } from 'lucide-react';
import { apiFetch } from '../lib/api';
import { Debt } from '../lib/types';
import { formatCurrency, formatDate, formatLabel, todayISO } from '../lib/format';
import { Badge, ConfirmDialog, EmptyState, ErrorBanner, Modal, PageLoader } from '../components/ui';

export const DebtsPage: React.FC = () => {
  const qc = useQueryClient();
  const { data: debts = [], isLoading } = useQuery<Debt[]>({
    queryKey: ['debts'],
    queryFn: () => apiFetch('/debts'),
  });

  const [openAdd, setOpenAdd] = useState(false);
  const [paying, setPaying] = useState<Debt | null>(null);
  const [deleting, setDeleting] = useState<Debt | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [form, setForm] = useState({
    debt_name: '',
    debt_type: 'personal_loan',
    principal_amount: '',
    outstanding_balance: '',
    interest_rate: '',
    emi_amount: '',
    due_date: '',
  });
  const [payForm, setPayForm] = useState({ amount: '', principal_portion: '', interest_portion: '', payment_date: todayISO(), notes: '' });

  const createMut = useMutation({
    mutationFn: () =>
      apiFetch('/debts', {
        method: 'POST',
        body: JSON.stringify({
          debt_name: form.debt_name,
          debt_type: form.debt_type,
          principal_amount: parseFloat(form.principal_amount),
          outstanding_balance: form.outstanding_balance ? parseFloat(form.outstanding_balance) : null,
          interest_rate: form.interest_rate ? parseFloat(form.interest_rate) : null,
          emi_amount: parseFloat(form.emi_amount || '0'),
          due_date: form.due_date || null,
        }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['debts'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
      setOpenAdd(false);
      setForm({ debt_name: '', debt_type: 'personal_loan', principal_amount: '', outstanding_balance: '', interest_rate: '', emi_amount: '', due_date: '' });
    },
    onError: (err: Error) => setError(err.message),
  });

  const payMut = useMutation({
    mutationFn: () =>
      apiFetch(`/debts/${paying?.id}/payments`, {
        method: 'POST',
        body: JSON.stringify({
          amount: parseFloat(payForm.amount),
          principal_portion: payForm.principal_portion !== '' ? parseFloat(payForm.principal_portion) : null,
          interest_portion: payForm.interest_portion !== '' ? parseFloat(payForm.interest_portion) : null,
          payment_date: payForm.payment_date,
          notes: payForm.notes || null,
        }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['debts'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
      setPaying(null);
    },
    onError: (err: Error) => setError(err.message),
  });

  const delMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/debts/${id}`, { method: 'DELETE' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['debts'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
      setDeleting(null);
    },
  });

  if (isLoading) return <PageLoader />;
  const totalOutstanding = debts.filter((d) => d.status === 'active').reduce((s, d) => s + parseFloat(d.outstanding_balance), 0);

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Debt & EMI Management</h1>
          <p className="text-sm text-slate-500">Total active outstanding debt: <strong className="text-rose-600">{formatCurrency(totalOutstanding)}</strong></p>
        </div>
        <button onClick={() => { setError(null); setOpenAdd(true); }} className="btn-primary"><Plus className="h-4 w-4" /> Add Debt / Loan</button>
      </div>

      {debts.length === 0 ? (
        <EmptyState
          icon={<CreditCard className="h-6 w-6" />}
          title="No debts or EMIs tracked"
          description="Add personal loans, education loans, vehicle loans, or credit card balances to track repayment progress."
          action={<button onClick={() => setOpenAdd(true)} className="btn-primary">Add Debt / Loan</button>}
        />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {debts.map((d) => (
            <div key={d.id} className="card p-5 space-y-3">
              <div className="flex items-start justify-between">
                <div>
                  <div className="flex gap-1.5">
                    <Badge variant={d.status === 'paid_off' ? 'success' : 'warning'}>{formatLabel(d.status)}</Badge>
                    <Badge>{formatLabel(d.debt_type)}</Badge>
                  </div>
                  <h3 className="mt-2 text-lg font-semibold">{d.debt_name}</h3>
                  <p className="text-xs text-slate-500">
                    Principal: {formatCurrency(d.principal_amount)}
                    {d.interest_rate ? ` • ${d.interest_rate}% APR` : ''}
                    {d.due_date ? ` • Next due ${formatDate(d.due_date)}` : ''}
                  </p>
                </div>
                <button onClick={() => setDeleting(d)} className="p-1.5 text-slate-400 hover:text-rose-600"><Trash2 className="h-4 w-4" /></button>
              </div>
              <div className="flex items-end justify-between pt-2 border-t border-slate-100 dark:border-slate-800">
                <div>
                  <p className="text-xs text-slate-500">Outstanding Balance</p>
                  <p className="text-2xl font-bold text-rose-600">{formatCurrency(d.outstanding_balance)}</p>
                  {d.estimated_months_remaining !== null && (
                    <p className="text-[11px] text-slate-500">
                      Est. {d.estimated_months_remaining} month(s) left {d.is_estimate_approximate ? '(approximate)' : ''}
                    </p>
                  )}
                </div>
                <button
                  onClick={() => { setError(null); setPayForm({ amount: String(d.emi_amount || ''), principal_portion: '', interest_portion: '', payment_date: todayISO(), notes: '' }); setPaying(d); }}
                  className="btn-secondary py-1.5 text-xs"
                >
                  <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" /> Record EMI
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      <Modal open={openAdd} onClose={() => setOpenAdd(false)} title="Add Debt / Loan">
        <form onSubmit={(e) => { e.preventDefault(); createMut.mutate(); }} className="space-y-4">
          <ErrorBanner message={error} />
          <div><label className="label">Debt Name</label><input required className="input" placeholder="e.g. Education Loan" value={form.debt_name} onChange={(e) => setForm({ ...form, debt_name: e.target.value })} /></div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="label">Type</label>
              <select className="input" value={form.debt_type} onChange={(e) => setForm({ ...form, debt_type: e.target.value })}>
                <option value="personal_loan">Personal Loan</option>
                <option value="education_loan">Education Loan</option>
                <option value="vehicle_loan">Vehicle Loan</option>
                <option value="credit_card">Credit Card Balance</option>
                <option value="other">Other</option>
              </select>
            </div>
            <div><label className="label">Interest Rate % (optional)</label><input type="number" step="0.01" className="input" value={form.interest_rate} onChange={(e) => setForm({ ...form, interest_rate: e.target.value })} /></div>
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div><label className="label">Principal Amount (₹)</label><input required type="number" step="0.01" className="input" value={form.principal_amount} onChange={(e) => setForm({ ...form, principal_amount: e.target.value })} /></div>
            <div><label className="label">Outstanding Balance (₹)</label><input type="number" step="0.01" className="input" placeholder="Defaults to principal" value={form.outstanding_balance} onChange={(e) => setForm({ ...form, outstanding_balance: e.target.value })} /></div>
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div><label className="label">EMI Amount (₹)</label><input type="number" step="0.01" className="input" value={form.emi_amount} onChange={(e) => setForm({ ...form, emi_amount: e.target.value })} /></div>
            <div><label className="label">Next Due Date</label><input type="date" className="input" value={form.due_date} onChange={(e) => setForm({ ...form, due_date: e.target.value })} /></div>
          </div>
          <div className="flex justify-end gap-3">
            <button type="button" onClick={() => setOpenAdd(false)} className="btn-secondary">Cancel</button>
            <button type="submit" disabled={createMut.isPending} className="btn-primary">Save</button>
          </div>
        </form>
      </Modal>

      <Modal open={!!paying} onClose={() => setPaying(null)} title={`Record Payment: ${paying?.debt_name}`}>
        <form onSubmit={(e) => { e.preventDefault(); payMut.mutate(); }} className="space-y-4">
          <ErrorBanner message={error} />
          <div className="rounded-xl bg-slate-50 dark:bg-slate-800/50 p-3 text-xs text-slate-600 dark:text-slate-300">
            Leave principal/interest blank if unknown — FinPilot AI will record it honestly as an <strong>unsplit debt payment</strong> rather than guessing.
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div><label className="label">Total Payment (₹)</label><input required type="number" step="0.01" className="input" value={payForm.amount} onChange={(e) => setPayForm({ ...payForm, amount: e.target.value })} /></div>
            <div><label className="label">Date</label><input required type="date" className="input" value={payForm.payment_date} onChange={(e) => setPayForm({ ...payForm, payment_date: e.target.value })} /></div>
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div><label className="label">Principal Portion (optional)</label><input type="number" step="0.01" className="input" value={payForm.principal_portion} onChange={(e) => setPayForm({ ...payForm, principal_portion: e.target.value })} /></div>
            <div><label className="label">Interest Portion (optional)</label><input type="number" step="0.01" className="input" value={payForm.interest_portion} onChange={(e) => setPayForm({ ...payForm, interest_portion: e.target.value })} /></div>
          </div>
          <div className="flex justify-end gap-3">
            <button type="button" onClick={() => setPaying(null)} className="btn-secondary">Cancel</button>
            <button type="submit" disabled={payMut.isPending} className="btn-primary">Record Payment</button>
          </div>
        </form>
      </Modal>

      <ConfirmDialog open={!!deleting} title="Delete Debt Record" description={`Delete "${deleting?.debt_name}" and its payment history?`} onConfirm={() => deleting && delMut.mutate(deleting.id)} onCancel={() => setDeleting(null)} />
    </div>
  );
};
