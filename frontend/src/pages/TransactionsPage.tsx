import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Plus, UploadCloud, Download, Search, Pencil, Trash2, ArrowLeftRight, AlertTriangle } from 'lucide-react';
import { apiDownloadCsv, apiFetch } from '../lib/api';
import { Category, Transaction, TransactionListResponse } from '../lib/types';
import { formatCurrency, formatDate, formatLabel } from '../lib/format';
import { Badge, ConfirmDialog, EmptyState, Modal, PageLoader } from '../components/ui';
import { TransactionFormModal } from '../components/TransactionFormModal';
import { StatementImportModal } from '../components/StatementImportModal';

export const TransactionsPage: React.FC = () => {
  const qc = useQueryClient();
  const [search, setSearch] = useState('');
  const [categoryId, setCategoryId] = useState('');
  const [txType, setTxType] = useState('');
  const [payMethod, setPayMethod] = useState('');
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [showAdd, setShowAdd] = useState(false);
  const [showImport, setShowImport] = useState(false);
  const [editing, setEditing] = useState<Transaction | null>(null);
  const [viewing, setViewing] = useState<Transaction | null>(null);
  const [deleting, setDeleting] = useState<Transaction | null>(null);

  const params = new URLSearchParams({ page: '1', page_size: '100' });
  if (search) params.set('search', search);
  if (categoryId) params.set('category_id', categoryId);
  if (txType) params.set('transaction_type', txType);
  if (payMethod) params.set('payment_method', payMethod);
  if (startDate) params.set('start_date', startDate);
  if (endDate) params.set('end_date', endDate);

  const { data, isLoading } = useQuery<TransactionListResponse>({
    queryKey: ['transactions', params.toString()],
    queryFn: () => apiFetch(`/transactions?${params.toString()}`),
  });
  const { data: categories = [] } = useQuery<Category[]>({
    queryKey: ['categories'],
    queryFn: () => apiFetch('/transactions/categories'),
  });

  const deleteMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/transactions/${id}`, { method: 'DELETE' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['transactions'] });
      qc.invalidateQueries({ queryKey: ['accounts'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
      qc.invalidateQueries({ queryKey: ['budgets'] });
      setDeleting(null);
    },
  });

  const handleExport = () => {
    const q = new URLSearchParams();
    if (startDate) q.set('start_date', startDate);
    if (endDate) q.set('end_date', endDate);
    apiDownloadCsv(`/reports/export?${q.toString()}`, 'finpilot_transactions.csv');
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Transactions</h1>
          <p className="text-sm text-slate-500">{data?.total || 0} recorded transaction(s)</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button onClick={handleExport} className="btn-secondary py-2"><Download className="h-4 w-4" /> Export CSV</button>
          <button onClick={() => setShowImport(true)} className="btn-secondary py-2"><UploadCloud className="h-4 w-4" /> Import Statement</button>
          <button onClick={() => { setEditing(null); setShowAdd(true); }} className="btn-primary py-2"><Plus className="h-4 w-4" /> Add Transaction</button>
        </div>
      </div>

      {/* Filters */}
      <div className="card p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-3">
        <div className="relative lg:col-span-2">
          <Search className="h-4 w-4 text-slate-400 absolute left-3 top-3" />
          <input className="input pl-9 py-2" placeholder="Search merchant, description, ref..." value={search} onChange={(e) => setSearch(e.target.value)} />
        </div>
        <select className="input py-2" value={categoryId} onChange={(e) => setCategoryId(e.target.value)}>
          <option value="">All Categories</option>
          {categories.map((c) => <option key={c.id} value={c.id}>{c.category_name}</option>)}
        </select>
        <select className="input py-2" value={txType} onChange={(e) => setTxType(e.target.value)}>
          <option value="">All Types</option>
          <option value="expense">Expense</option>
          <option value="income">Income</option>
          <option value="transfer">Transfer</option>
          <option value="cash_withdrawal">Cash Withdrawal</option>
          <option value="cash_deposit">Cash Deposit</option>
          <option value="savings_contribution">Savings</option>
          <option value="investment_contribution">Investment</option>
          <option value="debt_repayment">Debt Repayment</option>
          <option value="refund">Refund</option>
        </select>
        <select className="input py-2" value={payMethod} onChange={(e) => setPayMethod(e.target.value)}>
          <option value="">All Methods</option>
          <option value="upi">UPI</option>
          <option value="cash">Cash</option>
          <option value="debit_card">Debit Card</option>
          <option value="credit_card">Credit Card</option>
          <option value="bank_transfer">Bank Transfer</option>
          <option value="net_banking">Net Banking</option>
        </select>
        <input type="date" className="input py-2" value={startDate} onChange={(e) => setStartDate(e.target.value)} title="From date" />
      </div>

      {isLoading ? (
        <PageLoader />
      ) : !data?.items?.length ? (
        <EmptyState
          icon={<ArrowLeftRight className="h-6 w-6" />}
          title="No transactions found"
          description="Try adjusting your filters, add a transaction manually, or import a bank statement."
          action={
            <>
              <button onClick={() => setShowAdd(true)} className="btn-primary">Add Transaction</button>
              <button onClick={() => setShowImport(true)} className="btn-secondary">Import Statement</button>
            </>
          }
        />
      ) : (
        <div className="card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead className="bg-slate-50 dark:bg-slate-800 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-3">Date</th>
                  <th className="px-4 py-3">Description</th>
                  <th className="px-4 py-3">Category</th>
                  <th className="px-4 py-3">Account</th>
                  <th className="px-4 py-3">Method</th>
                  <th className="px-4 py-3">Source</th>
                  <th className="px-4 py-3 text-right">Amount</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {data.items.map((tx) => (
                  <tr key={tx.id} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/40">
                    <td className="px-4 py-3 whitespace-nowrap text-slate-600 dark:text-slate-300">{formatDate(tx.transaction_date)}</td>
                    <td className="px-4 py-3">
                      <button onClick={() => setViewing(tx)} className="font-medium text-slate-900 dark:text-white hover:text-brand-600 text-left">
                        {tx.description}
                      </button>
                      {tx.needs_review && (
                        <div className="mt-1 flex items-center gap-1 text-xs text-amber-600">
                          <AlertTriangle className="h-3.5 w-3.5" /> Needs review
                        </div>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <Badge variant={tx.transaction_type === 'income' ? 'success' : tx.transaction_type === 'expense' ? 'default' : 'info'}>
                        {tx.category_name || formatLabel(tx.transaction_type)}
                      </Badge>
                    </td>
                    <td className="px-4 py-3 text-slate-600 dark:text-slate-300 whitespace-nowrap">
                      {tx.account_name}
                      {tx.destination_account_name ? ` → ${tx.destination_account_name}` : ''}
                    </td>
                    <td className="px-4 py-3 text-slate-600 dark:text-slate-300 whitespace-nowrap">{formatLabel(tx.payment_method)}</td>
                    <td className="px-4 py-3"><Badge>{tx.import_source.toUpperCase()}</Badge></td>
                    <td className={`px-4 py-3 text-right font-semibold whitespace-nowrap ${
                      tx.transaction_type === 'income' || tx.transaction_type === 'refund' ? 'text-emerald-600' : tx.transaction_type === 'expense' ? 'text-slate-900 dark:text-white' : 'text-indigo-600'
                    }`}>
                      {tx.transaction_type === 'income' || tx.transaction_type === 'refund' ? '+' : tx.transaction_type === 'expense' ? '-' : ''}
                      {formatCurrency(tx.amount, tx.currency)}
                    </td>
                    <td className="px-4 py-3 text-right whitespace-nowrap">
                      <button onClick={() => { setEditing(tx); setShowAdd(true); }} className="p-1.5 text-slate-500 hover:text-brand-600" title="Edit"><Pencil className="h-4 w-4" /></button>
                      <button onClick={() => setDeleting(tx)} className="p-1.5 text-slate-500 hover:text-rose-600" title="Delete"><Trash2 className="h-4 w-4" /></button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Detail modal */}
      <Modal open={!!viewing} onClose={() => setViewing(null)} title="Transaction Details">
        {viewing && (
          <div className="space-y-3 text-sm">
            <div className="text-2xl font-bold text-slate-900 dark:text-white">{formatCurrency(viewing.amount, viewing.currency)}</div>
            <div className="grid grid-cols-2 gap-3 pt-2 border-t border-slate-200 dark:border-slate-800">
              <div><span className="text-xs text-slate-500 block">Date</span>{formatDate(viewing.transaction_date)}</div>
              <div><span className="text-xs text-slate-500 block">Type</span>{formatLabel(viewing.transaction_type)}</div>
              <div><span className="text-xs text-slate-500 block">Category</span>{viewing.category_name || '—'}</div>
              <div><span className="text-xs text-slate-500 block">Payment Method</span>{formatLabel(viewing.payment_method)}</div>
              <div><span className="text-xs text-slate-500 block">Account</span>{viewing.account_name}</div>
              <div><span className="text-xs text-slate-500 block">Source</span>{viewing.import_source.toUpperCase()}</div>
              <div><span className="text-xs text-slate-500 block">Merchant</span>{viewing.merchant || '—'}</div>
              <div><span className="text-xs text-slate-500 block">Reference ID</span>{viewing.transaction_reference || '—'}</div>
            </div>
            <div><span className="text-xs text-slate-500 block">Description</span>{viewing.description}</div>
            {viewing.notes && <div><span className="text-xs text-slate-500 block">Notes</span>{viewing.notes}</div>}
            {viewing.review_reason && (
              <div className="rounded-xl bg-amber-50 p-3 text-xs text-amber-800"><strong>Review note:</strong> {viewing.review_reason}</div>
            )}
          </div>
        )}
      </Modal>

      <TransactionFormModal open={showAdd} onClose={() => { setShowAdd(false); setEditing(null); }} editing={editing} />
      <StatementImportModal open={showImport} onClose={() => setShowImport(false)} />
      <ConfirmDialog
        open={!!deleting}
        title="Delete Transaction"
        description={`Deleting "${deleting?.description}" will permanently remove it and automatically reverse its impact on account balances.`}
        loading={deleteMut.isPending}
        onConfirm={() => deleting && deleteMut.mutate(deleting.id)}
        onCancel={() => setDeleting(null)}
      />
    </div>
  );
};
