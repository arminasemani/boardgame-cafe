'use client';

import { useState, useEffect } from 'react';

export interface ToastMessage {
  id: string;
  type: 'success' | 'error' | 'info';
  message: string;
}

let toastListener: ((msg: ToastMessage) => void) | null = null;

export function showToast(message: string, type: 'success' | 'error' | 'info' = 'success') {
  if (toastListener) {
    toastListener({ id: Math.random().toString(), message, type });
  }
}

export default function ToastContainer() {
  const [toasts, setToasts] = useState<ToastMessage[]>([]);

  useEffect(() => {
    toastListener = (newToast) => {
      setToasts((prev) => [...prev, newToast]);
      setTimeout(() => {
        setToasts((prev) => prev.filter((t) => t.id !== newToast.id));
      }, 4000);
    };
    return () => {
      toastListener = null;
    };
  }, []);

  if (toasts.length === 0) return null;

  return (
    <div
      id="toast-container"
      role="status"
      aria-live="polite"
      className="fixed bottom-20 md:bottom-6 left-6 z-50 flex flex-col gap-2.5 max-w-sm w-full pointer-events-none"
    >
      {toasts.map((t) => (
        <div
          key={t.id}
          className={`pointer-events-auto px-4 py-3 rounded-lg shadow-elevated backdrop-blur-md border text-xs sm:text-sm font-semibold transition-all transform animate-bounce-short flex items-center justify-between gap-3 ${
            t.type === 'success'
              ? 'bg-[var(--surface-dark-elevated)] text-[#9fe0c9] border-[rgba(93,184,166,0.45)]'
              : t.type === 'error'
              ? 'bg-[var(--surface-dark-elevated)] text-[#f2b8b8] border-[rgba(198,69,69,0.5)]'
              : 'bg-[var(--surface-dark-elevated)] text-[#faf9f5] border-[var(--border-strong)]'
          }`}
        >
          <span className="leading-snug">{t.message}</span>
          <button
            type="button"
            onClick={() => setToasts((prev) => prev.filter((item) => item.id !== t.id))}
            className="p-1 rounded-lg text-white/75 hover:text-white hover:bg-white/10 transition-colors shrink-0"
            aria-label="بستن اعلان"
          >
            ✕
          </button>
        </div>
      ))}
    </div>
  );
}
