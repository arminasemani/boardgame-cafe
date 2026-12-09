'use client';

import { useState, useEffect } from 'react';
import Link from 'next/link';
import { api } from '@/lib/api';
import { toPersianDigits, toJalaliDisplay, useCurrencyMode, currencyLabel, formatNumber } from '@/lib/utils';
import ShamsiDateFilter from '@/components/ShamsiDateFilter';
import { showToast } from '@/components/Toast';

export default function InventoryReportsPage() {
  useCurrencyMode();
  const [activeTab, setActiveTab] = useState<'movement' | 'stock' | 'purchases' | 'consumption' | 'adjustments'>('movement');
  const [items, setItems] = useState<any[]>([]);
  const [loading, setLoading] = useState(false);

  // Tab: Item Movement
  const [movementItemId, setMovementItemId] = useState<string>('');
  const [dateFrom, setDateFrom] = useState(() => {
    const d = new Date();
    d.setDate(d.getDate() - 30);
    return d.toISOString().slice(0, 10);
  });
  const [dateTo, setDateTo] = useState(() => new Date().toISOString().slice(0, 10));
  const [movementReport, setMovementReport] = useState<any | null>(null);

  // Tab: Stock
  const [stockItems, setStockItems] = useState<any[]>([]);

  // Tab: Purchases
  const [purchaseReceipts, setPurchaseReceipts] = useState<any[]>([]);

  // Tab: Consumption
  const [consumptionTxs, setConsumptionTxs] = useState<any[]>([]);

  // Tab: Adjustments
  const [adjustmentTxs, setAdjustmentTxs] = useState<any[]>([]);

  // On mount, check URL query parameters (e.g. ?item_id=12 or ?tab=stock)
  useEffect(() => {
    if (typeof window !== 'undefined') {
      const sp = new URLSearchParams(window.location.search);
      const urlItem = sp.get('item_id');
      const urlTab = sp.get('tab');
      if (urlItem) setMovementItemId(urlItem);
      if (urlTab && ['movement', 'stock', 'purchases', 'consumption', 'adjustments'].includes(urlTab)) {
        setActiveTab(urlTab as any);
      }
    }
    loadItems();
  }, []);

  useEffect(() => {
    if (activeTab === 'movement' && movementItemId) {
      loadMovementReport();
    } else if (activeTab === 'stock') {
      loadStockReport();
    } else if (activeTab === 'purchases') {
      loadPurchasesReport();
    } else if (activeTab === 'consumption') {
      loadConsumptionReport();
    } else if (activeTab === 'adjustments') {
      loadAdjustmentsReport();
    }
  }, [activeTab, movementItemId]);

  async function loadItems() {
    try {
      const data = await api.inventory.getItems({ is_active: true, limit: 200 });
      setItems(data);
      if (data.length > 0 && !movementItemId) {
        setMovementItemId(String(data[0].id));
      }
    } catch {}
  }

  async function loadMovementReport() {
    if (!movementItemId) return;
    setLoading(true);
    try {
      const dFrom = dateFrom ? `${dateFrom}T00:00:00` : '';
      const dTo = dateTo ? `${dateTo}T23:59:59` : '';
      const data = await api.inventory.getItemMovementReport(Number(movementItemId), dFrom, dTo);
      setMovementReport(data);
    } catch (err: any) {
      showToast(err.message || 'خطا در دریافت گزارش کاردکس کالا', 'error');
    } finally {
      setLoading(false);
    }
  }

  async function loadStockReport() {
    setLoading(true);
    try {
      const data = await api.inventory.getItems({ limit: 200 });
      setStockItems(data);
    } catch (err: any) {
      showToast(err.message || 'خطا در بارگذاری موجودی جاری', 'error');
    } finally {
      setLoading(false);
    }
  }

  async function loadPurchasesReport() {
    setLoading(true);
    try {
      const data = await api.inventory.getReceipts({ limit: 100 });
      setPurchaseReceipts(data);
    } catch (err: any) {
      showToast(err.message || 'خطا در بارگذاری گزارش خریدها', 'error');
    } finally {
      setLoading(false);
    }
  }

  async function loadConsumptionReport() {
    setLoading(true);
    try {
      const data = await api.inventory.getTransactions({
        transaction_type: 'CONSUMPTION',
        limit: 150,
      });
      setConsumptionTxs(data);
    } catch (err: any) {
      showToast(err.message || 'خطا در بارگذاری گزارش مصارف', 'error');
    } finally {
      setLoading(false);
    }
  }

  async function loadAdjustmentsReport() {
    setLoading(true);
    try {
      const data = await api.inventory.getTransactions({ limit: 150 });
      const types = ['MANUAL_INCREASE', 'MANUAL_DECREASE', 'COUNT_CORRECTION', 'WASTE_SPOILAGE', 'REVERSAL'];
      setAdjustmentTxs(data.filter((t: any) => types.includes(t.transaction_type)));
    } catch (err: any) {
      showToast(err.message || 'خطا در بارگذاری گزارش تعدیلات', 'error');
    } finally {
      setLoading(false);
    }
  }

  async function handleExportCsv() {
    if (!movementItemId) return;
    try {
      const dFrom = dateFrom ? `${dateFrom}T00:00:00` : '';
      const dTo = dateTo ? `${dateTo}T23:59:59` : '';
      await api.inventory.exportMovementReportCsv(Number(movementItemId), dFrom, dTo);
      showToast('فایل اکسل/CSV کاردکس کالا با موفقیت دانلود شد', 'success');
    } catch (err: any) {
      showToast(err.message || 'خطا در دریافت خروجی فایل', 'error');
    }
  }

  function formatPrice(val: any) {
    return formatNumber(val);
  }

  function formatQty(qty: any, u: string) {
    const num = parseFloat(String(qty)) || 0;
    return `${toPersianDigits(String(num))} ${u}`;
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

  const reportTabs = [
    { id: 'movement', label: 'تراز گردش کالا (کاردکس)', icon: '⚖️' },
    { id: 'stock', label: 'موجودی و ارزش انبار', icon: '📦' },
    { id: 'purchases', label: 'گزارش فاکتورهای خرید', icon: '📥' },
    { id: 'consumption', label: 'گزارش مصارف خودکار', icon: '☕' },
    { id: 'adjustments', label: 'تعدیلات، ضایعات و ابطال', icon: '📑' },
  ];

  return (
    <div className="space-y-6">
      {/* Top Header & Sub-Tabs */}
      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-5 shadow-xs space-y-4 print:hidden transition-colors">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <h2 className="text-lg font-black text-slate-800 dark:text-slate-100 flex items-center gap-2">
              <span>📈</span> گزارش‌های تحلیلی و تراز مالی انبارداری
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
              تطبیق ریاضی ورودی‌ها و خروجی‌ها، محاسبه موجودی اول و پایان دوره، ارزش‌گذاری و خروجی اکسل
            </p>
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={() => window.print()}
              className="py-2 px-3.5 bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 text-slate-700 dark:text-slate-300 rounded-xl text-xs font-bold transition-all flex items-center gap-1.5"
            >
              <span>🖨️</span> چاپ گزارش
            </button>
            {activeTab === 'movement' && movementItemId && (
              <button
                onClick={handleExportCsv}
                className="py-2 px-3.5 bg-emerald-600 hover:bg-emerald-700 text-white rounded-xl text-xs font-bold transition-all shadow-xs flex items-center gap-1.5"
              >
                <span>📊</span> خروجی اکسل (CSV)
              </button>
            )}
          </div>
        </div>

        {/* Tab switchers */}
        <div className="flex items-center gap-2 overflow-x-auto pb-1 border-t border-slate-100 dark:border-slate-800 pt-3">
          {reportTabs.map((t) => (
            <button
              key={t.id}
              onClick={() => setActiveTab(t.id as any)}
              className={`flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs font-bold whitespace-nowrap transition-all ${
                activeTab === t.id
                  ? 'bg-amber-600 text-white shadow-xs'
                  : 'bg-slate-50 dark:bg-slate-800 text-slate-600 dark:text-slate-400 hover:bg-slate-100'
              }`}
            >
              <span>{t.icon}</span>
              <span>{t.label}</span>
            </button>
          ))}
        </div>
      </div>

      {/* Formal Print Document Header (Visible only in Print / PDF) */}
      <div className="hidden print:flex items-center justify-between border-b-2 border-black pb-3 mb-4 text-black">
        <div>
          <div className="text-xs font-bold">سامانه مدیریت انبار و کاردکس کالا — کافه بردگیم</div>
          <h1 className="text-lg font-black mt-0.5">
            {reportTabs.find((t) => t.id === activeTab)?.label || 'گزارش انبارداری'}
          </h1>
        </div>
        <div className="text-left text-xs font-mono space-y-0.5">
          <div>تاریخ چاپ: {formatDate(new Date().toISOString())}</div>
          {(dateFrom || dateTo) && (
            <div>بازه گزارش: {dateFrom ? formatDate(dateFrom) : 'ابتدا'} تا {dateTo ? formatDate(dateTo) : 'اکنون'}</div>
          )}
        </div>
      </div>

      {/* TAB 1: ITEM MOVEMENT / CARDEX RECONCILIATION */}
      {activeTab === 'movement' && (
        <div className="space-y-5">
          {items.length === 0 ? (
            <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-12 text-center space-y-3">
              <span className="text-4xl block">📦</span>
              <h3 className="font-extrabold text-sm text-slate-800 dark:text-slate-200">
                هیچ کالایی در انبار تعریف نشده است
              </h3>
              <p className="text-xs text-slate-400">
                برای مشاهده کاردکس و تراز گردش انبار، ابتدا باید اقلام کالا را تعریف نمایید.
              </p>
              <div className="pt-2">
                <Link
                  href="/inventory/items"
                  className="px-4 py-2 bg-amber-600 hover:bg-amber-700 text-white rounded-xl text-xs font-bold transition-all inline-block shadow-xs"
                >
                  ➕ تعریف کالای جدید
                </Link>
              </div>
            </div>
          ) : (
            <>
              {/* Movement Filters (Print Hidden) */}
              <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-4 shadow-xs flex flex-wrap items-center gap-3 print:hidden transition-colors">
                <div className="flex-1 min-w-[200px]">
                  <label className="block text-[11px] font-bold text-slate-600 dark:text-slate-400 mb-1">
                    انتخاب کالا جهت بررسی تراز:
                  </label>
                  <select
                    value={movementItemId}
                    onChange={(e) => setMovementItemId(e.target.value)}
                    className="w-full text-xs p-2.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none"
                  >
                    {items.map((it) => (
                      <option key={it.id} value={it.id}>
                        {it.name} ({it.unit}) - موجودی: {toPersianDigits(it.current_quantity)}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="sm:col-span-2 lg:col-span-3">
                  <ShamsiDateFilter
                    startDate={dateFrom}
                    endDate={dateTo}
                    onChange={(s, e) => {
                      setDateFrom(s);
                      setDateTo(e);
                    }}
                    title="فیلتر بازه زمانی کاردکس (شمسی):"
                  />
                </div>

                <div>
                  <button
                    onClick={loadMovementReport}
                    className="w-full py-2.5 px-5 bg-amber-600 hover:bg-amber-700 text-white rounded-xl text-xs font-bold transition-all shadow-xs flex items-center justify-center gap-1.5"
                  >
                    <span>✓</span>
                    <span>اعمال فیلتر کاردکس</span>
                  </button>
                </div>
              </div>

              {/* Movement Reconciliation Summary Card */}
              {loading ? (
                <div className="flex items-center justify-center p-12">
                  <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-amber-600"></div>
                </div>
              ) : movementReport ? (
                <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-6 shadow-xs space-y-6 transition-colors">
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-slate-100 dark:border-slate-800 pb-4">
                    <div>
                      <h3 className="text-base font-black text-slate-800 dark:text-slate-100">
                        صورت گردش و تراز انبار: {movementReport.item_name}
                      </h3>
                      <div className="text-xs text-slate-400 mt-0.5">
                        واحد سنجش: {movementReport.unit} | کد: {movementReport.sku || '—'}
                      </div>
                    </div>

                    <div className="flex items-center gap-2">
                      <span className="text-xs font-bold text-slate-500">وضعیت تراز ریاضی:</span>
                      {movementReport.is_reconciled ? (
                        <span className="bg-emerald-100 dark:bg-emerald-950/60 text-emerald-800 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800 px-3 py-1 rounded-full text-xs font-black">
                          ✓ تراز کاملاً منطبق و دقیق
                        </span>
                      ) : (
                        <span className="bg-rose-100 dark:bg-rose-950/60 text-rose-800 dark:text-rose-300 border border-rose-200 dark:border-rose-800 px-3 py-1 rounded-full text-xs font-black">
                          ⚠️ نیاز به بررسی
                        </span>
                      )}
                    </div>
                  </div>

                  {/* Mathematical Equation Ribbon */}
                  <div className="p-4 bg-slate-50 dark:bg-slate-800/80 rounded-2xl border border-slate-200 dark:border-slate-700 space-y-3">
                    <div className="text-xs font-extrabold text-slate-700 dark:text-slate-300">
                      فرمول استاندارد تطبیق گردش انبار:
                    </div>
                    <div className="text-xs text-slate-500 font-mono text-center dir-ltr">
                      Closing = Opening + Receipts + Increases + Reversals - Consumptions - Decreases
                    </div>
                    <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-2 pt-1 text-center text-xs">
                      <div className="p-2 bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-700">
                        <span className="text-[10px] text-slate-400 block">موجودی اول دوره</span>
                        <span className="font-black text-slate-900 dark:text-slate-100">
                          {formatQty(movementReport.opening_quantity, movementReport.unit)}
                        </span>
                      </div>

                      <div className="p-2 bg-emerald-50 dark:bg-emerald-950/40 rounded-xl border border-emerald-200 dark:border-emerald-900 text-emerald-800 dark:text-emerald-300">
                        <span className="text-[10px] text-emerald-600 dark:text-emerald-400 block">+ ورود خرید</span>
                        <span className="font-black">
                          {formatQty(movementReport.total_receipts, movementReport.unit)}
                        </span>
                      </div>

                      <div className="p-2 bg-teal-50 dark:bg-teal-950/40 rounded-xl border border-teal-200 dark:border-teal-900 text-teal-800 dark:text-teal-300">
                        <span className="text-[10px] text-teal-600 dark:text-teal-400 block">+ افزایش دستی</span>
                        <span className="font-black">
                          {formatQty(movementReport.total_manual_increases, movementReport.unit)}
                        </span>
                      </div>

                      <div className="p-2 bg-blue-50 dark:bg-blue-950/40 rounded-xl border border-blue-200 dark:border-blue-900 text-blue-800 dark:text-blue-300">
                        <span className="text-[10px] text-blue-600 dark:text-blue-400 block">+ بازگشت ابطال</span>
                        <span className="font-black">
                          {formatQty(movementReport.total_reversals, movementReport.unit)}
                        </span>
                      </div>

                      <div className="p-2 bg-rose-50 dark:bg-rose-950/40 rounded-xl border border-rose-200 dark:border-rose-900 text-rose-800 dark:text-rose-300">
                        <span className="text-[10px] text-rose-600 dark:text-rose-400 block">- مصرف فاکتورها</span>
                        <span className="font-black">
                          {formatQty(movementReport.total_consumption, movementReport.unit)}
                        </span>
                      </div>

                      <div className="p-2 bg-orange-50 dark:bg-orange-950/40 rounded-xl border border-orange-200 dark:border-orange-900 text-orange-800 dark:text-orange-300">
                        <span className="text-[10px] text-orange-600 dark:text-orange-400 block">- کاهش و ضایعات</span>
                        <span className="font-black">
                          {formatQty(movementReport.total_manual_decreases, movementReport.unit)}
                        </span>
                      </div>

                      <div className="p-2 bg-amber-50 dark:bg-amber-950/40 rounded-xl border border-amber-300 dark:border-amber-800 text-amber-950 dark:text-amber-200">
                        <span className="text-[10px] text-amber-700 dark:text-amber-400 block">= موجودی پایان دوره</span>
                        <span className="font-black text-sm">
                          {formatQty(movementReport.closing_quantity, movementReport.unit)}
                        </span>
                      </div>
                    </div>
                  </div>

                  {/* Transactions List */}
                  <div className="space-y-3">
                    <h4 className="font-extrabold text-xs text-slate-700 dark:text-slate-300">
                      ریز تراکنش‌های دوره ({toPersianDigits(movementReport.transactions.length)} ردیف)
                    </h4>

                    <div className="overflow-x-auto">
                      <table className="print-table w-full text-right text-xs border-collapse" style={{ tableLayout: 'fixed', width: '100%' }}>
                        <thead>
                          <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-400 font-bold">
                            <th className="pb-2.5">شماره تراکنش</th>
                            <th className="pb-2.5">نوع رویداد</th>
                            <th className="pb-2.5">مقدار تغییر</th>
                            <th className="pb-2.5">موجودی پس از رویداد</th>
                            <th className="pb-2.5">بهای واحد</th>
                            <th className="pb-2.5">مرجع / فاکتور</th>
                            <th className="pb-2.5">علت و توضیحات</th>
                            <th className="pb-2.5">تاریخ و زمان</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60 font-medium">
                          {movementReport.transactions.map((tx: any) => {
                            const isPos = parseFloat(tx.quantity_change) > 0;
                            return (
                              <tr key={tx.id} className="hover:bg-slate-50 dark:hover:bg-slate-800/40">
                                <td className="py-2.5 font-mono text-[11px] text-slate-500">{tx.transaction_number}</td>
                                <td className="py-2.5 font-bold">{tx.transaction_type}</td>
                                <td
                                  className={`py-2.5 font-black dir-ltr text-right ${
                                    isPos ? 'text-emerald-600 dark:text-emerald-400' : 'text-rose-600 dark:text-rose-400'
                                  }`}
                                >
                                  {isPos ? '+' : ''}
                                  {toPersianDigits(String(tx.quantity_change))}
                                </td>
                                <td className="py-2.5 font-bold text-slate-800 dark:text-slate-200">
                                  {toPersianDigits(String(tx.quantity_after))}
                                </td>
                                <td className="py-2.5 text-slate-600 dark:text-slate-400">
                                  {formatPrice(tx.unit_cost_snapshot)}
                                </td>
                                <td className="py-2.5 text-slate-500">
                                  {tx.invoice_id ? `فاکتور #${tx.invoice_id}` : tx.receipt_id ? `رسید #${tx.receipt_id}` : '—'}
                                </td>
                                <td className="py-2.5 text-slate-600 dark:text-slate-400 max-w-xs truncate">
                                  {tx.reason || tx.notes || '—'}
                                </td>
                                <td className="py-2.5 text-slate-400 text-[11px] whitespace-nowrap">
                                  {tx.created_at_jalali || formatDate(tx.created_at)}
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>
                  </div>
                </div>
              ) : null}
            </>
          )}
        </div>
      )}

      {/* TAB 2: CURRENT STOCK REPORT */}
      {activeTab === 'stock' && (
        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl shadow-xs overflow-hidden transition-colors">
          <div className="p-4 border-b border-slate-100 dark:border-slate-800 flex items-center justify-between">
            <h3 className="font-extrabold text-sm text-slate-800 dark:text-slate-100">
              گزارش وضعیت و ارزش لحظه‌ای موجودی انبار ({toPersianDigits(stockItems.length)} قلم)
            </h3>
          </div>
          <div className="overflow-x-auto">
            <table className="print-table w-full text-right text-xs border-collapse" style={{ tableLayout: 'fixed', width: '100%' }}>
              <thead className="bg-slate-50 dark:bg-slate-800 border-b border-slate-200 dark:border-slate-800 text-slate-500 font-bold">
                <tr>
                  <th className="py-3 px-4">کد / SKU</th>
                  <th className="py-3 px-4">نام کالا</th>
                  <th className="py-3 px-4">دسته‌بندی</th>
                  <th className="py-3 px-4">موجودی فعلی</th>
                  <th className="py-3 px-4">بهای میانگین خرید (WAC)</th>
                  <th className="py-3 px-4">ارزش ریالی موجودی</th>
                  <th className="py-3 px-4">حد بحرانی</th>
                  <th className="py-3 px-4 text-center">وضعیت</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800 font-medium">
                {stockItems.map((it) => (
                  <tr key={it.id} className="hover:bg-slate-50 dark:hover:bg-slate-800/40">
                    <td className="py-3 px-4 font-mono text-slate-400">{it.sku || `ITEM-${it.id}`}</td>
                    <td className="py-3 px-4 font-bold text-slate-800 dark:text-slate-100">{it.name}</td>
                    <td className="py-3 px-4 text-slate-500">{it.category}</td>
                    <td className="py-3 px-4 font-black">{formatQty(it.current_quantity, it.unit)}</td>
                    <td className="py-3 px-4 font-bold">{formatPrice(it.average_unit_cost)} {currencyLabel()}</td>
                    <td className="py-3 px-4 font-black text-emerald-700 dark:text-emerald-400">
                      {formatPrice(it.total_inventory_value)} {currencyLabel()}
                    </td>
                    <td className="py-3 px-4 text-slate-400">{formatQty(it.critical_threshold, it.unit)}</td>
                    <td className="py-3 px-4 text-center">
                      {it.stock_status === 'OUT_OF_STOCK' ? (
                        <span className="bg-rose-100 text-rose-800 px-2 py-0.5 rounded-full text-[10px] font-bold">
                          ناموجود
                        </span>
                      ) : it.stock_status === 'LOW_STOCK' ? (
                        <span className="bg-amber-100 text-amber-800 px-2 py-0.5 rounded-full text-[10px] font-bold">
                          کمبود
                        </span>
                      ) : (
                        <span className="bg-emerald-100 text-emerald-800 px-2 py-0.5 rounded-full text-[10px] font-bold">
                          عادی
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
              <tfoot>
                <tr className="bg-slate-100 dark:bg-slate-800 border-t-2 border-slate-400 print:border-black font-black text-slate-900 dark:text-slate-100">
                  <td colSpan={5} className="py-3 px-4 text-right">
                    جمع کل ارزش موجودی انبار ({toPersianDigits(stockItems.length)} قلم کالا):
                  </td>
                  <td className="py-3 px-4 font-mono text-emerald-800 dark:text-emerald-300">
                    {formatPrice(stockItems.reduce((acc, it) => acc + (Number(it.total_inventory_value) || 0), 0))} {currencyLabel()}
                  </td>
                  <td colSpan={2} className="py-3 px-4"></td>
                </tr>
              </tfoot>
            </table>
          </div>
        </div>
      )}

      {/* TAB 3: PURCHASES REPORT */}
      {activeTab === 'purchases' && (
        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl shadow-xs overflow-hidden transition-colors">
          <div className="p-4 border-b border-slate-100 dark:border-slate-800">
            <h3 className="font-extrabold text-sm text-slate-800 dark:text-slate-100">
              گزارش جامع فاکتورهای خرید ثبت‌شده ({toPersianDigits(purchaseReceipts.length)} فاکتور)
            </h3>
          </div>
          <div className="overflow-x-auto">
            <table className="print-table w-full text-right text-xs border-collapse" style={{ tableLayout: 'fixed', width: '100%' }}>
              <thead className="bg-slate-50 dark:bg-slate-800 border-b border-slate-200 dark:border-slate-800 text-slate-500 font-bold">
                <tr>
                  <th className="py-3 px-4">شماره رسید</th>
                  <th className="py-3 px-4">تأمین‌کننده</th>
                  <th className="py-3 px-4">شماره فاکتور مرجع</th>
                  <th className="py-3 px-4">مبلغ کل فاکتور</th>
                  <th className="py-3 px-4">ثبت‌کننده</th>
                  <th className="py-3 px-4">تاریخ خرید</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800 font-medium">
                {purchaseReceipts.map((r) => (
                  <tr key={r.id} className="hover:bg-slate-50 dark:hover:bg-slate-800/40">
                    <td className="py-3 px-4 font-mono font-bold text-slate-700 dark:text-slate-300">
                      {r.receipt_number}
                    </td>
                    <td className="py-3 px-4 font-bold">{r.supplier || '—'}</td>
                    <td className="py-3 px-4 font-mono text-slate-400">{r.invoice_number || '—'}</td>
                    <td className="py-3 px-4 font-black text-emerald-700 dark:text-emerald-400">
                      {formatPrice(r.total_cost)} {currencyLabel()}
                    </td>
                    <td className="py-3 px-4 text-slate-400 text-[11px]">{r.created_by_name || 'مدیرکل'}</td>
                    <td className="py-3 px-4 text-slate-400 text-[11px] whitespace-nowrap">
                      {formatDate(r.purchase_date)}
                    </td>
                  </tr>
                ))}
              </tbody>
              <tfoot>
                <tr className="bg-slate-100 dark:bg-slate-800 border-t-2 border-slate-400 print:border-black font-black text-slate-900 dark:text-slate-100">
                  <td colSpan={3} className="py-3 px-4 text-right">
                    جمع کل فاکتورهای خرید ({toPersianDigits(purchaseReceipts.length)} فاکتور):
                  </td>
                  <td className="py-3 px-4 font-mono text-emerald-800 dark:text-emerald-300">
                    {formatPrice(purchaseReceipts.reduce((acc, r) => acc + (Number(r.total_cost) || 0), 0))} {currencyLabel()}
                  </td>
                  <td colSpan={2} className="py-3 px-4"></td>
                </tr>
              </tfoot>
            </table>
          </div>
        </div>
      )}

      {/* TAB 4: CONSUMPTION REPORT */}
      {activeTab === 'consumption' && (
        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl shadow-xs overflow-hidden transition-colors">
          <div className="p-4 border-b border-slate-100 dark:border-slate-800">
            <h3 className="font-extrabold text-sm text-slate-800 dark:text-slate-100">
              گزارش مصارف خودکار ناشی از تسویه فاکتورهای کافه ({toPersianDigits(consumptionTxs.length)} تراکنش)
            </h3>
          </div>
          <div className="overflow-x-auto">
            <table className="print-table w-full text-right text-xs border-collapse" style={{ tableLayout: 'fixed', width: '100%' }}>
              <thead className="bg-slate-50 dark:bg-slate-800 border-b border-slate-200 dark:border-slate-800 text-slate-500 font-bold">
                <tr>
                  <th className="py-3 px-4">کد تراکنش</th>
                  <th className="py-3 px-4">ماده اولیه</th>
                  <th className="py-3 px-4">مقدار مصرفی</th>
                  <th className="py-3 px-4">کالای منوی کافه</th>
                  <th className="py-3 px-4">شماره فاکتور فروش</th>
                  <th className="py-3 px-4">بهای واحد در زمان مصرف</th>
                  <th className="py-3 px-4">ارزش ریالی مصرف</th>
                  <th className="py-3 px-4">زمان تسویه</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800 font-medium">
                {consumptionTxs.map((c) => (
                  <tr key={c.id} className="hover:bg-slate-50 dark:hover:bg-slate-800/40">
                    <td className="py-3 px-4 font-mono text-[11px] text-slate-400">{c.transaction_number}</td>
                    <td className="py-3 px-4 font-bold text-slate-800 dark:text-slate-100">{c.item_name}</td>
                    <td className="py-3 px-4 font-black text-rose-600 dark:text-rose-400 dir-ltr text-right">
                      {toPersianDigits(String(Math.abs(c.quantity_change)))} {c.item_unit}
                    </td>
                    <td className="py-3 px-4 font-bold text-amber-700 dark:text-amber-400">{c.product_name || '—'}</td>
                    <td className="py-3 px-4 text-blue-600 font-bold">فاکتور #{c.invoice_id}</td>
                    <td className="py-3 px-4 text-slate-500">{formatPrice(c.unit_cost_snapshot)} {currencyLabel()}</td>
                    <td className="py-3 px-4 font-bold text-slate-800 dark:text-slate-200">
                      {formatPrice(c.total_value_snapshot)} {currencyLabel()}
                    </td>
                    <td className="py-3 px-4 text-slate-400 text-[11px] whitespace-nowrap">
                      {formatDate(c.created_at)}
                    </td>
                  </tr>
                ))}
              </tbody>
              <tfoot>
                <tr className="bg-slate-100 dark:bg-slate-800 border-t-2 border-slate-400 print:border-black font-black text-slate-900 dark:text-slate-100">
                  <td colSpan={6} className="py-3 px-4 text-right">
                    جمع کل ارزش ریالی مصارف دوره ({toPersianDigits(consumptionTxs.length)} تراکنش):
                  </td>
                  <td className="py-3 px-4 font-mono text-slate-900 dark:text-slate-100">
                    {formatPrice(consumptionTxs.reduce((acc, c) => acc + (Number(c.total_value_snapshot) || 0), 0))} {currencyLabel()}
                  </td>
                  <td className="py-3 px-4"></td>
                </tr>
              </tfoot>
            </table>
          </div>
        </div>
      )}

      {/* TAB 5: ADJUSTMENTS & REVERSALS REPORT */}
      {activeTab === 'adjustments' && (
        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl shadow-xs overflow-hidden transition-colors">
          <div className="p-4 border-b border-slate-100 dark:border-slate-800">
            <h3 className="font-extrabold text-sm text-slate-800 dark:text-slate-100">
              گزارش تعدیلات دستی، ضایعات و بازگشت‌های ابطال فاکتور ({toPersianDigits(adjustmentTxs.length)} تراکنش)
            </h3>
          </div>
          <div className="overflow-x-auto">
            <table className="print-table w-full text-right text-xs border-collapse" style={{ tableLayout: 'fixed', width: '100%' }}>
              <thead className="bg-slate-50 dark:bg-slate-800 border-b border-slate-200 dark:border-slate-800 text-slate-500 font-bold">
                <tr>
                  <th className="py-3 px-4">کد تراکنش</th>
                  <th className="py-3 px-4">کالای انبار</th>
                  <th className="py-3 px-4">نوع رویداد</th>
                  <th className="py-3 px-4">تغییر موجودی</th>
                  <th className="py-3 px-4">موجودی قبل</th>
                  <th className="py-3 px-4">موجودی بعد</th>
                  <th className="py-3 px-4">علت / یادداشت</th>
                  <th className="py-3 px-4">ثبت‌کننده</th>
                  <th className="py-3 px-4">تاریخ ثبت</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800 font-medium">
                {adjustmentTxs.map((t) => {
                  const isPos = parseFloat(t.quantity_change) > 0;
                  return (
                    <tr key={t.id} className="hover:bg-slate-50 dark:hover:bg-slate-800/40">
                      <td className="py-3 px-4 font-mono text-[11px] text-slate-400">{t.transaction_number}</td>
                      <td className="py-3 px-4 font-bold text-slate-800 dark:text-slate-100">{t.item_name}</td>
                      <td className="py-3 px-4">
                        <span className="px-2 py-0.5 rounded-md text-[10px] font-bold bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300">
                          {t.transaction_type}
                        </span>
                      </td>
                      <td
                        className={`py-3 px-4 font-black dir-ltr text-right ${
                          isPos ? 'text-emerald-600 dark:text-emerald-400' : 'text-rose-600 dark:text-rose-400'
                        }`}
                      >
                        {isPos ? '+' : ''}
                        {toPersianDigits(String(t.quantity_change))} {t.item_unit}
                      </td>
                      <td className="py-3 px-4 text-slate-400">{toPersianDigits(String(t.quantity_before))}</td>
                      <td className="py-3 px-4 font-bold">{toPersianDigits(String(t.quantity_after))}</td>
                      <td className="py-3 px-4 text-slate-600 dark:text-slate-400 max-w-xs truncate">
                        {t.reason || t.notes || '—'}
                      </td>
                      <td className="py-3 px-4 text-slate-400 text-[11px]">{t.created_by_name || 'سیستم'}</td>
                      <td className="py-3 px-4 text-slate-400 text-[11px] whitespace-nowrap">
                        {formatDate(t.created_at)}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Formal Print Signature Footer */}
      <div className="hidden print:flex items-center justify-between border-t border-black pt-6 mt-8 text-xs text-black">
        <div>امضای مسئول انبار و کنترل موجودی: .......................................</div>
        <div>تأیید مدیریت مالی کافه: .......................................</div>
      </div>
    </div>
  );
}
