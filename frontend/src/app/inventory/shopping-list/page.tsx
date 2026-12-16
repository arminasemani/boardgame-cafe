'use client';

import { confirmAction } from '@/components/ui/ConfirmDialog';

import { useState, useEffect } from 'react';
import { api } from '@/lib/api';
import { toPersianDigits, useCurrencyMode, currencyLabel, formatNumber, toDisplay, toBase } from '@/lib/utils';
import { showToast } from '@/components/Toast';

export default function ShoppingListPage() {
  useCurrencyMode();
  const [entries, setEntries] = useState<any[]>([]);
  const [items, setItems] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [includePurchased, setIncludePurchased] = useState(false);

  // Manual Add Modal
  const [isAddOpen, setIsAddOpen] = useState(false);
  const [selectedItemId, setSelectedItemId] = useState('');
  const [suggestedQty, setSuggestedQty] = useState('');
  const [unit, setUnit] = useState('g');
  const [estimatedCost, setEstimatedCost] = useState('');
  const [notes, setNotes] = useState('');
  const [savingAdd, setSavingAdd] = useState(false);

  // Edit Modal
  const [editingEntry, setEditingEntry] = useState<any | null>(null);
  const [editQty, setEditQty] = useState('');
  const [editCost, setEditCost] = useState('');
  const [editNotes, setEditNotes] = useState('');
  const [savingEdit, setSavingEdit] = useState(false);

  useEffect(() => {
    loadData();
    loadItems();
  }, [includePurchased]);

  async function loadData() {
    setLoading(true);
    try {
      const data = await api.inventory.getShoppingList(includePurchased);
      setEntries(data);
    } catch (err: any) {
      showToast(err.message || 'خطا در دریافت لیست خرید', 'error');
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

  async function handleAutoGenerate() {
    try {
      const res = await api.inventory.autoGenerateShoppingList();
      showToast(res.message || 'بررسی موجودی و همگام‌سازی لیست انجام شد', 'success');
      loadData();
    } catch (err: any) {
      showToast(err.message || 'خطا در همگام‌سازی لیست خرید', 'error');
    }
  }

  async function handleTogglePurchased(id: number) {
    try {
      await api.inventory.toggleShoppingListPurchased(id);
      loadData();
    } catch (err: any) {
      showToast(err.message || 'خطا در به‌روزرسانی وضعیت', 'error');
    }
  }

  async function handleDeleteEntry(id: number, name: string) {
    if (!await confirmAction(`آیا از حذف "${name}" از لیست خرید اطمینان دارید؟`)) return;
    try {
      await api.inventory.deleteShoppingListEntry(id);
      showToast('قلم از لیست خرید حذف شد', 'info');
      loadData();
    } catch (err: any) {
      showToast(err.message || 'خطا در حذف آیتم', 'error');
    }
  }

  async function handleAddManual(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedItemId) {
      showToast('لطفاً کالا را انتخاب فرمایید', 'error');
      return;
    }
    const qNum = parseFloat(suggestedQty);
    if (!qNum || qNum <= 0) {
      showToast('مقدار خرید پیشنهادی نامعتبر است', 'error');
      return;
    }

    setSavingAdd(true);
    try {
      await api.inventory.addShoppingListEntry({
        item_id: Number(selectedItemId),
        suggested_quantity: qNum,
        unit: unit.trim(),
        estimated_cost: estimatedCost ? toBase(parseFloat(estimatedCost)) : undefined,
        notes: notes.trim() || undefined,
      });
      showToast('کالا به لیست خرید افزوده شد', 'success');
      setIsAddOpen(false);
      setSelectedItemId('');
      setSuggestedQty('');
      setEstimatedCost('');
      setNotes('');
      loadData();
    } catch (err: any) {
      showToast(err.message || 'خطا در افزودن به لیست خرید', 'error');
    } finally {
      setSavingAdd(false);
    }
  }

  function openEditModal(entry: any) {
    setEditingEntry(entry);
    setEditQty(String(entry.suggested_quantity));
    setEditCost(entry.estimated_cost ? String(toDisplay(entry.estimated_cost)) : '');
    setEditNotes(entry.notes || '');
  }

  async function handleSaveEdit(e: React.FormEvent) {
    e.preventDefault();
    if (!editingEntry) return;

    setSavingEdit(true);
    try {
      await api.inventory.updateShoppingListEntry(editingEntry.id, {
        suggested_quantity: parseFloat(editQty) || editingEntry.suggested_quantity,
        estimated_cost: editCost ? toBase(parseFloat(editCost)) : null,
        notes: editNotes.trim() || null,
      });
      showToast('مشخصات قلم خرید ویرایش شد', 'success');
      setEditingEntry(null);
      loadData();
    } catch (err: any) {
      showToast(err.message || 'خطا در ویرایش آیتم', 'error');
    } finally {
      setSavingEdit(false);
    }
  }

  function formatPrice(val: any) {
    if (!val) return '—';
    return formatNumber(val) + ' ' + currencyLabel();
  }

  function formatQty(qty: any, u: string) {
    const num = parseFloat(String(qty)) || 0;
    return `${toPersianDigits(String(num))} ${u}`;
  }

  const currentDatePersian = toPersianDigits(
    new Date().toLocaleDateString('fa-IR', {
      year: 'numeric',
      month: 'long',
      day: 'numeric',
    })
  );

  return (
    <div className="space-y-6">
      {/* Screen Header & Action Bar (Hidden in Print) */}
      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-5 shadow-xs space-y-4 print:hidden transition-colors">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <h2 className="text-lg font-black text-slate-800 dark:text-slate-100 flex items-center gap-2">
              <span>🛒</span> لیست خرید و تأمین کسری اقلام انبار
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
              شناسایی خودکار اقلام زیر آستانه بحرانی، محاسبه مقادیر پیشنهادی و قالب استاندارد چاپی A4
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              onClick={handleAutoGenerate}
              className="py-2.5 px-3.5 bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 text-slate-700 dark:text-slate-200 rounded-xl text-xs font-bold transition-all flex items-center gap-1.5"
            >
              <span>🔄</span> بررسی و بروزرسانی خودکار
            </button>
            <button
              onClick={() => setIsAddOpen(true)}
              className="py-2.5 px-3.5 bg-amber-600 hover:bg-amber-700 text-white rounded-xl text-xs font-bold transition-all shadow-xs flex items-center gap-1.5"
            >
              <span>➕</span> افزودن دستی کالا
            </button>
            <button
              onClick={() => window.print()}
              className="py-2.5 px-4 bg-teal-600 hover:bg-teal-700 text-white rounded-xl text-xs font-bold transition-all shadow-xs flex items-center gap-1.5"
            >
              <span>🖨️</span> چاپ لیست خرید (A4)
            </button>
          </div>
        </div>

        <div className="pt-2 border-t border-slate-100 dark:border-slate-800 flex items-center justify-between">
          <label className="flex items-center gap-2 text-xs font-bold text-slate-600 dark:text-slate-400 cursor-pointer select-none">
            <input
              type="checkbox"
              checked={includePurchased}
              onChange={(e) => setIncludePurchased(e.target.checked)}
              className="rounded text-amber-600 focus:ring-amber-500 w-4 h-4"
            />
            <span>نمایش اقلام خریداری‌شده (تیک خورده)</span>
          </label>

          <span className="text-xs text-slate-400">
            مجموع اقلام نیازمند خرید: <strong>{toPersianDigits(entries.filter((e) => !e.is_purchased).length)}</strong> قلم
          </span>
        </div>
      </div>

      {/* Printable Sheet View */}
      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl shadow-xs p-6 print:p-0 print:border-none print:shadow-none transition-colors">
        {/* Print Header */}
        <div className="border-b-2 border-slate-800 dark:border-slate-200 pb-4 mb-5 flex items-center justify-between">
          <div>
            <div className="text-xs font-bold text-slate-400">کافه بردگیم — مدیریت انبار و زنجیره تأمین</div>
            <h1 className="text-xl sm:text-2xl font-black text-slate-900 dark:text-slate-100 mt-1">
              لیست سفارش و خرید اقلام کسری انبار
            </h1>
          </div>
          <div className="text-left text-xs font-bold text-slate-600 dark:text-slate-300 space-y-1">
            <div>تاریخ تنظیم: {currentDatePersian}</div>
            <div className="text-[11px] text-slate-400">نسخه نهایی جهت خرید مسئول تدارکات</div>
          </div>
        </div>

        {/* Table */}
        {loading ? (
          <div className="flex items-center justify-center p-12 print:hidden">
            <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-amber-600"></div>
          </div>
        ) : entries.length > 0 ? (
          <div className="overflow-x-auto print:overflow-visible">
            <table className="print-table w-full text-right text-xs border-collapse" style={{ tableLayout: 'fixed', width: '100%' }}>
              <thead>
                <tr className="border-b-2 border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-800/80 text-slate-700 dark:text-slate-300 font-extrabold">
                  <th className="py-2.5 px-3 w-10 text-center">خرید</th>
                  <th className="py-2.5 px-3 w-12 text-center">ردیف</th>
                  <th className="py-2.5 px-3">نام قلم کالا</th>
                  <th className="py-2.5 px-3">دسته‌بندی</th>
                  <th className="py-2.5 px-3 text-left">موجودی فعلی</th>
                  <th className="py-2.5 px-3 text-left">آستانه بحرانی</th>
                  <th className="py-2.5 px-3 text-left bg-amber-50 dark:bg-amber-950/40 text-amber-950 dark:text-amber-200">
                    مقدار پیشنهادی خرید
                  </th>
                  <th className="py-2.5 px-3 text-left">برآورد هزینه</th>
                  <th className="py-2.5 px-3">علت / یادداشت</th>
                  <th className="py-2.5 px-3 text-center print:hidden">عملیات</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 dark:divide-slate-800 font-medium">
                {entries.map((e, idx) => (
                  <tr
                    key={e.id}
                    className={`break-inside-avoid hover:bg-slate-50/60 dark:hover:bg-slate-800/40 transition-colors ${
                      e.is_purchased ? 'bg-slate-50/80 dark:bg-slate-800/30 text-slate-400 line-through' : ''
                    }`}
                  >
                    <td className="py-3 px-3 text-center">
                      <input
                        type="checkbox"
                        checked={e.is_purchased}
                        onChange={() => handleTogglePurchased(e.id)}
                        className="rounded text-emerald-600 focus:ring-emerald-500 w-4 h-4 cursor-pointer print:hidden"
                        title="علامت‌گذاری به عنوان خریداری‌شده"
                      />
                      <span className="hidden print:inline-block font-mono text-sm font-black">
                        {e.is_purchased ? '☑' : '☐'}
                      </span>
                    </td>
                    <td className="py-3 px-3 font-bold text-slate-400 text-center">
                      {toPersianDigits(idx + 1)}
                    </td>
                    <td className="py-3 px-3 font-black text-slate-900 dark:text-slate-100">
                      {e.item_name}
                      {e.is_auto_generated ? (
                        <span className="mr-1.5 px-1.5 py-0.2 bg-amber-100 dark:bg-amber-950/60 text-amber-800 dark:text-amber-300 rounded text-[9px] font-bold print:hidden">
                          خودکار
                        </span>
                      ) : (
                        <span className="mr-1.5 px-1.5 py-0.2 bg-blue-100 dark:bg-blue-950/60 text-blue-800 dark:text-blue-300 rounded text-[9px] font-bold print:hidden">
                          دستی
                        </span>
                      )}
                    </td>
                    <td className="py-3 px-3 text-slate-500">{e.item_category}</td>
                    <td className="py-3 px-3 font-bold text-rose-600 dark:text-rose-400">
                      {formatQty(e.current_stock, e.unit)}
                    </td>
                    <td className="py-3 px-3 text-slate-400">
                      {formatQty(e.critical_threshold, e.unit)}
                    </td>
                    <td className="py-3 px-3 font-black text-amber-900 dark:text-amber-200 bg-amber-50/70 dark:bg-amber-950/30 text-sm">
                      {formatQty(e.suggested_quantity, e.unit)}
                    </td>
                    <td className="py-3 px-3 text-slate-600 dark:text-slate-400 font-bold">
                      {formatPrice(e.estimated_cost)}
                    </td>
                    <td className="py-3 px-3 text-slate-600 dark:text-slate-400 max-w-xs">
                      {e.notes || '—'}
                    </td>
                    <td className="py-3 px-3 text-center print:hidden">
                      <div className="flex items-center justify-center gap-1">
                        <button
                          onClick={() => openEditModal(e)}
                          className="p-1 text-slate-500 hover:text-amber-600 font-bold"
                          title="ویرایش مقدار خرید"
                        >
                          ✏️
                        </button>
                        <button
                          onClick={() => handleDeleteEntry(e.id, e.item_name)}
                          className="p-1 text-slate-400 hover:text-rose-600 font-bold"
                          title="حذف از لیست"
                        >
                          ✕
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
              <tfoot>
                <tr className="bg-slate-100 dark:bg-slate-800 border-t-2 border-slate-400 print:border-black font-black text-slate-900 dark:text-slate-100 print:text-black">
                  <td colSpan={6} className="py-2.5 px-3 text-right">
                    جمع کل اقلام نیازمند خرید ({toPersianDigits(entries.filter((x) => !x.is_purchased).length)} قلم):
                  </td>
                  <td className="py-2.5 px-3 text-left font-mono">
                    {toPersianDigits(entries.length)} ردیف کل
                  </td>
                  <td className="py-2.5 px-3 text-left font-mono text-emerald-800 dark:text-emerald-300 print:text-black">
                    {formatPrice(entries.filter((x) => !x.is_purchased).reduce((acc, cur) => acc + (Number(cur.estimated_cost) || 0), 0))}
                  </td>
                  <td className="py-2.5 px-3"></td>
                  <td className="py-2.5 px-3 print:hidden"></td>
                </tr>
              </tfoot>
            </table>
          </div>
        ) : (
          <div className="text-center py-16 text-slate-400 space-y-2">
            <span className="text-4xl block">🎉</span>
            <p className="text-sm font-bold">تمام اقلام انبار دارای موجودی کافی هستند.</p>
            <p className="text-xs">هیچ کالایی زیر آستانه بحرانی قرار ندارد.</p>
          </div>
        )}

        {/* Print Footer */}
        <div className="hidden print:flex items-center justify-between border-t border-slate-300 pt-6 mt-12 text-xs text-slate-500">
          <div>امضای مسئول تدارکات و خرید: .......................................</div>
          <div>تأیید مدیرکل کافه: .......................................</div>
        </div>
      </div>

      {/* Modal: Manual Add to Shopping List */}
      {isAddOpen && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-3xl max-w-md w-full p-6 shadow-2xl space-y-4">
            <div className="flex items-center justify-between border-b border-slate-100 dark:border-slate-800 pb-3">
              <h3 className="font-extrabold text-sm text-slate-800 dark:text-slate-100">
                افزودن دستی کالا به لیست خرید
              </h3>
              <button onClick={() => setIsAddOpen(false)} className="text-slate-400 hover:text-slate-600 text-lg font-bold">
                ✕
              </button>
            </div>

            <form onSubmit={handleAddManual} className="space-y-3 text-xs">
              <div>
                <label className="block font-bold text-slate-700 dark:text-slate-300 mb-1">
                  انتخاب قلم کالا *
                </label>
                <select
                  required
                  value={selectedItemId}
                  onChange={(e) => {
                    setSelectedItemId(e.target.value);
                    const it = items.find((x) => x.id === Number(e.target.value));
                    if (it) {
                      setUnit(it.unit);
                      if (it.average_unit_cost > 0 && suggestedQty) {
                        setEstimatedCost(String(Math.round(toDisplay(parseFloat(suggestedQty) * parseFloat(it.average_unit_cost)))));
                      }
                    }
                  }}
                  className="w-full p-2.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none"
                >
                  <option value="">-- انتخاب کالا --</option>
                  {items.map((it) => (
                    <option key={it.id} value={it.id}>
                      {it.name} (موجودی: {formatQty(it.current_quantity, it.unit)})
                    </option>
                  ))}
                </select>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-bold text-slate-700 dark:text-slate-300 mb-1">
                    مقدار خرید *
                  </label>
                  <input
                    type="number"
                    step="any"
                    required
                    value={suggestedQty}
                    onChange={(e) => setSuggestedQty(e.target.value)}
                    placeholder="مثال: 5"
                    className="w-full p-2.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none"
                  />
                </div>
                <div>
                  <label className="block font-bold text-slate-700 dark:text-slate-300 mb-1">
                    واحد خرید
                  </label>
                  <input
                    type="text"
                    value={unit}
                    onChange={(e) => setUnit(e.target.value)}
                    className="w-full p-2.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none"
                  />
                </div>
              </div>

              <div>
                <label className="block font-bold text-slate-700 dark:text-slate-300 mb-1">
                  برآورد هزینه کل خرید ({currencyLabel()} - اختیاری)
                </label>
                <input
                  type="number"
                  step="any"
                  value={estimatedCost}
                  onChange={(e) => setEstimatedCost(e.target.value)}
                  placeholder="مثال: 500000"
                  className="w-full p-2.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none"
                />
              </div>

              <div>
                <label className="block font-bold text-slate-700 dark:text-slate-300 mb-1">
                  یادداشت و جزئیات سفارش
                </label>
                <textarea
                  rows={2}
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  placeholder="نام برند خاص، تاریخ تحویل، آدرس فروشگاه..."
                  className="w-full p-2.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none"
                />
              </div>

              <div className="flex items-center justify-end gap-2 pt-2 border-t border-slate-100 dark:border-slate-800">
                <button
                  type="button"
                  onClick={() => setIsAddOpen(false)}
                  className="px-4 py-2 bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 text-slate-700 dark:text-slate-300 rounded-xl font-bold"
                >
                  انصراف
                </button>
                <button
                  type="submit"
                  disabled={savingAdd}
                  className="px-5 py-2 bg-amber-600 hover:bg-amber-700 text-white rounded-xl font-bold shadow-xs"
                >
                  {savingAdd ? 'در حال ثبت...' : 'افزودن به لیست'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Modal: Edit Shopping List Entry */}
      {editingEntry && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-3xl max-w-md w-full p-6 shadow-2xl space-y-4">
            <div className="flex items-center justify-between border-b border-slate-100 dark:border-slate-800 pb-3">
              <h3 className="font-extrabold text-sm text-slate-800 dark:text-slate-100">
                ویرایش قلم خرید «{editingEntry.item_name}»
              </h3>
              <button onClick={() => setEditingEntry(null)} className="text-slate-400 hover:text-slate-600 text-lg font-bold">
                ✕
              </button>
            </div>

            <form onSubmit={handleSaveEdit} className="space-y-3 text-xs">
              <div>
                <label className="block font-bold text-slate-700 dark:text-slate-300 mb-1">
                  مقدار پیشنهادی خرید ({editingEntry.unit}) *
                </label>
                <input
                  type="number"
                  step="any"
                  required
                  value={editQty}
                  onChange={(e) => setEditQty(e.target.value)}
                  className="w-full p-2.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none"
                />
              </div>

              <div>
                <label className="block font-bold text-slate-700 dark:text-slate-300 mb-1">
                  برآورد هزینه کل ({currencyLabel()})
                </label>
                <input
                  type="number"
                  step="any"
                  value={editCost}
                  onChange={(e) => setEditCost(e.target.value)}
                  className="w-full p-2.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none"
                />
              </div>

              <div>
                <label className="block font-bold text-slate-700 dark:text-slate-300 mb-1">
                  یادداشت
                </label>
                <textarea
                  rows={2}
                  value={editNotes}
                  onChange={(e) => setEditNotes(e.target.value)}
                  className="w-full p-2.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none"
                />
              </div>

              <div className="flex items-center justify-end gap-2 pt-2 border-t border-slate-100 dark:border-slate-800">
                <button
                  type="button"
                  onClick={() => setEditingEntry(null)}
                  className="px-4 py-2 bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 text-slate-700 dark:text-slate-300 rounded-xl font-bold"
                >
                  انصراف
                </button>
                <button
                  type="submit"
                  disabled={savingEdit}
                  className="px-5 py-2 bg-amber-600 hover:bg-amber-700 text-white rounded-xl font-bold shadow-xs"
                >
                  {savingEdit ? 'در حال ذخیره...' : 'ذخیره تغییرات'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
