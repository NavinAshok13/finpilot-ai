import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { UploadCloud, CheckCircle2, AlertTriangle, Loader2 } from 'lucide-react';
import { apiFetch } from '../lib/api';
import { Account, Category, ImportPreviewResponse, ImportPreviewRow } from '../lib/types';
import { formatCurrency } from '../lib/format';
import { Badge, ErrorBanner, Modal } from './ui';

export const StatementImportModal: React.FC<{
  open: boolean;
  onClose: () => void;
}> = ({ open, onClose }) => {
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

  const [accountId, setAccountId] = useState('');
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<ImportPreviewResponse | null>(null);
  const [rows, setRows] = useState<ImportPreviewRow[]>([]);
  const [mapping, setMapping] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const [doneMsg, setDoneMsg] = useState<string | null>(null);

  const selectedAccount = accountId || accounts[0]?.id || '';

  const previewMutation = useMutation({
    mutationFn: async (customMapping?: Record<string, string>) => {
      if (!file) throw new Error('Please choose a CSV or PDF bank statement file.');
      if (!selectedAccount) throw new Error('Please select a financial account first.');
      const fd = new FormData();
      fd.append('account_id', selectedAccount);
      fd.append('file', file);
      if (customMapping) {
        fd.append('column_mapping', JSON.stringify(customMapping));
      }
      return apiFetch<ImportPreviewResponse>('/transactions/import/preview', {
        method: 'POST',
        body: fd,
      });
    },
    onSuccess: (data) => {
      setError(null);
      setPreview(data);
      setRows(data.rows);
      const initMap: Record<string, string> = {};
      Object.entries(data.suggested_mapping || {}).forEach(([k, v]) => {
        if (v) initMap[k] = v;
      });
      setMapping(initMap);
    },
    onError: (err: Error) => setError(err.message),
  });

  const confirmMutation = useMutation({
    mutationFn: async () => {
      if (!preview) throw new Error('No preview to import.');
      const payload = {
        account_id: selectedAccount,
        file_name: preview.file_name,
        file_type: preview.file_type,
        rows: rows
          .filter((r) => r.is_valid && r.transaction_date && r.amount && parseFloat(r.amount) > 0)
          .map((r) => ({
            row_index: r.row_index,
            transaction_date: r.transaction_date,
            description: r.description,
            merchant: r.merchant,
            amount: parseFloat(r.amount || '0'),
            transaction_type: r.transaction_type,
            payment_method: r.payment_method,
            category_id: r.category_id,
            transaction_reference: r.transaction_reference,
            include: r.include,
          })),
      };
      return apiFetch('/transactions/import/confirm', {
        method: 'POST',
        body: JSON.stringify(payload),
      });
    },
    onSuccess: (res: any) => {
      qc.invalidateQueries({ queryKey: ['transactions'] });
      qc.invalidateQueries({ queryKey: ['accounts'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
      qc.invalidateQueries({ queryKey: ['notifications'] });
      setDoneMsg(`Imported ${res.imported_rows} transaction(s), skipped ${res.skipped_rows}, failed ${res.failed_rows}.`);
    },
    onError: (err: Error) => setError(err.message),
  });

  const resetAndClose = () => {
    setFile(null);
    setPreview(null);
    setRows([]);
    setError(null);
    setDoneMsg(null);
    onClose();
  };

  const toggleRow = (idx: number) => {
    setRows((prev) => prev.map((r) => (r.row_index === idx ? { ...r, include: !r.include } : r)));
  };

  const updateRowField = (idx: number, field: keyof ImportPreviewRow, val: any) => {
    setRows((prev) => prev.map((r) => (r.row_index === idx ? { ...r, [field]: val } : r)));
  };

  return (
    <Modal open={open} onClose={resetAndClose} title="Import Bank Statement (CSV / PDF)" maxWidth="max-w-5xl">
      <div className="space-y-5">
        <ErrorBanner message={error} />

        {doneMsg ? (
          <div className="rounded-2xl bg-emerald-50 dark:bg-emerald-950/40 p-6 text-center space-y-3">
            <CheckCircle2 className="h-10 w-10 text-emerald-600 mx-auto" />
            <h4 className="text-base font-semibold text-emerald-900 dark:text-emerald-200">Import Completed</h4>
            <p className="text-sm text-emerald-700 dark:text-emerald-300">{doneMsg}</p>
            <button onClick={resetAndClose} className="btn-primary mt-2">Done</button>
          </div>
        ) : !preview ? (
          <div className="space-y-4">
            <div>
              <label className="label">Target Account</label>
              <select className="input" value={selectedAccount} onChange={(e) => setAccountId(e.target.value)}>
                {accounts.length === 0 && <option value="">No accounts created yet</option>}
                {accounts.map((a) => (
                  <option key={a.id} value={a.id}>{a.account_name} ({formatCurrency(a.current_balance, a.currency)})</option>
                ))}
              </select>
            </div>

            <label className="flex flex-col items-center justify-center rounded-2xl border-2 border-dashed border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-800/40 p-10 cursor-pointer hover:border-brand-500 transition">
              <UploadCloud className="h-10 w-10 text-brand-500 mb-3" />
              <span className="text-sm font-semibold text-slate-800 dark:text-slate-100">
                {file ? file.name : 'Choose a CSV (recommended) or text-based PDF statement'}
              </span>
              <span className="mt-1 text-xs text-slate-500">Max 10 MB • Parsed in memory, raw file is never retained</span>
              <input
                type="file"
                accept=".csv,.pdf"
                className="hidden"
                onChange={(e) => setFile(e.target.files?.[0] || null)}
              />
            </label>

            <div className="flex justify-end gap-3">
              <button onClick={resetAndClose} className="btn-secondary">Cancel</button>
              <button
                onClick={() => previewMutation.mutate(undefined)}
                disabled={!file || !selectedAccount || previewMutation.isPending}
                className="btn-primary"
              >
                {previewMutation.isPending && <Loader2 className="h-4 w-4 animate-spin" />}
                Preview Transactions
              </button>
            </div>
          </div>
        ) : (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center gap-2 text-sm">
              <Badge variant="info">{preview.file_type.toUpperCase()}</Badge>
              <span className="font-medium">{preview.file_name}</span>
              <Badge variant="success">{preview.valid_rows} valid</Badge>
              {preview.duplicate_rows > 0 && <Badge variant="warning">{preview.duplicate_rows} possible duplicate(s)</Badge>}
              {preview.invalid_rows > 0 && <Badge variant="danger">{preview.invalid_rows} invalid</Badge>}
            </div>

            {preview.warning && (
              <div className="flex items-start gap-2 rounded-xl bg-amber-50 dark:bg-amber-950/40 px-4 py-3 text-xs text-amber-800 dark:text-amber-200">
                <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
                <span>{preview.warning}</span>
              </div>
            )}

            {preview.file_type === 'csv' && preview.headers.length > 0 && (
              <div className="rounded-xl border border-slate-200 dark:border-slate-800 p-3 bg-slate-50 dark:bg-slate-800/40">
                <div className="flex items-center justify-between mb-2">
                  <span className="text-xs font-semibold uppercase text-slate-600 dark:text-slate-400">CSV Column Mapping</span>
                  <button
                    onClick={() => previewMutation.mutate(mapping)}
                    className="text-xs font-semibold text-brand-600 hover:underline"
                  >
                    Re-parse with mapping
                  </button>
                </div>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                  {['date', 'description', 'debit', 'credit', 'amount', 'reference'].map((field) => (
                    <div key={field}>
                      <label className="text-[11px] font-medium capitalize text-slate-500">{field}</label>
                      <select
                        className="input py-1.5 text-xs"
                        value={mapping[field] || ''}
                        onChange={(e) => setMapping({ ...mapping, [field]: e.target.value })}
                      >
                        <option value="">—</option>
                        {preview.headers.map((h) => (
                          <option key={h} value={h}>{h}</option>
                        ))}
                      </select>
                    </div>
                  ))}
                </div>
              </div>
            )}

            <div className="overflow-x-auto rounded-xl border border-slate-200 dark:border-slate-800 max-h-96">
              <table className="w-full text-xs text-left">
                <thead className="bg-slate-50 dark:bg-slate-800 sticky top-0 text-slate-600 dark:text-slate-300">
                  <tr>
                    <th className="p-2.5">Import</th>
                    <th className="p-2.5">Date</th>
                    <th className="p-2.5">Description</th>
                    <th className="p-2.5">Type</th>
                    <th className="p-2.5">Category</th>
                    <th className="p-2.5 text-right">Amount</th>
                    <th className="p-2.5">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {rows.map((r) => (
                    <tr key={r.row_index} className={!r.is_valid ? 'bg-rose-50/40 dark:bg-rose-950/20' : r.is_duplicate ? 'bg-amber-50/40 dark:bg-amber-950/20' : ''}>
                      <td className="p-2.5">
                        <input
                          type="checkbox"
                          disabled={!r.is_valid}
                          checked={r.include}
                          onChange={() => toggleRow(r.row_index)}
                        />
                      </td>
                      <td className="p-2.5 whitespace-nowrap">{r.transaction_date || '—'}</td>
                      <td className="p-2.5 min-w-[200px]">
                        <input
                          className="input py-1 text-xs"
                          value={r.description}
                          onChange={(e) => updateRowField(r.row_index, 'description', e.target.value)}
                        />
                      </td>
                      <td className="p-2.5">
                        <select
                          className="input py-1 text-xs"
                          value={r.transaction_type}
                          onChange={(e) => updateRowField(r.row_index, 'transaction_type', e.target.value)}
                        >
                          <option value="expense">Expense</option>
                          <option value="income">Income</option>
                          <option value="transfer">Transfer</option>
                          <option value="cash_withdrawal">Cash Wdl</option>
                          <option value="refund">Refund</option>
                        </select>
                      </td>
                      <td className="p-2.5">
                        <select
                          className="input py-1 text-xs"
                          value={r.category_id || ''}
                          onChange={(e) => updateRowField(r.row_index, 'category_id', e.target.value || null)}
                        >
                          <option value="">Auto</option>
                          {categories.map((c) => (
                            <option key={c.id} value={c.id}>{c.category_name}</option>
                          ))}
                        </select>
                      </td>
                      <td className="p-2.5 text-right font-medium whitespace-nowrap">
                        {r.amount ? formatCurrency(r.amount) : '—'}
                      </td>
                      <td className="p-2.5">
                        {!r.is_valid ? (
                          <Badge variant="danger">{r.errors[0] || 'Invalid'}</Badge>
                        ) : r.is_duplicate ? (
                          <span title={r.duplicate_reason || 'Possible duplicate'}><Badge variant="warning">Duplicate?</Badge></span>
                        ) : (
                          <Badge variant="success">Ready</Badge>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="flex items-center justify-between pt-2">
              <button onClick={() => setPreview(null)} className="btn-secondary">Back</button>
              <button
                onClick={() => confirmMutation.mutate()}
                disabled={confirmMutation.isPending || rows.filter((r) => r.include && r.is_valid).length === 0}
                className="btn-primary"
              >
                {confirmMutation.isPending && <Loader2 className="h-4 w-4 animate-spin" />}
                Confirm Import ({rows.filter((r) => r.include && r.is_valid).length} rows)
              </button>
            </div>
          </div>
        )}
      </div>
    </Modal>
  );
};
