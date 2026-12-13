'use client';

import { useState, useEffect } from 'react';
import { useRouter } from 'next/navigation';
import { getStoredUser, clearAuth, getRoleLabel } from '@/lib/auth';
import { User } from '@/types';
import { api } from '@/lib/api';
import { showToast } from '@/components/Toast';
import LiveTimer from '@/components/LiveTimer';
import ThemeToggle from '@/components/ThemeToggle';
import { useNormalCafeMode } from '@/lib/cafeMode';
import { useSettingsContext } from '@/lib/settingsContext';

export default function Header() {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [shiftStatus, setShiftStatus] = useState<any>(null);
  const [loadingShift, setLoadingShift] = useState(false);
  const normalCafeMode = useNormalCafeMode();
  const settingsContext = useSettingsContext();
  const [cafeName, setCafeName] = useState<string>('کافه');

  useEffect(() => {
    const u = getStoredUser();
    setUser(u);
    if (u) {
      loadShiftStatus();
    }
    try {
      const cached = localStorage.getItem('cafe_name');
      if (cached) {
        setCafeName(cached);
        document.title = `${cached} | ${normalCafeMode ? 'سامانه مدیریت کافه' : 'سامانه مدیریت کافه بردگیم'}`;
      }
    } catch (_) {}

    const onCafeNameUpdated = () => {
      try {
        const updated = localStorage.getItem('cafe_name');
        if (updated) {
          setCafeName(updated);
          document.title = `${updated} | ${normalCafeMode ? 'سامانه مدیریت کافه' : 'سامانه مدیریت کافه بردگیم'}`;
        }
      } catch (_) {}
    };

    const onAuthUpdated = () => {
      const updatedUser = getStoredUser();
      setUser(updatedUser);
      if (updatedUser) loadShiftStatus();
    };

    window.addEventListener('cafe_name_updated', onCafeNameUpdated);
    window.addEventListener('storage', onCafeNameUpdated);
    window.addEventListener('auth_updated', onAuthUpdated);
    return () => {
      window.removeEventListener('cafe_name_updated', onCafeNameUpdated);
      window.removeEventListener('storage', onCafeNameUpdated);
      window.removeEventListener('auth_updated', onAuthUpdated);
    };
  }, []);

  useEffect(() => {
    const name = settingsContext?.settings?.cafe_name;
    if (name) setCafeName(name);
  }, [settingsContext?.settings?.cafe_name]);

  useEffect(() => {
    document.title = `${cafeName} | ${normalCafeMode ? 'سامانه مدیریت کافه' : 'سامانه مدیریت کافه بردگیم'}`;
  }, [cafeName, normalCafeMode]);

  async function loadShiftStatus() {
    try {
      const status = await api.employees.getMyStatus();
      setShiftStatus(status);
    } catch {
      // Ignored if not yet configured
    }
  }

  async function toggleShift() {
    if (!shiftStatus?.employee_id) return;
    setLoadingShift(true);
    try {
      if (shiftStatus.is_clocked_in) {
        await api.employees.clockOut(shiftStatus.employee_id);
        showToast('پایان شیفت کاری با موفقیت ثبت شد', 'info');
      } else {
        await api.employees.clockIn(shiftStatus.employee_id);
        showToast('شروع شیفت کاری با موفقیت ثبت شد', 'success');
      }
      await loadShiftStatus();
    } catch (err: any) {
      showToast(err.message || 'خطا در ثبت شیفت', 'error');
    } finally {
      setLoadingShift(false);
    }
  }

  function handleLogout() {
    clearAuth();
    router.push('/login');
  }

  return (
    <header className="bg-white/90 dark:bg-slate-900/90 backdrop-blur-md border-b border-slate-200/80 dark:border-slate-800/80 sticky top-0 z-30 px-4 md:px-6 py-3 flex items-center justify-between shadow-xs transition-colors">
      {/* Brand & Title */}
      <div className="flex items-center gap-3.5">
        <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-amber-600 via-amber-500 to-rose-500 flex items-center justify-center text-white font-black text-xl shadow-sm ring-1 ring-amber-500/20">
          {normalCafeMode ? '☕' : '🎲'}
        </div>
        <div>
          <h1 className="font-extrabold text-base md:text-lg text-slate-900 dark:text-slate-50 leading-tight tracking-tight">
            {cafeName}
          </h1>
          <p className="text-[11px] text-slate-500 dark:text-slate-400 font-medium hidden sm:block">
            {normalCafeMode ? 'سامانه جامع مدیریت کافه' : 'سامانه جامع مدیریت و هوشمندسازی کافه بازی'}
          </p>
        </div>
      </div>

      {/* Employee Shift, Theme Toggle & User Controls */}
      <div className="flex items-center gap-2 sm:gap-3">
        {/* Clock In / Out Widget */}
        {shiftStatus && (
          <button
            onClick={toggleShift}
            disabled={loadingShift}
            className={`px-3.5 py-1.5 rounded-xl text-xs font-bold transition-all flex items-center gap-2 border shadow-2xs active:scale-[0.98] disabled:opacity-60 ${
              shiftStatus.is_clocked_in
                ? 'bg-rose-50 dark:bg-rose-950/50 border-rose-200 dark:border-rose-800/70 text-rose-700 dark:text-rose-300 hover:bg-rose-100 dark:hover:bg-rose-900/50'
                : 'bg-emerald-50 dark:bg-emerald-950/50 border-emerald-200 dark:border-emerald-800/70 text-emerald-700 dark:text-emerald-300 hover:bg-emerald-100 dark:hover:bg-emerald-900/50'
            }`}
            title={shiftStatus.is_clocked_in ? 'کلیک جهت ثبت پایان شیفت' : 'کلیک جهت شروع شیفت'}
          >
            <span
              className={`w-2 h-2 rounded-full ${
                shiftStatus.is_clocked_in ? 'bg-rose-500 animate-pulse' : 'bg-emerald-500'
              }`}
            />
            {shiftStatus.is_clocked_in ? (
              <span className="flex items-center gap-1.5">
                <span>شیفت فعال:</span>
                <LiveTimer startTime={shiftStatus.active_shift?.start_time} showSeconds={false} />
              </span>
            ) : (
              <span>ثبت ورود شیفت</span>
            )}
          </button>
        )}

        {/* Theme Toggle (Dark / Light Mode) */}
        <ThemeToggle />

        {/* User Role Badge & Name */}
        {user && (
          <div className="hidden md:flex items-center gap-2.5 bg-slate-50/90 dark:bg-slate-800/90 border border-slate-200/80 dark:border-slate-700/80 px-3 py-1.5 rounded-xl transition-colors">
            <span className="w-7 h-7 rounded-full bg-amber-500/15 dark:bg-amber-500/20 text-amber-800 dark:text-amber-300 border border-amber-500/25 flex items-center justify-center text-xs font-extrabold">
              {user.full_name?.charAt(0) || '👤'}
            </span>
            <div className="text-right leading-tight">
              <div className="text-xs font-bold text-slate-800 dark:text-slate-100">{user.full_name}</div>
              <div className="text-[10px] font-medium text-slate-500 dark:text-slate-400 mt-0.5">{getRoleLabel(user.role)}</div>
            </div>
          </div>
        )}

        {/* Logout */}
        <button
          onClick={handleLogout}
          className="px-2.5 py-2 text-slate-500 dark:text-slate-400 hover:text-rose-600 dark:hover:text-rose-400 hover:bg-rose-50 dark:hover:bg-rose-950/40 rounded-xl transition-all text-xs font-semibold flex items-center gap-1.5 active:scale-[0.98]"
          title="خروج از حساب کاربری"
          aria-label="خروج از حساب کاربری"
        >
          <span className="hidden sm:inline">خروج</span>
          <svg className="w-4 h-4 transform rotate-180" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M17 16l4-4m0 0l-4-4m4 4H7m6 4v1a3 3 0 01-3 3H6a3 3 0 01-3-3V7a3 3 0 013-3h4a3 3 0 013 3v1" />
          </svg>
        </button>
      </div>
    </header>
  );
}
