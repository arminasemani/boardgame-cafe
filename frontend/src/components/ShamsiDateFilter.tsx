'use client';

import { useState, useEffect } from 'react';
import { toPersianDigits, toJalaliDateString } from '@/lib/utils';
import ShamsiDateTimePicker from '@/components/ShamsiDateTimePicker';

export interface ShamsiDateFilterProps {
  startDate?: string;
  endDate?: string;
  activePreset?: string;
  onChange?: (start: string, end: string, preset: string) => void;
  title?: string;
  className?: string;
}

function formatDateISOString(d: Date): string {
  const year = d.getFullYear();
  const month = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${year}-${month}-${day}`;
}

export default function ShamsiDateFilter({
  startDate = '',
  endDate = '',
  activePreset = 'ALL',
  onChange,
  title = 'فیلتر بازه زمانی (شمسی):',
  className = '',
}: ShamsiDateFilterProps) {
  const [preset, setPreset] = useState<string>(activePreset || 'ALL');
  const [localStart, setLocalStart] = useState<string>(startDate || '');
  const [localEnd, setLocalEnd] = useState<string>(endDate || '');
  const [showCustomRange, setShowCustomRange] = useState<boolean>(activePreset === 'CUSTOM');

  useEffect(() => {
    if (activePreset) {
      setPreset(activePreset);
      setShowCustomRange(activePreset === 'CUSTOM');
    }
  }, [activePreset]);

  useEffect(() => {
    setLocalStart(startDate || '');
    setLocalEnd(endDate || '');
  }, [startDate, endDate]);

  function handleSelectPreset(key: string) {
    setPreset(key);
    const now = new Date();

    if (key === 'ALL') {
      setShowCustomRange(false);
      setLocalStart('');
      setLocalEnd('');
      if (onChange) onChange('', '', 'ALL');
      return;
    }

    if (key === 'TODAY') {
      setShowCustomRange(false);
      const str = formatDateISOString(now);
      setLocalStart(str);
      setLocalEnd(str);
      if (onChange) onChange(str, str, 'TODAY');
      return;
    }

    if (key === 'YESTERDAY') {
      setShowCustomRange(false);
      const yDate = new Date();
      yDate.setDate(yDate.getDate() - 1);
      const str = formatDateISOString(yDate);
      setLocalStart(str);
      setLocalEnd(str);
      if (onChange) onChange(str, str, 'YESTERDAY');
      return;
    }

    if (key === 'WEEK') {
      setShowCustomRange(false);
      const wDate = new Date();
      wDate.setDate(wDate.getDate() - 7);
      const s = formatDateISOString(wDate);
      const e = formatDateISOString(now);
      setLocalStart(s);
      setLocalEnd(e);
      if (onChange) onChange(s, e, 'WEEK');
      return;
    }

    if (key === 'MONTH') {
      setShowCustomRange(false);
      const mDate = new Date();
      mDate.setDate(mDate.getDate() - 30);
      const s = formatDateISOString(mDate);
      const e = formatDateISOString(now);
      setLocalStart(s);
      setLocalEnd(e);
      if (onChange) onChange(s, e, 'MONTH');
      return;
    }

    if (key === 'CUSTOM') {
      setShowCustomRange(true);
      if (onChange) onChange(localStart, localEnd, 'CUSTOM');
      return;
    }
  }

  function handleCustomStartChange(iso: string) {
    const dateOnly = iso ? iso.slice(0, 10) : '';
    setLocalStart(dateOnly);
    setPreset('CUSTOM');
    if (onChange) onChange(dateOnly, localEnd, 'CUSTOM');
  }

  function handleCustomEndChange(iso: string) {
    const dateOnly = iso ? iso.slice(0, 10) : '';
    setLocalEnd(dateOnly);
    setPreset('CUSTOM');
    if (onChange) onChange(localStart, dateOnly, 'CUSTOM');
  }

  const presets = [
    { key: 'ALL', label: 'کل دوره‌ها' },
    { key: 'TODAY', label: 'امروز' },
    { key: 'YESTERDAY', label: 'دیروز' },
    { key: 'WEEK', label: '۷ روز اخیر' },
    { key: 'MONTH', label: '۳۰ روز اخیر' },
    { key: 'CUSTOM', label: 'بازه دلخواه 📅' },
  ];

  return (
    <div
      className={`bg-white dark:bg-slate-900 p-4 rounded-2xl border border-slate-200 dark:border-slate-800 shadow-2xs space-y-3 print:hidden ${className}`}
      dir="rtl"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 dark:border-slate-800/80 pb-2.5">
        <div className="flex items-center gap-2">
          <span className="text-base">📅</span>
          <span className="text-xs font-bold text-slate-700 dark:text-slate-300">{title}</span>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          {presets.map((p) => {
            const isSelected = preset === p.key;
            return (
              <button
                key={p.key}
                type="button"
                onClick={() => handleSelectPreset(p.key)}
                className={`px-2.5 py-1 rounded-lg text-xs font-bold transition-all ${
                  isSelected
                    ? 'bg-amber-600 text-white shadow-2xs ring-2 ring-amber-400/40'
                    : 'bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-slate-700'
                }`}
              >
                {p.label}
              </button>
            );
          })}
        </div>
      </div>

      {showCustomRange && (
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1 bg-amber-50/50 dark:bg-amber-950/20 p-3 rounded-xl border border-amber-200/60 dark:border-amber-900/40">
          <div>
            <ShamsiDateTimePicker
              label="از تاریخ (شروع):"
              includeTime={false}
              value={localStart ? new Date(localStart) : null}
              onChange={handleCustomStartChange}
            />
          </div>
          <div>
            <ShamsiDateTimePicker
              label="تا تاریخ (پایان):"
              includeTime={false}
              value={localEnd ? new Date(localEnd) : null}
              onChange={handleCustomEndChange}
            />
          </div>
        </div>
      )}

      {(localStart || localEnd) && (
        <div className="flex items-center justify-between text-[11px] text-slate-500 dark:text-slate-400 bg-slate-50 dark:bg-slate-800/60 px-3 py-1.5 rounded-lg border border-slate-200/70 dark:border-slate-800">
          <div className="flex items-center gap-1">
            <span>دامنه فعال:</span>
            <strong className="text-slate-800 dark:text-slate-200">
              {localStart ? toJalaliDateString(localStart) : 'ابتدا'}
            </strong>
            <span>تا</span>
            <strong className="text-slate-800 dark:text-slate-200">
              {localEnd ? toJalaliDateString(localEnd) : 'اکنون'}
            </strong>
          </div>
          {preset !== 'ALL' && (
            <button
              type="button"
              onClick={() => handleSelectPreset('ALL')}
              className="text-rose-600 dark:text-rose-400 font-bold hover:underline"
            >
              حذف فیلتر
            </button>
          )}
        </div>
      )}
    </div>
  );
}
