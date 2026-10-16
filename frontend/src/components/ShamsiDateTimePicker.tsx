'use client';

import { useState, useEffect } from 'react';
import {
  toJalaliParts,
  fromJalaliParts,
  jalaliToGregorian,
  getDaysInJalaliMonth,
  JALALI_MONTH_NAMES,
  toPersianDigits,
  toJalaliDisplay,
  getTehranDateString,
} from '@/lib/utils';

export interface ShamsiDateTimePickerProps {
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
  const [year, setYear] = useState<number>(initialParts?.jy || 1405);
  const [month, setMonth] = useState<number>(initialParts?.jm || 1);
  const [day, setDay] = useState<number>(initialParts?.jd || 1);
  const [hour, setHour] = useState<number>(initialParts?.hour ?? 12);
  const [minute, setMinute] = useState<number>(initialParts?.minute ?? 0);

  useEffect(() => {
    if (value) {
      try {
        const p = toJalaliParts(value);
        if (p && !isNaN(p.jy)) {
          setYear(p.jy);
          setMonth(p.jm);
          setDay(p.jd);
          setHour(p.hour ?? 12);
          setMinute(p.minute ?? 0);
        }
      } catch (err) {
        console.error('Error parsing value in ShamsiDateTimePicker:', err);
      }
    }
  }, [value]);

  const safeYear = Number(year) || 1405;
  const safeMonth = Math.max(1, Math.min(12, Number(month) || 1));
  const daysInMonth = Math.max(1, Math.min(31, getDaysInJalaliMonth(safeYear, safeMonth) || 30));
  const effectiveDay = Math.max(1, Math.min(daysInMonth, Number(day) || 1));

  function emitChange(y: number, m: number, d: number, h: number, min: number) {
    try {
      const sY = Number(y) || 1405;
      const sM = Math.max(1, Math.min(12, Number(m) || 1));
      const maxD = Math.max(1, Math.min(31, getDaysInJalaliMonth(sY, sM) || 30));
      const sD = Math.max(1, Math.min(maxD, Number(d) || 1));
      const sH = Math.max(0, Math.min(23, Number(h) || 0));
      const sMin = Math.max(0, Math.min(59, Number(min) || 0));
      if (!includeTime) {
        const [gy, gm, gd] = jalaliToGregorian(sY, sM, sD);
        const pad = (n: number) => String(n).padStart(2, '0');
        onChange(`${gy}-${pad(gm)}-${pad(gd)}`);
        return;
      }
      const targetDate = fromJalaliParts(sY, sM, sD, sH, sMin);
      if (targetDate && !isNaN(targetDate.getTime())) {
        onChange(targetDate.toISOString());
      }
    } catch (err) {
      console.error('Error emitting Shamsi datetime change:', err);
    }
  }

  function handleSetNow() {
    try {
      const now = new Date();
      const p = toJalaliParts(now);
      setYear(p.jy);
      setMonth(p.jm);
      setDay(p.jd);
      setHour(p.hour);
      setMinute(p.minute);
      if (!includeTime) {
        onChange(getTehranDateString(now));
      } else {
        onChange(now.toISOString());
      }
    } catch (err) {
      console.error('Error setting now in ShamsiDateTimePicker:', err);
    }
  }

  let currentJy = 1405;
  try {
    currentJy = toJalaliParts(new Date()).jy;
  } catch {}
  const yearsSet = new Set<number>();
  for (let y = currentJy - 5; y <= currentJy + 5; y++) {
    yearsSet.add(y);
  }
  if (safeYear) {
    yearsSet.add(safeYear);
  }
  const years = Array.from(yearsSet).sort((a, b) => a - b);

  let displayString: string | null = null;
  if (value) {
    if (typeof value === 'string' && value.trim()) {
      displayString = value;
    } else if (value instanceof Date && !isNaN(value.getTime())) {
      displayString = value.toISOString();
    }
  }

  return (
    <div className={'space-y-1.5 text-xs ' + className} dir="rtl">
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
            <span>⏱️</span> اکنون (تهران)
          </button>
        </div>
      )}

      <div className="grid grid-cols-3 gap-1.5">
        <div>
          <select
            value={effectiveDay}
            onChange={(e) => {
              const newD = Number(e.target.value);
              setDay(newD);
              emitChange(safeYear, safeMonth, newD, hour, minute);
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

        <div>
          <select
            value={safeMonth}
            onChange={(e) => {
              const newM = Number(e.target.value);
              setMonth(newM);
              emitChange(safeYear, newM, effectiveDay, hour, minute);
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

        <div>
          <select
            value={safeYear}
            onChange={(e) => {
              const newY = Number(e.target.value);
              setYear(newY);
              emitChange(newY, safeMonth, effectiveDay, hour, minute);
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

      {includeTime && (
        <div className="flex items-center gap-1.5 pt-0.5">
          <span className="text-[11px] text-slate-500 font-medium">ساعت (تهران):</span>
          <div className="flex items-center gap-1 font-mono text-center flex-1" dir="ltr">
            <select
              value={hour}
              onChange={(e) => {
                const newH = Number(e.target.value);
                setHour(newH);
                emitChange(safeYear, safeMonth, effectiveDay, newH, minute);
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
                emitChange(safeYear, safeMonth, effectiveDay, hour, newMin);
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

      {displayString && (
        <div className="text-[10px] text-slate-500 dark:text-slate-400 bg-amber-50/60 dark:bg-amber-950/30 px-2 py-1 rounded-md border border-amber-200/60 flex items-center justify-between">
          <span>📅 شمسی (GMT+3:30):</span>
          <strong className="text-amber-900 dark:text-amber-300">
            {toJalaliDisplay(displayString, includeTime)}
          </strong>
        </div>
      )}
    </div>
  );
}
