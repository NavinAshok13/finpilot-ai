import React, { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Save, Download, Trash2, Smartphone, CheckCircle2 } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { apiDownloadCsv, apiFetch } from '../lib/api';
import { useAuth } from '../lib/auth';
import { Badge, ConfirmDialog, ErrorBanner } from '../components/ui';

export const SettingsPage: React.FC = () => {
  const { user, refreshUser, logout } = useAuth();
  const qc = useQueryClient();
  const navigate = useNavigate();

  const { data: syncStatus } = useQuery({
    queryKey: ['mobile', 'sync-status'],
    queryFn: () => apiFetch('/mobile/sync-status'),
  });

  const [profile, setProfile] = useState({
    full_name: user?.full_name || '',
    preferred_currency: user?.preferred_currency || 'INR',
    financial_month_start: String(user?.financial_month_start || 1),
    preferred_tracking_method: user?.preferred_tracking_method || 'manual',
    timezone: user?.timezone || 'Asia/Kolkata',
  });
  const [carryForward, setCarryForward] = useState(true);
  const [weekendMult, setWeekendMult] = useState('1.0');
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);

  useEffect(() => {
    if (user) {
      setProfile({
        full_name: user.full_name,
        preferred_currency: user.preferred_currency,
        financial_month_start: String(user.financial_month_start),
        preferred_tracking_method: user.preferred_tracking_method,
        timezone: user.timezone,
      });
      const ds = user.preferences?.daily_budget_settings || {};
      setCarryForward(ds.carry_forward !== false);
      setWeekendMult(String(ds.weekend_allowance_multiplier ?? 1.0));
    }
  }, [user]);

  const saveMut = useMutation({
    mutationFn: async () => {
      await apiFetch('/auth/me', {
        method: 'PUT',
        body: JSON.stringify({
          full_name: profile.full_name,
          preferred_currency: profile.preferred_currency,
          financial_month_start: parseInt(profile.financial_month_start, 10) || 1,
          preferred_tracking_method: profile.preferred_tracking_method,
          timezone: profile.timezone,
        }),
      });
      await apiFetch('/auth/preferences', {
        method: 'PUT',
        body: JSON.stringify({
          daily_budget_settings: {
            carry_forward: carryForward,
            weekend_allowance_multiplier: parseFloat(weekendMult) || 1.0,
          },
        }),
      });
    },
    onSuccess: async () => {
      await refreshUser();
      qc.invalidateQueries({ queryKey: ['budgets'] });
      setMsg('Settings saved successfully.');
      setError(null);
      setTimeout(() => setMsg(null), 3000);
    },
    onError: (err: Error) => setError(err.message),
  });

  const revokeMut = useMutation({
    mutationFn: (device_id: string) =>
      apiFetch('/mobile/device/revoke', { method: 'POST', body: JSON.stringify({ device_id }) }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['mobile'] }),
  });

  const deleteAccountMut = useMutation({
    mutationFn: () => apiFetch('/auth/account', { method: 'DELETE' }),
    onSuccess: async () => {
      await logout();
      navigate('/');
    },
  });

  return (
    <div className="space-y-6 max-w-3xl">
      <div>
        <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Settings & Privacy</h1>
        <p className="text-sm text-slate-500">Manage profile preferences, SMS companion status, data export, and account deletion.</p>
      </div>

      <ErrorBanner message={error} />
      {msg && <div className="flex items-center gap-2 rounded-xl bg-emerald-50 px-4 py-3 text-sm text-emerald-700"><CheckCircle2 className="h-4 w-4" />{msg}</div>}

      <form onSubmit={(e) => { e.preventDefault(); saveMut.mutate(); }} className="card p-6 space-y-4">
        <h3 className="text-base font-semibold">Profile & Financial Month</h3>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div><label className="label">Full Name</label><input className="input" value={profile.full_name} onChange={(e) => setProfile({ ...profile, full_name: e.target.value })} /></div>
          <div>
            <label className="label">Preferred Currency</label>
            <select className="input" value={profile.preferred_currency} onChange={(e) => setProfile({ ...profile, preferred_currency: e.target.value })}>
              <option value="INR">INR (₹)</option>
              <option value="USD">USD ($)</option>
              <option value="EUR">EUR (€)</option>
              <option value="GBP">GBP (£)</option>
            </select>
          </div>
          <div><label className="label">Financial Month Start Day</label><input type="number" min="1" max="28" className="input" value={profile.financial_month_start} onChange={(e) => setProfile({ ...profile, financial_month_start: e.target.value })} /></div>
          <div><label className="label">Timezone</label><input className="input" value={profile.timezone} onChange={(e) => setProfile({ ...profile, timezone: e.target.value })} /></div>
          <div className="sm:col-span-2">
            <label className="label">Preferred Tracking Method</label>
            <select className="input" value={profile.preferred_tracking_method} onChange={(e) => setProfile({ ...profile, preferred_tracking_method: e.target.value })}>
              <option value="manual">Manual entry + Statement upload</option>
              <option value="statement">Weekly statement upload</option>
              <option value="android_sms">Android companion SMS detection (optional)</option>
            </select>
          </div>
        </div>

        <div className="pt-4 border-t border-slate-200 dark:border-slate-800 space-y-3">
          <h4 className="text-sm font-semibold">Daily Spending Allowance Rules</h4>
          <label className="flex items-center gap-2 text-sm cursor-pointer">
            <input type="checkbox" checked={carryForward} onChange={(e) => setCarryForward(e.target.checked)} />
            Carry forward unused daily allowance within the month
          </label>
          <div className="max-w-xs">
            <label className="label">Weekend Allowance Multiplier</label>
            <input type="number" step="0.1" min="0.5" max="3" className="input" value={weekendMult} onChange={(e) => setWeekendMult(e.target.value)} />
          </div>
        </div>

        <div className="flex justify-end pt-2">
          <button type="submit" disabled={saveMut.isPending} className="btn-primary"><Save className="h-4 w-4" /> Save Preferences</button>
        </div>
      </form>

      {/* SMS Companion Status */}
      <div className="card p-6 space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="text-base font-semibold flex items-center gap-2"><Smartphone className="h-4 w-4 text-brand-500" /> Android SMS Companion</h3>
          <Badge variant={syncStatus?.sms_tracking_enabled ? 'success' : 'default'}>
            {syncStatus?.sms_tracking_enabled ? 'Enabled' : 'Disabled'}
          </Badge>
        </div>
        <p className="text-xs text-slate-500 leading-relaxed">
          SMS detection is completely optional and works only in the native Kotlin Android companion app with explicit user permission. Web browsers cannot read bank SMS messages. OTPs, verification codes, and personal conversations are strictly excluded.
        </p>
        {syncStatus?.devices?.length > 0 && (
          <div className="space-y-2 pt-2">
            {syncStatus.devices.map((d: any) => (
              <div key={d.id} className="flex items-center justify-between rounded-xl bg-slate-50 dark:bg-slate-800/50 p-3 text-xs">
                <div>
                  <span className="font-semibold">{d.device_name}</span> ({d.platform}) — {d.is_active ? 'Active' : 'Revoked'}
                </div>
                {d.is_active && (
                  <button onClick={() => revokeMut.mutate(d.id)} className="text-rose-600 font-semibold hover:underline">Revoke</button>
                )}
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Data Export & Deletion */}
      <div className="card p-6 space-y-4">
        <h3 className="text-base font-semibold">Data Portability & Account Deletion</h3>
        <div className="flex flex-wrap gap-3">
          <button onClick={() => apiDownloadCsv('/reports/export', 'finpilot_full_export.csv')} className="btn-secondary">
            <Download className="h-4 w-4" /> Export All Transactions (CSV)
          </button>
          <button onClick={() => setConfirmDelete(true)} className="btn-danger">
            <Trash2 className="h-4 w-4" /> Delete Account Permanently
          </button>
        </div>
      </div>

      <ConfirmDialog
        open={confirmDelete}
        title="Delete Account Permanently"
        description="This will permanently delete your profile, accounts, transactions, budgets, goals, debts, and investments. This action cannot be undone."
        confirmLabel="Yes, delete everything"
        loading={deleteAccountMut.isPending}
        onConfirm={() => deleteAccountMut.mutate()}
        onCancel={() => setConfirmDelete(false)}
      />
    </div>
  );
};
