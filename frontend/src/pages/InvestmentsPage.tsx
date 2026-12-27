import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Plus, LineChart, Pencil, Trash2 } from 'lucide-react';
import { apiFetch } from '../lib/api';
import { Investment } from '../lib/types';
import { formatCurrency, formatDate, formatLabel, todayISO } from '../lib/format';
import { Badge, ConfirmDialog, EmptyState, ErrorBanner, Modal, PageLoader } from '../components/ui';

export const InvestmentsPage: React.FC = () => {
  const qc = useQueryClient();
  const { data: items = [], isLoading } = useQuery<Investment[]>({
    queryKey: ['investments'],
    queryFn: () => apiFetch('/investments'),
  });
  const { data: summary } = useQuery({
    queryKey: ['investments', 'summary'],
    queryFn: () => apiFetch('/investments/summary'),
  });

  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState<Investment | null>(null);
  const [deleting, setDeleting] = useState<Investment | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [form, setForm] = useState({
    investment_name: '',
    investment_type: 'mutual_fund',
    symbol: '',
    quantity: '',
    purchase_price: '',
    purchase_date: todayISO(),
    current_valuation: '',
    notes: '',
  });

  const saveMut = useMutation({
    mutationFn: () => {
      const payload = {
        investment_name: form.investment_name,
        investment_type: form.investment_type,
        symbol: form.symbol || null,
        quantity: parseFloat(form.quantity),
        purchase_price: parseFloat(form.purchase_price),
        purchase_date: form.purchase_date,
        current_valuation: form.current_valuation !== '' ? parseFloat(form.current_valuation) : null,
        notes: form.notes || null,
      };
      return editing
        ? apiFetch(`/investments/${editing.id}`, { method: 'PUT', body: JSON.stringify(payload) })
        : apiFetch('/investments', { method: 'POST', body: JSON.stringify(payload) });
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['investments'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
      setOpen(false);
      setEditing(null);
    },
    onError: (err: Error) => setError(err.message),
  });

  const delMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/investments/${id}`, { method: 'DELETE' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['investments'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
      setDeleting(null);
    },
  });

  if (isLoading) return <PageLoader />;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Investment Portfolio</h1>
          <p className="text-sm text-slate-500">{summary?.valuation_note || 'Track manual holdings and valuations.'}</p>
        </div>
        <button
          onClick={() => {
            setEditing(null);
            setError(null);
            setForm({ investment_name: '', investment_type: 'mutual_fund', symbol: '', quantity: '', purchase_price: '', purchase_date: todayISO(), current_valuation: '', notes: '' });
            setOpen(true);
          }}
          className="btn-primary"
        >
          <Plus className="h-4 w-4" /> Add Holding
        </button>
      </div>

      {summary && (
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <div className="card p-5"><span className="text-xs font-semibold uppercase text-slate-500">Total Invested</span><p className="mt-2 text-2xl font-bold">{formatCurrency(summary.total_invested)}</p></div>
          <div className="card p-5"><span className="text-xs font-semibold uppercase text-slate-500">Current Portfolio Value</span><p className="mt-2 text-2xl font-bold">{formatCurrency(summary.current_portfolio_value)}</p></div>
          <div className="card p-5">
            <span className="text-xs font-semibold uppercase text-slate-500">Unrealised Gain / Loss</span>
            <p className={`mt-2 text-2xl font-bold ${summary.unrealised_gain_loss >= 0 ? 'text-emerald-600' : 'text-rose-600'}`}>
              {summary.unrealised_gain_loss >= 0 ? '+' : ''}{formatCurrency(summary.unrealised_gain_loss)} ({summary.gain_loss_percent.toFixed(2)}%)
            </p>
          </div>
        </div>
      )}

      {items.length === 0 ? (
        <EmptyState
          icon={<LineChart className="h-6 w-6" />}
          title="No investments added yet"
          description="Record stocks, mutual funds, fixed deposits, or gold with manually updated valuations."
          action={<button onClick={() => setOpen(true)} className="btn-primary">Add Holding</button>}
        />
      ) : (
        <div className="card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead className="bg-slate-50 dark:bg-slate-800 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-3">Holding</th>
                  <th className="px-4 py-3">Type</th>
                  <th className="px-4 py-3 text-right">Qty</th>
                  <th className="px-4 py-3 text-right">Invested</th>
                  <th className="px-4 py-3 text-right">Current Value</th>
                  <th className="px-4 py-3 text-right">Gain/Loss</th>
                  <th className="px-4 py-3">Updated</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {items.map((inv) => {
                  const gain = parseFloat(inv.unrealised_gain_loss);
                  return (
                    <tr key={inv.id}>
                      <td className="px-4 py-3 font-medium">{inv.investment_name} {inv.symbol && <span className="text-xs text-slate-400">({inv.symbol})</span>}</td>
                      <td className="px-4 py-3"><Badge>{formatLabel(inv.investment_type)}</Badge></td>
                      <td className="px-4 py-3 text-right">{parseFloat(inv.quantity)}</td>
                      <td className="px-4 py-3 text-right">{formatCurrency(inv.invested_amount)}</td>
                      <td className="px-4 py-3 text-right font-semibold">{formatCurrency(inv.current_valuation)}</td>
                      <td className={`px-4 py-3 text-right font-semibold ${gain >= 0 ? 'text-emerald-600' : 'text-rose-600'}`}>
                        {gain >= 0 ? '+' : ''}{formatCurrency(gain)} ({inv.gain_loss_percent.toFixed(1)}%)
                      </td>
                      <td className="px-4 py-3 text-xs text-slate-500">{formatDate(inv.last_valuation_update)}</td>
                      <td className="px-4 py-3 text-right whitespace-nowrap">
                        <button
                          onClick={() => {
                            setEditing(inv);
                            setError(null);
                            setForm({
                              investment_name: inv.investment_name,
                              investment_type: inv.investment_type,
                              symbol: inv.symbol || '',
                              quantity: String(inv.quantity),
                              purchase_price: String(inv.purchase_price),
                              purchase_date: inv.purchase_date,
                              current_valuation: String(inv.current_valuation),
                              notes: inv.notes || '',
                            });
                            setOpen(true);
                          }}
                          className="p-1.5 text-slate-500 hover:text-brand-600"
                        >
                          <Pencil className="h-4 w-4" />
                        </button>
                        <button onClick={() => setDeleting(inv)} className="p-1.5 text-slate-500 hover:text-rose-600"><Trash2 className="h-4 w-4" /></button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <Modal open={open} onClose={() => setOpen(false)} title={editing ? 'Update Holding / Valuation' : 'Add Investment Holding'}>
        <form onSubmit={(e) => { e.preventDefault(); saveMut.mutate(); }} className="space-y-4">
          <ErrorBanner message={error} />
          <div><label className="label">Investment Name</label><input required className="input" placeholder="e.g. Nifty 50 Index Fund" value={form.investment_name} onChange={(e) => setForm({ ...form, investment_name: e.target.value })} /></div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="label">Type</label>
              <select className="input" value={form.investment_type} onChange={(e) => setForm({ ...form, investment_type: e.target.value })}>
                <option value="mutual_fund">Mutual Fund</option>
                <option value="stock">Stock</option>
                <option value="fixed_deposit">Fixed Deposit</option>
                <option value="gold">Gold</option>
                <option value="other">Other</option>
              </select>
            </div>
            <div><label className="label">Symbol (optional)</label><input className="input" value={form.symbol} onChange={(e) => setForm({ ...form, symbol: e.target.value })} /></div>
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div><label className="label">Quantity / Units</label><input required type="number" step="0.0001" className="input" value={form.quantity} onChange={(e) => setForm({ ...form, quantity: e.target.value })} /></div>
            <div><label className="label">Purchase Price / Unit (₹)</label><input required type="number" step="0.01" className="input" value={form.purchase_price} onChange={(e) => setForm({ ...form, purchase_price: e.target.value })} /></div>
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div><label className="label">Purchase Date</label><input required type="date" className="input" value={form.purchase_date} onChange={(e) => setForm({ ...form, purchase_date: e.target.value })} /></div>
            <div><label className="label">Current Total Valuation (₹)</label><input type="number" step="0.01" className="input" placeholder="Defaults to cost" value={form.current_valuation} onChange={(e) => setForm({ ...form, current_valuation: e.target.value })} /></div>
          </div>
          <div className="flex justify-end gap-3">
            <button type="button" onClick={() => setOpen(false)} className="btn-secondary">Cancel</button>
            <button type="submit" disabled={saveMut.isPending} className="btn-primary">Save</button>
          </div>
        </form>
      </Modal>

      <ConfirmDialog open={!!deleting} title="Delete Holding" description={`Remove "${deleting?.investment_name}" from your portfolio tracker?`} onConfirm={() => deleting && delMut.mutate(deleting.id)} onCancel={() => setDeleting(null)} />
    </div>
  );
};
