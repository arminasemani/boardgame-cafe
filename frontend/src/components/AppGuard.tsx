'use client';

import { useState, useEffect, useCallback } from 'react';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { api } from '@/lib/api';
import {
  getStoredUser,
  canAccessManagement,
  canAccessRoute,
  isSalonRole,
  isSuperAdmin,
} from '@/lib/auth';
import { LicenseStatus, User } from '@/types';
import { showToast } from '@/components/Toast';
import { toPersianDigits } from '@/lib/utils';
import { useNormalCafeMode, isRouteBlockedInNormalCafeMode } from '@/lib/cafeMode';

export default function AppGuard({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const normalCafeMode = useNormalCafeMode();
  const [user, setUser] = useState<User | null>(null);
  const [license, setLicense] = useState<LicenseStatus | null>(null);
  const [loadingLicense, setLoadingLicense] = useState(true);
  const [licenseInput, setLicenseInput] = useState('');
  const [activating, setActivating] = useState(false);
  const [activateError, setActivateError] = useState<string | null>(null);

  const fetchLicenseStatus = useCallback(async () => {
    try {
      const data = await api.license.getStatus();
      setLicense(data);
    } catch {
      // If backend is momentarily unreachable, don't crash layout
    } finally {
      setLoadingLicense(false);
    }
  }, []);

  useEffect(() => {
    setUser(getStoredUser());
    fetchLicenseStatus();

    const onAuth = () => {
      setUser(getStoredUser());
      fetchLicenseStatus();
    };
    const onLicenseEvent = () => {
      fetchLicenseStatus();
    };

    window.addEventListener('auth_updated', onAuth);
    window.addEventListener('license_updated', onLicenseEvent);
    window.addEventListener('license_invalid', onLicenseEvent);
    return () => {
      window.removeEventListener('auth_updated', onAuth);
      window.removeEventListener('license_updated', onLicenseEvent);
      window.removeEventListener('license_invalid', onLicenseEvent);
    };
  }, [fetchLicenseStatus, pathname]);

  async function handleActivate(e: React.FormEvent) {
    e.preventDefault();
    const trimmed = licenseInput.trim();
    if (!trimmed) {
      setActivateError('لطفاً رشته لایسنس را وارد کنید');
      return;
    }
    setActivating(true);
    setActivateError(null);
    try {
      const res = await api.license.activate(trimmed);
      setLicense(res.license);
      setLicenseInput('');
      showToast('لایسنس با موفقیت فعال‌سازی شد', 'success');
      window.dispatchEvent(new Event('license_updated'));
    } catch (err: any) {
      const msg = err?.message || 'خطا در فعال‌سازی لایسنس';
      setActivateError(msg);
      showToast(msg, 'error');
    } finally {
      setActivating(false);
    }
  }

  function handleFileUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      const text = typeof reader.result === 'string' ? reader.result.trim() : '';
      if (text) setLicenseInput(text);
    };
    reader.readAsText(file, 'utf-8');
  }

  function copyInstallationId() {
    if (!license?.installation_id) return;
    try {
      navigator.clipboard.writeText(license.installation_id);
      showToast('شناسه نصب کپی شد', 'success');
    } catch {
      showToast('امکان کپی خودکار وجود نداشت', 'info');
    }
  }

  // Always allow login page so admin can sign in and activate license
  const cleanPath = (pathname || '/').replace(/\/+$/, '') || '/';
  if (cleanPath === '/login') {
    return <>{children}</>;
  }

  if (loadingLicense) {
    return (
      <div className="flex items-center justify-center min-h-[360px]">
        <div className="flex flex-col items-center gap-3">
          <div className="animate-spin rounded-full h-9 w-9 border-b-2 border-amber-600" />
          <span className="text-xs font-bold text-slate-500">در حال بررسی وضعیت لایسنس سامانه...</span>
        </div>
      </div>
    );
  }

  // 1. License Enforcement Gate
  if (license && license.enforcement_enabled && !license.is_valid) {
    const isMgmt = isSuperAdmin(user?.role);
    const isTampered = license.status === 'clock_tampered';
    const isExpired = license.status === 'expired';

    return (
      <div className="max-w-2xl mx-auto my-8 bg-white dark:bg-slate-900 border border-rose-200 dark:border-rose-900/70 rounded-3xl p-6 sm:p-8 shadow-md space-y-6">
        <div className="flex items-start gap-4">
          <div className="w-14 h-14 rounded-2xl bg-rose-100 dark:bg-rose-950/70 text-rose-600 dark:text-rose-400 flex items-center justify-center text-3xl shrink-0">
            {isTampered ? '⏱️' : isExpired ? '⌛' : '🔐'}
          </div>
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-xl font-black text-slate-900 dark:text-slate-100">
                دسترسی به سامانه محدود شده است
              </h2>
              <span className="px-2.5 py-0.5 rounded-full text-xs font-extrabold bg-rose-100 dark:bg-rose-950 text-rose-700 dark:text-rose-300 border border-rose-200 dark:border-rose-800">
                {license.status_label_fa}
              </span>
            </div>
            <p className="text-sm text-slate-600 dark:text-slate-300 leading-relaxed">
              {license.message}
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 bg-slate-50 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-700/70 rounded-2xl p-4 text-xs">
          <div className="flex items-center justify-between gap-2">
            <span className="text-slate-500 font-bold">شناسه نصب (Installation ID):</span>
            <button
              type="button"
              onClick={copyInstallationId}
              className="font-mono font-bold text-amber-700 dark:text-amber-300 bg-amber-50 dark:bg-amber-950/50 px-2 py-1 rounded-lg border border-amber-200 dark:border-amber-800 hover:bg-amber-100"
              title="کلیک برای کپی"
            >
              {license.installation_id} 📋
            </button>
          </div>
          {license.expires_at_jalali && (
            <div className="flex items-center justify-between gap-2">
              <span className="text-slate-500 font-bold">تاریخ انقضا:</span>
              <span className="font-bold text-slate-800 dark:text-slate-100">
                {toPersianDigits(license.expires_at_jalali)}
              </span>
            </div>
          )}
          {license.customer_name && (
            <div className="flex items-center justify-between gap-2">
              <span className="text-slate-500 font-bold">دارنده لایسنس:</span>
              <span className="font-bold text-slate-800 dark:text-slate-100">{license.customer_name}</span>
            </div>
          )}
          <div className="flex items-center justify-between gap-2">
            <span className="text-slate-500 font-bold">روز باقی‌مانده:</span>
            <span className="font-extrabold text-rose-600 dark:text-rose-400">
              {toPersianDigits(license.days_remaining ?? 0)} روز
            </span>
          </div>
        </div>

        {!user ? (
          <div className="bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-800/60 rounded-2xl p-4 text-sm text-amber-900 dark:text-amber-200 flex flex-col sm:flex-row items-center justify-between gap-3">
            <span>برای ثبت یا تمدید لایسنس، ابتدا با حساب مدیر سیستم وارد شوید.</span>
            <Link
              href="/login"
              className="px-4 py-2 rounded-xl bg-amber-600 hover:bg-amber-700 text-white text-xs font-bold whitespace-nowrap"
            >
              ورود مدیر سیستم
            </Link>
          </div>
        ) : isMgmt ? (
          <form onSubmit={handleActivate} className="space-y-4">
            <div className="flex items-center justify-between">
              <label className="text-sm font-extrabold text-slate-800 dark:text-slate-100">
                ثبت / تمدید لایسنس جدید
              </label>
              <label className="cursor-pointer text-xs font-bold text-amber-700 dark:text-amber-300 hover:underline">
                <span>انتخاب فایل لایسنس (.lic)</span>
                <input
                  type="file"
                  accept=".lic,.txt"
                  onChange={handleFileUpload}
                  className="hidden"
                />
              </label>
            </div>
            <textarea
              dir="ltr"
              rows={4}
              value={licenseInput}
              onChange={(e) => setLicenseInput(e.target.value)}
              placeholder="BGC1.eyJjdXN0b21lcl9pZCI6..."
              className="w-full rounded-2xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-4 py-3 text-xs font-mono text-slate-800 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-amber-500"
            />
            {activateError && (
              <div className="p-3 rounded-xl bg-rose-50 dark:bg-rose-950/50 border border-rose-200 dark:border-rose-800 text-xs font-bold text-rose-700 dark:text-rose-300">
                {activateError}
              </div>
            )}
            <button
              type="submit"
              disabled={activating}
              className="w-full py-3 rounded-2xl bg-amber-600 hover:bg-amber-700 disabled:opacity-60 text-white font-extrabold text-sm transition-all shadow-sm"
            >
              {activating ? 'در حال اعتبارسنجی و فعال‌سازی...' : 'فعال‌سازی / تمدید لایسنس'}
            </button>
          </form>
        ) : (
          <div className="bg-slate-100 dark:bg-slate-800 rounded-2xl p-4 text-xs font-bold text-slate-600 dark:text-slate-300 text-center">
            تنها مدیر کل (مدیر ارشد) مجاز به ثبت یا تمدید لایسنس است. لطفاً با مدیریت تماس بگیرید.
          </div>
        )}
      </div>
    );
  }

  // 2. Role-based Route Guard for 'salon' (سالن دار)
  if (isSalonRole(user?.role) && !canAccessRoute(cleanPath, user?.role)) {
    return (
      <div className="max-w-xl mx-auto my-12 bg-white dark:bg-slate-900 border border-rose-200 dark:border-rose-900/60 rounded-3xl p-8 text-center space-y-4 shadow-sm">
        <div className="w-16 h-16 bg-rose-100 dark:bg-rose-950/60 text-rose-600 dark:text-rose-400 rounded-2xl flex items-center justify-center text-3xl mx-auto">
          🚫
        </div>
        <h2 className="text-xl font-black text-slate-800 dark:text-slate-100">
          عدم دسترسی به این بخش
        </h2>
        <p className="text-sm text-slate-500 dark:text-slate-400 leading-relaxed">
          نقش <strong className="text-amber-700 dark:text-amber-300">سالن دار</strong> تنها به صفحات{' '}
          <strong>داشبورد اصلی</strong>، <strong>رزرواسیون</strong> و <strong>مشتریان و باشگاه</strong> دسترسی دارد.
        </p>
        <div className="pt-2 flex items-center justify-center gap-3">
          <Link
            href="/"
            className="inline-flex items-center gap-2 px-5 py-2.5 bg-amber-600 hover:bg-amber-700 text-white rounded-xl text-xs font-bold transition-all"
          >
            <span>📊</span> داشبورد اصلی
          </Link>
          <Link
            href="/reservations"
            className="inline-flex items-center gap-2 px-5 py-2.5 bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 rounded-xl text-xs font-bold transition-all"
          >
            <span>📅</span> رزرواسیون
          </Link>
        </div>
      </div>
    );
  }

  // 3. Admin-only Route Guard for /settings (تنظیمات باشگاه و سیستم)
  if ((cleanPath === '/settings' || cleanPath.startsWith('/settings/')) && !isSuperAdmin(user?.role)) {
    return (
      <div className="max-w-xl mx-auto my-12 bg-white dark:bg-slate-900 border border-rose-200 dark:border-rose-900/60 rounded-3xl p-8 text-center space-y-4 shadow-sm">
        <div className="w-16 h-16 bg-rose-100 dark:bg-rose-950/60 text-rose-600 dark:text-rose-400 rounded-2xl flex items-center justify-center text-3xl mx-auto">
          🔒
        </div>
        <h2 className="text-xl font-black text-slate-800 dark:text-slate-100">
          عدم دسترسی به تنظیمات باشگاه و سیستم
        </h2>
        <p className="text-sm text-slate-500 dark:text-slate-400 leading-relaxed">
          دسترسی به بخش <strong className="text-amber-700 dark:text-amber-300">تنظیمات سیستم و باشگاه مشتریان</strong> منحصراً در اختیار <strong>مدیر ارشد (مدیر کل)</strong> می‌باشد.
        </p>
        <div className="pt-2">
          <Link
            href="/"
            className="inline-flex items-center gap-2 px-5 py-2.5 bg-amber-600 hover:bg-amber-700 text-white rounded-xl text-xs font-bold transition-all"
          >
            <span>📊</span> بازگشت به داشبورد اصلی
          </Link>
        </div>
      </div>
    );
  }

  // 4. Normal Cafe Mode Route Guard (blocks direct URL access to board-game pages)
  if (normalCafeMode && isRouteBlockedInNormalCafeMode(cleanPath)) {
    return (
      <div className="max-w-xl mx-auto my-12 bg-white dark:bg-slate-900 border border-amber-200 dark:border-amber-900/60 rounded-3xl p-8 text-center space-y-4 shadow-sm">
        <div className="w-16 h-16 bg-amber-100 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300 rounded-2xl flex items-center justify-center text-3xl mx-auto">
          ☕
        </div>
        <h2 className="text-xl font-black text-slate-800 dark:text-slate-100">
          این صفحه در حالت کافه نرمال غیرفعال است
        </h2>
        <p className="text-sm text-slate-500 dark:text-slate-400 leading-relaxed">
          سامانه هم‌اکنون در <strong>حالت کافه نرمال</strong> قرار دارد. برای بازگرداندن این بخش، مدیر ارشد می‌تواند حالت کافه نرمال را در تنظیمات غیرفعال کند.
        </p>
        <div className="pt-2">
          <Link
            href="/"
            className="inline-flex items-center gap-2 px-5 py-2.5 bg-amber-600 hover:bg-amber-700 text-white rounded-xl text-xs font-bold transition-all"
          >
            <span>📊</span> بازگشت به داشبورد اصلی
          </Link>
        </div>
      </div>
    );
  }

  return <>{children}</>;
}
