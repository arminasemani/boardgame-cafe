'use client';

import { useState, useEffect } from 'react';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { getStoredUser, isSuperAdmin } from '@/lib/auth';
import { User } from '@/types';

export default function InventoryLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const [user, setUser] = useState<User | null>(null);
  const [isReady, setIsReady] = useState(false);

  useEffect(() => {
    setUser(getStoredUser());
    setIsReady(true);
  }, []);

  if (!isReady) {
    return (
      <div className="flex items-center justify-center min-h-[400px]">
        <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-amber-600"></div>
      </div>
    );
  }

  const isSuper = isSuperAdmin(user?.role);

  if (!isSuper) {
    return (
      <div className="max-w-2xl mx-auto my-12 bg-white dark:bg-slate-900 border border-rose-200 dark:border-rose-900/60 rounded-3xl p-8 text-center space-y-4 shadow-sm">
        <div className="w-16 h-16 bg-rose-100 dark:bg-rose-950/60 text-rose-600 dark:text-rose-400 rounded-2xl flex items-center justify-center text-3xl mx-auto">
          🚫
        </div>
        <h2 className="text-xl font-black text-slate-800 dark:text-slate-100">
          عدم دسترسی به ماژول انبارداری
        </h2>
        <p className="text-sm text-slate-500 dark:text-slate-400 leading-relaxed">
          دسترسی به بخش انبار، ثبت خرید، تعدیل موجودی، فرمولاسیون و گزارشات مالی انبار منحصراً در اختیار <strong className="text-rose-700 dark:text-rose-300">مدیرکل (Super Admin)</strong> سامانه می‌باشد.
        </p>
        <div className="pt-2">
          <Link
            href="/"
            className="inline-flex items-center gap-2 px-5 py-2.5 bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 rounded-xl text-xs font-bold transition-all"
          >
            <span>🔙</span> بازگشت به داشبورد اصلی
          </Link>
        </div>
      </div>
    );
  }

  const tabs = [
    { href: '/inventory', label: 'داشبورد', icon: '📊', exact: true },
    { href: '/inventory/items', label: 'اقلام و موجودی', icon: '📦' },
    { href: '/inventory/receipts', label: 'فاکتورهای خرید', icon: '📥' },
    { href: '/inventory/adjustments', label: 'تعدیل دستی', icon: '⚖️' },
    { href: '/inventory/recipes', label: 'رسپی‌ها و بهای تمام‌شده', icon: '📖' },
    { href: '/inventory/shopping-list', label: 'لیست خرید', icon: '🛒' },
    { href: '/inventory/reports', label: 'گزارشات و کاردکس', icon: '📈' },
    { href: '/inventory/transactions', label: 'دفتر کل گردش', icon: '📑' },
  ];

  return (
    <div className="space-y-6">
      {/* Top Header & Sub-navigation */}
      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-4 sm:p-5 shadow-xs space-y-4 print:hidden transition-colors">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-amber-500/10 dark:bg-amber-950/40 border border-amber-500/20 text-amber-700 dark:text-amber-300 flex items-center justify-center text-xl font-bold">
              📦
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-lg sm:text-xl font-extrabold text-slate-800 dark:text-slate-100">
                  انبارداری و بهای تمام‌شده مواد اولیه
                </h1>
                <span className="text-[10px] font-bold bg-amber-100 dark:bg-amber-950/60 text-amber-800 dark:text-amber-300 px-2 py-0.5 rounded-full border border-amber-200 dark:border-amber-800">
                  دسترسی اختصاصی مدیرکل
                </span>
              </div>
              <p className="text-xs text-slate-400 dark:text-slate-500 font-medium mt-0.5">
                مدیریت موجودی، ثبت خریدهای چندقلمی، کاردکس انبار، فرمولاسیون و کسر خودکار با تسویه فاکتور
              </p>
            </div>
          </div>
        </div>

        {/* Tab links */}
        <div className="flex items-center gap-1.5 overflow-x-auto pb-1 border-t border-slate-100 dark:border-slate-800/80 pt-3 no-scrollbar">
          {tabs.map((tab) => {
            const isActive = tab.exact
              ? pathname === tab.href
              : pathname.startsWith(tab.href);
            return (
              <Link
                key={tab.href}
                href={tab.href}
                className={`flex items-center gap-2 px-3 py-2 rounded-xl text-xs font-bold whitespace-nowrap transition-all ${
                  isActive
                    ? 'bg-amber-600 text-white shadow-xs'
                    : 'bg-slate-50 dark:bg-slate-800/60 text-slate-600 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800 hover:text-slate-900 dark:hover:text-slate-100'
                }`}
              >
                <span>{tab.icon}</span>
                <span>{tab.label}</span>
              </Link>
            );
          })}
        </div>
      </div>

      {/* Main Page Content */}
      {children}
    </div>
  );
}
