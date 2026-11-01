'use client';

import { useState, useEffect } from 'react';
import Link from 'next/link';
import { api } from '@/lib/api';
import { toPersianDigits, formatDateTime, toJalaliDisplay } from '@/lib/utils';
import { showToast } from '@/components/Toast';
import { canAccessManagement, getStoredUser } from '@/lib/auth';

export default function InventoryTransactionsPage() {
  const [transactions, setTransactions] = useState<any[]>([]);
  const [items, setItems] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  // Filters
  const [filterItemId, setFilterItemId] = useState('');
  const [filterType, setFilterType] = useState('');
  const [filterInvoiceId, setFilterInvoiceId] = useState('');

  // Modals state
  const [viewTx, setViewTx] = useState<any | null>(null);
  const [deleteTx, setDeleteTx] = useState<any | null>(null);
  const [deleteReason, setDeleteReason] = useState('');
  const [deleting, setDeleting] = useState(false);

  const currentUser = getStoredUser();
  const isMgmt = canAccessManagement(currentUser?.role);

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
    if (!iso) return '—';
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

  async function handleConfirmDelete(e: React.FormEvent) {
    e.preventDefault();
    if (!deleteTx) return;

    setDeleting(true);
    try {
      const res = await api.inventory.deleteTransaction(deleteTx.id, deleteReason.trim() || undefined);
      showToast(res.message || 'تراکنش با موفقیت حذف شد و اثر موجودی تعدیل گردید', 'success');
      setDeleteTx(null);
      setDeleteReason('');
      await loadTransactions();
    } catch (err: any) {
      showToast(err.message || 'خطا در حذف تراکنش انبار', 'error');
    } finally {
      setDeleting(false);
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
              <span>📑</span> دفتر کل گردش و سوابق انبار (Ledger)
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
              منبع حقیقت کلیه تحرکات انبارداری، شامل ثبت قطعی ورود، مصارف فاکتورها، تعدیلات و قابلیت حذف و اصلاح امن
            </p>
          </div>

          <div className="flex items-center gap-2">
            <Link
              href="/inventory/reports"
              className="py-2 px-3.5 bg-amber-50 hover:bg-amber-100 text-amber-900 text-xs font-bold rounded-xl border border-amber-200 shadow-2xs flex items-center gap-1.5 transition-all"
            >
              <span>📈</span> کاردکس و تراز گردش کالا
            </Link>
          </div>
        </div>

        {/* Filter controls */}
        <div className="pt-2 border-t border-slate-100 dark:border-slate-800 flex flex-wrap items-center gap-3">
          <div className="flex-1 min-w-[200px]">
            <select
              value={filterItemId}
              onChange={(e) => setFilterItemId(e.target.value)}
              className="w-full text-xs p-2.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100 font-bold"
            >
              <option value="">همه اقلام کالا</option>
              {items.map((it) => (
                <option key={it.id} value={it.id}>
                  {it.name} ({it.unit})
                </option>
              ))}
            </select>
          </div>

          <div className="w-48">
            <select
              value={filterType}
              onChange={(e) => setFilterType(e.target.value)}
              className="w-full text-xs p-2.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100 font-bold"
            >
              <option value="">همه انواع عملیات</option>
              <option value="RECEIPT">ورود خرید (RECEIPT)</option>
              <option value="CONSUMPTION">مصرف فاکتور (CONSUMPTION)</option>
              <option value="REVERSAL">بازگشت ابطال (REVERSAL)</option>
              <option value="MANUAL_INCREASE">افزایش دستی (MANUAL_INCREASE)</option>
              <option value="MANUAL_DECREASE">کاهش دستی (MANUAL_DECREASE)</option>
              <option value="COUNT_CORRECTION">انبارگردانی (COUNT_CORRECTION)</option>
              <option value="WASTE_SPOILAGE">ضایعات و فساد (WASTE_SPOILAGE)</option>
            </select>
          </div>

          <div className="w-36">
            <input
              type="number"
              placeholder="شماره فاکتور..."
              value={filterInvoiceId}
              onChange={(e) => setFilterInvoiceId(e.target.value)}
              className="w-full text-xs p-2.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100 font-mono text-left"
            />
          </div>

          {(filterItemId || filterType || filterInvoiceId) && (
            <button
              onClick={() => {
                setFilterItemId('');
                setFilterType('');
                setFilterInvoiceId('');
              }}
              className="text-xs text-rose-500 hover:text-rose-700 font-bold py-2 px-3 hover:bg-rose-50 rounded-xl transition-all"
            >
              پاک‌سازی فیلترها
            </button>
          )}
        </div>
      </div>

      {/* Ledger Table */}
      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl shadow-xs overflow-hidden transition-colors">
        <div className="p-4 border-b border-slate-100 dark:border-slate-800 flex items-center justify-between">
          <h3 className="font-extrabold text-sm text-slate-800 dark:text-slate-100">
            تراکنش‌های فعال دفتر کل ({toPersianDigits(transactions.length)} رکورد)
          </h3>
          <span className="text-[11px] text-slate-400">
            کلیه تاریخ‌ها به تقویم هجری شمسی نمایش داده می‌شوند
          </span>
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
                  <th className="py-3 px-4">بهای واحد</th>
                  <th className="py-3 px-4">ارزش کل</th>
                  <th className="py-3 px-4">فاکتور / رسید</th>
                  <th className="py-3 px-4">شرح رویداد</th>
                  <th className="py-3 px-4">کاربر</th>
                  <th className="py-3 px-4">تاریخ و زمان (شمسی)</th>
                  <th className="py-3 px-4 text-center">عملیات</th>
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
                      <td className="py-3.5 px-4 text-slate-600 dark:text-slate-300 text-[11px] font-mono whitespace-nowrap">
                        {tx.created_at_jalali || formatDate(tx.created_at)}
                      </td>
                      <td className="py-3.5 px-4 text-center whitespace-nowrap">
                        <div className="flex items-center justify-center gap-1">
                          <button
                            type="button"
                            onClick={() => setViewTx(tx)}
                            className="p-1.5 text-slate-500 hover:text-amber-700 hover:bg-amber-50 rounded-lg text-xs transition-all"
                            title="مشاهده جزئیات تراکنش"
                          >
                            👁️
                          </button>
                          {isMgmt && (
                            <button
                              type="button"
                              onClick={() => {
                                setDeleteTx(tx);
                                setDeleteReason('');
                              }}
                              className="p-1.5 text-rose-500 hover:text-rose-700 hover:bg-rose-50 rounded-lg text-xs transition-all"
                              title="حذف / ابطال تراکنش و اصلاح موجودی"
                            >
                              🗑️
                            </button>
                          )}
                        </div>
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

      {/* 1. Transaction Detail Modal */}
      {viewTx && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-fadeIn">
          <div className="bg-white dark:bg-slate-900 rounded-2xl shadow-2xl max-w-md w-full p-6 border border-slate-100 dark:border-slate-800 text-xs space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-slate-100 dark:border-slate-800">
              <h3 className="font-extrabold text-sm text-slate-900 dark:text-slate-100 flex items-center gap-2">
                <span>📑</span>
                <span>جزئیات تراکنش انبار:</span>
                <span className="font-mono text-amber-800">{viewTx.transaction_number}</span>
              </h3>
              <button
                type="button"
                onClick={() => setViewTx(null)}
                className="text-slate-400 hover:text-slate-600 text-lg leading-none"
              >
                ✕
              </button>
            </div>

            <div className="space-y-2.5 bg-slate-50 dark:bg-slate-800 p-4 rounded-xl border border-slate-200 dark:border-slate-700">
              <div className="flex justify-between">
                <span className="text-slate-500">کالای انبار:</span>
                <strong className="text-slate-900 dark:text-slate-100">{viewTx.item_name}</strong>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">نوع عملیات:</span>
                <span className="font-bold">{txTypeBadges[viewTx.transaction_type]?.label || viewTx.transaction_type}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">میزان تغییر موجودی:</span>
                <strong className="font-mono dir-ltr">{toPersianDigits(String(viewTx.quantity_change))} {viewTx.item_unit}</strong>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">موجودی قبل / بعد:</span>
                <span className="font-mono">{toPersianDigits(String(viewTx.quantity_before))} ← {toPersianDigits(String(viewTx.quantity_after))}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">بهای واحد اسنپ‌شات:</span>
                <span className="font-mono">{formatPrice(viewTx.unit_cost_snapshot)}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">ارزش کل تراکنش:</span>
                <strong className="font-mono text-emerald-700">{formatPrice(viewTx.total_value_snapshot)}</strong>
              </div>
              {viewTx.invoice_id && (
                <div className="flex justify-between">
                  <span className="text-slate-500">فاکتور متصل:</span>
                  <span className="text-blue-600 font-bold">فاکتور #{viewTx.invoice_id}</span>
                </div>
              )}
              {viewTx.receipt_id && (
                <div className="flex justify-between">
                  <span className="text-slate-500">رسید خرید متصل:</span>
                  <span className="text-amber-700 font-bold">رسید #{viewTx.receipt_id}</span>
                </div>
              )}
              <div className="flex justify-between">
                <span className="text-slate-500">ثبت‌کننده:</span>
                <span>{viewTx.created_by_name || 'سیستم'}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">تاریخ و زمان (شمسی):</span>
                <span className="font-mono font-bold text-slate-800 dark:text-slate-200">
                  {viewTx.created_at_jalali || formatDate(viewTx.created_at)}
                </span>
              </div>
              {viewTx.reason && (
                <div className="pt-2 border-t border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300">
                  <span className="font-bold block mb-0.5">علت / شرح رویداد:</span>
                  <p>{viewTx.reason}</p>
                </div>
              )}
            </div>

            <div className="flex justify-end pt-2">
              <button
                type="button"
                onClick={() => setViewTx(null)}
                className="py-2 px-5 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-xl font-bold"
              >
                بستن
              </button>
            </div>
          </div>
        </div>
      )}

      {/* 2. Delete Confirmation Modal */}
      {deleteTx && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-fadeIn">
          <form
            onSubmit={handleConfirmDelete}
            className="bg-white dark:bg-slate-900 rounded-2xl shadow-2xl max-w-md w-full p-6 border border-slate-100 dark:border-slate-800 text-xs space-y-4"
          >
            <div className="font-black text-sm text-rose-600 pb-2 border-b border-slate-100 dark:border-slate-800 flex items-center gap-2">
              <span>⚠️</span>
              <span>تایید حذف و ابطال تراکنش انبار</span>
            </div>

            <p className="text-slate-600 dark:text-slate-300 leading-relaxed text-[11px]">
              آیا از حذف تراکنش شماره <strong className="font-mono text-slate-900 dark:text-slate-100">{deleteTx.transaction_number}</strong> برای کالای{' '}
              <strong>{deleteTx.item_name}</strong> اطمینان دارید؟
            </p>

            <div className="bg-rose-50 dark:bg-rose-950/40 p-3 rounded-xl border border-rose-200 dark:border-rose-800 text-rose-900 dark:text-rose-200 text-[11px] space-y-1">
              <div className="font-bold">⚠️ هشدار یکپارچگی انبار:</div>
              <p>
                اثر این تراکنش بر روی موجودی انبار، بهای تمام‌شده و کاردکس کالا به صورت خودکار و اتمیک تعدیل خواهد شد.
              </p>
            </div>

            <div>
              <label className="block text-[11px] font-bold text-slate-700 dark:text-slate-300 mb-1">
                علت حذف یا اصلاح (اختیاری جهت درج در لاگ حسابرسی):
              </label>
              <textarea
                rows={2}
                value={deleteReason}
                onChange={(e) => setDeleteReason(e.target.value)}
                placeholder="مثلاً: ثبت اشتباه کاربر، شمارش مجدد انبار..."
                className="w-full px-3 py-2 bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-xl"
              />
            </div>

            <div className="flex gap-2 pt-2 border-t border-slate-100 dark:border-slate-800">
              <button
                type="button"
                disabled={deleting}
                onClick={() => setDeleteTx(null)}
                className="flex-1 py-2 px-3 bg-slate-100 hover:bg-slate-200 text-slate-600 rounded-xl font-bold"
              >
                انصراف
              </button>
              <button
                type="submit"
                disabled={deleting}
                className="flex-1 py-2 px-3 bg-rose-600 hover:bg-rose-700 text-white rounded-xl font-bold shadow-xs transition-all disabled:opacity-50"
              >
                {deleting ? 'در حال حذف و تعدیل موجودی...' : 'تایید حذف و اصلاح موجودی'}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
