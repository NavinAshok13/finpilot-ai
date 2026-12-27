import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Loader2, ShieldCheck } from 'lucide-react';
import { useAuth } from '../lib/auth';
import { apiFetch } from '../lib/api';
import { ErrorBanner } from '../components/ui';

export const OnboardingPage: React.FC = () => {
  const { user, refreshUser } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({
    full_name: user?.full_name || '',
    preferred_currency: user?.preferred_currency || 'INR',
    monthly_income_estimate: '',
    income_frequency: 'monthly',
    salary_payment_day: '1',
    financial_month_start: '1',
    preferred_tracking_method: 'manual',
    create_default_accounts: true,
    bank_opening_balance: '',
    cash_opening_balance: '',
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const finishOnboarding = async (skip: boolean) => {
    setBusy(true);
    setError(null);
    try {
      await apiFetch('/auth/me', {
        method: 'PUT',
        body: JSON.stringify({
          full_name: form.full_name || user?.full_name,
          preferred_currency: form.preferred_currency,
          monthly_income_estimate: !skip && form.monthly_income_estimate ? parseFloat(form.monthly_income_estimate) : 0,
          income_frequency: form.income_frequency,
          salary_payment_day: form.salary_payment_day ? parseInt(form.salary_payment_day, 10) : null,
          financial_month_start: parseInt(form.financial_month_start, 10) || 1,
          preferred_tracking_method: form.preferred_tracking_method,
          onboarding_completed: true,
        }),
      });
      if (!skip && form.create_default_accounts) {
        if (form.bank_opening_balance !== '') {
          await apiFetch('/accounts', {
            method: 'POST',
            body: JSON.stringify({
              account_name: 'Primary Bank Account',
              account_type: 'bank',
              currency: form.preferred_currency,
              opening_balance: parseFloat(form.bank_opening_balance) || 0,
            }),
          });
        }
        if (form.cash_opening_balance !== '') {
          await apiFetch('/accounts', {
            method: 'POST',
            body: JSON.stringify({
              account_name: 'Cash Wallet',
              account_type: 'cash',
              currency: form.preferred_currency,
              opening_balance: parseFloat(form.cash_opening_balance) || 0,
            }),
          });
        }
      }
      await refreshUser();
      navigate('/dashboard');
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-slate-50 dark:bg-slate-950 p-4">
      <div className="w-full max-w-2xl card p-8 space-y-6">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-brand-500 text-white">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-xl font-bold text-slate-900 dark:text-white">Personalize FinPilot AI</h1>
            <p className="text-sm text-slate-500">All fields are optional — you can update them anytime in Settings.</p>
          </div>
        </div>

        <ErrorBanner message={error} />

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label className="label">Full Name</label>
            <input className="input" value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} />
          </div>
          <div>
            <label className="label">Preferred Currency</label>
            <select className="input" value={form.preferred_currency} onChange={(e) => setForm({ ...form, preferred_currency: e.target.value })}>
              <option value="INR">INR (₹)</option>
              <option value="USD">USD ($)</option>
              <option value="EUR">EUR (€)</option>
              <option value="GBP">GBP (£)</option>
            </select>
          </div>
          <div>
            <label className="label">Monthly Income Estimate</label>
            <input type="number" min="0" className="input" placeholder="e.g. 55000" value={form.monthly_income_estimate} onChange={(e) => setForm({ ...form, monthly_income_estimate: e.target.value })} />
          </div>
          <div>
            <label className="label">Income Frequency</label>
            <select className="input" value={form.income_frequency} onChange={(e) => setForm({ ...form, income_frequency: e.target.value })}>
              <option value="monthly">Monthly</option>
              <option value="weekly">Weekly</option>
              <option value="irregular">Irregular / Freelance</option>
            </select>
          </div>
          <div>
            <label className="label">Salary Payment Date (1-31)</label>
            <input type="number" min="1" max="31" className="input" value={form.salary_payment_day} onChange={(e) => setForm({ ...form, salary_payment_day: e.target.value })} />
          </div>
          <div>
            <label className="label">Financial Month Start Day</label>
            <input type="number" min="1" max="28" className="input" value={form.financial_month_start} onChange={(e) => setForm({ ...form, financial_month_start: e.target.value })} />
          </div>
          <div className="sm:col-span-2">
            <label className="label">Preferred Transaction Tracking Method</label>
            <select className="input" value={form.preferred_tracking_method} onChange={(e) => setForm({ ...form, preferred_tracking_method: e.target.value })}>
              <option value="manual">Manual entry + CSV statement uploads</option>
              <option value="statement">Primarily weekly bank statement uploads</option>
              <option value="android_sms">Android companion SMS detection (optional)</option>
            </select>
          </div>
          <div>
            <label className="label">Starting Bank Balance (optional)</label>
            <input type="number" step="0.01" className="input" placeholder="Leave blank to add later" value={form.bank_opening_balance} onChange={(e) => setForm({ ...form, bank_opening_balance: e.target.value })} />
          </div>
          <div>
            <label className="label">Cash in Hand (optional)</label>
            <input type="number" step="0.01" className="input" placeholder="e.g. 2000" value={form.cash_opening_balance} onChange={(e) => setForm({ ...form, cash_opening_balance: e.target.value })} />
          </div>
        </div>

        <div className="flex items-center justify-between pt-4 border-t border-slate-200 dark:border-slate-800">
          <button onClick={() => finishOnboarding(true)} disabled={busy} className="btn-secondary">
            Skip for now
          </button>
          <button onClick={() => finishOnboarding(false)} disabled={busy} className="btn-primary">
            {busy && <Loader2 className="h-4 w-4 animate-spin" />}
            Save & Go to Dashboard
          </button>
        </div>
      </div>
    </div>
  );
};
