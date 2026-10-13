'use client';

import { useState, useEffect } from 'react';
import {
  JALALI_MONTH_NAMES,
  toJalaliParts,
  fromJalaliParts,
  getDaysInJalaliMonth,
  toJalaliDisplay,
} from '@/lib/jalali';
import { toPersianDigits } from '@/lib/utils';

interface ShamsiDateTimePickerProps {
  value?: string | Date | null;
  onChange: (isoString: string) => void;
  label?: string;
  required?: boolean;
  includeTime?: boolean;
  className?: string;
}

export default function ShamsiDateTimePicker({
  value,
  onChange,
  label,
  required = false,
  includeTime = true,
  className = '',
}: ShamsiDateTimePickerProps) {
  const initialParts = toJalaliParts(value || new Date());
  const [year, setYear] = useState<number>(initialParts.jy);
  const [month, setMonth] = useState<number>(initialParts.jm);
  const [day, setDay] = useState<number>(initialParts.jd);
  const [hour, setHour] = useState<number>(initialParts.hour);
  const [minute, setMinute] = useState<number>(initialParts.minute);

  useEffect(() => {
    if (value) {
      const p = toJalaliParts(value);
      setYear(p.jy);
      setMonth(p.jm);
      setDay(p.jd);
      setHour(p.hour);
      setMinute(p.minute);
    }
  }, [value]);

  const daysInMonth = getDaysInJalaliMonth(year, month);
  const effectiveDay = Math.min(day, daysInMonth);

  function emitChange(y: number, m: number, d: number, h: number, min: number) {
    try {
      const validD = Math.min(d, getDaysInJalaliMonth(y, m));
      const targetDate = fromJalaliParts(y, m, validD, includeTime ? h : 12, includeTime ? min : 0);
      if (!isNaN(targetDate.getTime())) {
        onChange(targetDate.toISOString());
      }
    } catch {
      // Ignored
    }
  }

  function handleSetNow() {
    const now = new Date();
    const p = toJalaliParts(now);
    setYear(p.jy);
    setMonth(p.jm);
    setDay(p.jd);
    setHour(p.hour);
    setMinute(p.minute);
    onChange(now.toISOString());
  }

  // Generate Year options around current Jalali year and selected year
  const currentJy = toJalaliParts(new Date()).jy;
  const yearsSet = new Set<number>();
  for (let y = currentJy - 5; y <= currentJy + 5; y++) {
    yearsSet.add(y);
  }
  if (year) {
    yearsSet.add(year);
  }
  const years = Array.from(yearsSet).sort((a, b) => a - b);

  const displayString = value ? (typeof value === 'string' ? value : value.toISOString()) : null;

  return (
    <div className={`space-y-1.5 text-xs ${className}`}>
      {label && (
        <div className="flex items-center justify-between">
          <label className="block font-bold text-slate-700 dark:text-slate-300">
            {label} {required && <span className="text-rose-500">*</span>}
          </label>
          <button
            type="button"
            onClick={handleSetNow}
            className="text-[10px] text-amber-700 hover:text-amber-800 dark:text-amber-400 font-bold hover:underline flex items-center gap-0.5"
          >
            <span>⏱️</span> اکنون
          </button>
        </div>
      )}

      {/* Date Pickers (Jalali: Day / Month / Year) */}
      <div className="grid grid-cols-3 gap-1.5">
        {/* Day */}
        <div>
          <select
            value={effectiveDay}
            onChange={(e) => {
              const newD = Number(e.target.value);
              setDay(newD);
              emitChange(year, month, newD, hour, minute);
            }}
            className="w-full px-2 py-1.5 bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-lg text-slate-800 dark:text-slate-100 font-bold text-center"
          >
            {Array.from({ length: Math.max(1, daysInMonth) }, (_, i) => i + 1).map((d) => (
              <option key={d} value={d}>
                {toPersianDigits(d)}
              </option>
            ))}
          </select>
        </div>

        {/* Month */}
        <div>
          <select
            value={month}
            onChange={(e) => {
              const newM = Number(e.target.value);
              setMonth(newM);
              emitChange(year, newM, day, hour, minute);
            }}
            className="w-full px-2 py-1.5 bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-lg text-slate-800 dark:text-slate-100 font-bold text-center"
          >
            {JALALI_MONTH_NAMES.map((mName, idx) => (
              <option key={idx + 1} value={idx + 1}>
                {mName}
              </option>
            ))}
          </select>
        </div>

        {/* Year */}
        <div>
          <select
            value={year}
            onChange={(e) => {
              const newY = Number(e.target.value);
              setYear(newY);
              emitChange(newY, month, day, hour, minute);
            }}
            className="w-full px-2 py-1.5 bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-lg text-slate-800 dark:text-slate-100 font-bold text-center font-mono"
          >
            {years.map((y) => (
              <option key={y} value={y}>
                {toPersianDigits(y)}
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Time Pickers (Hour : Minute) */}
      {includeTime && (
        <div className="flex items-center gap-1.5 pt-0.5">
          <span className="text-[11px] text-slate-500 font-medium">ساعت:</span>
          <div className="flex items-center gap-1 font-mono text-center flex-1" dir="ltr">
            <select
              value={hour}
              onChange={(e) => {
                const newH = Number(e.target.value);
                setHour(newH);
                emitChange(year, month, day, newH, minute);
              }}
              className="flex-1 px-2 py-1 bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-lg text-slate-800 dark:text-slate-100 font-bold text-center"
            >
              {Array.from({ length: 24 }, (_, i) => i).map((h) => (
                <option key={h} value={h}>
                  {String(h).padStart(2, '0')}
                </option>
              ))}
            </select>
            <span className="text-slate-400 font-bold">:</span>
            <select
              value={minute}
              onChange={(e) => {
                const newMin = Number(e.target.value);
                setMinute(newMin);
                emitChange(year, month, day, hour, newMin);
              }}
              className="flex-1 px-2 py-1 bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-lg text-slate-800 dark:text-slate-100 font-bold text-center"
            >
              {Array.from({ length: 60 }, (_, i) => i).map((m) => (
                <option key={m} value={m}>
                  {String(m).padStart(2, '0')}
                </option>
              ))}
            </select>
          </div>
        </div>
      )}

      {/* Live Shamsi Preview Badge */}
      {displayString && (
        <div className="text-[10px] text-slate-500 dark:text-slate-400 bg-amber-50/60 dark:bg-amber-950/30 px-2 py-1 rounded-md border border-amber-200/60 flex items-center justify-between">
          <span>📅 شمسی:</span>
          <strong className="text-amber-900 dark:text-amber-300">
            {toJalaliDisplay(displayString, includeTime)}
          </strong>
        </div>
      )}
    </div>
  );
}
