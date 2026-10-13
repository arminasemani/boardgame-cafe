'use client';

import { useState, useEffect } from 'react';
import { useRouter } from 'next/navigation';
import { getStoredUser, clearAuth } from '@/lib/auth';
import { User } from '@/types';
import { api } from '@/lib/api';
import { showToast } from '@/components/Toast';
import LiveTimer from '@/components/LiveTimer';
import ThemeToggle from '@/components/ThemeToggle';

export default function Header() {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [shiftStatus, setShiftStatus] = useState<any>(null);
  const [loadingShift, setLoadingShift] = useState(false);
  const [cafeName, setCafeName] = useState<string>('کافه بردگیم');

  useEffect(() => {
    const u = getStoredUser();
    setUser(u);
    if (u) {
      loadShiftStatus();
    }
    // Load cafe name from cache and API
    try {
      const cached = localStorage.getItem('cafe_name');
      if (cached) {
        setCafeName(cached);
        document.title = `${cached} | سامانه مدیریت کافه بردگیم`;
      }
    } catch (_) {}

    api.settings.get().then((s: any) => {
      if (s?.cafe_name) {
        setCafeName(s.cafe_name);
        document.title = `${s.cafe_name} | سامانه مدیریت کافه بردگیم`;
        try {
          localStorage.setItem('cafe_name', s.cafe_name);
        } catch (_) {}
      }
    }).catch(() => {});

    const onCafeNameUpdated = () => {
      try {
        const updated = localStorage.getItem('cafe_name');
        if (updated) {
          setCafeName(updated);
          document.title = `${updated} | سامانه مدیریت کافه بردگیم`;
        }
      } catch (_) {}
    };

    window.addEventListener('cafe_name_updated', onCafeNameUpdated);
    window.addEventListener('storage', onCafeNameUpdated);
    return () => {
      window.removeEventListener('cafe_name_updated', onCafeNameUpdated);
      window.removeEventListener('storage', onCafeNameUpdated);
    };
  }, []);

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

  const roleLabels: Record<string, string> = {
    admin: 'مدیر کل',
    manager: 'مدیر کافه',
    staff: 'پرسنل / بازی‌یار',
  };

  return (
    <header className="bg-white dark:bg-slate-900 border-b border-slate-200 dark:border-slate-800 sticky top-0 z-30 px-4 py-3 flex items-center justify-between shadow-xs transition-colors">
      {/* Brand & Title */}
      <div className="flex items-center gap-3">
        <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-amber-600 to-rose-500 flex items-center justify-center text-white font-black text-xl shadow-sm">
          🎲
        </div>
        <div>
          <h1 className="font-extrabold text-base md:text-lg text-slate-800 dark:text-slate-100 leading-tight">
            {cafeName}
          </h1>
          <p className="text-xs text-slate-400 dark:text-slate-500 font-medium hidden sm:block">
            سامانه جامع مدیریت و هوشمندسازی کافه بازی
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
            className={`px-3 py-1.5 rounded-lg text-xs font-bold transition-all flex items-center gap-2 border ${
              shiftStatus.is_clocked_in
                ? 'bg-rose-50 dark:bg-rose-950/40 border-rose-200 dark:border-rose-900 text-rose-700 dark:text-rose-300 hover:bg-rose-100'
                : 'bg-emerald-50 dark:bg-emerald-950/40 border-emerald-200 dark:border-emerald-900 text-emerald-700 dark:text-emerald-300 hover:bg-emerald-100'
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
          <div className="hidden md:flex items-center gap-2 bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 px-3 py-1.5 rounded-xl transition-colors">
            <span className="w-7 h-7 rounded-full bg-slate-200 dark:bg-slate-700 text-slate-700 dark:text-slate-200 flex items-center justify-center text-xs font-bold">
              {user.full_name?.charAt(0) || '👤'}
            </span>
            <div className="text-right">
              <div className="text-xs font-bold text-slate-800 dark:text-slate-200">{user.full_name}</div>
              <div className="text-[10px] text-slate-500 dark:text-slate-400">{roleLabels[user.role] || user.role}</div>
            </div>
          </div>
        )}

        {/* Logout */}
        <button
          onClick={handleLogout}
          className="p-2 text-slate-400 hover:text-rose-600 dark:hover:text-rose-400 hover:bg-rose-50 dark:hover:bg-rose-950/30 rounded-lg transition-colors text-xs font-medium flex items-center gap-1"
          title="خروج از حساب"
        >
          <span>خروج</span>
          <svg className="w-4 h-4 transform rotate-180" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M17 16l4-4m0 0l-4-4m4 4H7m6 4v1a3 3 0 01-3 3H6a3 3 0 01-3-3V7a3 3 0 013-3h4a3 3 0 013 3v1" />
          </svg>
        </button>
      </div>
    </header>
  );
}
