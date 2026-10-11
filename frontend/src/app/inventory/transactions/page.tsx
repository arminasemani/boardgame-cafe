'use client';

import { useState, useEffect } from 'react';
import Link from 'next/link';
import { api } from '@/lib/api';
import { toPersianDigits } from '@/lib/utils';
import { showToast } from '@/components/Toast';

export default function InventoryTransactionsPage() {
  const [transactions, setTransactions] = useState<any[]>([]);
  const [items, setItems] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  // Filters
  const [filterItemId, setFilterItemId] = useState('');
  const [filterType, setFilterType] = useState('');
  const [filterInvoiceId, setFilterInvoiceId] = useState('');

  useEffect(() => {
    loadItems();
    loadTransactions();
  }, [filterItemId, filterType, filterInvoiceId]);

  async function loadItems() {
    try {
      const data = await api.inventory.getItems({ is_active: true, limit: 200 });
      setItems(data);
    } catch {}
  }

  async function loadTransactions() {
    setLoading(true);
    try {
      const data = await api.inventory.getTransactions({
        item_id: filterItemId ? Number(filterItemId) : undefined,
        transaction_type: filterType || undefined,
        invoice_id: filterInvoiceId ? Number(filterInvoiceId) : undefined,
        limit: 150,
      });
      setTransactions(data);
    } catch (err: any) {
      showToast(err.message || 'خطا در بارگذاری دفتر کل گردش انبار', 'error');
    } finally {
      setLoading(false);
    }
  }

  function formatPrice(val: any) {
    if (!val) return '۰';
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

  const txTypeBadges: Record<string, { label: string; color: string }> = {
    RECEIPT: { label: 'ورود خرید', color: 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300' },
    CONSUMPTION: { label: 'مصرف فاکتور کافه', color: 'bg-rose-100 text-rose-800 dark:bg-rose-950/60 dark:text-rose-300' },
    REVERSAL: { label: 'بازگشت به انبار (ابطال)', color: 'bg-blue-100 text-blue-800 dark:bg-blue-950/60 dark:text-blue-300' },
    MANUAL_INCREASE: { label: 'افزایش دستی', color: 'bg-teal-100 text-teal-800 dark:bg-teal-950/60 dark:text-teal-300' },
    MANUAL_DECREASE: { label: 'کاهش دستی', color: 'bg-orange-100 text-orange-800 dark:bg-orange-950/60 dark:text-orange-300' },
    COUNT_CORRECTION: { label: 'انبارگردانی و اصلاح', color: 'bg-purple-100 text-purple-800 dark:bg-purple-950/60 dark:text-purple-300' },
    WASTE_SPOILAGE: { label: 'ضایعات و خرابی', color: 'bg-rose-200 text-rose-900 dark:bg-rose-900/60 dark:text-rose-200' },
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-5 shadow-xs space-y-4 transition-colors">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <h2 className="text-lg font-black text-slate-800 dark:text-slate-100 flex items-center gap-2">
              <span>📑</span> دفتر کل گردش و سوابق غیرقابل تغییر انبار (Ledger)
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
              منبع حقیقت کلیه تحرکات انبارداری، شامل ثبت قطعی ورود، مصارف خودکار، تعدیلات و بازگشت‌های ابطال
            </p>
          </div>
        </div>

        {/* Filter controls */}
        <div className="pt-2 border-t border-slate-100 dark:border-slate-800 flex flex-wrap items-center gap-3">
          <div className="flex-1 min-w-[200px]">
            <select
              value={filterItemId}
              onChange={(e) => setFilterItemId(e.target.value)}
              className="w-full text-xs p-2.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none"
            >
              <option value="">همه اقلام کالا</option>
              {items.map((it) => (
                <option key={it.id} value={it.id}>
                  {it.name} ({it.unit})
                </option>
              ))}
            </select>
          </div>

          <div>
            <select
              value={filterType}
              onChange={(e) => setFilterType(e.target.value)}
              className="text-xs p-2.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none"
            >
              <option value="">همه انواع رویدادها</option>
              <option value="RECEIPT">ورود خرید (RECEIPT)</option>
              <option value="CONSUMPTION">مصرف فاکتور (CONSUMPTION)</option>
              <option value="REVERSAL">بازگشت ابطال (REVERSAL)</option>
              <option value="MANUAL_INCREASE">افزایش دستی (MANUAL_INCREASE)</option>
              <option value="MANUAL_DECREASE">کاهش دستی (MANUAL_DECREASE)</option>
              <option value="COUNT_CORRECTION">انبارگردانی (COUNT_CORRECTION)</option>
              <option value="WASTE_SPOILAGE">ضایعات و خرابی (WASTE_SPOILAGE)</option>
            </select>
          </div>

          <div>
            <input
              type="text"
              value={filterInvoiceId}
              onChange={(e) => setFilterInvoiceId(e.target.value)}
              placeholder="فیلتر بر اساس شماره فاکتور..."
              className="text-xs p-2.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none w-44"
            />
          </div>

          {(filterItemId || filterType || filterInvoiceId) && (
            <button
              onClick={() => {
                setFilterItemId('');
                setFilterType('');
                setFilterInvoiceId('');
              }}
              className="text-xs text-rose-600 hover:underline font-bold px-2 py-1"
            >
              پاکسازی فیلترها
            </button>
          )}
        </div>
      </div>

      {/* Ledger Table */}
      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl shadow-xs overflow-hidden transition-colors">
        <div className="p-4 border-b border-slate-100 dark:border-slate-800 flex items-center justify-between">
          <h3 className="font-extrabold text-sm text-slate-800 dark:text-slate-100">
            تراکنش‌های ثبت‌شده در دفتر کل ({toPersianDigits(transactions.length)} رکورد)
          </h3>
        </div>

        {loading ? (
          <div className="flex items-center justify-center p-12">
            <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-amber-600"></div>
          </div>
        ) : transactions.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full text-right text-xs">
              <thead className="bg-slate-50 dark:bg-slate-800/80 border-b border-slate-200 dark:border-slate-800 text-slate-500 font-bold">
                <tr>
                  <th className="py-3 px-4">کد رهگیری</th>
                  <th className="py-3 px-4">کالای انبار</th>
                  <th className="py-3 px-4">نوع عملیات</th>
                  <th className="py-3 px-4">تغییر موجودی</th>
                  <th className="py-3 px-4">قبل</th>
                  <th className="py-3 px-4">بعد</th>
                  <th className="py-3 px-4">بهای واحد اسنپ‌شات</th>
                  <th className="py-3 px-4">ارزش کل</th>
                  <th className="py-3 px-4">فاکتور / رسید</th>
                  <th className="py-3 px-4">شرح رویداد</th>
                  <th className="py-3 px-4">کاربر</th>
                  <th className="py-3 px-4">تاریخ و زمان</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60 font-medium">
                {transactions.map((tx) => {
                  const isPos = parseFloat(tx.quantity_change) > 0;
                  const badge = txTypeBadges[tx.transaction_type] || {
                    label: tx.transaction_type,
                    color: 'bg-slate-100 text-slate-700',
                  };

                  return (
                    <tr key={tx.id} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/40">
                      <td className="py-3.5 px-4 font-mono text-[11px] text-slate-400">
                        {tx.transaction_number}
                      </td>
                      <td className="py-3.5 px-4 font-bold text-slate-800 dark:text-slate-100">
                        <Link
                          href={`/inventory/items/${tx.item_id}`}
                          className="hover:text-amber-600 hover:underline"
                        >
                          {tx.item_name}
                        </Link>
                      </td>
                      <td className="py-3.5 px-4">
                        <span className={`px-2 py-0.5 rounded-md text-[10px] font-bold ${badge.color}`}>
                          {badge.label}
                        </span>
                      </td>
                      <td
                        className={`py-3.5 px-4 font-black dir-ltr text-right ${
                          isPos ? 'text-emerald-600 dark:text-emerald-400' : 'text-rose-600 dark:text-rose-400'
                        }`}
                      >
                        {isPos ? '+' : ''}
                        {toPersianDigits(String(tx.quantity_change))} {tx.item_unit}
                      </td>
                      <td className="py-3.5 px-4 text-slate-400">{toPersianDigits(String(tx.quantity_before))}</td>
                      <td className="py-3.5 px-4 font-bold text-slate-800 dark:text-slate-200">
                        {toPersianDigits(String(tx.quantity_after))}
                      </td>
                      <td className="py-3.5 px-4 text-slate-600 dark:text-slate-400">
                        {formatPrice(tx.unit_cost_snapshot)}
                      </td>
                      <td className="py-3.5 px-4 font-bold text-slate-700 dark:text-slate-300">
                        {formatPrice(tx.total_value_snapshot)}
                      </td>
                      <td className="py-3.5 px-4 text-slate-500">
                        {tx.invoice_id ? (
                          <span className="text-blue-600 font-bold">فاکتور #{tx.invoice_id}</span>
                        ) : tx.receipt_id ? (
                          <Link href={`/inventory/receipts`} className="text-amber-600 font-bold hover:underline">
                            رسید #{tx.receipt_id}
                          </Link>
                        ) : (
                          '—'
                        )}
                      </td>
                      <td className="py-3.5 px-4 text-slate-600 dark:text-slate-400 max-w-xs truncate">
                        {tx.reason || tx.notes || '—'}
                      </td>
                      <td className="py-3.5 px-4 text-slate-400 text-[11px]">{tx.created_by_name || 'سیستم'}</td>
                      <td className="py-3.5 px-4 text-slate-400 text-[11px] whitespace-nowrap">
                        {formatDate(tx.created_at)}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="text-center py-16 text-slate-400 space-y-2">
            <span className="text-4xl block">📑</span>
            <p className="text-sm font-bold">هیچ تراکنشی با فیلترهای مشخص‌شده یافت نشد.</p>
          </div>
        )}
      </div>
    </div>
  );
}
