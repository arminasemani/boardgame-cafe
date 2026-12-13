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
      className="lg:hidden fixed bottom-0 left-0 right-0 z-40 bg-[var(--bg-glass)] backdrop-blur-md border-t border-[var(--border-default)] px-2 py-1.5 flex items-center justify-around transition-colors"
    >
      {items.map((item) => {
        const isActive = pathname === item.href;
        return (
          <Link
            key={item.href}
            href={item.href}
            aria-current={isActive ? 'page' : undefined}
            className={`flex flex-col items-center justify-center py-1.5 px-2.5 rounded-lg text-center transition-all ${
              isActive
                ? 'bg-[var(--brand-surface)] text-[var(--brand-text)] font-bold'
                : 'text-[var(--text-muted)] font-medium hover:text-[var(--text-primary)]'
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
