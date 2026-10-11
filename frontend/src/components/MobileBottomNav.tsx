'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';

export default function MobileBottomNav() {
  const pathname = usePathname();

  const items = [
    { href: '/', label: 'داشبورد', icon: '📊' },
    { href: '/tables', label: 'میزها', icon: '🪑' },
    { href: '/invoices', label: 'فاکتورها', icon: '🧾' },
    { href: '/boardgames', label: 'بازی‌ها', icon: '🎲' },
    { href: '/orders', label: 'سفارشات', icon: '☕' },
    { href: '/customers', label: 'مشتریان', icon: '👥' },
  ];

  return (
    <nav className="lg:hidden fixed bottom-0 left-0 right-0 z-40 bg-white/95 dark:bg-slate-900/95 backdrop-blur-md border-t border-slate-200 dark:border-slate-800 px-2 py-1.5 flex items-center justify-around shadow-lg transition-colors">
      {items.map((item) => {
        const isActive = pathname === item.href;
        return (
          <Link
            key={item.href}
            href={item.href}
            className={`flex flex-col items-center justify-center py-1 px-2 rounded-xl text-center transition-all ${
              isActive
                ? 'text-amber-600 dark:text-amber-400 font-extrabold scale-105'
                : 'text-slate-500 dark:text-slate-400 font-medium hover:text-slate-900 dark:hover:text-slate-100'
            }`}
          >
            <span className="text-xl mb-0.5">{item.icon}</span>
            <span className="text-[11px] leading-none">{item.label}</span>
          </Link>
        );
      })}
    </nav>
  );
}
