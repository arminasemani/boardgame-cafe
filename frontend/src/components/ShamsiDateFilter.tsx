'use client';

import { useState, useEffect } from 'react';
import {
  JALALI_MONTH_NAMES,
  toJalaliParts,
  fromJalaliParts,
  getDaysInJalaliMonth,
  toJalaliDateString,
  toPersianDigits,
  jalaliToGregorian,
  gregorianToJalali,
} from '@/lib/utils';

export interface ShamsiDateFilterProps {
  startDate?: string; // YYYY-MM-DD (Gregorian)
  endDate?: string;   // YYYY-MM-DD (Gregorian)
  onChange: (start: string, end: string, preset: string) => void;
  activePreset?: string;
  className?: string;
  title?: string;
}

const PRESETS = [
  { id: 'ALL', label: 'همه' },
  { id: 'TODAY', label: 'امروز' },
  { id: 'YESTERDAY', label: 'دیروز' },
  { id: 'WEEK', label: '۷ روز گذشته' },
  { id: 'MONTH', label: 'ماه گذشته' },
];

function pad(n: number) {
  return String(n).padStart(2, '0');
}

export default function ShamsiDateFilter({
  startDate = '',
  endDate = '',
  onChange,
  activePreset = 'ALL',
  className = '',
  title = '',
}: ShamsiDateFilterProps) {
  // Current Jalali Year for baseline
  const now = new Date();
  const currentJalaliParts = toJalaliParts(now);
  const currentJy = currentJalaliParts.jy || 1405;

  // Years options (e.g. 1400 to currentJy + 2)
  const years: number[] = [];
  for (let y = currentJy - 4; y <= currentJy + 1; y++) {
    years.push(y);
  }

  // Parse current startDate into Jalali parts
  const startParts = startDate ? toJalaliParts(startDate) : null;
  const [startYear, setStartYear] = useState<number>(startParts?.jy || currentJy);
  const [startMonth, setStartMonth] = useState<number>(startParts?.jm || 1);
  const [startDay, setStartDay] = useState<number>(startParts?.jd || 1);
  const [startActive, setStartActive] = useState<boolean>(!!startDate);

  // Parse current endDate into Jalali parts
  const endParts = endDate ? toJalaliParts(endDate) : null;
  const [endYear, setEndYear] = useState<number>(endParts?.jy || currentJy);
  const [endMonth, setEndMonth] = useState<number>(endParts?.jm || currentJalaliParts.jm || 1);
  const [endDay, setEndDay] = useState<number>(endParts?.jd || currentJalaliParts.jd || 1);
  const [endActive, setEndActive] = useState<boolean>(!!endDate);

  // Sync when props change externally
  useEffect(() => {
    if (startDate) {
      const p = toJalaliParts(startDate);
      setStartYear(p.jy);
      setStartMonth(p.jm);
      setStartDay(p.jd);
      setStartActive(true);
    } else {
      setStartActive(false);
    }

    if (endDate) {
      const p = toJalaliParts(endDate);
      setEndYear(p.jy);
      setEndMonth(p.jm);
      setEndDay(p.jd);
      setEndActive(true);
    } else {
      setEndActive(false);
    }
  }, [startDate, endDate]);

  function convertJalaliToIsoDate(jy: number, jm: number, jd: number): string {
    try {
      const maxD = Math.max(1, Math.min(31, getDaysInJalaliMonth(jy, jm) || 30));
      const validD = Math.max(1, Math.min(maxD, jd));
      const [gy, gm, gd] = jalaliToGregorian(jy, jm, validD);
      return `${gy}-${pad(gm)}-${pad(gd)}`;
    } catch {
      return '';
    }
  }

  function handlePresetClick(presetId: string) {
    if (presetId === 'ALL') {
      setStartActive(false);
      setEndActive(false);
      onChange('', '', 'ALL');
      return;
    }

    const today = new Date();
    const todayIso = today.toISOString().slice(0, 10);

    if (presetId === 'TODAY') {
      setStartActive(true);
      setEndActive(true);
      const p = toJalaliParts(today);
      setStartYear(p.jy); setStartMonth(p.jm); setStartDay(p.jd);
      setEndYear(p.jy); setEndMonth(p.jm); setEndDay(p.jd);
      onChange(todayIso, todayIso, 'TODAY');
    } else if (presetId === 'YESTERDAY') {
      const y = new Date(today);
      y.setDate(y.getDate() - 1);
      const yIso = y.toISOString().slice(0, 10);
      setStartActive(true);
      setEndActive(true);
      const p = toJalaliParts(y);
      setStartYear(p.jy); setStartMonth(p.jm); setStartDay(p.jd);
      setEndYear(p.jy); setEndMonth(p.jm); setEndDay(p.jd);
      onChange(yIso, yIso, 'YESTERDAY');
    } else if (presetId === 'WEEK') {
      const w = new Date(today);
      w.setDate(w.getDate() - 6);
      const wIso = w.toISOString().slice(0, 10);
      setStartActive(true);
      setEndActive(true);
      const pStart = toJalaliParts(w);
      const pEnd = toJalaliParts(today);
      setStartYear(pStart.jy); setStartMonth(pStart.jm); setStartDay(pStart.jd);
      setEndYear(pEnd.jy); setEndMonth(pEnd.jm); setEndDay(pEnd.jd);
      onChange(wIso, todayIso, 'WEEK');
    } else if (presetId === 'MONTH') {
      const m = new Date(today);
      m.setDate(m.getDate() - 29);
      const mIso = m.toISOString().slice(0, 10);
      setStartActive(true);
      setEndActive(true);
      const pStart = toJalaliParts(m);
      const pEnd = toJalaliParts(today);
      setStartYear(pStart.jy); setStartMonth(pStart.jm); setStartDay(pStart.jd);
      setEndYear(pEnd.jy); setEndMonth(pEnd.jm); setEndDay(pEnd.jd);
      onChange(mIso, todayIso, 'MONTH');
    }
  }

  function handleStartChange(newY: number, newM: number, newD: number) {
    setStartActive(true);
    setStartYear(newY);
    setStartMonth(newM);
    setStartDay(newD);
    const newStartIso = convertJalaliToIsoDate(newY, newM, newD);
    const currentEndIso = endActive ? convertJalaliToIsoDate(endYear, endMonth, endDay) : '';
    onChange(newStartIso, currentEndIso, 'CUSTOM');
  }

  function handleEndChange(newY: number, newM: number, newD: number) {
    setEndActive(true);
    setEndYear(newY);
    setEndMonth(newM);
    setEndDay(newD);
    const currentStartIso = startActive ? convertJalaliToIsoDate(startYear, startMonth, startDay) : '';
    const newEndIso = convertJalaliToIsoDate(newY, newM, newD);
    onChange(currentStartIso, newEndIso, 'CUSTOM');
  }

  function clearStartDate() {
    setStartActive(false);
    const currentEndIso = endActive ? convertJalaliToIsoDate(endYear, endMonth, endDay) : '';
    onChange('', currentEndIso, currentEndIso ? 'CUSTOM' : 'ALL');
  }

  function clearEndDate() {
    setEndActive(false);
    const currentStartIso = startActive ? convertJalaliToIsoDate(startYear, startMonth, startDay) : '';
    onChange(currentStartIso, '', currentStartIso ? 'CUSTOM' : 'ALL');
  }

  const startDaysCount = Math.max(1, Math.min(31, getDaysInJalaliMonth(startYear, startMonth) || 30));
  const endDaysCount = Math.max(1, Math.min(31, getDaysInJalaliMonth(endYear, endMonth) || 30));

  return (
    <div className={`p-3 bg-white border border-slate-200/90 rounded-2xl shadow-xs space-y-3 ${className}`}>
      {/* Top Header & Presets */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2.5">
        <div className="flex items-center gap-2">
          <span className="text-base">📅</span>
          <span className="font-extrabold text-xs text-slate-800">
            {title || 'فیلتر زمانی (تقویم شمسی):'}
          </span>
          {(startActive || endActive) && (
            <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-amber-100 text-amber-900 border border-amber-200">
              {startActive ? `${startYear}/${pad(startMonth)}/${pad(Math.min(startDay, startDaysCount))}` : 'ابتدا'}
              {' تا '}
              {endActive ? `${endYear}/${pad(endMonth)}/${pad(Math.min(endDay, endDaysCount))}` : 'اکنون'}
            </span>
          )}
        </div>

        {/* Preset Buttons */}
        <div className="flex flex-wrap items-center gap-1">
          {PRESETS.map((p) => {
            const isSelected = activePreset === p.id;
            return (
              <button
                key={p.id}
                type="button"
                onClick={() => handlePresetClick(p.id)}
                className={`py-1 px-2.5 rounded-lg text-xs font-bold transition-all ${
                  isSelected
                    ? 'bg-amber-800 text-white shadow-xs'
                    : 'bg-slate-100 hover:bg-slate-200 text-slate-700'
                }`}
              >
                {p.label}
              </button>
            );
          })}
        </div>
      </div>

      {/* Date Pickers: Start Date & End Date (Shamsi Dropdowns) */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1 border-t border-slate-100">
        {/* 1. From Date (از تاریخ) */}
        <div className="space-y-1">
          <div className="flex items-center justify-between text-[11px] font-bold text-slate-700">
            <span className="flex items-center gap-1">
              <span>از تاریخ:</span>
              {startActive && (
                <span className="font-mono text-amber-900 font-bold">
                  ({toPersianDigits(startYear)}/{toPersianDigits(pad(startMonth))}/{toPersianDigits(pad(Math.min(startDay, startDaysCount)))})
                </span>
              )}
            </span>
            {startActive && (
              <button
                type="button"
                onClick={clearStartDate}
                className="text-[10px] text-rose-600 hover:underline font-bold"
              >
                ✕ بدون تاریخ شروع
              </button>
            )}
          </div>

          <div className="grid grid-cols-3 gap-1 text-xs">
            {/* Day */}
            <select
              value={Math.min(startDay, startDaysCount)}
              onChange={(e) => handleStartChange(startYear, startMonth, Number(e.target.value))}
              className={`w-full px-2 py-1.5 rounded-lg border text-center font-bold font-mono text-xs ${
                startActive ? 'bg-amber-50/50 border-amber-300 text-amber-950 font-bold' : 'bg-slate-50 border-slate-200 text-slate-700'
              }`}
            >
              {Array.from({ length: startDaysCount }, (_, i) => i + 1).map((d) => (
                <option key={d} value={d}>
                  {toPersianDigits(d)}
                </option>
              ))}
            </select>

            {/* Month */}
            <select
              value={startMonth}
              onChange={(e) => handleStartChange(startYear, Number(e.target.value), startDay)}
              className={`w-full px-1.5 py-1.5 rounded-lg border text-center font-bold text-xs ${
                startActive ? 'bg-amber-50/50 border-amber-300 text-amber-950 font-bold' : 'bg-slate-50 border-slate-200 text-slate-700'
              }`}
            >
              {JALALI_MONTH_NAMES.map((mName, idx) => (
                <option key={idx + 1} value={idx + 1}>
                  {mName}
                </option>
              ))}
            </select>

            {/* Year */}
            <select
              value={startYear}
              onChange={(e) => handleStartChange(Number(e.target.value), startMonth, startDay)}
              className={`w-full px-1.5 py-1.5 rounded-lg border text-center font-bold font-mono text-xs ${
                startActive ? 'bg-amber-50/50 border-amber-300 text-amber-950 font-bold' : 'bg-slate-50 border-slate-200 text-slate-700'
              }`}
            >
              {years.map((y) => (
                <option key={y} value={y}>
                  {toPersianDigits(y)}
                </option>
              ))}
            </select>
          </div>
        </div>

        {/* 2. To Date (تا تاریخ) */}
        <div className="space-y-1">
          <div className="flex items-center justify-between text-[11px] font-bold text-slate-700">
            <span className="flex items-center gap-1">
              <span>تا تاریخ:</span>
              {endActive && (
                <span className="font-mono text-amber-900 font-bold">
                  ({toPersianDigits(endYear)}/{toPersianDigits(pad(endMonth))}/{toPersianDigits(pad(Math.min(endDay, endDaysCount)))})
                </span>
              )}
            </span>
            {endActive && (
              <button
                type="button"
                onClick={clearEndDate}
                className="text-[10px] text-rose-600 hover:underline font-bold"
              >
                ✕ بدون تاریخ پایان
              </button>
            )}
          </div>

          <div className="grid grid-cols-3 gap-1 text-xs">
            {/* Day */}
            <select
              value={Math.min(endDay, endDaysCount)}
              onChange={(e) => handleEndChange(endYear, endMonth, Number(e.target.value))}
              className={`w-full px-2 py-1.5 rounded-lg border text-center font-bold font-mono text-xs ${
                endActive ? 'bg-amber-50/50 border-amber-300 text-amber-950 font-bold' : 'bg-slate-50 border-slate-200 text-slate-700'
              }`}
            >
              {Array.from({ length: endDaysCount }, (_, i) => i + 1).map((d) => (
                <option key={d} value={d}>
                  {toPersianDigits(d)}
                </option>
              ))}
            </select>

            {/* Month */}
            <select
              value={endMonth}
              onChange={(e) => handleEndChange(endYear, Number(e.target.value), endDay)}
              className={`w-full px-1.5 py-1.5 rounded-lg border text-center font-bold text-xs ${
                endActive ? 'bg-amber-50/50 border-amber-300 text-amber-950 font-bold' : 'bg-slate-50 border-slate-200 text-slate-700'
              }`}
            >
              {JALALI_MONTH_NAMES.map((mName, idx) => (
                <option key={idx + 1} value={idx + 1}>
                  {mName}
                </option>
              ))}
            </select>

            {/* Year */}
            <select
              value={endYear}
              onChange={(e) => handleEndChange(Number(e.target.value), endMonth, endDay)}
              className={`w-full px-1.5 py-1.5 rounded-lg border text-center font-bold font-mono text-xs ${
                endActive ? 'bg-amber-50/50 border-amber-300 text-amber-950 font-bold' : 'bg-slate-50 border-slate-200 text-slate-700'
              }`}
            >
              {years.map((y) => (
                <option key={y} value={y}>
                  {toPersianDigits(y)}
                </option>
              ))}
            </select>
          </div>
        </div>
      </div>
    </div>
  );
}
