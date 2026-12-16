'use client';

import { useEffect, useState } from 'react';

export interface ToastMessage {
  id: string;
  type: 'success' | 'error' | 'info';
  message: string;
  duration?: number;
}

let toastListener: ((msg: ToastMessage) => void) | null = null;

export function showToast(message: string, type: 'success' | 'error' | 'info' = 'success') {
  if (toastListener) {
    toastListener({
      id: Math.random().toString(),
      message,
      type,
      duration: type === 'error' ? 8000 : 4000,
    });
  }
}

function ToastItem({
  toast,
  onDismiss,
}: {
  toast: ToastMessage;
  onDismiss: (id: string) => void;
}) {
  const [paused, setPaused] = useState(false);

  useEffect(() => {
    if (paused) return;
    const timer = window.setTimeout(() => onDismiss(toast.id), toast.duration ?? 4000);
    return () => window.clearTimeout(timer);
  }, [paused, toast.duration, toast.id, onDismiss]);

  return (
    <div
      role={toast.type === 'error' ? 'alert' : 'status'}
      aria-live={toast.type === 'error' ? 'assertive' : 'polite'}
      aria-atomic="true"
      onMouseEnter={() => setPaused(true)}
      onMouseLeave={() => setPaused(false)}
      onFocus={() => setPaused(true)}
      onBlur={() => setPaused(false)}
      className={`pointer-events-auto flex items-center justify-between gap-3 rounded-lg border px-4 py-3 text-xs font-semibold shadow-elevated backdrop-blur-md transition-all sm:text-sm ${
        toast.type === 'success'
          ? 'border-[rgba(93,184,166,0.45)] bg-[var(--surface-dark-elevated)] text-[#9fe0c9]'
          : toast.type === 'error'
          ? 'border-[rgba(198,69,69,0.5)] bg-[var(--surface-dark-elevated)] text-[#f2b8b8]'
          : 'border-[var(--border-strong)] bg-[var(--surface-dark-elevated)] text-[#faf9f5]'
      }`}
    >
      <span className="leading-snug">{toast.message}</span>
      <button
        type="button"
        onClick={() => onDismiss(toast.id)}
        className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-lg text-white/75 transition-colors hover:bg-white/10 hover:text-white"
        aria-label="بستن اعلان"
      >
        ✕
      </button>
    </div>
  );
}

export default function ToastContainer() {
  const [toasts, setToasts] = useState<ToastMessage[]>([]);

  useEffect(() => {
    toastListener = (newToast) => {
      setToasts((prev) => [...prev, newToast]);
    };
    return () => {
      toastListener = null;
    };
  }, []);

  if (toasts.length === 0) return null;

  const dismiss = (id: string) => setToasts((prev) => prev.filter((toast) => toast.id !== id));

  return (
    <div
      id="toast-container"
      className="pointer-events-none fixed bottom-20 left-4 right-4 z-50 flex flex-col gap-2.5 sm:bottom-6 sm:left-auto sm:right-6 sm:w-full sm:max-w-sm md:bottom-6"
    >
      {toasts.map((toast) => (
        <ToastItem key={toast.id} toast={toast} onDismiss={dismiss} />
      ))}
    </div>
  );
}
