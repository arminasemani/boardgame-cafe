'use client';

import { useState, useEffect } from 'react';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { getStoredUser, isSalonRole, canAccessManagement, isSuperAdmin } from '@/lib/auth';
import { User } from '@/types';
import { useNormalCafeMode, isRouteBlockedInNormalCafeMode } from '@/lib/cafeMode';
import Modal from '@/components/ui/Modal';

function isNavActive(pathname: string, href: string) {
  if (href === '/') return pathname === '/';
  return pathname === href || pathname.startsWith(`${href}/`);
}

export default function MobileBottomNav() {
  const pathname = usePathname();
  const [user, setUser] = useState<User | null>(null);
  const [moreOpen, setMoreOpen] = useState(false);
  const normalCafeMode = useNormalCafeMode();

  useEffect(() => {
    const sync = () => setUser(getStoredUser());
    sync();
    window.addEventListener('auth_updated', sync);
    return () => window.removeEventListener('auth_updated', sync);
  }, []);

  const mainItems = [
    { href: '/', label: 'داشبورد', icon: '📊' },
    { href: '/tables', label: 'میزها', icon: '🪑' },
    { href: '/invoices', label: 'فاکتورها', icon: '🧾' },
    { href: '/boardgames', label: 'بازی‌ها', icon: '🎲' },
    { href: '/orders', label: 'سفارشات', icon: '☕' },
    { href: '/reservations', label: 'رزرواسیون', icon: '📅' },
    { href: '/customers', label: 'مشتریان', icon: '👥' },
    { href: '/game-services', label: 'خدمات بردگیم', icon: '🎭' },
    { href: '/shelves', label: 'قفسه‌ها', icon: '📦' },
    { href: '/boardgames/qr-catalog', label: 'چاپ QR', icon: '🏷️' },
  ];

  const adminItems = [
    { href: '/employees', label: 'پرسنل و شیفت‌ها', icon: '👔' },
    { href: '/staff-accounts', label: 'حساب پرسنلی', icon: '💳' },
    { href: '/reports', label: 'گزارش‌های تحلیلی', icon: '📈' },
    { href: '/audit', label: 'لاگ رویدادها', icon: '📜' },
    ...(isSuperAdmin(user?.role)
      ? [
          { href: '/backup', label: 'پشتیبان‌گیری', icon: '💾' },
          { href: '/settings', label: 'تنظیمات', icon: '⚙️' },
        ]
      : []),
  ];

  const inventoryItems = [
    { href: '/inventory', label: 'داشبورد انبار', icon: '📊' },
    { href: '/inventory/items', label: 'اقلام انبار', icon: '📦' },
    { href: '/inventory/receipts', label: 'فاکتورهای خرید', icon: '📥' },
    { href: '/inventory/adjustments', label: 'تعدیل موجودی', icon: '⚖️' },
    { href: '/inventory/recipes', label: 'رسپی‌ها', icon: '📖' },
    { href: '/inventory/shopping-list', label: 'لیست خرید', icon: '🛒' },
    { href: '/inventory/reports', label: 'گزارش انبار', icon: '📈' },
    { href: '/inventory/transactions', label: 'گردش انبار', icon: '📑' },
  ];

  const isSalon = isSalonRole(user?.role);
  const isMgmt = canAccessManagement(user?.role);
  const isSuper = isSuperAdmin(user?.role);

  const visibleMain = isSalon
    ? [
        { href: '/', label: 'داشبورد', icon: '📊' },
        { href: '/reservations', label: 'رزرواسیون', icon: '📅' },
        { href: '/customers', label: 'مشتریان', icon: '👥' },
      ]
    : mainItems.filter((item) => !normalCafeMode || !isRouteBlockedInNormalCafeMode(item.href));

  const primaryItems = visibleMain.slice(0, 5);
  const overflowItems = [
    ...visibleMain.slice(5),
    ...(isMgmt ? adminItems : []),
    ...(isSuper ? inventoryItems : []),
  ];

  return (
    <>
      <nav
        aria-label="ناوبری پایین صفحه موبایل"
        className="fixed bottom-0 left-0 right-0 z-40 flex items-center justify-around border-t border-[var(--border-default)] bg-[var(--bg-glass)] px-1 py-1.5 backdrop-blur-md transition-colors lg:hidden"
      >
        {primaryItems.map((item) => {
          const isActive = isNavActive(pathname, item.href);
          return (
            <Link
              key={item.href}
              href={item.href}
              aria-current={isActive ? 'page' : undefined}
              className={`flex min-h-11 min-w-11 flex-col items-center justify-center rounded-lg px-1.5 py-1 text-center transition-all ${
                isActive
                  ? 'bg-[var(--brand-surface)] font-bold text-[var(--brand-text)]'
                  : 'font-medium text-[var(--text-muted)] hover:text-[var(--text-primary)]'
              }`}
            >
              <span className="mb-0.5 text-lg leading-none" aria-hidden="true">{item.icon}</span>
              <span className="text-[11px] leading-none">{item.label}</span>
            </Link>
          );
        })}
        {overflowItems.length > 0 && (
          <button
            type="button"
            onClick={() => setMoreOpen(true)}
            aria-haspopup="dialog"
            aria-expanded={moreOpen}
            className="flex min-h-11 min-w-11 flex-col items-center justify-center rounded-lg px-1.5 py-1 text-center font-medium text-[var(--text-muted)] transition-all hover:text-[var(--text-primary)]"
          >
            <span className="mb-0.5 text-lg leading-none" aria-hidden="true">⋯</span>
            <span className="text-[11px] leading-none">بیشتر</span>
          </button>
        )}
      </nav>

      <Modal
        open={moreOpen}
        onClose={() => setMoreOpen(false)}
        title="بخش‌های بیشتر"
        description="دسترسی سریع به ماژول‌های مدیریتی و انبار"
        position="bottom"
        size="md"
      >
        <div className="grid grid-cols-2 gap-2">
          {overflowItems.map((item) => {
            const isActive = isNavActive(pathname, item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={() => setMoreOpen(false)}
                aria-current={isActive ? 'page' : undefined}
                className={`flex min-h-12 items-center gap-2 rounded-xl border px-3 py-2 text-xs font-bold transition-colors ${
                  isActive
                    ? 'border-[var(--brand-border)] bg-[var(--brand-surface)] text-[var(--brand-text)]'
                    : 'border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200'
                }`}
              >
                <span className="text-lg" aria-hidden="true">{item.icon}</span>
                <span>{item.label}</span>
              </Link>
            );
          })}
        </div>
      </Modal>
    </>
  );
}
