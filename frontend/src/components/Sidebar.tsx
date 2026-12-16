'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { getStoredUser, canAccessManagement, isSuperAdmin, isSalonRole } from '@/lib/auth';
import { useState, useEffect } from 'react';
import { User } from '@/types';
import { useNormalCafeMode, isRouteBlockedInNormalCafeMode } from '@/lib/cafeMode';

function isNavActive(pathname: string, href: string) {
  if (href === '/') return pathname === '/';
  return pathname === href || pathname.startsWith(`${href}/`);
}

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
    ...(isSuper
      ? [
          { href: '/backup', label: 'پشتیبان‌گیری و بازیابی', icon: '💾' },
          { href: '/settings', label: 'تنظیمات باشگاه و سیستم', icon: '⚙️' },
        ]
      : []),
    { href: '/audit', label: 'لاگ رویدادها', icon: '📜' },
  ];

  return (
    <aside
      aria-label="منوی ناوبری اصلی"
      className="hidden lg:flex flex-col w-64 bg-[var(--bg-surface)] border-l border-[var(--border-default)] h-full overflow-y-auto overscroll-contain p-4 shrink-0 transition-colors"
    >
      <div className="space-y-6 flex-1">
        <div>
          <div className="text-[11px] font-bold text-[var(--text-faint)] uppercase tracking-wider px-3 mb-2">
            عملیات روزمره کافه
          </div>
          <nav className="space-y-1">
            {mainNav.map((item) => {
              const isActive = isNavActive(pathname, item.href);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  aria-current={isActive ? 'page' : undefined}
                  className={`flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-semibold transition-all duration-150 ${
                    isActive
                      ? 'bg-[var(--brand-surface)] text-[var(--brand-text)] border border-[var(--brand-border)] font-bold'
                      : 'text-[var(--text-tertiary)] hover:bg-[var(--bg-subtle)] hover:text-[var(--text-primary)]'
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
            <div className="text-[11px] font-bold text-[var(--brand-text)] uppercase tracking-wider px-3 mb-2 flex items-center justify-between">
              <span>انبارداری و مواد اولیه</span>
              <span className="text-[9px] bg-[var(--brand-surface)] text-[var(--brand-text)] border border-[var(--brand-border)] px-1.5 py-0.5 rounded-full font-bold">
                مدیرکل
              </span>
            </div>
            <nav className="space-y-1">
              {inventoryNav.map((item) => {
                const isActive = isNavActive(pathname, item.href);
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    aria-current={isActive ? 'page' : undefined}
                    className={`flex items-center gap-3 px-3 py-2 rounded-lg text-xs font-semibold transition-all duration-150 ${
                      isActive
                        ? 'bg-[var(--brand-surface)] text-[var(--brand-text)] border border-[var(--brand-border)] font-bold'
                        : 'text-[var(--text-tertiary)] hover:bg-[var(--bg-subtle)] hover:text-[var(--text-primary)]'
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
            <div className="text-[11px] font-bold text-[var(--text-faint)] uppercase tracking-wider px-3 mb-2">
              مدیریت و گزارشات
            </div>
            <nav className="space-y-1">
              {adminNav.map((item) => {
                const isActive = isNavActive(pathname, item.href);
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    aria-current={isActive ? 'page' : undefined}
                    className={`flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-semibold transition-all duration-150 ${
                      isActive
                        ? 'bg-[var(--brand-surface)] text-[var(--brand-text)] border border-[var(--brand-border)] font-bold'
                        : 'text-[var(--text-tertiary)] hover:bg-[var(--bg-subtle)] hover:text-[var(--text-primary)]'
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

      <div className="mt-auto pt-4 border-t border-[var(--border-subtle)]">
        <div className="p-3.5 bg-[var(--brand-surface)] rounded-lg border border-[var(--brand-border)] text-xs text-[var(--brand-text)] leading-relaxed">
          <div className="font-bold flex items-center gap-1.5 mb-1 text-[var(--brand-text)]">
            <span>💡</span> راهنمای سریع پرسنل:
          </div>
          {normalCafeMode ? 'برای پذیرش مشتری روی هر میز، کافیست روی کارت میز کلیک کرده و میز را باز کنید.' : 'برای شروع بازی روی هر میز، کافیست روی کارت میز کلیک کنید و در ۳ کلیک بازی را فعال نمایید.'}
        </div>
      </div>
    </aside>
  );
}
