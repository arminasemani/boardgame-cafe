'use client';

import { useState, useEffect } from 'react';

export default function ThemeToggle() {
  const [isDark, setIsDark] = useState(false);
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setMounted(true);
    const stored = localStorage.getItem('theme');
    const prefersDark = window.matchMedia('(prefers-color-scheme: dark)').matches;
    if (stored === 'dark' || (!stored && prefersDark)) {
      setIsDark(true);
      document.documentElement.classList.add('dark');
    } else {
      setIsDark(false);
      document.documentElement.classList.remove('dark');
    }
  }, []);

  function toggleTheme() {
    if (isDark) {
      document.documentElement.classList.remove('dark');
      localStorage.setItem('theme', 'light');
      setIsDark(false);
    } else {
      document.documentElement.classList.add('dark');
      localStorage.setItem('theme', 'dark');
      setIsDark(true);
    }
  }

  if (!mounted) {
    return (
      <div className="w-20 h-9 rounded-lg bg-[var(--bg-subtle)] animate-pulse" />
    );
  }

  return (
    <button
      type="button"
      onClick={toggleTheme}
      aria-pressed={isDark}
      className="px-3 py-1.5 rounded-lg bg-[var(--bg-subtle)] hover:bg-[var(--bg-muted)] border border-[var(--border-default)] text-[var(--text-tertiary)] transition-all flex items-center justify-center gap-1.5 text-xs font-bold active:scale-[0.98]"
      title={isDark ? 'تغییر به حالت روشن (Light Mode)' : 'تغییر به حالت تاریک (Dark Mode)'}
      aria-label="تغییر تم تاریک و روشن"
    >
      <span className="text-base transform transition-transform duration-300 hover:rotate-12 leading-none">
        {isDark ? '☀️' : '🌙'}
      </span>
      <span className="hidden sm:inline text-[11px] font-semibold text-[var(--text-tertiary)]">
        {isDark ? 'روشن' : 'تاریک'}
      </span>
    </button>
  );
}
