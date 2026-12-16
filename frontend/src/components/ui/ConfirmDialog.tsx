'use client';

import React, { useEffect, useRef, useState } from 'react';
import Modal from './Modal';
import FormField from './FormField';

export interface ConfirmActionOptions {
  title?: string;
  description?: string;
  confirmLabel?: string;
  cancelLabel?: string;
  tone?: 'default' | 'warning' | 'danger';
  requireText?: string;
}

type PendingConfirmation = {
  options: ConfirmActionOptions;
  resolve: (confirmed: boolean) => void;
};

let confirmationListener: ((pending: PendingConfirmation) => void) | null = null;

export function confirmAction(
  input: string | ConfirmActionOptions,
  options?: ConfirmActionOptions
): Promise<boolean> {
  const normalized: ConfirmActionOptions =
    typeof input === 'string'
      ? { description: input, ...options }
      : { ...input, ...options };

  return new Promise((resolve) => {
    if (!confirmationListener) {
      resolve(false);
      return;
    }
    confirmationListener({ options: normalized, resolve });
  });
}

export function useConfirmDialog() {
  return confirmAction;
}

export function ConfirmDialogHost() {
  const [current, setCurrent] = useState<PendingConfirmation | null>(null);
  const [typedText, setTypedText] = useState('');
  const currentRef = useRef<PendingConfirmation | null>(null);
  const queueRef = useRef<PendingConfirmation[]>([]);

  useEffect(() => {
    confirmationListener = (pending) => {
      if (!currentRef.current) {
        currentRef.current = pending;
        setCurrent(pending);
      } else {
        queueRef.current.push(pending);
      }
    };
    return () => {
      confirmationListener = null;
      const pending = currentRef.current;
      if (pending) pending.resolve(false);
      currentRef.current = null;
      queueRef.current = [];
    };
  }, []);

  useEffect(() => {
    setTypedText('');
  }, [current]);

  function settle(confirmed: boolean) {
    const pending = currentRef.current;
    if (!pending) return;
    pending.resolve(confirmed);
    const next = queueRef.current.shift() || null;
    currentRef.current = next;
    setCurrent(next);
  }

  if (!current) return null;

  const options = current.options;
  const requireText = options.requireText?.trim();
  const tone = options.tone || 'default';
  const confirmDisabled = Boolean(requireText) && typedText.trim() !== requireText;
  const confirmLabel =
    options.confirmLabel ||
    (tone === 'danger' ? 'تأیید حذف' : tone === 'warning' ? 'ادامه' : 'تأیید');

  return (
    <Modal
      open
      onClose={() => settle(false)}
      title={options.title || 'تأیید عملیات'}
      description={options.description}
      role="alertdialog"
      size="sm"
      tone={tone === 'danger' ? 'danger' : 'default'}
      closeOnBackdrop={false}
      footer={
        <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
          <button
            type="button"
            onClick={() => settle(false)}
            className="min-h-11 rounded-xl bg-slate-100 px-4 py-2 text-xs font-bold text-slate-700 transition-colors hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
          >
            {options.cancelLabel || 'انصراف'}
          </button>
          <button
            type="button"
            disabled={confirmDisabled}
            onClick={() => settle(true)}
            className={`min-h-11 rounded-xl px-4 py-2 text-xs font-bold text-white transition-colors disabled:cursor-not-allowed disabled:opacity-50 ${
              tone === 'danger'
                ? 'bg-rose-700 hover:bg-rose-800'
                : tone === 'warning'
                ? 'bg-amber-700 hover:bg-amber-800'
                : 'bg-slate-900 hover:bg-slate-800'
            }`}
          >
            {confirmLabel}
          </button>
        </div>
      }
    >
      {requireText && (
        <FormField
          label={`برای تأیید، عبارت «${requireText}» را وارد کنید`}
          hint="این عملیات غیرقابل بازگشت است."
        >
          <input
            type="text"
            value={typedText}
            onChange={(event) => setTypedText(event.target.value)}
            className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2.5 text-sm text-slate-900 outline-none focus:border-amber-500 focus:ring-2 focus:ring-amber-500/20 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
            autoFocus
          />
        </FormField>
      )}
    </Modal>
  );
}
