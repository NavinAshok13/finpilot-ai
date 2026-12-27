import React from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Bell, CheckCheck } from 'lucide-react';
import { apiFetch } from '../lib/api';
import { NotificationItem } from '../lib/types';
import { formatDate } from '../lib/format';
import { Badge, EmptyState, PageLoader } from '../components/ui';

export const NotificationsPage: React.FC = () => {
  const qc = useQueryClient();
  const { data: items = [], isLoading } = useQuery<NotificationItem[]>({
    queryKey: ['notifications'],
    queryFn: () => apiFetch('/notifications'),
  });

  const markMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/notifications/${id}/read`, { method: 'PUT' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['notifications'] }),
  });

  const allMut = useMutation({
    mutationFn: () => apiFetch('/notifications/read-all', { method: 'PUT' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['notifications'] }),
  });

  if (isLoading) return <PageLoader />;

  return (
    <div className="space-y-6 max-w-3xl">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Notifications</h1>
          <p className="text-sm text-slate-500">Budget threshold alerts, upcoming bills, EMIs, and import summaries.</p>
        </div>
        {items.some((i) => !i.is_read) && (
          <button onClick={() => allMut.mutate()} className="btn-secondary text-xs">
            <CheckCheck className="h-4 w-4" /> Mark all read
          </button>
        )}
      </div>

      {items.length === 0 ? (
        <EmptyState
          icon={<Bell className="h-6 w-6" />}
          title="You're all caught up"
          description="Alerts for budget thresholds, upcoming bills, EMIs, and statement imports will appear here."
        />
      ) : (
        <div className="space-y-3">
          {items.map((n) => (
            <div
              key={n.id}
              onClick={() => !n.is_read && markMut.mutate(n.id)}
              className={`card p-4 cursor-pointer transition ${!n.is_read ? 'border-brand-300 bg-brand-50/30 dark:border-brand-800 dark:bg-brand-950/20' : ''}`}
            >
              <div className="flex items-start justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2">
                    <Badge variant={n.severity === 'critical' ? 'danger' : n.severity === 'warning' ? 'warning' : n.severity === 'success' ? 'success' : 'info'}>
                      {n.notification_type.replace(/_/g, ' ')}
                    </Badge>
                    {!n.is_read && <span className="h-2 w-2 rounded-full bg-brand-500" />}
                  </div>
                  <h4 className="mt-1.5 text-sm font-semibold text-slate-900 dark:text-white">{n.title}</h4>
                  <p className="mt-0.5 text-xs text-slate-600 dark:text-slate-300">{n.message}</p>
                </div>
                <span className="text-[11px] text-slate-400 whitespace-nowrap">{formatDate(n.created_at)}</span>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
