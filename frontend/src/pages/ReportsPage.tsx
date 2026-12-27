import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { ResponsiveContainer, BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid } from 'recharts';
import { Download } from 'lucide-react';
import { apiDownloadCsv, apiFetch } from '../lib/api';
import { currentMonthISO, formatCurrency, formatLabel } from '../lib/format';
import { PageLoader } from '../components/ui';

export const ReportsPage: React.FC = () => {
  const [reportType, setReportType] = useState<'weekly' | 'monthly' | 'yearly'>('monthly');
  const [month, setMonth] = useState(currentMonthISO());
  const [year, setYear] = useState(String(new Date().getFullYear()));

  const path =
    reportType === 'weekly'
      ? '/reports/weekly'
      : reportType === 'yearly'
      ? `/reports/yearly?year=${year}`
      : `/reports/monthly?month=${month}`;

  const { data: report, isLoading } = useQuery({
    queryKey: ['reports', path],
    queryFn: () => apiFetch(path),
  });

  if (isLoading || !report) return <PageLoader label="Building report..." />;

  const s = report.summary;

  return (
    <div className="space-y-6">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Reports & Analytics</h1>
          <p className="text-sm text-slate-500">
            {report.start_date} to {report.end_date} • Transfers, ATM withdrawals, and savings allocations are excluded from expenses.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <select className="input w-auto py-2" value={reportType} onChange={(e) => setReportType(e.target.value as any)}>
            <option value="weekly">Weekly Report</option>
            <option value="monthly">Monthly Report</option>
            <option value="yearly">Yearly Report</option>
          </select>
          {reportType === 'monthly' && <input type="month" className="input w-auto py-2" value={month} onChange={(e) => setMonth(e.target.value)} />}
          {reportType === 'yearly' && <input type="number" className="input w-24 py-2" value={year} onChange={(e) => setYear(e.target.value)} />}
          <button
            onClick={() => apiDownloadCsv(`/reports/export?start_date=${report.start_date}&end_date=${report.end_date}`, `finpilot_${reportType}_report.csv`)}
            className="btn-primary py-2"
          >
            <Download className="h-4 w-4" /> Export CSV
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="card p-5"><span className="text-xs font-semibold uppercase text-slate-500">Income</span><p className="mt-2 text-2xl font-bold text-emerald-600">{formatCurrency(s.income)}</p></div>
        <div className="card p-5"><span className="text-xs font-semibold uppercase text-slate-500">Net Expenses</span><p className="mt-2 text-2xl font-bold text-rose-600">{formatCurrency(s.expenses)}</p></div>
        <div className="card p-5"><span className="text-xs font-semibold uppercase text-slate-500">Net Cash Flow</span><p className="mt-2 text-2xl font-bold">{formatCurrency(s.net_cash_flow)}</p></div>
        <div className="card p-5"><span className="text-xs font-semibold uppercase text-slate-500">Active Recurring / mo</span><p className="mt-2 text-2xl font-bold text-brand-600">{formatCurrency(report.active_recurring_total)}</p></div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="card p-5">
          <h3 className="text-sm font-semibold mb-4">Category-wise Spending</h3>
          {report.category_breakdown.length === 0 ? (
            <p className="text-sm text-slate-500 py-10 text-center">No expenses in this period.</p>
          ) : (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={report.category_breakdown} layout="vertical">
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis type="number" tick={{ fontSize: 11 }} />
                  <YAxis dataKey="category" type="category" width={120} tick={{ fontSize: 11 }} />
                  <Tooltip formatter={(v: any) => formatCurrency(v)} />
                  <Bar dataKey="amount" fill="#4f46e5" radius={[0, 6, 6, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="card p-5">
          <h3 className="text-sm font-semibold mb-4">Payment Method Breakdown</h3>
          {report.payment_method_breakdown.length === 0 ? (
            <p className="text-sm text-slate-500 py-10 text-center">No expenses in this period.</p>
          ) : (
            <div className="space-y-3">
              {report.payment_method_breakdown.map((pm: any) => (
                <div key={pm.payment_method} className="flex items-center justify-between text-sm rounded-xl bg-slate-50 dark:bg-slate-800/50 px-4 py-3">
                  <span className="font-medium">{formatLabel(pm.payment_method)}</span>
                  <span className="font-semibold">{formatCurrency(pm.amount)}</span>
                </div>
              ))}
            </div>
          )}
          <div className="mt-4 pt-4 border-t border-slate-100 dark:border-slate-800 text-xs text-slate-500 space-y-1">
            <div className="flex justify-between"><span>Transfers excluded from expenses</span><span>{formatCurrency(s.transfers)}</span></div>
            <div className="flex justify-between"><span>ATM withdrawals excluded</span><span>{formatCurrency(s.cash_withdrawals)}</span></div>
            <div className="flex justify-between"><span>Savings contributions excluded</span><span>{formatCurrency(s.savings_contributions)}</span></div>
          </div>
        </div>
      </div>
    </div>
  );
};
