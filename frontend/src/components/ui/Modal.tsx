'use client';

import React, { useEffect, useId, useRef } from 'react';
import { createPortal } from 'react-dom';

const FOCUSABLE_SELECTOR = [
  'a[href]',
  'button:not([disabled])',
  'textarea:not([disabled])',
  'input:not([disabled])',
  'select:not([disabled])',
  '[tabindex]:not([tabindex="-1"])',
].join(',');

const modalStack: symbol[] = [];

function getFocusableElements(root: HTMLElement | null): HTMLElement[] {
  if (!root) return [];
  return Array.from(root.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR)).filter(
    (element) => !element.hasAttribute('disabled') && element.getAttribute('aria-hidden') !== 'true'
  );
}

export interface ModalProps {
  open: boolean;
  onClose: () => void;
  title: React.ReactNode;
  description?: React.ReactNode;
  children: React.ReactNode;
  footer?: React.ReactNode;
  headerActions?: React.ReactNode;
  size?: 'sm' | 'md' | 'lg' | 'xl' | 'full';
  position?: 'center' | 'bottom';
  tone?: 'default' | 'danger';
  role?: 'dialog' | 'alertdialog';
  closeOnBackdrop?: boolean;
  hideCloseButton?: boolean;
  className?: string;
  bodyClassName?: string;
  initialFocusRef?: React.RefObject<HTMLElement>;
}

const SIZE_CLASSES: Record<NonNullable<ModalProps['size']>, string> = {
  sm: 'max-w-sm',
  md: 'max-w-lg',
  lg: 'max-w-2xl',
  xl: 'max-w-4xl',
  full: 'max-w-6xl',
};

export default function Modal({
  open,
  onClose,
  title,
  description,
  children,
  footer,
  headerActions,
  size = 'md',
  position = 'center',
  tone = 'default',
  role = 'dialog',
  closeOnBackdrop = true,
  hideCloseButton = false,
  className = '',
  bodyClassName = '',
  initialFocusRef,
}: ModalProps) {
  const dialogRef = useRef<HTMLDivElement>(null);
  const titleId = useId();
  const descriptionId = useId();
  const instanceId = useRef(Symbol('modal')).current;

  useEffect(() => {
    if (!open) return;

    modalStack.push(instanceId);
    const previousActive = document.activeElement as HTMLElement | null;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';

    const focusTimer = window.setTimeout(() => {
      const initial = initialFocusRef?.current || getFocusableElements(dialogRef.current)[0] || dialogRef.current;
      initial?.focus();
    }, 0);

    const handleKeyDown = (event: KeyboardEvent) => {
      if (modalStack[modalStack.length - 1] !== instanceId) return;

      if (event.key === 'Escape') {
        event.preventDefault();
        onClose();
        return;
      }

      if (event.key !== 'Tab') return;

      const focusable = getFocusableElements(dialogRef.current);
      if (focusable.length === 0) {
        event.preventDefault();
        dialogRef.current?.focus();
        return;
      }

      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      const active = document.activeElement as HTMLElement | null;

      if (event.shiftKey && (active === first || active === dialogRef.current)) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && active === last) {
        event.preventDefault();
        first.focus();
      }
    };

    document.addEventListener('keydown', handleKeyDown);

    return () => {
      window.clearTimeout(focusTimer);
      document.removeEventListener('keydown', handleKeyDown);
      document.body.style.overflow = previousOverflow;
      const stackIndex = modalStack.indexOf(instanceId);
      if (stackIndex !== -1) modalStack.splice(stackIndex, 1);
      previousActive?.focus();
    };
  }, [open, onClose, initialFocusRef, instanceId]);

  if (!open) return null;

  const positionClasses =
    position === 'bottom'
      ? 'items-end p-0 sm:items-center sm:p-4'
      : 'items-center p-4';
  const radiusClasses =
    position === 'bottom'
      ? 'rounded-t-3xl sm:rounded-2xl'
      : 'rounded-2xl';
  const toneClasses =
    tone === 'danger'
      ? 'border-rose-200 dark:border-rose-900'
      : 'border-slate-200 dark:border-slate-800';

  return createPortal(
    <div
      className={`fixed inset-0 z-50 flex justify-center ${positionClasses} bg-slate-900/60 backdrop-blur-xs animate-fadeIn`}
      onMouseDown={(event) => {
        if (closeOnBackdrop && event.target === event.currentTarget) onClose();
      }}
    >
      <div
        ref={dialogRef}
        role={role}
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={description ? descriptionId : undefined}
        tabIndex={-1}
        className={`flex max-h-[90vh] w-full flex-col overflow-hidden border bg-white shadow-2xl outline-none dark:bg-slate-900 ${SIZE_CLASSES[size]} ${radiusClasses} ${toneClasses} ${className}`}
      >
        <div className="flex shrink-0 items-start justify-between gap-3 border-b border-slate-100 p-5 dark:border-slate-800 print:hidden">
          <div className="min-w-0">
            <h2 id={titleId} className="text-base font-extrabold text-slate-900 dark:text-slate-100">
              {title}
            </h2>
            {description && (
              <p id={descriptionId} className="mt-1 text-xs leading-relaxed text-slate-500 dark:text-slate-400">
                {description}
              </p>
            )}
          </div>
          <div className="flex shrink-0 items-center gap-2">
            {headerActions}
            {!hideCloseButton && (
              <button
                type="button"
                onClick={onClose}
                aria-label="بستن"
                className="inline-flex h-11 w-11 items-center justify-center rounded-lg text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-700 dark:hover:bg-slate-800 dark:hover:text-slate-200"
              >
                ✕
              </button>
            )}
          </div>
        </div>
        <div className={`min-h-0 flex-1 overflow-y-auto p-5 ${bodyClassName}`}>{children}</div>
        {footer && (
          <div className="shrink-0 border-t border-slate-100 p-4 dark:border-slate-800 print:hidden">{footer}</div>
        )}
      </div>
    </div>,
    document.body
  );
}
