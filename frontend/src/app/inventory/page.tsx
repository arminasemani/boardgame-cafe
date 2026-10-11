'use client';

import { useState, useEffect } from 'react';
import Link from 'next/link';
import { api } from '@/lib/api';
import { toPersianDigits } from '@/lib/utils';
import { showToast } from '@/components/Toast';

export default function InventoryDashboardPage() {
  const [stats, setStats] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    loadDashboard();
  }, []);

  async function loadDashboard() {
    setLoading(true);
    try {
      const data = await api.inventory.getDashboardStats();
      setStats(data);
    } catch (err: any) {
      showToast(err.message || 'خطا در دریافت اطلاعات داشبورد انبار', 'error');
    } finally {
      setLoading(false);
    }
  }

  function formatPrice(val: number | string | undefined | null) {
    if (val === undefined || val === null) return '۰';
    const num = typeof val === 'number' ? val : parseFloat(String(val)) || 0;
    return toPersianDigits(Math.round(num).toLocaleString('fa-IR'));
  }

  function formatDate(iso: string) {
    try {
      const d = new Date(iso);
      return toPersianDigits(
        d.toLocaleDateString('fa-IR', {
          year: 'numeric',
          month: 'short',
          day: 'numeric',
          hour: '2-digit',
          minute: '2-digit',
        })
      );
    } catch {
      return iso;
    }
  }

  if (loading && !stats) {
    return (
      <div className="flex items-center justify-center min-h-[300px]">
        <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-amber-600"></div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {/* Active Items */}
        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-5 shadow-xs transition-colors">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold text-slate-400 dark:text-slate-500">تعداد کل اقلام فعال</span>
            <span className="w-9 h-9 rounded-xl bg-blue-50 dark:bg-blue-950/50 text-blue-600 dark:text-blue-400 flex items-center justify-center text-lg">
              📦
            </span>
          </div>
          <div className="mt-3 flex items-baseline gap-2">
            <span className="text-2xl sm:text-3xl font-black text-slate-800 dark:text-slate-100">
              {toPersianDigits(stats?.active_items_count || 0)}
            </span>
            <span className="text-xs text-slate-400 font-medium">قلم کالا</span>
          </div>
          <div className="mt-2 text-[11px] text-slate-400 dark:text-slate-500">
            شامل مواد اولیه، نوشیدنی‌ها و بسته‌بندی
          </div>
        </div>

        {/* Low Stock Items */}
        <Link
          href="/inventory/shopping-list"
          className="bg-white dark:bg-slate-900 border border-amber-200 dark:border-amber-900/60 rounded-2xl p-5 shadow-xs hover:border-amber-400 transition-all block group"
        >
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold text-amber-700 dark:text-amber-400">اقلام زیر آستانه بحرانی</span>
            <span className="w-9 h-9 rounded-xl bg-amber-50 dark:bg-amber-950/50 text-amber-600 dark:text-amber-400 flex items-center justify-center text-lg">
              ⚠️
            </span>
          </div>
          <div className="mt-3 flex items-baseline gap-2">
            <span className="text-2xl sm:text-3xl font-black text-amber-900 dark:text-amber-200 group-hover:scale-105 transition-transform">
              {toPersianDigits(stats?.low_stock_count || 0)}
            </span>
            <span className="text-xs text-amber-600 font-medium">قلم کمبود</span>
          </div>
          <div className="mt-2 text-[11px] text-amber-700/80 dark:text-amber-400/80 flex items-center gap-1">
            <span>مشاهده و چاپ لیست خرید</span>
            <span>←</span>
          </div>
        </Link>

        {/* Out of Stock */}
        <div className="bg-white dark:bg-slate-900 border border-rose-200 dark:border-rose-900/60 rounded-2xl p-5 shadow-xs transition-colors">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold text-rose-700 dark:text-rose-400">اقلام ناموجود (صفر)</span>
            <span className="w-9 h-9 rounded-xl bg-rose-50 dark:bg-rose-950/50 text-rose-600 dark:text-rose-400 flex items-center justify-center text-lg">
              🚫
            </span>
          </div>
          <div className="mt-3 flex items-baseline gap-2">
            <span className="text-2xl sm:text-3xl font-black text-rose-900 dark:text-rose-200">
              {toPersianDigits(stats?.out_of_stock_count || 0)}
            </span>
            <span className="text-xs text-rose-600 font-medium">قلم ناموجود</span>
          </div>
          <div className="mt-2 text-[11px] text-rose-600/80 dark:text-rose-400/80">
            نیازمند سفارش‌گذاری و خرید فوری
          </div>
        </div>

        {/* Inventory Valuation */}
        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-5 shadow-xs transition-colors">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold text-slate-400 dark:text-slate-500">ارزش کل موجودی انبار</span>
            <span className="w-9 h-9 rounded-xl bg-emerald-50 dark:bg-emerald-950/50 text-emerald-600 dark:text-emerald-400 flex items-center justify-center text-lg">
              💰
            </span>
          </div>
          <div className="mt-3 flex items-baseline gap-2">
            <span className="text-xl sm:text-2xl font-black text-emerald-800 dark:text-emerald-300">
              {formatPrice(stats?.total_inventory_valuation || 0)}
            </span>
            <span className="text-xs text-slate-400 font-medium">تومان</span>
          </div>
          <div className="mt-2 text-[11px] text-slate-400 dark:text-slate-500">
            بر مبنای میانگین موزون قیمت تمام‌شده (WAC)
          </div>
        </div>
      </div>

      {/* Quick Action Bar */}
      <div className="bg-gradient-to-r from-amber-600 to-amber-700 text-white rounded-2xl p-5 shadow-sm flex flex-col md:flex-row items-center justify-between gap-4">
        <div className="space-y-1 text-center md:text-right">
          <h2 className="text-base font-extrabold">اقدامات سریع انبارداری</h2>
          <p className="text-xs text-amber-100">
            ثبت خریدهای جدید، تعدیل موجودی، مدیریت فرمولاسیون منو و بررسی کسری‌ها
          </p>
        </div>
        <div className="flex flex-wrap items-center justify-center gap-2">
          <Link
            href="/inventory/receipts"
            className="px-4 py-2 bg-white text-amber-900 hover:bg-amber-50 rounded-xl text-xs font-bold transition-all shadow-xs flex items-center gap-1.5"
          >
            <span>📥</span> ثبت فاکتور خرید
          </Link>
          <Link
            href="/inventory/adjustments"
            className="px-4 py-2 bg-amber-800/80 hover:bg-amber-800 text-white rounded-xl text-xs font-bold transition-all flex items-center gap-1.5"
          >
            <span>⚖️</span> تعدیل دستی موجودی
          </Link>
          <Link
            href="/inventory/items"
            className="px-4 py-2 bg-amber-800/80 hover:bg-amber-800 text-white rounded-xl text-xs font-bold transition-all flex items-center gap-1.5"
          >
            <span>➕</span> تعریف کالای جدید
          </Link>
          <Link
            href="/inventory/shopping-list"
            className="px-4 py-2 bg-amber-900 text-amber-100 hover:bg-amber-950 rounded-xl text-xs font-bold transition-all flex items-center gap-1.5"
          >
            <span>🛒</span> چاپ لیست خرید
          </Link>
        </div>
      </div>

      {/* Tables Row: Recent Receipts & Recent Consumptions */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Recent Purchases / Stock Receipts */}
        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-5 shadow-xs space-y-4 transition-colors">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <span className="text-lg">📥</span>
              <h3 className="font-extrabold text-sm text-slate-800 dark:text-slate-100">
                آخرین فاکتورهای خرید (ورود به انبار)
              </h3>
            </div>
            <Link
              href="/inventory/receipts"
              className="text-xs text-amber-600 dark:text-amber-400 font-bold hover:underline"
            >
              مشاهده همه ←
            </Link>
          </div>

          {stats?.recent_receipts?.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="w-full text-right text-xs">
                <thead>
                  <tr className="border-b border-slate-100 dark:border-slate-800 text-slate-400 dark:text-slate-500 font-bold">
                    <th className="pb-2.5">شماره رسید</th>
                    <th className="pb-2.5">تأمین‌کننده</th>
                    <th className="pb-2.5">مبلغ کل (تومان)</th>
                    <th className="pb-2.5">تاریخ ثبت</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60 font-medium">
                  {stats.recent_receipts.map((r: any) => (
                    <tr key={r.id} className="hover:bg-slate-50/60 dark:hover:bg-slate-800/40">
                      <td className="py-2.5 font-bold text-slate-700 dark:text-slate-200">
                        {r.receipt_number}
                      </td>
                      <td className="py-2.5 text-slate-500 dark:text-slate-400">
                        {r.supplier || '—'}
                      </td>
                      <td className="py-2.5 font-bold text-emerald-700 dark:text-emerald-400">
                        {formatPrice(r.total_cost)}
                      </td>
                      <td className="py-2.5 text-slate-400 text-[11px]">
                        {formatDate(r.purchase_date)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="text-center py-8 text-xs text-slate-400 dark:text-slate-500">
              هنوز رسید خریدی در سامانه ثبت نشده است.
            </div>
          )}
        </div>

        {/* Recent Automatic Consumptions */}
        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-5 shadow-xs space-y-4 transition-colors">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <span className="text-lg">☕</span>
              <h3 className="font-extrabold text-sm text-slate-800 dark:text-slate-100">
                آخرین مصارف خودکار (تسویه فاکتورها)
              </h3>
            </div>
            <Link
              href="/inventory/transactions"
              className="text-xs text-amber-600 dark:text-amber-400 font-bold hover:underline"
            >
              کاردکس کامل ←
            </Link>
          </div>

          {stats?.recent_consumptions?.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="w-full text-right text-xs">
                <thead>
                  <tr className="border-b border-slate-100 dark:border-slate-800 text-slate-400 dark:text-slate-500 font-bold">
                    <th className="pb-2.5">ماده اولیه</th>
                    <th className="pb-2.5">مقدار کسر شده</th>
                    <th className="pb-2.5">کالای منو / فاکتور</th>
                    <th className="pb-2.5">زمان</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60 font-medium">
                  {stats.recent_consumptions.map((c: any) => (
                    <tr key={c.id} className="hover:bg-slate-50/60 dark:hover:bg-slate-800/40">
                      <td className="py-2.5 font-bold text-slate-700 dark:text-slate-200">
                        {c.item_name || 'کالای انبار'}
                      </td>
                      <td className="py-2.5 font-bold text-rose-600 dark:text-rose-400 dir-ltr text-right">
                        {toPersianDigits(String(Math.abs(c.quantity_change)))} {c.item_unit}
                      </td>
                      <td className="py-2.5 text-slate-500 dark:text-slate-400">
                        {c.product_name ? (
                          <span className="bg-amber-50 dark:bg-amber-950/40 text-amber-800 dark:text-amber-300 px-2 py-0.5 rounded-md text-[11px] font-bold">
                            {c.product_name}
                          </span>
                        ) : c.invoice_id ? (
                          <span>فاکتور #{c.invoice_id}</span>
                        ) : (
                          '—'
                        )}
                      </td>
                      <td className="py-2.5 text-slate-400 text-[11px]">
                        {formatDate(c.created_at)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="text-center py-8 text-xs text-slate-400 dark:text-slate-500">
              هنوز مصرف خودکاری ثبت نشده است.
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
