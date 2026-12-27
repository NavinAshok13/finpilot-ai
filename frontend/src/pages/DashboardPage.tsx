import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
  PieChart,
  Pie,
  Cell,
  LineChart,
  Line,
} from 'recharts';
import {
  Plus,
  UploadCloud,
  TrendingUp,
  TrendingDown,
  Wallet,
  Banknote,
  PiggyBank,
  LineChart as LineChartIcon,
  CreditCard,
  CalendarClock,
  Sparkles,
  AlertTriangle,
  ArrowRight,
} from 'lucide-react';
import { apiFetch } from '../lib/api';
import { useAuth } from '../lib/auth';
import { formatCurrency, formatDate, formatLabel } from '../lib/format';
import { TransactionListResponse } from '../lib/types';
import { Badge, EmptyState, PageLoader } from '../components/ui';
import { TransactionFormModal } from '../components/TransactionFormModal';
import { StatementImportModal } from '../components/StatementImportModal';

const CHART_COLORS = ['#4f46e5', '#10b981', '#f59e0b', '#ec4899', '#06b6d4', '#8b5cf6', '#ef4444', '#64748b'];

export const DashboardPage: React.FC = () => {
  const { user } = useAuth();
  const currency = user?.preferred_currency || 'INR';
  const [period, setPeriod] = useState('this_month');
  const [customStart, setCustomStart] = useState('');
  const [customEnd, setCustomEnd] = useState('');
  const [showAddTx, setShowAddTx] = useState(false);
  const [showImport, setShowImport] = useState(false);

  const queryParams =
    period === 'custom' && customStart && customEnd
      ? `period=custom&start_date=${customStart}&end_date=${customEnd}`
      : `period=${period}`;

  const { data: summary, isLoading } = useQuery({
    queryKey: ['dashboard', 'summary', queryParams],
    queryFn: () => apiFetch(`/dashboard/summary?${queryParams}`),
  });
  const { data: trends } = useQuery({
    queryKey: ['dashboard', 'trends'],
    queryFn: () => apiFetch('/dashboard/spending-trends'),
  });
  const { data: categories = [] } = useQuery<any[]>({
    queryKey: ['dashboard', 'categories', queryParams],
    queryFn: () => apiFetch(`/dashboard/category-breakdown?${queryParams}`),
  });
  const { data: upcoming = [] } = useQuery<any[]>({
    queryKey: ['dashboard', 'upcoming'],
    queryFn: () => apiFetch('/dashboard/upcoming-payments?days=30'),
  });
  const { data: recent } = useQuery<TransactionListResponse>({
    queryKey: ['transactions', 'recent'],
    queryFn: () => apiFetch('/transactions?page=1&page_size=6'),
  });
  const { data: insightsData } = useQuery({
    queryKey: ['ai', 'insights'],
    queryFn: () => apiFetch('/ai/insights'),
  });

  if (isLoading || !summary) return <PageLoader label="Loading dashboard..." />;

  const kpiCards = [
    { label: 'Income', value: formatCurrency(summary.monthly_income, currency), icon: TrendingUp, accent: 'text-emerald-600 bg-emerald-50 dark:bg-emerald-950/40' },
    { label: 'Expenses (Net)', value: formatCurrency(summary.monthly_expenses, currency), icon: TrendingDown, accent: 'text-rose-600 bg-rose-50 dark:bg-rose-950/40' },
    { label: 'Remaining Budget', value: summary.monthly_budget > 0 ? formatCurrency(summary.remaining_monthly_budget, currency) : 'Not set', icon: Wallet, accent: 'text-indigo-600 bg-indigo-50 dark:bg-indigo-950/40' },
    { label: 'Daily Allowance', value: summary.daily_spending_allowance > 0 ? formatCurrency(summary.daily_spending_allowance, currency) : 'Not set', sub: `Today spent: ${formatCurrency(summary.today_spent, currency)}`, icon: CalendarClock, accent: 'text-amber-600 bg-amber-50 dark:bg-amber-950/40' },
    { label: 'Bank Balance', value: summary.bank_balance !== null ? formatCurrency(summary.bank_balance, currency) : 'Unverified', icon: Wallet, accent: 'text-sky-600 bg-sky-50 dark:bg-sky-950/40' },
    { label: 'Cash in Hand', value: formatCurrency(summary.cash_in_hand, currency), icon: Banknote, accent: 'text-teal-600 bg-teal-50 dark:bg-teal-950/40' },
    { label: 'Total Savings', value: formatCurrency(summary.total_savings, currency), icon: PiggyBank, accent: 'text-emerald-600 bg-emerald-50 dark:bg-emerald-950/40' },
    { label: 'Investments / Debt', value: formatCurrency(summary.total_investments, currency), sub: `Debt: ${formatCurrency(summary.total_outstanding_debt, currency)}`, icon: LineChartIcon, accent: 'text-violet-600 bg-violet-50 dark:bg-violet-950/40' },
  ];

  const budgetPct = Math.min(100, summary.budget_utilization_percent || 0);
  const savingsPct =
    summary.savings_goals_target > 0
      ? Math.min(100, (summary.savings_goals_saved / summary.savings_goals_target) * 100)
      : 0;

  return (
    <div className="space-y-6">
      {/* Header & Controls */}
      <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Financial Dashboard</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Showing {formatDate(summary.start_date)} – {formatDate(summary.end_date)} • Net worth: <span className="font-semibold text-slate-800 dark:text-slate-200">{formatCurrency(summary.net_worth, currency)}</span>
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select
            className="input w-auto py-2"
            value={period}
            onChange={(e) => setPeriod(e.target.value)}
          >
            <option value="today">Today</option>
            <option value="this_week">This Week</option>
            <option value="this_month">This Month</option>
            <option value="prev_month">Previous Month</option>
            <option value="custom">Custom Range</option>
          </select>
          {period === 'custom' && (
            <>
              <input type="date" className="input w-auto py-2" value={customStart} onChange={(e) => setCustomStart(e.target.value)} />
              <input type="date" className="input w-auto py-2" value={customEnd} onChange={(e) => setCustomEnd(e.target.value)} />
            </>
          )}
          <button onClick={() => setShowImport(true)} className="btn-secondary py-2">
            <UploadCloud className="h-4 w-4" />
            Import
          </button>
          <button onClick={() => setShowAddTx(true)} className="btn-primary py-2">
            <Plus className="h-4 w-4" />
            Add Transaction
          </button>
        </div>
      </div>

      {/* Onboarding checklist if user hasn't added accounts/transactions */}
      {(!summary.has_accounts || !summary.has_any_transactions) && (
        <div className="card p-5 border-brand-200 bg-brand-50/50 dark:border-brand-900 dark:bg-brand-950/30 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <h3 className="text-sm font-semibold text-brand-900 dark:text-brand-100">Complete your setup</h3>
            <p className="text-xs text-brand-700 dark:text-brand-200/80 mt-0.5">
              {!summary.has_accounts
                ? 'Step 1: Add a bank account or cash wallet to start tracking accurate balances.'
                : 'Step 2: Record your first transaction or upload a bank statement CSV.'}
            </p>
          </div>
          <div className="flex gap-2">
            {!summary.has_accounts && <Link to="/accounts" className="btn-primary py-2 text-xs">Add Account</Link>}
            <button onClick={() => setShowAddTx(true)} className="btn-secondary py-2 text-xs">Add Transaction</button>
            <button onClick={() => setShowImport(true)} className="btn-secondary py-2 text-xs">Import CSV</button>
          </div>
        </div>
      )}

      {/* Alerts */}
      {summary.allowance_alerts?.length > 0 && (
        <div className="rounded-2xl border border-amber-200 bg-amber-50 dark:border-amber-900/50 dark:bg-amber-950/30 p-4 flex items-start gap-3">
          <AlertTriangle className="h-5 w-5 text-amber-600 shrink-0 mt-0.5" />
          <div className="space-y-1 text-sm text-amber-800 dark:text-amber-200">
            {summary.allowance_alerts.map((a: string) => <div key={a}>{a}</div>)}
          </div>
        </div>
      )}

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {kpiCards.map(({ label, value, sub, icon: Icon, accent }) => (
          <div key={label} className="card p-5">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">{label}</span>
              <div className={`rounded-xl p-2 ${accent}`}><Icon className="h-4 w-4" /></div>
            </div>
            <div className="mt-3 text-xl font-bold text-slate-900 dark:text-white">{value}</div>
            {sub && <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">{sub}</p>}
          </div>
        ))}
      </div>

      {/* Utilization & Savings Progress */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div className="card p-5">
          <div className="flex items-center justify-between mb-2">
            <span className="text-sm font-semibold text-slate-900 dark:text-white">Budget Utilisation</span>
            <span className="text-xs font-semibold text-slate-600 dark:text-slate-300">
              {summary.monthly_budget > 0 ? `${summary.budget_utilization_percent.toFixed(1)}%` : 'No budget set'}
            </span>
          </div>
          <div className="h-3 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
            <div
              className={`h-full rounded-full transition-all ${
                budgetPct >= 100 ? 'bg-rose-500' : budgetPct >= 90 ? 'bg-amber-500' : 'bg-brand-500'
              }`}
              style={{ width: `${budgetPct}%` }}
            />
          </div>
          <div className="mt-2 flex justify-between text-xs text-slate-500">
            <span>Spent: {formatCurrency(summary.monthly_expenses, currency)}</span>
            <Link to="/budgets" className="text-brand-600 font-medium hover:underline">Manage budget →</Link>
          </div>
        </div>

        <div className="card p-5">
          <div className="flex items-center justify-between mb-2">
            <span className="text-sm font-semibold text-slate-900 dark:text-white">Savings Goals Progress</span>
            <span className="text-xs font-semibold text-emerald-600">
              {summary.savings_goals_target > 0 ? `${savingsPct.toFixed(1)}%` : 'No goals yet'}
            </span>
          </div>
          <div className="h-3 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
            <div className="h-full rounded-full bg-emerald-500 transition-all" style={{ width: `${savingsPct}%` }} />
          </div>
          <div className="mt-2 flex justify-between text-xs text-slate-500">
            <span>Saved: {formatCurrency(summary.savings_goals_saved, currency)} / {formatCurrency(summary.savings_goals_target, currency)}</span>
            <Link to="/savings" className="text-brand-600 font-medium hover:underline">View goals →</Link>
          </div>
        </div>
      </div>

      {/* Empty state if no transactions */}
      {!summary.has_any_transactions ? (
        <EmptyState
          icon={<Wallet className="h-6 w-6" />}
          title="No transactions recorded yet"
          description="Add your first income or expense, or import a bank statement CSV to populate your charts and insights."
          action={
            <>
              <button onClick={() => setShowAddTx(true)} className="btn-primary">
                <Plus className="h-4 w-4" /> Add Transaction
              </button>
              <button onClick={() => setShowImport(true)} className="btn-secondary">
                <UploadCloud className="h-4 w-4" /> Import Statement
              </button>
            </>
          }
        />
      ) : (
        <>
          {/* Charts Row 1 */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <div className="card p-5 lg:col-span-2">
              <h3 className="text-sm font-semibold text-slate-900 dark:text-white mb-4">Income vs Expenses (Last 6 Months)</h3>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={trends?.monthly || []}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="label" tick={{ fontSize: 12 }} />
                    <YAxis tick={{ fontSize: 12 }} />
                    <Tooltip formatter={(v: any) => formatCurrency(v, currency)} />
                    <Bar dataKey="income" name="Income" fill="#10b981" radius={[6, 6, 0, 0]} />
                    <Bar dataKey="expenses" name="Expenses" fill="#4f46e5" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="card p-5">
              <h3 className="text-sm font-semibold text-slate-900 dark:text-white mb-4">Expense Category Breakdown</h3>
              {categories.length === 0 ? (
                <p className="text-sm text-slate-500 py-16 text-center">No expenses in this period.</p>
              ) : (
                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie data={categories} dataKey="amount" nameKey="category" innerRadius={50} outerRadius={80} paddingAngle={2}>
                        {categories.map((_, idx) => (
                          <Cell key={idx} fill={CHART_COLORS[idx % CHART_COLORS.length]} />
                        ))}
                      </Pie>
                      <Tooltip formatter={(v: any) => formatCurrency(v, currency)} />
                    </PieChart>
                  </ResponsiveContainer>
                </div>
              )}
              <div className="space-y-1.5 mt-2">
                {categories.slice(0, 4).map((c, idx) => (
                  <div key={c.category} className="flex items-center justify-between text-xs">
                    <span className="flex items-center gap-2 text-slate-600 dark:text-slate-300">
                      <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: CHART_COLORS[idx % CHART_COLORS.length] }} />
                      {c.category}
                    </span>
                    <span className="font-semibold">{c.percentage}%</span>
                  </div>
                ))}
              </div>
            </div>
          </div>

          {/* Weekly trend + AI Insights */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <div className="card p-5 lg:col-span-2">
              <h3 className="text-sm font-semibold text-slate-900 dark:text-white mb-4">Weekly Spending Trend (Last 7 Days)</h3>
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={trends?.weekly || []}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="label" tick={{ fontSize: 12 }} />
                    <YAxis tick={{ fontSize: 12 }} />
                    <Tooltip formatter={(v: any) => formatCurrency(v, currency)} />
                    <Line type="monotone" dataKey="expenses" name="Expenses" stroke="#4f46e5" strokeWidth={2.5} dot={{ r: 4 }} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="card p-5 flex flex-col">
              <div className="flex items-center justify-between mb-3">
                <h3 className="text-sm font-semibold text-slate-900 dark:text-white flex items-center gap-1.5">
                  <Sparkles className="h-4 w-4 text-brand-500" />
                  Financial Insights
                </h3>
                <Badge variant={insightsData?.llm_configured ? 'success' : 'info'}>
                  {insightsData?.llm_configured ? 'AI Ready' : 'Rule-Based'}
                </Badge>
              </div>
              <div className="space-y-3 flex-1">
                {(insightsData?.insights || []).map((ins: any, i: number) => (
                  <div key={i} className="rounded-xl bg-slate-50 dark:bg-slate-800/60 p-3 text-xs">
                    <p className="font-semibold text-slate-900 dark:text-white">{ins.title}</p>
                    <p className="text-slate-600 dark:text-slate-300 mt-0.5">{ins.message}</p>
                  </div>
                ))}
              </div>
              <Link to="/ai-assistant" className="mt-4 inline-flex items-center gap-1 text-xs font-semibold text-brand-600 hover:underline">
                Ask AI Assistant <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </div>
          </div>
        </>
      )}

      {/* Bottom section: Recent Transactions + Upcoming Bills */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="card p-5 lg:col-span-2">
          <div className="flex items-center justify-between mb-4">
            <h3 className="text-sm font-semibold text-slate-900 dark:text-white">Recent Transactions</h3>
            <Link to="/transactions" className="text-xs font-semibold text-brand-600 hover:underline">View all →</Link>
          </div>
          {!recent?.items?.length ? (
            <p className="text-sm text-slate-500 py-8 text-center">No recent transactions.</p>
          ) : (
            <div className="divide-y divide-slate-100 dark:divide-slate-800">
              {recent.items.map((tx) => (
                <div key={tx.id} className="flex items-center justify-between py-3 gap-3">
                  <div className="min-w-0">
                    <p className="text-sm font-medium text-slate-900 dark:text-white truncate">{tx.description}</p>
                    <p className="text-xs text-slate-500">
                      {formatDate(tx.transaction_date)} • {tx.category_name || formatLabel(tx.transaction_type)} • {formatLabel(tx.payment_method)}
                    </p>
                  </div>
                  <span
                    className={`text-sm font-semibold whitespace-nowrap ${
                      tx.transaction_type === 'income' || tx.transaction_type === 'refund'
                        ? 'text-emerald-600'
                        : tx.transaction_type === 'expense'
                        ? 'text-slate-900 dark:text-white'
                        : 'text-indigo-600'
                    }`}
                  >
                    {tx.transaction_type === 'income' || tx.transaction_type === 'refund' ? '+' : tx.transaction_type === 'expense' ? '-' : ''}
                    {formatCurrency(tx.amount, tx.currency)}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="card p-5">
          <div className="flex items-center justify-between mb-4">
            <h3 className="text-sm font-semibold text-slate-900 dark:text-white flex items-center gap-1.5">
              <CreditCard className="h-4 w-4 text-slate-500" />
              Upcoming Bills & EMIs
            </h3>
            <Link to="/recurring" className="text-xs font-semibold text-brand-600 hover:underline">Manage</Link>
          </div>
          {upcoming.length === 0 ? (
            <p className="text-sm text-slate-500 py-8 text-center">No upcoming payments in the next 30 days.</p>
          ) : (
            <div className="space-y-3">
              {upcoming.slice(0, 6).map((u) => (
                <div key={u.id} className="flex items-center justify-between rounded-xl bg-slate-50 dark:bg-slate-800/50 p-3">
                  <div className="min-w-0">
                    <p className="text-sm font-medium truncate text-slate-900 dark:text-white">{u.title}</p>
                    <p className="text-xs text-slate-500">Due {formatDate(u.due_date)} ({u.days_until_due}d)</p>
                  </div>
                  <span className="text-sm font-semibold whitespace-nowrap">{formatCurrency(u.amount, currency)}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      <TransactionFormModal open={showAddTx} onClose={() => setShowAddTx(false)} />
      <StatementImportModal open={showImport} onClose={() => setShowImport(false)} />
    </div>
  );
};
