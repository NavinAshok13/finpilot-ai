import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Plus, Wallet, Pencil, Trash2, Loader2 } from 'lucide-react';
import { apiFetch } from '../lib/api';
import { Account } from '../lib/types';
import { formatCurrency, formatLabel } from '../lib/format';
import { Badge, ConfirmDialog, EmptyState, ErrorBanner, Modal, PageLoader } from '../components/ui';

export const AccountsPage: React.FC = () => {
  const qc = useQueryClient();
  const { data: accounts = [], isLoading } = useQuery<Account[]>({
    queryKey: ['accounts'],
    queryFn: () => apiFetch('/accounts'),
  });

  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState<Account | null>(null);
  const [deleting, setDeleting] = useState<Account | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [form, setForm] = useState({
    account_name: '',
    account_type: 'bank',
    institution_name: '',
    account_mask: '',
    currency: 'INR',
    opening_balance: '0',
    adjust_balance_to: '',
    adjustment_reason: '',
  });

  const openCreate = () => {
    setEditing(null);
    setError(null);
    setForm({
      account_name: '',
      account_type: 'bank',
      institution_name: '',
      account_mask: '',
      currency: 'INR',
      opening_balance: '0',
      adjust_balance_to: '',
      adjustment_reason: '',
    });
    setOpen(true);
  };

  const openEdit = (a: Account) => {
    setEditing(a);
    setError(null);
    setForm({
      account_name: a.account_name,
      account_type: a.account_type,
      institution_name: a.institution_name || '',
      account_mask: a.account_mask || '',
      currency: a.currency,
      opening_balance: String(a.opening_balance),
      adjust_balance_to: '',
      adjustment_reason: '',
    });
    setOpen(true);
  };

  const saveMut = useMutation({
    mutationFn: async () => {
      if (editing) {
        const body: any = {
          account_name: form.account_name,
          account_type: form.account_type,
          institution_name: form.institution_name || null,
          account_mask: form.account_mask || null,
        };
        if (form.adjust_balance_to !== '') {
          body.adjust_balance_to = parseFloat(form.adjust_balance_to);
          body.adjustment_reason = form.adjustment_reason || 'Manual balance reconciliation';
        }
        return apiFetch(`/accounts/${editing.id}`, { method: 'PUT', body: JSON.stringify(body) });
      }
      return apiFetch('/accounts', {
        method: 'POST',
        body: JSON.stringify({
          account_name: form.account_name,
          account_type: form.account_type,
          institution_name: form.institution_name || null,
          account_mask: form.account_mask || null,
          currency: form.currency,
          opening_balance: parseFloat(form.opening_balance || '0'),
        }),
      });
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['accounts'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
      setOpen(false);
    },
    onError: (err: Error) => setError(err.message),
  });

  const delMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/accounts/${id}`, { method: 'DELETE' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['accounts'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
      setDeleting(null);
    },
  });

  if (isLoading) return <PageLoader />;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Financial Accounts</h1>
          <p className="text-sm text-slate-500">Manage bank accounts, cash wallets, credit cards, and savings accounts.</p>
        </div>
        <button onClick={openCreate} className="btn-primary"><Plus className="h-4 w-4" /> Add Account</button>
      </div>

      {accounts.length === 0 ? (
        <EmptyState
          icon={<Wallet className="h-6 w-6" />}
          title="No accounts added yet"
          description="Add your bank account or cash wallet so FinPilot AI can accurately track your balances."
          action={<button onClick={openCreate} className="btn-primary">Add Account</button>}
        />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {accounts.map((acc) => (
            <div key={acc.id} className="card p-5 flex flex-col justify-between gap-4">
              <div className="flex items-start justify-between">
                <div>
                  <Badge variant={acc.account_type === 'credit_card' ? 'warning' : acc.account_type === 'cash' ? 'success' : 'info'}>
                    {formatLabel(acc.account_type)}
                  </Badge>
                  <h3 className="mt-2 text-base font-semibold text-slate-900 dark:text-white">{acc.account_name}</h3>
                  <p className="text-xs text-slate-500">
                    {acc.institution_name || 'Personal'} {acc.account_mask ? `• •••• ${acc.account_mask}` : ''}
                  </p>
                </div>
                <div className="flex gap-1">
                  <button onClick={() => openEdit(acc)} className="p-1.5 text-slate-400 hover:text-brand-600"><Pencil className="h-4 w-4" /></button>
                  <button onClick={() => setDeleting(acc)} className="p-1.5 text-slate-400 hover:text-rose-600"><Trash2 className="h-4 w-4" /></button>
                </div>
              </div>
              <div>
                <p className="text-xs text-slate-500">{acc.account_type === 'credit_card' ? 'Outstanding Balance' : 'Current Balance'}</p>
                <p className="text-2xl font-bold text-slate-900 dark:text-white">{formatCurrency(acc.current_balance, acc.currency)}</p>
              </div>
            </div>
          ))}
        </div>
      )}

      <Modal open={open} onClose={() => setOpen(false)} title={editing ? 'Edit Account' : 'Add Financial Account'}>
        <form onSubmit={(e) => { e.preventDefault(); saveMut.mutate(); }} className="space-y-4">
          <ErrorBanner message={error} />
          <div>
            <label className="label">Account Name</label>
            <input required className="input" placeholder="e.g. HDFC Salary Account" value={form.account_name} onChange={(e) => setForm({ ...form, account_name: e.target.value })} />
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="label">Account Type</label>
              <select className="input" value={form.account_type} onChange={(e) => setForm({ ...form, account_type: e.target.value })}>
                <option value="bank">Bank Account</option>
                <option value="cash">Cash Wallet</option>
                <option value="savings">Savings Account</option>
                <option value="credit_card">Credit Card</option>
                <option value="other">Other</option>
              </select>
            </div>
            <div>
              <label className="label">Last 4 Digits (optional)</label>
              <input maxLength={16} className="input" placeholder="1234" value={form.account_mask} onChange={(e) => setForm({ ...form, account_mask: e.target.value })} />
            </div>
          </div>
          <div>
            <label className="label">Institution Name (optional)</label>
            <input className="input" placeholder="e.g. HDFC, ICICI, SBI" value={form.institution_name} onChange={(e) => setForm({ ...form, institution_name: e.target.value })} />
          </div>
          {!editing ? (
            <div>
              <label className="label">Opening Balance (₹)</label>
              <input type="number" step="0.01" className="input" value={form.opening_balance} onChange={(e) => setForm({ ...form, opening_balance: e.target.value })} />
            </div>
          ) : (
            <div className="grid grid-cols-2 gap-4 pt-2 border-t border-slate-200 dark:border-slate-800">
              <div>
                <label className="label">Reconcile Balance To</label>
                <input type="number" step="0.01" className="input" placeholder="Leave blank to keep" value={form.adjust_balance_to} onChange={(e) => setForm({ ...form, adjust_balance_to: e.target.value })} />
              </div>
              <div>
                <label className="label">Reason</label>
                <input className="input" placeholder="Audit note" value={form.adjustment_reason} onChange={(e) => setForm({ ...form, adjustment_reason: e.target.value })} />
              </div>
            </div>
          )}
          <div className="flex justify-end gap-3 pt-2">
            <button type="button" onClick={() => setOpen(false)} className="btn-secondary">Cancel</button>
            <button type="submit" disabled={saveMut.isPending} className="btn-primary">
              {saveMut.isPending && <Loader2 className="h-4 w-4 animate-spin" />}
              {editing ? 'Save Changes' : 'Create Account'}
            </button>
          </div>
        </form>
      </Modal>

      <ConfirmDialog
        open={!!deleting}
        title="Delete Account"
        description={`Deleting "${deleting?.account_name}" will also remove transactions associated with it.`}
        loading={delMut.isPending}
        onConfirm={() => deleting && delMut.mutate(deleting.id)}
        onCancel={() => setDeleting(null)}
      />
    </div>
  );
};
