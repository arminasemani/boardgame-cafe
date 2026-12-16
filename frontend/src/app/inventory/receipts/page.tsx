'use client';

import { confirmAction } from '@/components/ui/ConfirmDialog';

import { useState, useEffect } from 'react';
import { api } from '@/lib/api';
import { toPersianDigits, useCurrencyMode, currencyLabel, formatNumber, toBase } from '@/lib/utils';
import { showToast } from '@/components/Toast';
import ShamsiDateTimePicker from '@/components/ShamsiDateTimePicker';

export default function StockReceiptsPage() {
  useCurrencyMode();
  const [receipts, setReceipts] = useState<any[]>([]);
  const [items, setItems] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  // Filters
  const [supplierFilter, setSupplierFilter] = useState('');

  // View Receipt Detail Modal
  const [selectedReceipt, setSelectedReceipt] = useState<any | null>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);

  // Create Receipt Modal
  const [isCreateOpen, setIsCreateOpen] = useState(false);
  const [supplier, setSupplier] = useState('');
  const [invoiceNumber, setInvoiceNumber] = useState('');
  const [purchaseDate, setPurchaseDate] = useState('');
  const [notes, setNotes] = useState('');
  const [lines, setLines] = useState<any[]>([
    {
      item_id: '',
      quantity: '',
      purchase_unit: 'kg',
      unit_conversion_factor: '1',
      total_cost: '',
      notes: '',
    },
  ]);
  const [savingReceipt, setSavingReceipt] = useState(false);

  useEffect(() => {
    loadReceipts();
    loadItems();
  }, [supplierFilter]);

  async function loadReceipts() {
    setLoading(true);
    try {
      const data = await api.inventory.getReceipts({
        supplier: supplierFilter || undefined,
        limit: 100,
      });
      setReceipts(data);
    } catch (err: any) {
      showToast(err.message || 'خطا در بارگذاری فاکتورهای خرید', 'error');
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

  async function handleDeleteReceipt(id: number, receiptNum: string) {
    if (!await confirmAction({
      title: 'حذف فاکتور خرید',
      description: `فاکتور خرید «${receiptNum}» حذف می‌شود و مقادیر اقلام اضافه‌شده از موجودی انبار کسر خواهد شد.`,
      confirmLabel: 'حذف فاکتور',
      tone: 'danger',
      requireText: receiptNum,
    })) {
      return;
    }
    try {
      await api.inventory.deleteReceipt(id);
      showToast("فاکتور خرید " + receiptNum + " با موفقیت حذف شد و مقادیر مربوطه از موجودی انبار کسر گردید", "success");
      setSelectedReceipt(null);
      await loadReceipts();
      await loadItems();
    } catch (err: any) {
      showToast(err.message || "خطا در حذف فاکتور خرید", "error");
    }
  }

  async function viewReceipt(id: number) {
    setLoadingDetail(true);
    try {
      const data = await api.inventory.getReceipt(id);
      setSelectedReceipt(data);
    } catch (err: any) {
      showToast(err.message || 'خطا در دریافت جزئیات رسید', 'error');
    } finally {
      setLoadingDetail(false);
    }
  }

  function addLine() {
    setLines([
      ...lines,
      {
        item_id: '',
        quantity: '',
        purchase_unit: 'kg',
        unit_conversion_factor: '1',
        total_cost: '',
        notes: '',
      },
    ]);
  }

  function removeLine(idx: number) {
    if (lines.length === 1) return;
    setLines(lines.filter((_, i) => i !== idx));
  }

  function updateLine(idx: number, field: string, value: any) {
    const updated = [...lines];
    updated[idx][field] = value;

    // Auto set purchase_unit to item's default unit if item changed
    if (field === 'item_id') {
      const selected = items.find((it) => it.id === Number(value));
      if (selected) {
        if (selected.measurement_type === 'weight') updated[idx].purchase_unit = 'kg';
        else if (selected.measurement_type === 'volume') updated[idx].purchase_unit = 'l';
        else updated[idx].purchase_unit = selected.unit;
      }
    }
    setLines(updated);
  }

  const grandTotalCost = lines.reduce((sum, l) => sum + toBase(parseFloat(l.total_cost) || 0), 0);

  async function handleCreateReceipt(e: React.FormEvent) {
    e.preventDefault();

    // Validate lines
    for (let i = 0; i < lines.length; i++) {
      const l = lines[i];
      if (!l.item_id) {
        showToast(`لطفاً کالای سطر ${i + 1} را انتخاب فرمایید`, 'error');
        return;
      }
      if (!l.quantity || parseFloat(l.quantity) <= 0) {
        showToast(`مقدار خرید سطر ${i + 1} باید بزرگتر از صفر باشد`, 'error');
        return;
      }
      if (!l.total_cost || parseFloat(l.total_cost) < 0) {
        showToast(`مبلغ خرید سطر ${i + 1} نامعتبر است`, 'error');
        return;
      }
    }

    setSavingReceipt(true);
    try {
      await api.inventory.createReceipt({
        supplier: supplier.trim() || undefined,
        invoice_number: invoiceNumber.trim() || undefined,
        purchase_date: purchaseDate ? new Date(purchaseDate).toISOString() : undefined,
        notes: notes.trim() || undefined,
        lines: lines.map((l) => ({
          item_id: Number(l.item_id),
          quantity: parseFloat(l.quantity),
          purchase_unit: l.purchase_unit.trim(),
          unit_conversion_factor: l.unit_conversion_factor ? parseFloat(l.unit_conversion_factor) : 1,
          total_cost: toBase(parseFloat(l.total_cost)),
          notes: l.notes.trim() || undefined,
        })),
      });

      showToast('فاکتور خرید با موفقیت ثبت و به موجودی انبار افزوده شد', 'success');
      setIsCreateOpen(false);
      setSupplier('');
      setInvoiceNumber('');
      setPurchaseDate('');
      setNotes('');
      setLines([
        {
          item_id: '',
          quantity: '',
          purchase_unit: 'kg',
          unit_conversion_factor: '1',
          total_cost: '',
          notes: '',
        },
      ]);
      loadReceipts();
    } catch (err: any) {
      showToast(err.message || 'خطا در ثبت فاکتور خرید', 'error');
    } finally {
      setSavingReceipt(false);
    }
  }

  function formatPrice(val: any) {
    return formatNumber(val);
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

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-5 shadow-xs flex flex-col sm:flex-row sm:items-center justify-between gap-4 transition-colors">
        <div>
          <h2 className="text-lg font-black text-slate-800 dark:text-slate-100">
            فاکتورهای خرید و ورود کالا به انبار
          </h2>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
            ثبت خریدهای چندقلمی، تبدیل واحدهای خرید به واحد پایه و محاسبه خودکار میانگین موزون بهای تمام‌شده (WAC)
          </p>
        </div>
        <button
          onClick={() => setIsCreateOpen(true)}
          className="py-2.5 px-4 bg-amber-600 hover:bg-amber-700 text-white rounded-xl text-xs font-bold transition-all shadow-xs flex items-center justify-center gap-2"
        >
          <span>📥</span>
          <span>ثبت فاکتور خرید جدید</span>
        </button>
      </div>

      {/* Receipts Table */}
      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl shadow-xs overflow-hidden transition-colors">
        {loading ? (
          <div className="flex items-center justify-center p-12">
            <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-amber-600"></div>
          </div>
        ) : receipts.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full text-right text-xs">
              <thead className="bg-slate-50 dark:bg-slate-800/80 border-b border-slate-200 dark:border-slate-800 text-slate-500 font-bold">
                <tr>
                  <th className="py-3 px-4">شماره رسید</th>
                  <th className="py-3 px-4">تأمین‌کننده / فروشنده</th>
                  <th className="py-3 px-4">شماره فاکتور مرجع</th>
                  <th className="py-3 px-4">تعداد اقلام</th>
                  <th className="py-3 px-4">مبلغ کل خرید</th>
                  <th className="py-3 px-4">ثبت‌کننده</th>
                  <th className="py-3 px-4">تاریخ خرید</th>
                  <th className="py-3 px-4 text-center print:hidden">عملیات</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60 font-medium">
                {receipts.map((r) => (
                  <tr key={r.id} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/40">
                    <td className="py-3.5 px-4 font-mono font-bold text-slate-700 dark:text-slate-200">
                      {r.receipt_number}
                    </td>
                    <td className="py-3.5 px-4 text-slate-800 dark:text-slate-100 font-bold">
                      {r.supplier || '—'}
                    </td>
                    <td className="py-3.5 px-4 font-mono text-slate-500">{r.invoice_number || '—'}</td>
                    <td className="py-3.5 px-4">
                      <span className="bg-slate-100 dark:bg-slate-800 px-2 py-0.5 rounded-md text-[11px] font-bold">
                        {toPersianDigits(r.lines_count)} قلم
                      </span>
                    </td>
                    <td className="py-3.5 px-4 font-black text-emerald-700 dark:text-emerald-400">
                      {formatPrice(r.total_cost)} {currencyLabel()}
                    </td>
                    <td className="py-3.5 px-4 text-slate-400 text-[11px]">{r.created_by_name || 'مدیرکل'}</td>
                    <td className="py-3.5 px-4 text-slate-400 text-[11px] whitespace-nowrap">
                      {formatDate(r.purchase_date)}
                    </td>
                    <td className="py-3.5 px-4 text-center print:hidden">
                      <div className="flex items-center justify-center gap-1.5">
                        <button
                          onClick={() => viewReceipt(r.id)}
                          className="px-2.5 py-1 bg-amber-50 dark:bg-amber-950/40 text-amber-700 dark:text-amber-300 hover:bg-amber-100 rounded-lg text-xs font-bold transition-all"
                          title="مشاهده ریز اقلام"
                        >
                          🔍 مشاهده
                        </button>
                        <button
                          onClick={() => handleDeleteReceipt(r.id, r.receipt_number)}
                          className="px-2 py-1 bg-rose-50 dark:bg-rose-950/40 text-rose-700 dark:text-rose-400 hover:bg-rose-100 rounded-lg text-xs font-bold transition-all"
                          title="حذف فاکتور و کسر اقلام اضافه شده از انبار"
                        >
                          🗑️ حذف
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="text-center py-16 text-slate-400 space-y-2">
            <span className="text-4xl block">📥</span>
            <p className="text-sm font-bold">هنوز فاکتور خریدی ثبت نشده است.</p>
          </div>
        )}
      </div>

      {/* Modal: View Receipt Detail (Printable Warehouse Voucher) */}
      {selectedReceipt && (
        <div className="print-modal-root fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-xs flex items-center justify-center p-4 print:p-0 print:bg-transparent print:static">
          <div className="printable-modal-box printable-receipt-card bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-3xl max-w-2xl w-full p-6 shadow-2xl space-y-4 max-h-[90vh] overflow-y-auto print:max-w-none print:w-full print:border-black print:rounded-none print:shadow-none">
            <div className="flex items-center justify-between border-b-2 border-slate-800 dark:border-slate-200 print:border-black pb-3">
              <div>
                <div className="text-[11px] font-bold text-slate-500 print:text-black">سند رسمی ورود کالا به انبار کافه بردگیم</div>
                <h3 className="font-black text-base text-slate-900 dark:text-slate-100 print:text-black mt-0.5">
                  رسید خرید انبار شماره {selectedReceipt.receipt_number}
                </h3>
                <div className="text-xs text-slate-600 dark:text-slate-400 print:text-black mt-1 flex flex-wrap gap-x-4 gap-y-1">
                  <span>تأمین‌کننده: <strong>{selectedReceipt.supplier || '—'}</strong></span>
                  <span>شماره فاکتور مرجع: <strong className="font-mono">{selectedReceipt.invoice_number || '—'}</strong></span>
                  <span>تاریخ خرید: <strong>{formatDate(selectedReceipt.purchase_date)}</strong></span>
                  <span>ثبت‌کننده: <strong>{selectedReceipt.created_by_name || 'مدیرکل'}</strong></span>
                </div>
              </div>
              <button
                onClick={() => setSelectedReceipt(null)}
                className="text-slate-400 hover:text-slate-600 text-lg font-bold print:hidden"
              >
                ✕
              </button>
            </div>

            <div className="overflow-x-auto print:overflow-visible">
              <table className="print-table w-full text-right text-xs border-collapse" style={{ tableLayout: 'fixed', width: '100%' }}>
                <thead className="bg-slate-50 dark:bg-slate-800/80 border-b border-slate-200 dark:border-slate-800 text-slate-700 font-bold">
                  <tr>
                    <th className="py-2.5 px-3 text-center w-10">ردیف</th>
                    <th className="py-2.5 px-3">نام کالا</th>
                    <th className="py-2.5 px-3 text-center">مقدار خریداری‌شده</th>
                    <th className="py-2.5 px-3 text-center">مقدار نرمال (پایه)</th>
                    <th className="py-2.5 px-3 text-left">بهای مؤثر واحد</th>
                    <th className="py-2.5 px-3 text-left">مبلغ کل خرید ({currencyLabel()})</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800 font-medium">
                  {selectedReceipt.lines?.map((l: any, i: number) => (
                    <tr key={l.id} className="hover:bg-slate-50 dark:hover:bg-slate-800/40">
                      <td className="py-2.5 px-3 text-center font-mono text-slate-500">{toPersianDigits(i + 1)}</td>
                      <td className="py-2.5 px-3 font-bold text-slate-900 dark:text-slate-200">{l.item_name}</td>
                      <td className="py-2.5 px-3 text-center font-mono">
                        {toPersianDigits(l.quantity)} {l.purchase_unit}
                      </td>
                      <td className="py-2.5 px-3 text-center font-mono text-amber-800 dark:text-amber-400 font-bold">
                        {toPersianDigits(l.base_quantity)}
                      </td>
                      <td className="py-2.5 px-3 text-left font-mono text-slate-700 dark:text-slate-300">
                        {formatPrice(l.effective_unit_cost)}
                      </td>
                      <td className="py-2.5 px-3 text-left font-mono font-bold text-emerald-800 dark:text-emerald-400">
                        {formatPrice(l.total_cost)}
                      </td>
                    </tr>
                  ))}
                </tbody>
                <tfoot>
                  <tr className="border-t-2 border-slate-400 dark:border-slate-700 print:border-black font-black text-slate-900 dark:text-slate-100">
                    <td colSpan={4} className="py-3 px-3 text-right">
                      جمع کل فاکتور خرید ({toPersianDigits(selectedReceipt.lines?.length || 0)} قلم):
                    </td>
                    <td colSpan={2} className="py-3 px-3 text-left font-mono text-emerald-800 dark:text-emerald-400 text-sm">
                      {formatPrice(selectedReceipt.total_cost)} {currencyLabel()}
                    </td>
                  </tr>
                </tfoot>
              </table>
            </div>

            {selectedReceipt.notes && (
              <div className="p-3 bg-slate-50 dark:bg-slate-800/60 print:bg-transparent border border-slate-200 dark:border-slate-700 print:border-black rounded-xl text-xs text-slate-700 dark:text-slate-300 print:text-black">
                <strong>توضیحات فاکتور خرید:</strong> {selectedReceipt.notes}
              </div>
            )}

            <div className="hidden print:flex items-center justify-between border-t border-black pt-6 mt-8 text-xs text-black">
              <div>تحویل‌گیرنده / انباردار: .......................................</div>
              <div>تأیید مدیریت مالی: .......................................</div>
            </div>

            <div className="flex flex-wrap justify-between items-center gap-2 pt-2 border-t border-slate-100 dark:border-slate-800 print:hidden">
              <button
                type="button"
                onClick={() => handleDeleteReceipt(selectedReceipt.id, selectedReceipt.receipt_number)}
                className="py-2 px-3 bg-rose-50 hover:bg-rose-100 text-rose-700 dark:bg-rose-950/40 dark:text-rose-400 rounded-xl text-xs font-bold transition-all flex items-center gap-1.5"
                title="حذف فاکتور و کسر اقلام اضافه شده از انبار"
              >
                <span>🗑️</span> حذف فاکتور و کسر اقلام از انبار
              </button>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => window.print()}
                  className="py-2 px-4 bg-amber-800 hover:bg-amber-900 text-white rounded-xl font-bold text-xs flex items-center gap-1.5 shadow-2xs"
                >
                  <span>🖨️</span> چاپ رسید خرید (A4)
                </button>
                <button
                  onClick={() => setSelectedReceipt(null)}
                  className="px-4 py-2 bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 text-slate-700 dark:text-slate-300 rounded-xl font-bold text-xs"
                >
                  بستن
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Modal: Create Stock Receipt */}
      {isCreateOpen && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-3xl max-w-4xl w-full p-6 shadow-2xl space-y-4 max-h-[92vh] overflow-y-auto">
            <div className="flex items-center justify-between border-b border-slate-100 dark:border-slate-800 pb-3">
              <div>
                <h3 className="font-extrabold text-base text-slate-800 dark:text-slate-100">
                  ثبت فاکتور خرید و ورود کالا به انبار
                </h3>
                <p className="text-xs text-slate-400">
                  افزایش خودکار موجودی و به‌روزرسانی میانگین موزون قیمت تمام‌شده (WAC)
                </p>
              </div>
              <button
                onClick={() => setIsCreateOpen(false)}
                className="text-slate-400 hover:text-slate-600 text-lg font-bold"
              >
                ✕
              </button>
            </div>

            <form onSubmit={handleCreateReceipt} className="space-y-4 text-xs">
              {/* Receipt Header */}
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 p-4 bg-slate-50 dark:bg-slate-800/60 rounded-2xl border border-slate-200 dark:border-slate-700">
                <div>
                  <label className="block font-bold text-slate-700 dark:text-slate-300 mb-1">
                    نام تأمین‌کننده / فروشگاه
                  </label>
                  <input
                    type="text"
                    value={supplier}
                    onChange={(e) => setSupplier(e.target.value)}
                    placeholder="مثال: بازرگانی قهوه ریو، لبنیات میهن"
                    className="w-full p-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
                  />
                </div>
                <div>
                  <label className="block font-bold text-slate-700 dark:text-slate-300 mb-1">
                    شماره فاکتور / رسید خرید
                  </label>
                  <input
                    type="text"
                    value={invoiceNumber}
                    onChange={(e) => setInvoiceNumber(e.target.value)}
                    placeholder="مثال: REC-1403-9821"
                    className="w-full p-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 font-mono"
                  />
                </div>
                <div>
                  <ShamsiDateTimePicker
                    label="تاریخ خرید (شمسی):"
                    value={purchaseDate}
                    onChange={(iso) => setPurchaseDate(iso)}
                  />
                </div>
              </div>

              {/* Multi-item Lines Table */}
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <h4 className="font-extrabold text-sm text-slate-800 dark:text-slate-200">
                    اقلام خریداری‌شده (سطرهای رسید)
                  </h4>
                  <button
                    type="button"
                    onClick={addLine}
                    className="px-3 py-1.5 bg-amber-100 dark:bg-amber-950/60 text-amber-800 dark:text-amber-300 hover:bg-amber-200 rounded-xl font-bold flex items-center gap-1"
                  >
                    <span>➕</span> افزودن سطر کالا
                  </button>
                </div>

                <div className="space-y-3">
                  {lines.map((line, idx) => {
                    const selectedItem = items.find((it) => it.id === Number(line.item_id));
                    const qtyNum = parseFloat(line.quantity) || 0;
                    const costNum = toBase(parseFloat(line.total_cost) || 0);
                    const unitCostCalc = qtyNum > 0 ? Math.round(costNum / qtyNum) : 0;

                    return (
                      <div
                        key={idx}
                        className="p-3.5 bg-white dark:bg-slate-800/80 border border-slate-200 dark:border-slate-700 rounded-2xl shadow-xs space-y-2"
                      >
                        <div className="flex items-center justify-between text-slate-400 pb-1 border-b border-slate-100 dark:border-slate-700/60">
                          <span className="font-bold text-slate-700 dark:text-slate-300">
                            سطر {toPersianDigits(idx + 1)}
                          </span>
                          {lines.length > 1 && (
                            <button
                              type="button"
                              onClick={() => removeLine(idx)}
                              className="text-rose-600 hover:text-rose-800 text-xs font-bold"
                            >
                              ✕ حذف این سطر
                            </button>
                          )}
                        </div>

                        <div className="grid grid-cols-1 sm:grid-cols-12 gap-3 items-end">
                          <div className="sm:col-span-4">
                            <label className="block text-[11px] font-bold text-slate-600 dark:text-slate-400 mb-1">
                              انتخاب قلم کالا *
                            </label>
                            <select
                              required
                              value={line.item_id}
                              onChange={(e) => updateLine(idx, 'item_id', e.target.value)}
                              className="w-full p-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none"
                            >
                              <option value="">-- انتخاب کالا --</option>
                              {items.map((it) => (
                                <option key={it.id} value={it.id}>
                                  {it.name} (واحد پایه: {it.unit})
                                </option>
                              ))}
                            </select>
                          </div>

                          <div className="sm:col-span-2">
                            <label className="block text-[11px] font-bold text-slate-600 dark:text-slate-400 mb-1">
                              مقدار خرید *
                            </label>
                            <input
                              type="number"
                              step="any"
                              required
                              placeholder="مثال: 5"
                              value={line.quantity}
                              onChange={(e) => updateLine(idx, 'quantity', e.target.value)}
                              className="w-full p-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none"
                            />
                          </div>

                          <div className="sm:col-span-2">
                            <label className="block text-[11px] font-bold text-slate-600 dark:text-slate-400 mb-1">
                              واحد خرید *
                            </label>
                            <select
                              value={line.purchase_unit}
                              onChange={(e) => updateLine(idx, 'purchase_unit', e.target.value)}
                              className="w-full p-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none"
                            >
                              <option value="kg">کیلوگرم (kg)</option>
                              <option value="g">گرم (g)</option>
                              <option value="l">لیتر (l)</option>
                              <option value="ml">میلی‌لیتر (ml)</option>
                              <option value="item">عدد (item)</option>
                              <option value="package">بسته / کارتن</option>
                              <option value="bottle">بطری</option>
                              <option value="can">قوطی</option>
                            </select>
                          </div>

                          <div className="sm:col-span-4">
                            <label className="block text-[11px] font-bold text-slate-600 dark:text-slate-400 mb-1">
                              مبلغ کل پرداختی این قلم ({currencyLabel()}) *
                            </label>
                            <input
                              type="number"
                              step="any"
                              required
                              placeholder="مثال: 2500000"
                              value={line.total_cost}
                              onChange={(e) => updateLine(idx, 'total_cost', e.target.value)}
                              className="w-full p-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none font-bold"
                            />
                          </div>
                        </div>

                        {/* Calculation preview for this line */}
                        {qtyNum > 0 && costNum > 0 && (
                          <div className="flex flex-wrap items-center justify-between text-[11px] bg-slate-50 dark:bg-slate-900/60 p-2 rounded-lg text-slate-600 dark:text-slate-400">
                            <div>
                              بهای واحد خرید: <strong className="text-slate-800 dark:text-slate-200">{formatPrice(unitCostCalc)}</strong> {currencyLabel()}/{line.purchase_unit}
                            </div>
                            {selectedItem && (
                              <div>
                                واحد پایه انبار: <strong>{selectedItem.unit}</strong>{' '}
                                {line.purchase_unit === 'kg' && selectedItem.unit === 'g' && (
                                  <span className="text-amber-600 font-bold">
                                    (معادل {toPersianDigits(qtyNum * 1000)} گرم @ {formatPrice(unitCostCalc / 1000)} {currencyLabel()}/گرم)
                                  </span>
                                )}
                                {line.purchase_unit === 'l' && selectedItem.unit === 'ml' && (
                                  <span className="text-amber-600 font-bold">
                                    (معادل {toPersianDigits(qtyNum * 1000)} میلی‌لیتر @ {formatPrice(unitCostCalc / 1000)} {currencyLabel()}/میلی‌لیتر)
                                  </span>
                                )}
                              </div>
                            )}
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              </div>

              {/* Total & Submit */}
              <div className="p-4 bg-teal-50 dark:bg-teal-950/30 border border-emerald-200 dark:border-emerald-900 rounded-2xl flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <div>
                  <div className="text-xs font-bold text-emerald-900 dark:text-emerald-300">
                    مجموع کل فاکتور خرید:
                  </div>
                  <div className="text-xl font-black text-emerald-800 dark:text-emerald-200">
                    {formatPrice(grandTotalCost)} {currencyLabel()}
                  </div>
                </div>

                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setIsCreateOpen(false)}
                    className="px-4 py-2 bg-white dark:bg-slate-800 hover:bg-slate-100 text-slate-700 dark:text-slate-300 rounded-xl font-bold"
                  >
                    انصراف
                  </button>
                  <button
                    type="submit"
                    disabled={savingReceipt}
                    className="px-6 py-2.5 bg-teal-600 hover:bg-teal-700 text-white rounded-xl font-bold shadow-xs flex items-center gap-1.5"
                  >
                    {savingReceipt ? 'در حال ثبت رسید...' : '✓ ثبت قطعی فاکتور خرید'}
                  </button>
                </div>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
