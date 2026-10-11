'use client';

import { useState, useEffect } from 'react';
import { api } from '@/lib/api';
import { toPersianDigits } from '@/lib/utils';
import { showToast } from '@/components/Toast';

export default function StockAdjustmentsPage() {
  const [transactions, setTransactions] = useState<any[]>([]);
  const [items, setItems] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  // Filter
  const [filterItemId, setFilterItemId] = useState('');

  // Modal
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [selectedItemId, setSelectedItemId] = useState('');
  const [quantityChange, setQuantityChange] = useState('');
  const [reason, setReason] = useState('انبارگردانی و اصلاح مغایرت');
  const [notes, setNotes] = useState('');
  const [savingAdj, setSavingAdj] = useState(false);

  useEffect(() => {
    loadData();
    loadItems();
  }, [filterItemId]);

  async function loadData() {
    setLoading(true);
    try {
      const data = await api.inventory.getTransactions({
        item_id: filterItemId ? Number(filterItemId) : undefined,
        limit: 100,
      });
      // Filter for manual adjustments, corrections, waste
      const adjTypes = ['MANUAL_INCREASE', 'MANUAL_DECREASE', 'COUNT_CORRECTION', 'WASTE_SPOILAGE'];
      const filtered = data.filter((t: any) => adjTypes.includes(t.transaction_type));
      setTransactions(filtered);
    } catch (err: any) {
      showToast(err.message || 'خطا در بارگذاری سوابق تعدیل', 'error');
    } finally {
      setLoading(false);
    }
  }

  async function loadItems() {
    try {
      const data = await api.inventory.getItems({ is_active: true, limit: 200 });
      setItems(data);
    } catch {}
  }

  const selectedItemObj = items.find((it) => it.id === Number(selectedItemId));
  const changeNum = parseFloat(quantityChange) || 0;
  const currQty = selectedItemObj ? parseFloat(selectedItemObj.current_quantity) : 0;
  const afterQty = currQty + changeNum;

  async function handleCreateAdjustment(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedItemId) {
      showToast('لطفاً کالا را انتخاب فرمایید', 'error');
      return;
    }
    if (changeNum === 0) {
      showToast('مقدار تغییر موجودی نمی‌تواند صفر باشد', 'error');
      return;
    }
    if (afterQty < 0) {
      showToast('موجودی انبار نمی‌تواند منفی شود', 'error');
      return;
    }
    if (!reason.trim()) {
      showToast('علت تعدیل الزامی است', 'error');
      return;
    }

    setSavingAdj(true);
    try {
      await api.inventory.createAdjustment({
        item_id: Number(selectedItemId),
        quantity_change: changeNum,
        reason: reason.trim(),
        notes: notes.trim() || undefined,
      });
      showToast('تعدیل موجودی با موفقیت ثبت شد', 'success');
      setIsModalOpen(false);
      setSelectedItemId('');
      setQuantityChange('');
      setReason('انبارگردانی و اصلاح مغایرت');
      setNotes('');
      loadData();
      loadItems();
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

  const txTypeLabels: Record<string, { label: string; color: string }> = {
    MANUAL_INCREASE: { label: 'افزایش دستی', color: 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300' },
    MANUAL_DECREASE: { label: 'کاهش دستی', color: 'bg-orange-100 text-orange-800 dark:bg-orange-950/60 dark:text-orange-300' },
    COUNT_CORRECTION: { label: 'انبارگردانی و شمارش', color: 'bg-purple-100 text-purple-800 dark:bg-purple-950/60 dark:text-purple-300' },
    WASTE_SPOILAGE: { label: 'ضایعات و خرابی', color: 'bg-rose-100 text-rose-800 dark:bg-rose-950/60 dark:text-rose-300' },
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-5 shadow-xs flex flex-col sm:flex-row sm:items-center justify-between gap-4 transition-colors">
        <div>
          <h2 className="text-lg font-black text-slate-800 dark:text-slate-100">
            تعدیل دستی موجودی و انبارگردانی
          </h2>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
            ثبت اصلاح مغایرت‌های انبارگردانی، ضایعات، فساد مواد اولیه و افزایش یا کاهش مستقیم در کاردکس
          </p>
        </div>
        <button
          onClick={() => setIsModalOpen(true)}
          className="py-2.5 px-4 bg-amber-600 hover:bg-amber-700 text-white rounded-xl text-xs font-bold transition-all shadow-xs flex items-center justify-center gap-2"
        >
          <span>⚖️</span>
          <span>ثبت تعدیل جدید</span>
        </button>
      </div>

      {/* Adjustments Table */}
      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl shadow-xs overflow-hidden transition-colors">
        <div className="p-4 border-b border-slate-100 dark:border-slate-800 flex flex-wrap items-center justify-between gap-3">
          <h3 className="font-extrabold text-sm text-slate-800 dark:text-slate-100">
            سوابق ثبت‌شده تعدیلات موجودی
          </h3>
          <select
            value={filterItemId}
            onChange={(e) => setFilterItemId(e.target.value)}
            className="text-xs p-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100"
          >
            <option value="">همه اقلام کالا</option>
            {items.map((it) => (
              <option key={it.id} value={it.id}>
                {it.name}
              </option>
            ))}
          </select>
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
                  <th className="py-3 px-4">کد تراکنش</th>
                  <th className="py-3 px-4">کالای انبار</th>
                  <th className="py-3 px-4">نوع تعدیل</th>
                  <th className="py-3 px-4">مقدار تغییر</th>
                  <th className="py-3 px-4">موجودی قبل</th>
                  <th className="py-3 px-4">موجودی بعد</th>
                  <th className="py-3 px-4">علت تعدیل</th>
                  <th className="py-3 px-4">ثبت‌کننده</th>
                  <th className="py-3 px-4">تاریخ ثبت</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60 font-medium">
                {transactions.map((tx) => {
                  const isPos = parseFloat(tx.quantity_change) > 0;
                  const badge = txTypeLabels[tx.transaction_type] || {
                    label: tx.transaction_type,
                    color: 'bg-slate-100 text-slate-700',
                  };

                  return (
                    <tr key={tx.id} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/40">
                      <td className="py-3.5 px-4 font-mono text-[11px] text-slate-500">
                        {tx.transaction_number}
                      </td>
                      <td className="py-3.5 px-4 font-bold text-slate-800 dark:text-slate-100">
                        {tx.item_name}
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
                      <td className="py-3.5 px-4 text-slate-500">
                        {toPersianDigits(String(tx.quantity_before))}
                      </td>
                      <td className="py-3.5 px-4 font-bold text-slate-900 dark:text-slate-100">
                        {toPersianDigits(String(tx.quantity_after))}
                      </td>
                      <td className="py-3.5 px-4 text-slate-700 dark:text-slate-300">
                        <div>{tx.reason}</div>
                        {tx.notes && <div className="text-[10px] text-slate-400">{tx.notes}</div>}
                      </td>
                      <td className="py-3.5 px-4 text-slate-400 text-[11px]">{tx.created_by_name || 'مدیرکل'}</td>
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
            <span className="text-4xl block">⚖️</span>
            <p className="text-sm font-bold">هیچ تعدیل دستی ثبت نشده است.</p>
          </div>
        )}
      </div>

      {/* Modal: New Stock Adjustment */}
      {isModalOpen && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-3xl max-w-md w-full p-6 shadow-2xl space-y-4">
            <div className="flex items-center justify-between border-b border-slate-100 dark:border-slate-800 pb-3">
              <h3 className="font-extrabold text-base text-slate-800 dark:text-slate-100">
                ثبت تعدیل دستی موجودی کالا
              </h3>
              <button onClick={() => setIsModalOpen(false)} className="text-slate-400 hover:text-slate-600 text-lg font-bold">
                ✕
              </button>
            </div>

            <form onSubmit={handleCreateAdjustment} className="space-y-4 text-xs">
              <div>
                <label className="block font-bold text-slate-700 dark:text-slate-300 mb-1">
                  انتخاب قلم کالا *
                </label>
                <select
                  required
                  value={selectedItemId}
                  onChange={(e) => setSelectedItemId(e.target.value)}
                  className="w-full p-2.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none"
                >
                  <option value="">-- انتخاب کالا --</option>
                  {items.map((it) => (
                    <option key={it.id} value={it.id}>
                      {it.name} (موجودی فعلی: {toPersianDigits(it.current_quantity)} {it.unit})
                    </option>
                  ))}
                </select>
              </div>

              {selectedItemObj && (
                <div className="p-3 bg-slate-50 dark:bg-slate-800/80 rounded-xl space-y-1.5 border border-slate-200 dark:border-slate-700">
                  <div className="flex justify-between text-slate-600 dark:text-slate-400">
                    <span>موجودی فعلی انبار:</span>
                    <span className="font-bold text-slate-900 dark:text-slate-100">
                      {toPersianDigits(selectedItemObj.current_quantity)} {selectedItemObj.unit}
                    </span>
                  </div>
                  {quantityChange && !isNaN(changeNum) && (
                    <div className="flex justify-between font-bold text-amber-700 dark:text-amber-400 pt-1 border-t border-slate-200 dark:border-slate-700">
                      <span>موجودی پس از تعدیل:</span>
                      <span className={afterQty < 0 ? 'text-rose-600' : ''}>
                        {toPersianDigits(String(afterQty))} {selectedItemObj.unit}
                      </span>
                    </div>
                  )}
                  {afterQty < 0 && (
                    <div className="text-[11px] text-rose-600 font-bold pt-1">
                      ⚠️ خطا: موجودی انبار نمی‌تواند به مقدار منفی برسد!
                    </div>
                  )}
                </div>
              )}

              <div>
                <label className="block font-bold text-slate-700 dark:text-slate-300 mb-1">
                  مقدار تغییر ({selectedItemObj?.unit || 'واحد کالا'}) *
                </label>
                <input
                  type="number"
                  step="any"
                  required
                  value={quantityChange}
                  onChange={(e) => setQuantityChange(e.target.value)}
                  placeholder="مثبت برای افزودن (مثال: 50)، منفی برای کسر (مثال: 15-)"
                  className="w-full p-2.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none"
                />
                <span className="text-[10px] text-slate-400">
                  جهت کسر موجودی از علامت منفی (-) استفاده فرمایید.
                </span>
              </div>

              <div>
                <label className="block font-bold text-slate-700 dark:text-slate-300 mb-1">
                  علت تعدیل موجودی *
                </label>
                <select
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  className="w-full p-2.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none mb-1.5"
                >
                  <option value="انبارگردانی و اصلاح مغایرت">انبارگردانی و اصلاح مغایرت</option>
                  <option value="ضایعات و خرابی مواد اولیه">ضایعات و خرابی مواد اولیه</option>
                  <option value="فساد یا انقضای تاریخ مصرف">فساد یا انقضای تاریخ مصرف</option>
                  <option value="کشف اضافه بار در انبار">کشف اضافه بار در انبار</option>
                  <option value="شکستگی و آسیب‌دیدگی حین جابجایی">شکستگی و آسیب‌دیدگی حین جابجایی</option>
                  <option value="سایر موارد">سایر موارد (توضیح در یادداشت)</option>
                </select>
              </div>

              <div>
                <label className="block font-bold text-slate-700 dark:text-slate-300 mb-1">
                  یادداشت تکمیلی
                </label>
                <textarea
                  rows={2}
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  placeholder="توضیحات تکمیلی پیرامون علت تعدیل..."
                  className="w-full p-2.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none"
                />
              </div>

              <div className="flex items-center justify-end gap-2 pt-2 border-t border-slate-100 dark:border-slate-800">
                <button
                  type="button"
                  onClick={() => setIsModalOpen(false)}
                  className="px-4 py-2 bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 text-slate-700 dark:text-slate-300 rounded-xl font-bold"
                >
                  انصراف
                </button>
                <button
                  type="submit"
                  disabled={savingAdj || afterQty < 0}
                  className="px-5 py-2.5 bg-amber-600 hover:bg-amber-700 disabled:opacity-50 text-white rounded-xl font-bold shadow-xs flex items-center gap-1.5"
                >
                  {savingAdj ? 'در حال ثبت...' : 'ثبت قطعی تعدیل'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
