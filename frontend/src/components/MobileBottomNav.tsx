'use client';

import { useState, useEffect } from 'react';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { getStoredUser, isSalonRole } from '@/lib/auth';
import { User } from '@/types';
import { useNormalCafeMode, isRouteBlockedInNormalCafeMode } from '@/lib/cafeMode';

export default function MobileBottomNav() {
  const pathname = usePathname();
  const [user, setUser] = useState<User | null>(null);
  const normalCafeMode = useNormalCafeMode();

  useEffect(() => {
    const sync = () => setUser(getStoredUser());
    sync();
    window.addEventListener('auth_updated', sync);
    return () => window.removeEventListener('auth_updated', sync);
  }, []);

  const allItems = [
    { href: '/', label: 'داشبورد', icon: '📊' },
    { href: '/tables', label: 'میزها', icon: '🪑' },
    { href: '/invoices', label: 'فاکتورها', icon: '🧾' },
    { href: '/boardgames', label: 'بازی‌ها', icon: '🎲' },
    { href: '/orders', label: 'سفارشات', icon: '☕' },
    { href: '/reservations', label: 'رزرواسیون', icon: '📅' },
    { href: '/customers', label: 'مشتریان', icon: '👥' },
  ];

  const items = isSalonRole(user?.role)
    ? [
        { href: '/', label: 'داشبورد', icon: '📊' },
        { href: '/reservations', label: 'رزرواسیون', icon: '📅' },
        { href: '/customers', label: 'مشتریان', icon: '👥' },
      ]
    : allItems.filter((i) => i.href !== '/reservations' && (!normalCafeMode || !isRouteBlockedInNormalCafeMode(i.href)));

  return (
    <nav
      aria-label="ناوبری پایین صفحه موبایل"
      className="lg:hidden fixed bottom-0 left-0 right-0 z-40 bg-white/95 dark:bg-slate-900/95 backdrop-blur-md border-t border-slate-200/80 dark:border-slate-800/80 px-2 py-1.5 flex items-center justify-around shadow-elevated transition-colors"
    >
      {items.map((item) => {
        const isActive = pathname === item.href;
        return (
          <Link
            key={item.href}
            href={item.href}
            aria-current={isActive ? 'page' : undefined}
            className={`flex flex-col items-center justify-center py-1.5 px-2.5 rounded-xl text-center transition-all ${
              isActive
                ? 'bg-amber-500/12 dark:bg-amber-500/20 text-amber-700 dark:text-amber-300 font-extrabold scale-105'
                : 'text-slate-500 dark:text-slate-400 font-medium hover:text-slate-900 dark:hover:text-slate-100'
            }`}
          >
            <span className="text-xl mb-0.5 leading-none">{item.icon}</span>
            <span className="text-[11px] leading-none">{item.label}</span>
          </Link>
        );
      })}
    </nav>
  );
}
