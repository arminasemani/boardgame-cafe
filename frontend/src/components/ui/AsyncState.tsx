'use client';

import React from 'react';

export function LoadingState({ label = 'در حال بارگذاری اطلاعات...' }: { label?: string }) {
  return (
    <div role="status" aria-live="polite" aria-busy="true" className="flex items-center justify-center gap-2 py-16 text-xs text-slate-500 dark:text-slate-400">
      <span className="h-5 w-5 animate-spin rounded-full border-2 border-slate-200 border-b-amber-700" aria-hidden="true" />
      <span>{label}</span>
    </div>
  );
}

export function ErrorState({
  title = 'خطا در بارگذاری اطلاعات',
  message,
  onRetry,
}: {
  title?: string;
  message?: string;
  onRetry?: () => void;
}) {
  return (
    <div role="alert" className="mx-auto max-w-md space-y-3 rounded-2xl border border-rose-200 bg-rose-50/70 p-6 text-center dark:border-rose-900 dark:bg-rose-950/30">
      <div className="text-3xl" aria-hidden="true">⚠️</div>
      <h3 className="text-sm font-extrabold text-rose-900 dark:text-rose-200">{title}</h3>
      {message && <p className="text-xs leading-relaxed text-rose-700 dark:text-rose-300">{message}</p>}
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="rounded-xl bg-rose-700 px-4 py-2 text-xs font-bold text-white transition-colors hover:bg-rose-800"
        >
          تلاش مجدد
        </button>
      )}
    </div>
  );
}

export function EmptyState({
  icon = '📭',
  title,
  description,
  action,
}: {
  icon?: React.ReactNode;
  title: string;
  description?: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="space-y-3 py-14 text-center">
      <div className="text-4xl" aria-hidden="true">{icon}</div>
      <h3 className="text-sm font-extrabold text-slate-800 dark:text-slate-100">{title}</h3>
      {description && <p className="mx-auto max-w-md text-xs leading-relaxed text-slate-500 dark:text-slate-400">{description}</p>}
      {action && <div className="pt-2">{action}</div>}
    </div>
  );
}
