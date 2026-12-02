'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { getStoredUser, canAccessManagement, isSuperAdmin, isSalonRole } from '@/lib/auth';
import { useState, useEffect } from 'react';
import { User } from '@/types';
import { useNormalCafeMode, isRouteBlockedInNormalCafeMode } from '@/lib/cafeMode';

export default function Sidebar() {
  const pathname = usePathname();
  const [user, setUser] = useState<User | null>(null);

  useEffect(() => {
    const sync = () => setUser(getStoredUser());
    sync();
    window.addEventListener('auth_updated', sync);
    return () => window.removeEventListener('auth_updated', sync);
  }, []);

  const isMgmt = canAccessManagement(user?.role);
  const isSuper = isSuperAdmin(user?.role);
  const isSalon = isSalonRole(user?.role);
  const normalCafeMode = useNormalCafeMode();

  const allMainNav = [
    { href: '/', label: 'داشبورد اصلی', icon: '📊' },
    { href: '/tables', label: normalCafeMode ? 'مدیریت میزها' : 'میزها و نشست‌ها', icon: '🪑' },
    { href: '/boardgames', label: 'آرشیو بردگیم‌ها', icon: '🎲' },
    { href: '/game-services', label: 'تعریف خدمات بردگیم', icon: '🎭' },
    { href: '/boardgames/qr-catalog', label: 'چاپ کدهای QR', icon: '🏷️' },
    { href: '/shelves', label: 'قفسه‌ها و چیدمان', icon: '📦' },
    { href: '/orders', label: 'سفارشات کافه', icon: '☕' },
    { href: '/invoices', label: 'فاکتورها و تسویه‌ها', icon: '🧾' },
    { href: '/reservations', label: 'رزرواسیون', icon: '📅' },
    { href: '/customers', label: 'مشتریان و باشگاه', icon: '👥' },
  ];

  const roleFilteredNav = isSalon
    ? allMainNav.filter((item) => item.href === '/' || item.href === '/reservations' || item.href === '/customers')
    : allMainNav;
  const mainNav = normalCafeMode
    ? roleFilteredNav.filter((item) => !isRouteBlockedInNormalCafeMode(item.href))
    : roleFilteredNav;

  const inventoryNav = [
    { href: '/inventory', label: 'داشبورد انبار', icon: '📊' },
    { href: '/inventory/items', label: 'اقلام و موجودی کالا', icon: '📦' },
    { href: '/inventory/receipts', label: 'فاکتورهای خرید (ورود)', icon: '📥' },
    { href: '/inventory/adjustments', label: 'تعدیل دستی موجودی', icon: '⚖️' },
    { href: '/inventory/recipes', label: 'رسپی‌ها و بهای تمام‌شده', icon: '📖' },
    { href: '/inventory/shopping-list', label: 'لیست خرید کسری', icon: '🛒' },
    { href: '/inventory/reports', label: 'گزارشات و کاردکس کالا', icon: '📈' },
    { href: '/inventory/transactions', label: 'دفتر کل گردش انبار', icon: '📑' },
  ];

  const adminNav = [
    { href: '/employees', label: 'پرسنل و شیفت‌ها', icon: '👔' },
    { href: '/staff-accounts', label: 'حساب پرسنلی', icon: '💳' },
    { href: '/reports', label: 'گزارش‌های تحلیلی', icon: '📈' },
    { href: '/backup', label: 'پشتیبان‌گیری و بازیابی', icon: '💾' },
    ...(isSuper ? [{ href: '/settings', label: 'تنظیمات باشگاه و سیستم', icon: '⚙️' }] : []),
    { href: '/audit', label: 'لاگ رویدادها', icon: '📜' },
  ];

  return (
    <aside
      aria-label="منوی ناوبری اصلی"
      className="hidden lg:flex flex-col w-64 bg-white dark:bg-slate-900 border-l border-slate-200/80 dark:border-slate-800/80 min-h-[calc(100vh-65px)] p-4 shrink-0 shadow-xs transition-colors"
    >
      <div className="space-y-6 flex-1">
        <div>
          <div className="text-[11px] font-bold text-slate-400 dark:text-slate-500 uppercase tracking-wider px-3 mb-2">
            عملیات روزمره کافه
          </div>
          <nav className="space-y-1">
            {mainNav.map((item) => {
              const isActive = pathname === item.href;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  aria-current={isActive ? 'page' : undefined}
                  className={`flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm font-semibold transition-all duration-150 ${
                    isActive
                      ? 'bg-amber-500/12 dark:bg-amber-500/15 text-amber-900 dark:text-amber-300 border border-amber-500/25 shadow-2xs font-bold'
                      : 'text-slate-600 dark:text-slate-400 hover:bg-slate-100/80 dark:hover:bg-slate-800/70 hover:text-slate-900 dark:hover:text-slate-100'
                  }`}
                >
                  <span className="text-lg leading-none">{item.icon}</span>
                  <span>{item.label}</span>
                </Link>
              );
            })}
          </nav>
        </div>

        {/* Inventory Navigation (ONLY accessible to Super Admin) */}
        {isSuper && (
          <div>
            <div className="text-[11px] font-bold text-amber-700 dark:text-amber-400 uppercase tracking-wider px-3 mb-2 flex items-center justify-between">
              <span>انبارداری و مواد اولیه</span>
              <span className="text-[9px] bg-amber-100 dark:bg-amber-950/70 text-amber-800 dark:text-amber-300 border border-amber-300/60 dark:border-amber-700/50 px-1.5 py-0.5 rounded-full font-bold">
                مدیرکل
              </span>
            </div>
            <nav className="space-y-1">
              {inventoryNav.map((item) => {
                const isActive = pathname === item.href;
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    aria-current={isActive ? 'page' : undefined}
                    className={`flex items-center gap-3 px-3 py-2 rounded-xl text-xs font-semibold transition-all duration-150 ${
                      isActive
                        ? 'bg-amber-500/15 dark:bg-amber-500/20 text-amber-900 dark:text-amber-200 border border-amber-500/30 shadow-2xs font-bold'
                        : 'text-slate-600 dark:text-slate-400 hover:bg-amber-50/60 dark:hover:bg-slate-800/70 hover:text-amber-950 dark:hover:text-slate-100'
                    }`}
                  >
                    <span className="text-base leading-none">{item.icon}</span>
                    <span>{item.label}</span>
                  </Link>
                );
              })}
            </nav>
          </div>
        )}

        {isMgmt && (
          <div>
            <div className="text-[11px] font-bold text-slate-400 dark:text-slate-500 uppercase tracking-wider px-3 mb-2">
              مدیریت و گزارشات
            </div>
            <nav className="space-y-1">
              {adminNav.map((item) => {
                const isActive = pathname === item.href;
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    aria-current={isActive ? 'page' : undefined}
                    className={`flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm font-semibold transition-all duration-150 ${
                      isActive
                        ? 'bg-amber-500/12 dark:bg-amber-500/15 text-amber-900 dark:text-amber-300 border border-amber-500/25 shadow-2xs font-bold'
                        : 'text-slate-600 dark:text-slate-400 hover:bg-slate-100/80 dark:hover:bg-slate-800/70 hover:text-slate-900 dark:hover:text-slate-100'
                    }`}
                  >
                    <span className="text-lg leading-none">{item.icon}</span>
                    <span>{item.label}</span>
                  </Link>
                );
              })}
            </nav>
          </div>
        )}
      </div>

      <div className="mt-auto pt-4 border-t border-slate-100 dark:border-slate-800">
        <div className="p-3.5 bg-amber-50/70 dark:bg-amber-950/30 rounded-xl border border-amber-200/70 dark:border-amber-800/40 text-xs text-amber-900 dark:text-amber-200/90 leading-relaxed">
          <div className="font-bold flex items-center gap-1.5 mb-1 text-amber-950 dark:text-amber-200">
            <span>💡</span> راهنمای سریع پرسنل:
          </div>
          {normalCafeMode ? 'برای پذیرش مشتری روی هر میز، کافیست روی کارت میز کلیک کرده و میز را باز کنید.' : 'برای شروع بازی روی هر میز، کافیست روی کارت میز کلیک کنید و در ۳ کلیک بازی را فعال نمایید.'}
        </div>
      </div>
    </aside>
  );
}
