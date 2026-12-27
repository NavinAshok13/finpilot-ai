import React, { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Loader2 } from 'lucide-react';
import { apiFetch } from '../lib/api';
import { Account, Category, Transaction } from '../lib/types';
import { todayISO } from '../lib/format';
import { ErrorBanner, Modal } from './ui';

const TX_TYPES = [
  { value: 'expense', label: 'Expense' },
  { value: 'income', label: 'Income' },
  { value: 'transfer', label: 'Transfer (between own accounts)' },
  { value: 'cash_withdrawal', label: 'Cash Withdrawal (ATM → Cash Wallet)' },
  { value: 'cash_deposit', label: 'Cash Deposit (Cash Wallet → Bank)' },
  { value: 'savings_contribution', label: 'Savings Contribution' },
  { value: 'investment_contribution', label: 'Investment Contribution' },
  { value: 'debt_repayment', label: 'Debt Repayment' },
  { value: 'refund', label: 'Refund' },
];

const PAYMENT_METHODS = [
  { value: 'upi', label: 'UPI' },
  { value: 'cash', label: 'Cash' },
  { value: 'debit_card', label: 'Debit Card' },
  { value: 'credit_card', label: 'Credit Card' },
  { value: 'bank_transfer', label: 'Bank Transfer' },
  { value: 'net_banking', label: 'Net Banking' },
  { value: 'other', label: 'Other' },
];

export const TransactionFormModal: React.FC<{
  open: boolean;
  onClose: () => void;
  editing?: Transaction | null;
}> = ({ open, onClose, editing }) => {
  const qc = useQueryClient();
  const { data: accounts = [] } = useQuery<Account[]>({
    queryKey: ['accounts'],
    queryFn: () => apiFetch('/accounts'),
    enabled: open,
  });
  const { data: categories = [] } = useQuery<Category[]>({
    queryKey: ['categories'],
    queryFn: () => apiFetch('/transactions/categories'),
    enabled: open,
  });

  const [form, setForm] = useState({
    account_id: '',
    destination_account_id: '',
    transaction_type: 'expense',
    amount: '',
    transaction_date: todayISO(),
    transaction_time: '',
    category_id: '',
    payment_method: 'upi',
    merchant: '',
    description: '',
    transaction_reference: '',
    notes: '',
    is_recurring: false,
    recurring_frequency: 'monthly',
    learn_category_rule: true,
  });
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setError(null);
    if (editing) {
      setForm({
        account_id: editing.account_id,
        destination_account_id: editing.destination_account_id || '',
        transaction_type: editing.transaction_type,
        amount: String(editing.amount),
        transaction_date: editing.transaction_date,
        transaction_time: editing.transaction_time ? editing.transaction_time.slice(0, 5) : '',
        category_id: editing.category_id || '',
        payment_method: editing.payment_method,
        merchant: editing.merchant || '',
        description: editing.description,
        transaction_reference: editing.transaction_reference || '',
        notes: editing.notes || '',
        is_recurring: editing.is_recurring,
        recurring_frequency: editing.recurring_frequency || 'monthly',
        learn_category_rule: true,
      });
    } else {
      setForm({
        account_id: accounts[0]?.id || '',
        destination_account_id: '',
        transaction_type: 'expense',
        amount: '',
        transaction_date: todayISO(),
        transaction_time: '',
        category_id: '',
        payment_method: 'upi',
        merchant: '',
        description: '',
        transaction_reference: '',
        notes: '',
        is_recurring: false,
        recurring_frequency: 'monthly',
        learn_category_rule: false,
      });
    }
  }, [open, editing, accounts.length]);

  useEffect(() => {
    if (open && !editing && !form.account_id && accounts.length > 0) {
      setForm((f) => ({ ...f, account_id: accounts[0].id }));
    }
  }, [open, editing, accounts, form.account_id]);

  const mutation = useMutation({
    mutationFn: async () => {
      const payload: any = {
        account_id: form.account_id,
        destination_account_id: form.destination_account_id || null,
        transaction_type: form.transaction_type,
        amount: parseFloat(form.amount),
        transaction_date: form.transaction_date,
        transaction_time: form.transaction_time ? `${form.transaction_time}:00` : null,
        category_id: form.category_id || null,
        payment_method: form.payment_method,
        merchant: form.merchant || null,
        description: form.description.trim(),
        transaction_reference: form.transaction_reference || null,
        notes: form.notes || null,
        is_recurring: form.is_recurring,
        recurring_frequency: form.is_recurring ? form.recurring_frequency : null,
        learn_category_rule: form.learn_category_rule,
      };
      if (editing) {
        return apiFetch(`/transactions/${editing.id}`, { method: 'PUT', body: JSON.stringify(payload) });
      }
      return apiFetch('/transactions', { method: 'POST', body: JSON.stringify(payload) });
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['transactions'] });
      qc.invalidateQueries({ queryKey: ['accounts'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
      qc.invalidateQueries({ queryKey: ['budgets'] });
      qc.invalidateQueries({ queryKey: ['notifications'] });
      onClose();
    },
    onError: (err: Error) => setError(err.message),
  });

  const needsDestination = ['transfer', 'cash_withdrawal', 'cash_deposit'].includes(form.transaction_type);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!form.account_id) {
      setError('Please select a financial account first.');
      return;
    }
    if (!form.amount || parseFloat(form.amount) <= 0) {
      setError('Please enter a valid positive amount.');
      return;
    }
    if (!form.description.trim()) {
      setError('Please enter a description.');
      return;
    }
    mutation.mutate();
  };

  return (
    <Modal open={open} onClose={onClose} title={editing ? 'Edit Transaction' : 'Add Transaction'} maxWidth="max-w-2xl">
      <form onSubmit={handleSubmit} className="space-y-4">
        <ErrorBanner message={error} />

        {form.transaction_type === 'cash_withdrawal' && (
          <div className="rounded-xl bg-indigo-50 dark:bg-indigo-950/40 px-4 py-2.5 text-xs text-indigo-800 dark:text-indigo-200">
            <strong>Accounting note:</strong> ATM withdrawals move money from your bank account to Cash Wallet. They are <strong>never</strong> counted as an expense until you record cash spending.
          </div>
        )}
        {form.transaction_type === 'transfer' && (
          <div className="rounded-xl bg-indigo-50 dark:bg-indigo-950/40 px-4 py-2.5 text-xs text-indigo-800 dark:text-indigo-200">
            Transfers between your own accounts are excluded from income and expense totals.
          </div>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label className="label">Transaction Type</label>
            <select
              className="input"
              value={form.transaction_type}
              onChange={(e) => setForm({ ...form, transaction_type: e.target.value })}
            >
              {TX_TYPES.map((t) => (
                <option key={t.value} value={t.value}>{t.label}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="label">Amount (₹)</label>
            <input
              type="number"
              step="0.01"
              min="0.01"
              required
              className="input"
              placeholder="0.00"
              value={form.amount}
              onChange={(e) => setForm({ ...form, amount: e.target.value })}
            />
          </div>

          <div>
            <label className="label">{form.transaction_type === 'cash_deposit' ? 'Bank Account (Receiving)' : 'Account'}</label>
            <select
              className="input"
              required
              value={form.account_id}
              onChange={(e) => setForm({ ...form, account_id: e.target.value })}
            >
              <option value="">Select account...</option>
              {accounts.map((a) => (
                <option key={a.id} value={a.id}>{a.account_name} ({a.account_type.replace('_', ' ')})</option>
              ))}
            </select>
          </div>

          {needsDestination && (
            <div>
              <label className="label">
                {form.transaction_type === 'cash_withdrawal'
                  ? 'Destination Cash Wallet (auto-selected if blank)'
                  : form.transaction_type === 'cash_deposit'
                  ? 'Source Cash Wallet (auto-selected if blank)'
                  : 'Destination Account'}
              </label>
              <select
                className="input"
                value={form.destination_account_id}
                onChange={(e) => setForm({ ...form, destination_account_id: e.target.value })}
              >
                <option value="">Auto / None</option>
                {accounts.filter((a) => a.id !== form.account_id).map((a) => (
                  <option key={a.id} value={a.id}>{a.account_name}</option>
                ))}
              </select>
            </div>
          )}

          <div>
            <label className="label">Date</label>
            <input
              type="date"
              required
              className="input"
              value={form.transaction_date}
              onChange={(e) => setForm({ ...form, transaction_date: e.target.value })}
            />
          </div>
          <div>
            <label className="label">Time (optional)</label>
            <input
              type="time"
              className="input"
              value={form.transaction_time}
              onChange={(e) => setForm({ ...form, transaction_time: e.target.value })}
            />
          </div>

          <div>
            <label className="label">Category (auto-detected if blank)</label>
            <select
              className="input"
              value={form.category_id}
              onChange={(e) => setForm({ ...form, category_id: e.target.value })}
            >
              <option value="">Auto-categorise</option>
              {categories.map((c) => (
                <option key={c.id} value={c.id}>{c.category_name} ({c.category_type.replace('_', ' ')})</option>
              ))}
            </select>
          </div>

          <div>
            <label className="label">Payment Method</label>
            <select
              className="input"
              value={form.payment_method}
              onChange={(e) => setForm({ ...form, payment_method: e.target.value })}
            >
              {PAYMENT_METHODS.map((m) => (
                <option key={m.value} value={m.value}>{m.label}</option>
              ))}
            </select>
          </div>

          <div>
            <label className="label">Merchant</label>
            <input
              type="text"
              className="input"
              placeholder="e.g. Swiggy, BigBasket, Amazon"
              value={form.merchant}
              onChange={(e) => setForm({ ...form, merchant: e.target.value })}
            />
          </div>
          <div>
            <label className="label">Reference ID (optional)</label>
            <input
              type="text"
              className="input"
              placeholder="UTR / UPI Ref"
              value={form.transaction_reference}
              onChange={(e) => setForm({ ...form, transaction_reference: e.target.value })}
            />
          </div>
        </div>

        <div>
          <label className="label">Description</label>
          <input
            type="text"
            required
            className="input"
            placeholder="Brief description of this transaction"
            value={form.description}
            onChange={(e) => setForm({ ...form, description: e.target.value })}
          />
        </div>

        <div>
          <label className="label">Notes (optional)</label>
          <textarea
            rows={2}
            className="input"
            placeholder="Additional notes..."
            value={form.notes}
            onChange={(e) => setForm({ ...form, notes: e.target.value })}
          />
        </div>

        <div className="flex flex-wrap items-center gap-6 pt-1">
          <label className="flex items-center gap-2 text-sm text-slate-700 dark:text-slate-300 cursor-pointer">
            <input
              type="checkbox"
              className="rounded border-slate-300 text-brand-500"
              checked={form.is_recurring}
              onChange={(e) => setForm({ ...form, is_recurring: e.target.checked })}
            />
            Recurring transaction
          </label>
          {form.category_id && (
            <label className="flex items-center gap-2 text-sm text-slate-700 dark:text-slate-300 cursor-pointer">
              <input
                type="checkbox"
                className="rounded border-slate-300 text-brand-500"
                checked={form.learn_category_rule}
                onChange={(e) => setForm({ ...form, learn_category_rule: e.target.checked })}
              />
              Remember category for similar merchants
            </label>
          )}
        </div>

        <div className="flex justify-end gap-3 pt-4 border-t border-slate-200 dark:border-slate-800">
          <button type="button" onClick={onClose} className="btn-secondary">Cancel</button>
          <button type="submit" disabled={mutation.isPending} className="btn-primary">
            {mutation.isPending && <Loader2 className="h-4 w-4 animate-spin" />}
            {editing ? 'Save Changes' : 'Add Transaction'}
          </button>
        </div>
      </form>
    </Modal>
  );
};
