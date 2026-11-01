'use client';

import { useState, useEffect } from 'react';
import Link from 'next/link';
import { useParams, useRouter } from 'next/navigation';
import { api } from '@/lib/api';
import { toPersianDigits, toJalaliDisplay } from '@/lib/utils';
import { showToast } from '@/components/Toast';

export default function ItemDetailPage() {
  const params = useParams();
  const router = useRouter();
  const itemId = Number(params?.id);

  const [item, setItem] = useState<any>(null);
  const [transactions, setTransactions] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  // Quick Adjustment Modal
  const [isAdjOpen, setIsAdjOpen] = useState(false);
  const [adjChange, setAdjChange] = useState('');
  const [adjReason, setAdjReason] = useState('');
  const [adjNotes, setAdjNotes] = useState('');
  const [savingAdj, setSavingAdj] = useState(false);

  useEffect(() => {
    if (itemId) {
      loadData();
    }
  }, [itemId]);

  async function loadData() {
    setLoading(true);
    try {
      const [itemData, txData] = await Promise.all([
        api.inventory.getItem(itemId),
        api.inventory.getItemTransactions(itemId, { limit: 200 }),
      ]);
      setItem(itemData);
      setTransactions(txData);
    } catch (err: any) {
      showToast(err.message || 'خطا در بارگذاری کاردکس کالا', 'error');
    } finally {
      setLoading(false);
    }
  }

  async function handleQuickAdjustment(e: React.FormEvent) {
    e.preventDefault();
    const changeNum = parseFloat(adjChange);
    if (isNaN(changeNum) || changeNum === 0) {
      showToast('مقدار تغییر نمی‌تواند صفر یا خالی باشد', 'error');
      return;
    }
    if (!adjReason.trim()) {
      showToast('علت تعدیل موجودی الزامی است', 'error');
      return;
    }

    setSavingAdj(true);
    try {
      await api.inventory.createAdjustment({
        item_id: itemId,
        quantity_change: changeNum,
        reason: adjReason.trim(),
        notes: adjNotes.trim() || undefined,
      });
      showToast('تعدیل موجودی با موفقیت ثبت شد', 'success');
      setIsAdjOpen(false);
      setAdjChange('');
      setAdjReason('');
      setAdjNotes('');
      loadData();
    } catch (err: any) {
      showToast(err.message || 'خطا در ثبت تعدیل', 'error');
    } finally {
      setSavingAdj(false);
    }
  }

  function formatPrice(val: any) {
    if (!val) return '۰';
    const num = typeof val === 'number' ? val : parseFloat(String(val)) || 0;
    return toPersianDigits(Math.round(num).toLocaleString('fa-IR'));
  }

  function formatQty(qty: any, unit: string) {
    const num = parseFloat(String(qty)) || 0;
    return `${toPersianDigits(String(num))} ${unit}`;
  }

  function formatDate(iso: string) {
    if (!iso) return "—";
    try {
      return toJalaliDisplay(iso, true);
    } catch {
      try {
        const d = new Date(iso);
        return toPersianDigits(
          d.toLocaleDateString('fa-IR', {
            year: 'numeric',
            month: '2-digit',
            day: '2-digit',
            hour: '2-digit',
            minute: '2-digit',
          })
        );
      } catch {
        return iso;
      }
    }
  }

  const txTypeLabels: Record<string, { label: string; color: string }> = {
    RECEIPT: { label: 'ورود خرید', color: 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300' },
    CONSUMPTION: { label: 'مصرف فاکتور کافه', color: 'bg-rose-100 text-rose-800 dark:bg-rose-950/60 dark:text-rose-300' },
    REVERSAL: { label: 'بازگشت به انبار (ابطال)', color: 'bg-blue-100 text-blue-800 dark:bg-blue-950/60 dark:text-blue-300' },
    MANUAL_INCREASE: { label: 'افزایش دستی', color: 'bg-teal-100 text-teal-800 dark:bg-teal-950/60 dark:text-teal-300' },
    MANUAL_DECREASE: { label: 'کاهش دستی', color: 'bg-orange-100 text-orange-800 dark:bg-orange-950/60 dark:text-orange-300' },
    COUNT_CORRECTION: { label: 'انبارگردانی و اصلاح', color: 'bg-purple-100 text-purple-800 dark:bg-purple-950/60 dark:text-purple-300' },
    WASTE_SPOILAGE: { label: 'ضایعات و خرابی', color: 'bg-rose-200 text-rose-900 dark:bg-rose-900/60 dark:text-rose-200' },
  };

  if (loading && !item) {
    return (
      <div className="flex items-center justify-center min-h-[300px]">
        <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-amber-600"></div>
      </div>
    );
  }

  if (!item) {
    return (
      <div className="bg-white dark:bg-slate-900 p-8 rounded-2xl text-center space-y-3">
        <p className="text-sm font-bold text-slate-700 dark:text-slate-300">کالای انبار یافت نشد.</p>
        <Link href="/inventory/items" className="text-xs text-amber-600 font-bold hover:underline">
          بازگشت به لیست اقلام
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Header & Back */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <Link
            href="/inventory/items"
            className="p-2 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl text-slate-600 dark:text-slate-300 hover:bg-slate-50 text-xs font-bold transition-all shadow-xs"
          >
            ← بازگشت
          </Link>
          <div>
            <div className="flex items-center gap-2">
              <h2 className="text-lg font-black text-slate-800 dark:text-slate-100">
                کاردکس گردش کالا: {item.name}
              </h2>
              <span className="text-xs font-mono bg-slate-100 dark:bg-slate-800 px-2 py-0.5 rounded-md text-slate-600 dark:text-slate-400">
                {item.sku || `ITEM-${item.id}`}
              </span>
            </div>
            <p className="text-xs text-slate-400 mt-0.5">
              دسته‌بندی: {item.category} | واحد پایه: {item.unit}
            </p>
          </div>
        </div>

        <button
          onClick={() => setIsAdjOpen(true)}
          className="px-4 py-2.5 bg-amber-600 hover:bg-amber-700 text-white rounded-xl text-xs font-bold transition-all shadow-xs flex items-center gap-1.5"
        >
          <span>⚖️</span> ثبت تعدیل دستی
        </button>
      </div>

      {/* Item Overview Metrics */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-4 shadow-xs">
          <div className="text-[11px] font-bold text-slate-400">موجودی فعلی انبار</div>
          <div className="text-xl font-black text-slate-900 dark:text-slate-100 mt-1">
            {formatQty(item.current_quantity, item.unit)}
          </div>
          <div className="mt-1 text-[10px] text-slate-400">
            حد بحرانی: {formatQty(item.critical_threshold, item.unit)}
          </div>
        </div>

        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-4 shadow-xs">
          <div className="text-[11px] font-bold text-slate-400">بهای واحد میانگین (WAC)</div>
          <div className="text-xl font-black text-slate-900 dark:text-slate-100 mt-1">
            {formatPrice(item.average_unit_cost)}
          </div>
          <div className="mt-1 text-[10px] text-slate-400">تومان به ازای هر {item.unit}</div>
        </div>

        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-4 shadow-xs">
          <div className="text-[11px] font-bold text-slate-400">ارزش کل موجودی</div>
          <div className="text-xl font-black text-emerald-700 dark:text-emerald-400 mt-1">
            {formatPrice(item.total_inventory_value)}
          </div>
          <div className="mt-1 text-[10px] text-slate-400">تومان بر اساس بهای تمام‌شده</div>
        </div>

        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-4 shadow-xs">
          <div className="text-[11px] font-bold text-slate-400">وضعیت موجودی</div>
          <div className="mt-2">
            {item.stock_status === 'OUT_OF_STOCK' ? (
              <span className="bg-rose-100 text-rose-800 px-3 py-1 rounded-full text-xs font-black">
                🚫 ناموجود
              </span>
            ) : item.stock_status === 'LOW_STOCK' ? (
              <span className="bg-amber-100 text-amber-800 px-3 py-1 rounded-full text-xs font-black">
                ⚠️ کمبود موجودی
              </span>
            ) : (
              <span className="bg-emerald-100 text-emerald-800 px-3 py-1 rounded-full text-xs font-black">
                ✓ موجودی کافی
              </span>
            )}
          </div>
        </div>
      </div>

      {/* Cardex Transactions Table */}
      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl shadow-xs overflow-hidden transition-colors">
        <div className="p-4 border-b border-slate-100 dark:border-slate-800 flex items-center justify-between">
          <h3 className="font-extrabold text-sm text-slate-800 dark:text-slate-100 flex items-center gap-2">
            <span>📑</span> سوابق کامل کاردکس و گردش‌های این کالا ({toPersianDigits(transactions.length)} رکورد)
          </h3>
          <Link
            href={`/inventory/reports?item_id=${item.id}`}
            className="text-xs text-amber-600 dark:text-amber-400 font-bold hover:underline"
          >
            گزارش تراز و چاپ ←
          </Link>
        </div>

        {transactions.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full text-right text-xs">
              <thead className="bg-slate-50 dark:bg-slate-800/80 border-b border-slate-200 dark:border-slate-800 text-slate-500 font-bold">
                <tr>
                  <th className="py-3 px-4">شماره تراکنش</th>
                  <th className="py-3 px-4">نوع عملیات</th>
                  <th className="py-3 px-4">تغییر موجودی</th>
                  <th className="py-3 px-4">قبل</th>
                  <th className="py-3 px-4">بعد</th>
                  <th className="py-3 px-4">بهای واحد</th>
                  <th className="py-3 px-4">مرجع / فاکتور</th>
                  <th className="py-3 px-4">علت و توضیحات</th>
                  <th className="py-3 px-4">کاربر</th>
                  <th className="py-3 px-4">تاریخ و زمان</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60 font-medium">
                {transactions.map((tx) => {
                  const isPositive = parseFloat(tx.quantity_change) > 0;
                  const typeBadge = txTypeLabels[tx.transaction_type] || {
                    label: tx.transaction_type,
                    color: 'bg-slate-100 text-slate-700',
                  };

                  return (
                    <tr key={tx.id} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/40">
                      <td className="py-3 px-4 font-mono text-[11px] text-slate-500">
                        {tx.transaction_number}
                      </td>
                      <td className="py-3 px-4">
                        <span className={`px-2 py-0.5 rounded-md text-[10px] font-bold ${typeBadge.color}`}>
                          {typeBadge.label}
                        </span>
                      </td>
                      <td
                        className={`py-3 px-4 font-black dir-ltr text-right ${
                          isPositive ? 'text-emerald-600 dark:text-emerald-400' : 'text-rose-600 dark:text-rose-400'
                        }`}
                      >
                        {isPositive ? '+' : ''}
                        {toPersianDigits(String(tx.quantity_change))} {item.unit}
                      </td>
                      <td className="py-3 px-4 text-slate-500">{toPersianDigits(String(tx.quantity_before))}</td>
                      <td className="py-3 px-4 font-bold text-slate-800 dark:text-slate-200">
                        {toPersianDigits(String(tx.quantity_after))}
                      </td>
                      <td className="py-3 px-4 text-slate-600 dark:text-slate-300">
                        {formatPrice(tx.unit_cost_snapshot)}
                      </td>
                      <td className="py-3 px-4 text-slate-500">
                        {tx.invoice_id ? (
                          <Link href={`/invoices`} className="text-blue-600 hover:underline">
                            فاکتور #{tx.invoice_id}
                          </Link>
                        ) : tx.receipt_id ? (
                          <Link href={`/inventory/receipts`} className="text-amber-600 hover:underline">
                            رسید خرید #{tx.receipt_id}
                          </Link>
                        ) : (
                          '—'
                        )}
                      </td>
                      <td className="py-3 px-4 text-slate-600 dark:text-slate-400 max-w-xs truncate">
                        {tx.reason || tx.notes || '—'}
                      </td>
                      <td className="py-3 px-4 text-slate-400 text-[11px]">{tx.created_by_name || 'سیستم'}</td>
                      <td className="py-3 px-4 text-slate-400 text-[11px] whitespace-nowrap">
                        {tx.created_at_jalali || formatDate(tx.created_at)}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="text-center py-12 text-slate-400 text-xs">
            هیچ گردش کالایی برای این قلم ثبت نشده است.
          </div>
        )}
      </div>

      {/* Quick Adjustment Modal */}
      {isAdjOpen && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-3xl max-w-md w-full p-6 shadow-2xl space-y-4">
            <div className="flex items-center justify-between border-b border-slate-100 dark:border-slate-800 pb-3">
              <h3 className="font-extrabold text-sm text-slate-800 dark:text-slate-100">
                تعدیل دستی موجودی «{item.name}»
              </h3>
              <button onClick={() => setIsAdjOpen(false)} className="text-slate-400 hover:text-slate-600 text-lg font-bold">
                ✕
              </button>
            </div>

            <form onSubmit={handleQuickAdjustment} className="space-y-3 text-xs">
              <div className="p-3 bg-slate-50 dark:bg-slate-800 rounded-xl space-y-1">
                <div className="flex justify-between text-slate-500">
                  <span>موجودی فعلی:</span>
                  <span className="font-bold text-slate-800 dark:text-slate-200">
                    {formatQty(item.current_quantity, item.unit)}
                  </span>
                </div>
                {adjChange && !isNaN(parseFloat(adjChange)) && (
                  <div className="flex justify-between font-bold text-amber-700 dark:text-amber-400 pt-1 border-t border-slate-200 dark:border-slate-700">
                    <span>موجودی پس از تعدیل:</span>
                    <span>
                      {formatQty(parseFloat(item.current_quantity) + parseFloat(adjChange), item.unit)}
                    </span>
                  </div>
                )}
              </div>

              <div>
                <label className="block font-bold text-slate-700 dark:text-slate-300 mb-1">
                  مقدار تغییر ({item.unit}) *
                </label>
                <input
                  type="number"
                  step="any"
                  required
                  value={adjChange}
                  onChange={(e) => setAdjChange(e.target.value)}
                  placeholder="مثبت جهت افزایش، منفی جهت کسر (مثال: 50 یا -10)"
                  className="w-full p-2.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none"
                />
                <span className="text-[10px] text-slate-400">
                  برای کسر موجودی، عدد منفی وارد فرمایید (مانند ۲.۵-).
                </span>
              </div>

              <div>
                <label className="block font-bold text-slate-700 dark:text-slate-300 mb-1">
                  علت تعدیل *
                </label>
                <input
                  type="text"
                  required
                  value={adjReason}
                  onChange={(e) => setAdjReason(e.target.value)}
                  placeholder="اصلاح انبارگردانی، ضایعات، کشف کسری یا اضافه"
                  className="w-full p-2.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none"
                />
              </div>

              <div>
                <label className="block font-bold text-slate-700 dark:text-slate-300 mb-1">
                  یادداشت تکمیلی
                </label>
                <textarea
                  rows={2}
                  value={adjNotes}
                  onChange={(e) => setAdjNotes(e.target.value)}
                  className="w-full p-2.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none"
                />
              </div>

              <div className="flex items-center justify-end gap-2 pt-2 border-t border-slate-100 dark:border-slate-800">
                <button
                  type="button"
                  onClick={() => setIsAdjOpen(false)}
                  className="px-4 py-2 bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 text-slate-600 dark:text-slate-300 rounded-xl font-bold"
                >
                  انصراف
                </button>
                <button
                  type="submit"
                  disabled={savingAdj}
                  className="px-5 py-2 bg-amber-600 hover:bg-amber-700 text-white rounded-xl font-bold shadow-xs"
                >
                  {savingAdj ? 'در حال ثبت...' : 'ثبت تعدیل در کاردکس'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
