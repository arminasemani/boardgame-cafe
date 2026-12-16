'use client';

import React, { useId } from 'react';

export interface FormFieldProps {
  label: React.ReactNode;
  children: React.ReactElement;
  error?: React.ReactNode;
  hint?: React.ReactNode;
  required?: boolean;
  className?: string;
  labelClassName?: string;
}

export default function FormField({
  label,
  children,
  error,
  hint,
  required = false,
  className = '',
  labelClassName = '',
}: FormFieldProps) {
  const id = useId();
  const errorId = `${id}-error`;
  const hintId = `${id}-hint`;
  const describedBy = [hint ? hintId : null, error ? errorId : null].filter(Boolean).join(' ') || undefined;

  const child = React.cloneElement(children as React.ReactElement<any>, {
    id,
    'aria-invalid': error ? true : undefined,
    'aria-describedby': describedBy,
    'aria-required': required || undefined,
  });

  return (
    <div className={className}>
      <label
        htmlFor={id}
        className={`mb-1 block text-xs font-bold text-slate-700 dark:text-slate-300 ${labelClassName}`}
      >
        {label}
        {required && <span aria-hidden="true" className="text-rose-500"> *</span>}
      </label>
      {child}
      {hint && (
        <p id={hintId} className="mt-1 text-[11px] text-slate-500 dark:text-slate-400">
          {hint}
        </p>
      )}
      {error && (
        <p id={errorId} role="alert" className="mt-1 text-[11px] font-medium text-rose-600 dark:text-rose-400">
          {error}
        </p>
      )}
    </div>
  );
}
