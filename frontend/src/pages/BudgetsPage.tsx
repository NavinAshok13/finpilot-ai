import React, { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertTriangle, CheckCircle2, Loader2, Save } from 'lucide-react';
import { apiFetch } from '../lib/api';
import { Budget } from '../lib/types';
import { currentMonthISO, formatCurrency } from '../lib/format';
import { ErrorBanner, PageLoader } from '../components/ui';

export const BudgetsPage: React.FC = () => {
  const qc = useQueryClient();
  const [month, setMonth] = useState(currentMonthISO());
  const { data: budget, isLoading } = useQuery<Budget | null>({
    queryKey: ['budgets', month],
    queryFn: () => apiFetch(`/budgets/current?month=${month}`),
  });
  const { data: allowance } = useQuery({
    queryKey: ['budgets', 'allowance'],
    queryFn: () => apiFetch('/budgets/allowance'),
  });

  const [form, setForm] = useState({
    total_income: '55000',
    rent_amount: '0',
    utilities_amount: '0',
    emi_amount: '0',
    subscriptions_amount: '0',
    transport_allowance: '0',
    grocery_allowance: '0',
    savings_target: '0',
    emergency_reserve_target: '0',
    investment_allocation: '0',
    discretionary_budget: '',
  });
  const [savedMsg, setSavedMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (budget) {
      setForm({
        total_income: String(budget.total_income),
        rent_amount: String(budget.rent_amount),
        utilities_amount: String(budget.utilities_amount),
        emi_amount: String(budget.emi_amount),
        subscriptions_amount: String(budget.subscriptions_amount),
        transport_allowance: String(budget.transport_allowance),
        grocery_allowance: String(budget.grocery_allowance),
        savings_target: String(budget.savings_target),
        emergency_reserve_target: String(budget.emergency_reserve_target),
        investment_allocation: String(budget.investment_allocation),
        discretionary_budget: String(budget.discretionary_budget),
      });
    }
  }, [budget]);

  const n = (v: string) => parseFloat(v || '0') || 0;
  const income = n(form.total_income);
  const fixed = n(form.rent_amount) + n(form.utilities_amount) + n(form.emi_amount) + n(form.subscriptions_amount);
  const essentials = n(form.transport_allowance) + n(form.grocery_allowance);
  const wealth = n(form.savings_target) + n(form.emergency_reserve_target) + n(form.investment_allocation);
  const autoDiscretionary = Math.max(0, income - fixed - essentials - wealth) * 0.6;
  const discretionary = form.discretionary_budget !== '' ? n(form.discretionary_budget) : autoDiscretionary;
  const reserve = Math.max(0, income - fixed - essentials - wealth - discretionary);
  const totalPlanned = fixed + essentials + wealth + discretionary + reserve;
  const overBy = totalPlanned - income;
  const previewDaily = discretionary / 30;

  const saveMut = useMutation({
    mutationFn: () =>
      apiFetch('/budgets', {
        method: 'POST',
        body: JSON.stringify({
          budget_month: month,
          total_income: income,
          rent_amount: n(form.rent_amount),
          utilities_amount: n(form.utilities_amount),
          emi_amount: n(form.emi_amount),
          subscriptions_amount: n(form.subscriptions_amount),
          transport_allowance: n(form.transport_allowance),
          grocery_allowance: n(form.grocery_allowance),
          savings_target: n(form.savings_target),
          emergency_reserve_target: n(form.emergency_reserve_target),
          investment_allocation: n(form.investment_allocation),
          discretionary_budget: form.discretionary_budget !== '' ? n(form.discretionary_budget) : null,
        }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['budgets'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
      setSavedMsg('Monthly budget saved and daily allowance updated.');
      setError(null);
      setTimeout(() => setSavedMsg(null), 3500);
    },
    onError: (err: Error) => setError(err.message),
  });

  if (isLoading) return <PageLoader />;

  const fields: { key: keyof typeof form; label: string; group: string }[] = [
    { key: 'total_income', label: 'Planned Monthly Income', group: 'Income' },
    { key: 'rent_amount', label: 'Rent / Housing', group: 'Fixed' },
    { key: 'utilities_amount', label: 'Utilities (Power, Internet, Mobile)', group: 'Fixed' },
    { key: 'emi_amount', label: 'EMI Payments', group: 'Fixed' },
    { key: 'subscriptions_amount', label: 'Subscriptions', group: 'Fixed' },
    { key: 'transport_allowance', label: 'Transportation Allowance', group: 'Essentials' },
    { key: 'grocery_allowance', label: 'Grocery Allowance', group: 'Essentials' },
    { key: 'savings_target', label: 'Savings Target', group: 'Goals' },
    { key: 'emergency_reserve_target', label: 'Emergency Reserve Target', group: 'Goals' },
    { key: 'investment_allocation', label: 'Investment Allocation', group: 'Goals' },
    { key: 'discretionary_budget', label: 'Discretionary Spending (optional override)', group: 'Flexible' },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Budget Planner & Daily Allowance</h1>
          <p className="text-sm text-slate-500">Planning system only — never moves real money between accounts.</p>
        </div>
        <input type="month" className="input w-auto" value={month} onChange={(e) => setMonth(e.target.value)} />
      </div>

      {allowance && (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <div className="card p-5">
            <span className="text-xs font-semibold uppercase text-slate-500">Today's Daily Allowance</span>
            <p className="mt-2 text-2xl font-bold text-brand-600">{formatCurrency(allowance.daily_allowance)}</p>
            <p className="text-xs text-slate-500 mt-1">{allowance.remaining_days} day(s) left in month</p>
          </div>
          <div className="card p-5">
            <span className="text-xs font-semibold uppercase text-slate-500">Today Spent</span>
            <p className="mt-2 text-2xl font-bold">{formatCurrency(allowance.today_spent)}</p>
            <p className={`text-xs mt-1 ${allowance.today_remaining < 0 ? 'text-rose-600 font-semibold' : 'text-emerald-600'}`}>
              Remaining today: {formatCurrency(allowance.today_remaining)}
            </p>
          </div>
          <div className="card p-5">
            <span className="text-xs font-semibold uppercase text-slate-500">Monthly Spent</span>
            <p className="mt-2 text-2xl font-bold">{formatCurrency(allowance.monthly_spent)}</p>
            <p className="text-xs text-slate-500 mt-1">of {formatCurrency(allowance.monthly_budget)}</p>
          </div>
          <div className="card p-5">
            <span className="text-xs font-semibold uppercase text-slate-500">Utilisation</span>
            <p className="mt-2 text-2xl font-bold">{allowance.utilization_percent.toFixed(1)}%</p>
            <div className="mt-2 h-2 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
              <div
                className={`h-full rounded-full ${allowance.utilization_percent >= 100 ? 'bg-rose-500' : allowance.utilization_percent >= 75 ? 'bg-amber-500' : 'bg-emerald-500'}`}
                style={{ width: `${Math.min(100, allowance.utilization_percent)}%` }}
              />
            </div>
          </div>
        </div>
      )}

      <ErrorBanner message={error} />
      {savedMsg && (
        <div className="flex items-center gap-2 rounded-xl bg-emerald-50 dark:bg-emerald-950/40 px-4 py-3 text-sm text-emerald-700 dark:text-emerald-200">
          <CheckCircle2 className="h-4 w-4" /> {savedMsg}
        </div>
      )}
      {fixed > income && (
        <div className="flex items-center gap-2 rounded-xl bg-rose-50 dark:bg-rose-950/40 px-4 py-3 text-sm text-rose-700 dark:text-rose-200">
          <AlertTriangle className="h-4 w-4" /> Fixed commitments ({formatCurrency(fixed)}) exceed monthly income ({formatCurrency(income)}).
        </div>
      )}
      {overBy > 0.01 && (
        <div className="flex items-center gap-2 rounded-xl bg-amber-50 dark:bg-amber-950/40 px-4 py-3 text-sm text-amber-800 dark:text-amber-200">
          <AlertTriangle className="h-4 w-4" /> Total planned allocation exceeds income by {formatCurrency(overBy)}.
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <form onSubmit={(e) => { e.preventDefault(); saveMut.mutate(); }} className="card p-6 lg:col-span-2 space-y-5">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            {fields.map((f) => (
              <div key={f.key}>
                <label className="label">{f.label}</label>
                <input
                  type="number"
                  min="0"
                  step="100"
                  className="input"
                  value={form[f.key]}
                  onChange={(e) => setForm({ ...form, [f.key]: e.target.value })}
                />
              </div>
            ))}
          </div>
          <div className="flex justify-end">
            <button type="submit" disabled={saveMut.isPending} className="btn-primary">
              {saveMut.isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : <Save className="h-4 w-4" />}
              Save Monthly Allocation
            </button>
          </div>
        </form>

        <div className="card p-6 space-y-4 h-fit">
          <h3 className="text-base font-semibold">Live Allocation Summary</h3>
          <div className="space-y-2.5 text-sm">
            <div className="flex justify-between"><span className="text-slate-500">Income</span><span className="font-semibold">{formatCurrency(income)}</span></div>
            <div className="flex justify-between"><span className="text-slate-500">Fixed Commitments</span><span className="font-semibold">{formatCurrency(fixed)}</span></div>
            <div className="flex justify-between"><span className="text-slate-500">Groceries + Transport</span><span className="font-semibold">{formatCurrency(essentials)}</span></div>
            <div className="flex justify-between"><span className="text-slate-500">Savings + Investments</span><span className="font-semibold text-emerald-600">{formatCurrency(wealth)}</span></div>
            <div className="flex justify-between"><span className="text-slate-500">Discretionary Spending</span><span className="font-semibold">{formatCurrency(discretionary)}</span></div>
            <div className="flex justify-between"><span className="text-slate-500">Flexible Reserve</span><span className="font-semibold text-brand-600">{formatCurrency(reserve)}</span></div>
            <div className="border-t border-slate-200 dark:border-slate-800 pt-2.5 flex justify-between font-bold">
              <span>Total Allocated</span>
              <span className={overBy > 0.01 ? 'text-rose-600' : ''}>{formatCurrency(totalPlanned)}</span>
            </div>
            <div className="rounded-xl bg-brand-50 dark:bg-brand-950/40 p-3 text-xs text-brand-800 dark:text-brand-200">
              Suggested base daily discretionary limit: <strong>{formatCurrency(previewDaily)}</strong> / day
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
