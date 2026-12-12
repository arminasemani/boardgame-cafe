'use client';

import { useEffect, useState } from 'react';
import { api } from '@/lib/api';
import { StaffAccountSummary, StaffAccountTransaction, StaffAccountReport } from '@/types';
import { getStoredUser, isSuperAdmin, canAccessManagement, getRoleLabel } from '@/lib/auth';
import {
  toPersianDigits,
  formatPrice,
  toJalaliDisplay,
  toJalaliDateString,
  toJalaliParts,
  jalaliToGregorian,
  getTehranDateString,
  useCurrencyMode,
  currencyLabel,
  toDisplay,
  toBase,
} from '@/lib/utils';
import ShamsiDateTimePicker from '@/components/ShamsiDateTimePicker';
import { showToast } from '@/components/Toast';

function getDefaultReportRange(): { start: string; end: string } {
  try {
    const parts = toJalaliParts(new Date());
    const [gy, gm, gd] = jalaliToGregorian(parts.jy, parts.jm, 1);
    const pad = (n: number) => String(n).padStart(2, '0');
    return { start: `${gy}-${pad(gm)}-${pad(gd)}`, end: getTehranDateString(new Date()) };
  } catch {
    return { start: '', end: '' };
  }
}

function reportPaymentLabel(code?: string | null): string {
  if (!code) return '—';
  const c = code.toLowerCase();
  if (c === 'card' || c === 'pos') return 'کارت‌خوان';
  if (c === 'cash') return 'وجه نقد';
  if (c === 'card_to_card' || c === 'transfer') return 'کارت به کارت';
  if (c === 'points') return 'امتیاز باشگاه';
  if (c === 'staff_account') return 'حساب پرسنلی';
  if (c === 'multi') return 'پرداخت ترکیبی';
  return code;
}

function reportInvoiceStatusLabel(status?: string | null, paymentStatus?: string | null): string {
  const s = (status || '').toUpperCase();
  if (s === 'PAID' || (paymentStatus || '').toLowerCase() === 'paid') return 'تسویه‌شده';
  if (s === 'VOID' || s === 'CANCELLED' || (paymentStatus || '').toLowerCase() === 'voided') return 'باطل‌شده';
  if (s === 'OPEN' || s === 'DRAFT') return 'باز';
  if (s === 'PARTIALLY_PAID') return 'پرداخت جزئی';
  return status || paymentStatus || '—';
}

export default function StaffAccountsPage() {
  useCurrencyMode();
  const user = getStoredUser();
  const isSuper = isSuperAdmin(user?.role);
  const canView = canAccessManagement(user?.role);

  const [accounts, setAccounts] = useState<StaffAccountSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');

  // History modal
  const [selectedEmp, setSelectedEmp] = useState<StaffAccountSummary | null>(null);
  const [transactions, setTransactions] = useState<StaffAccountTransaction[]>([]);
  const [loadingTx, setLoadingTx] = useState(false);

  // Adjust balance modal (admin only)
  const [adjustEmp, setAdjustEmp] = useState<StaffAccountSummary | null>(null);
  const [newBalanceInput, setNewBalanceInput] = useState<string>('');
  const [adjustReason, setAdjustReason] = useState<string>('');
  const [submittingAdjust, setSubmittingAdjust] = useState(false);

  // Printable report modal (staff invoices + all account activity within a Jalali range)
  const [reportEmp, setReportEmp] = useState<StaffAccountSummary | null>(null);
  const [reportStart, setReportStart] = useState<string>('');
  const [reportEnd, setReportEnd] = useState<string>('');
  const [reportData, setReportData] = useState<StaffAccountReport | null>(null);
  const [loadingReport, setLoadingReport] = useState(false);

  useEffect(() => {
    if (canView) {
      loadAccounts();
    } else {
      setLoading(false);
    }
  }, [canView]);

  async function loadAccounts() {
    setLoading(true);
    try {
      const data = await api.staffAccounts.list(true);
      setAccounts(data || []);
    } catch (err: any) {
      showToast(err?.message || 'خطا در بارگذاری حساب‌های پرسنلی', 'error');
    } finally {
      setLoading(false);
    }
  }

  async function openHistory(emp: StaffAccountSummary) {
    setSelectedEmp(emp);
    setLoadingTx(true);
    try {
      const txs = await api.staffAccounts.getTransactions(emp.employee_id);
      setTransactions(txs || []);
    } catch (err: any) {
      showToast(err?.message || 'خطا در دریافت تاریخچه تراکنش‌ها', 'error');
      setTransactions([]);
    } finally {
      setLoadingTx(false);
    }
  }

  function openAdjustModal(emp: StaffAccountSummary) {
    if (!isSuper) return;
    setAdjustEmp(emp);
    setNewBalanceInput(String(Math.round(toDisplay(emp.account_balance || 0))));
    setAdjustReason('');
  }

  async function handleSubmitAdjust(e: React.FormEvent) {
    e.preventDefault();
    if (!adjustEmp || !isSuper) return;
    const parsedDisplay = Number(newBalanceInput);
    if (!Number.isFinite(parsedDisplay)) {
      showToast('مبلغ مانده جدید نامعتبر است', 'error');
      return;
    }
    const parsed = toBase(parsedDisplay);
    if (!adjustReason.trim() || adjustReason.trim().length < 2) {
      showToast('ثبت دلیل تغییر مانده حساب الزامی است', 'error');
      return;
    }
    setSubmittingAdjust(true);
    try {
      await api.staffAccounts.adjust(adjustEmp.employee_id, {
        new_balance: parsed,
        reason: adjustReason.trim(),
      });
      showToast(`مانده حساب پرسنلی «${adjustEmp.name}» با ثبت سند تعدیل به‌روزرسانی شد`, 'success');
      setAdjustEmp(null);
      await loadAccounts();
      if (selectedEmp && selectedEmp.employee_id === adjustEmp.employee_id) {
        const refreshed = (await api.staffAccounts.list(true)).find(
          (a) => a.employee_id === adjustEmp.employee_id
        );
        if (refreshed) setSelectedEmp(refreshed);
        const txs = await api.staffAccounts.getTransactions(adjustEmp.employee_id);
        setTransactions(txs || []);
      }
    } catch (err: any) {
      showToast(err?.message || 'خطا در ثبت تعدیل حساب پرسنلی', 'error');
    } finally {
      setSubmittingAdjust(false);
    }
  }

  async function fetchReport(emp: StaffAccountSummary, start: string, end: string) {
    setLoadingReport(true);
    try {
      const data = await api.staffAccounts.getReport(emp.employee_id, {
        start_date: start,
        end_date: end,
      });
      setReportData(data);
    } catch (err: any) {
      showToast(err?.message || 'خطا در دریافت گزارش حساب پرسنلی', 'error');
      setReportData(null);
    } finally {
      setLoadingReport(false);
    }
  }

  function openReport(emp: StaffAccountSummary) {
    const range = getDefaultReportRange();
    setReportEmp(emp);
    setReportStart(range.start);
    setReportEnd(range.end);
    setReportData(null);
    fetchReport(emp, range.start, range.end);
  }

  function handleReportStartChange(iso: string) {
    const dateOnly = iso ? iso.slice(0, 10) : '';
    setReportStart(dateOnly);
    if (reportEmp) fetchReport(reportEmp, dateOnly, reportEnd);
  }

  function handleReportEndChange(iso: string) {
    const dateOnly = iso ? iso.slice(0, 10) : '';
    setReportEnd(dateOnly);
    if (reportEmp) fetchReport(reportEmp, reportStart, dateOnly);
  }

  function triggerReportPrint() {
    window.print();
  }

  if (!canView) {
    return (
      <div className="p-8 text-center text-rose-700 font-bold text-sm">
        فقط مدیرکل و مدیرکافه مجاز به مشاهده حساب‌های پرسنلی هستند.
      </div>
    );
  }

  const filtered = accounts.filter((a) => {
    const q = search.trim().toLowerCase();
    if (!q) return true;
    return (
      a.name.toLowerCase().includes(q) ||
      (a.phone || '').includes(q) ||
      getRoleLabel(a.role).toLowerCase().includes(q)
    );
  });

  const totalDebt = filtered.reduce((sum, a) => sum + Number(a.account_balance || 0), 0);

  return (
    <div className="space-y-6 pb-20" dir="rtl">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 bg-white p-5 rounded-2xl border border-slate-200 shadow-2xs print:hidden">
        <div>
          <h1 className="text-xl font-black text-slate-900 flex items-center gap-2">
            <span>💳</span> حساب پرسنلی
          </h1>
          <p className="text-xs text-slate-500 mt-1">
            مشاهده مانده حساب و دفتر کل تراکنش‌های پرسنل (ثبت تسویه فاکتورها و تعدیل‌های حسابرسی‌شده)
          </p>
        </div>
        <div className="bg-amber-50 border border-amber-200 rounded-xl px-4 py-2.5 text-xs">
          <div className="text-amber-800 font-medium">جمع کل مانده حساب پرسنل:</div>
          <div className="text-base font-black font-mono text-amber-950 mt-0.5">
            {formatPrice(totalDebt)}
          </div>
        </div>
      </div>

      <div className="bg-white p-4 rounded-2xl border border-slate-200 shadow-2xs space-y-4 print:hidden">
        <div className="flex flex-col sm:flex-row gap-3 items-stretch sm:items-center justify-between">
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="جستجو بر اساس نام، شماره تماس یا نقش پرسنل..."
            className="w-full sm:w-80 px-3.5 py-2 text-xs bg-slate-50 border border-slate-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-amber-500/30"
          />
          <button
            type="button"
            onClick={loadAccounts}
            className="px-3.5 py-2 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-xl text-xs font-bold transition-all"
          >
            🔄 بروزرسانی لیست
          </button>
        </div>

        {loading ? (
          <div className="py-12 text-center text-slate-400 text-xs">در حال بارگذاری حساب‌های پرسنلی...</div>
        ) : filtered.length === 0 ? (
          <div className="py-12 text-center text-slate-400 text-xs">پرسنلی مطابق با جستجو یافت نشد.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-right border-collapse">
              <thead>
                <tr className="bg-slate-50 border-y border-slate-200 text-slate-600 font-extrabold">
                  <th className="py-3 px-3">نام پرسنل</th>
                  <th className="py-3 px-3">شماره تماس</th>
                  <th className="py-3 px-3">نقش</th>
                  <th className="py-3 px-3">وضعیت</th>
                  <th className="py-3 px-3">مانده حساب ({currencyLabel()})</th>
                  <th className="py-3 px-3">تعداد تراکنش</th>
                  <th className="py-3 px-3 text-left">عملیات</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filtered.map((emp) => (
                  <tr key={emp.employee_id} className="hover:bg-slate-50/70">
                    <td className="py-3 px-3 font-bold text-slate-900">{emp.name}</td>
                    <td className="py-3 px-3 font-mono text-slate-600" dir="ltr">{toPersianDigits(emp.phone)}</td>
                    <td className="py-3 px-3 text-slate-700">{getRoleLabel(emp.role)}</td>
                    <td className="py-3 px-3">
                      <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${emp.is_active ? 'bg-emerald-100 text-emerald-800' : 'bg-slate-100 text-slate-500'}`}>
                        {emp.is_active ? 'فعال' : 'غیرفعال'}
                      </span>
                    </td>
                    <td className="py-3 px-3 font-mono font-black text-slate-900">
                      {formatPrice(emp.account_balance)}
                    </td>
                    <td className="py-3 px-3 font-mono text-slate-600">
                      {toPersianDigits(emp.transactions_count)}
                    </td>
                    <td className="py-3 px-3 text-left space-x-2 space-x-reverse whitespace-nowrap">
                      <button
                        type="button"
                        onClick={() => openHistory(emp)}
                        className="px-2.5 py-1.5 bg-amber-50 hover:bg-amber-100 text-amber-900 border border-amber-200 rounded-lg font-bold text-[11px]"
                      >
                        📜 گردش حساب
                      </button>
                      <button
                        type="button"
                        onClick={() => openReport(emp)}
                        className="px-2.5 py-1.5 bg-emerald-50 hover:bg-emerald-100 text-emerald-900 border border-emerald-200 rounded-lg font-bold text-[11px]"
                      >
                        🖨️ گزارش فاکتورها
                      </button>
                      {isSuper && (
                        <button
                          type="button"
                          onClick={() => openAdjustModal(emp)}
                          className="px-2.5 py-1.5 bg-slate-800 hover:bg-slate-900 text-white rounded-lg font-bold text-[11px]"
                        >
                          ✏️ ویرایش مانده
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Transaction History Modal */}
      {selectedEmp && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs print:hidden">
          <div className="bg-white rounded-2xl shadow-2xl max-w-3xl w-full p-5 border border-slate-200 max-h-[90vh] overflow-y-auto space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-slate-100">
              <div>
                <h2 className="font-black text-base text-slate-900">
                  گردش حساب پرسنلی — {selectedEmp.name}
                </h2>
                <p className="text-xs text-slate-500 mt-0.5">
                  مانده فعلی: <strong className="font-mono text-amber-900">{formatPrice(selectedEmp.account_balance)}</strong>
                </p>
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => openReport(selectedEmp)}
                  className="px-3 py-1.5 bg-emerald-50 hover:bg-emerald-100 text-emerald-900 border border-emerald-200 rounded-lg text-xs font-bold"
                >
                  🖨️ گزارش دوره‌ای
                </button>
                {isSuper && (
                  <button
                    type="button"
                    onClick={() => openAdjustModal(selectedEmp)}
                    className="px-3 py-1.5 bg-slate-800 hover:bg-slate-900 text-white rounded-lg text-xs font-bold"
                  >
                    ✏️ ثبت تعدیل / تسویه
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => setSelectedEmp(null)}
                  className="p-1.5 text-slate-400 hover:text-slate-700 rounded-lg text-sm"
                >
                  ✕
                </button>
              </div>
            </div>

            {loadingTx ? (
              <div className="py-10 text-center text-slate-400 text-xs">در حال بارگذاری تراکنش‌ها...</div>
            ) : transactions.length === 0 ? (
              <div className="py-10 text-center text-slate-400 text-xs bg-slate-50 rounded-xl border border-dashed border-slate-200">
                هنوز تراکنشی برای این حساب ثبت نشده است.
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-[11px] text-right border-collapse">
                  <thead>
                    <tr className="bg-slate-50 border-y border-slate-200 text-slate-600 font-bold">
                      <th className="py-2 px-2.5">تاریخ و ساعت</th>
                      <th className="py-2 px-2.5">نوع</th>
                      <th className="py-2 px-2.5">مبلغ تغییر</th>
                      <th className="py-2 px-2.5">مانده قبل</th>
                      <th className="py-2 px-2.5">مانده بعد</th>
                      <th className="py-2 px-2.5">فاکتور / دلیل</th>
                      <th className="py-2 px-2.5">ثبت‌کننده</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {transactions.map((tx) => (
                      <tr key={tx.id}>
                        <td className="py-2 px-2.5 font-mono text-slate-600 whitespace-nowrap">
                          {toJalaliDisplay(tx.created_at, true)}
                        </td>
                        <td className="py-2 px-2.5">
                          <span className={`px-2 py-0.5 rounded-md text-[10px] font-bold ${
                            tx.transaction_type === 'adjustment'
                              ? 'bg-purple-100 text-purple-900'
                              : 'bg-amber-100 text-amber-900'
                          }`}>
                            {tx.transaction_type === 'adjustment' ? 'تعدیل مدیرکل' : 'تسویه فاکتور'}
                          </span>
                        </td>
                        <td className={`py-2 px-2.5 font-mono font-bold whitespace-nowrap ${tx.difference >= 0 ? 'text-rose-700' : 'text-emerald-700'}`}>
                          {tx.difference >= 0 ? '+' : ''}{formatPrice(tx.difference)}
                        </td>
                        <td className="py-2 px-2.5 font-mono text-slate-500 whitespace-nowrap">
                          {formatPrice(tx.old_balance)}
                        </td>
                        <td className="py-2 px-2.5 font-mono font-black text-slate-900 whitespace-nowrap">
                          {formatPrice(tx.balance_after)}
                        </td>
                        <td className="py-2 px-2.5 text-slate-700">
                          {tx.invoice_number && (
                            <span className="font-mono font-bold text-amber-900 ml-1" dir="ltr">
                              [{tx.invoice_number}]
                            </span>
                          )}
                          {tx.reason || '—'}
                        </td>
                        <td className="py-2 px-2.5 text-slate-600 font-bold">{tx.actor_username}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Admin-Only Adjust Balance Modal */}
      {adjustEmp && isSuper && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs print:hidden">
          <form
            onSubmit={handleSubmitAdjust}
            className="bg-white rounded-2xl shadow-2xl max-w-md w-full p-5 border border-slate-200 space-y-4 text-xs"
          >
            <div className="flex items-center justify-between pb-2 border-b border-slate-100">
              <h3 className="font-black text-sm text-slate-900">
                ویرایش مانده حساب پرسنلی — {adjustEmp.name}
              </h3>
              <button
                type="button"
                onClick={() => setAdjustEmp(null)}
                className="p-1 text-slate-400 hover:text-slate-700"
              >
                ✕
              </button>
            </div>
            <div className="p-3 bg-slate-50 rounded-xl border border-slate-200 flex justify-between">
              <span className="text-slate-600">مانده فعلی:</span>
              <strong className="font-mono text-slate-900">{formatPrice(adjustEmp.account_balance)}</strong>
            </div>
            <div>
              <label className="block font-bold text-slate-700 mb-1">مانده جدید ({currencyLabel()}):</label>
              <input
                type="number"
                required
                value={newBalanceInput}
                onChange={(e) => setNewBalanceInput(e.target.value)}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl font-mono text-left"
                dir="ltr"
              />
            </div>
            <div>
              <label className="block font-bold text-slate-700 mb-1">دلیل تغییر (الزامی برای ثبت در دفتر کل):</label>
              <textarea
                required
                rows={2}
                placeholder="مثلاً: تسویه نقدی ماهانه یا اصلاح حساب..."
                value={adjustReason}
                onChange={(e) => setAdjustReason(e.target.value)}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
              />
            </div>
            <div className="flex gap-2 pt-1">
              <button
                type="button"
                onClick={() => setAdjustEmp(null)}
                className="py-2 px-4 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-xl font-bold"
              >
                انصراف
              </button>
              <button
                type="submit"
                disabled={submittingAdjust}
                className="flex-1 py-2 px-4 bg-slate-900 hover:bg-slate-800 text-white rounded-xl font-bold disabled:opacity-50"
              >
                {submittingAdjust ? 'در حال ثبت...' : 'ثبت سند تعدیل حساب'}
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Printable Report Modal — staff invoices + every account activity (incl. edits) in a Jalali range */}
      {reportEmp && (
        <div className="print-modal-root fixed inset-0 z-50 flex items-center justify-center p-2 sm:p-4 bg-slate-950/80 backdrop-blur-xs overflow-y-auto print:p-0 print:bg-transparent print:static">
          <style media="print">{`@page { size: A4 portrait; margin: 8mm 8mm; }`}</style>
          <div className="printable-modal-box bg-white rounded-3xl shadow-2xl max-w-4xl w-full p-6 sm:p-8 border border-slate-200 my-4 max-h-[92vh] overflow-y-auto print:max-w-none print:w-full print:p-0 print:border-none print:shadow-none print:m-0 print:overflow-visible">
            {/* Toolbar (hidden on print) */}
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-4 border-b border-slate-200 mb-5 print:hidden">
              <div className="flex items-center gap-2.5">
                <span className="text-2xl">🧾</span>
                <div>
                  <h2 className="font-black text-lg text-slate-900">گزارش فاکتورها و گردش حساب پرسنلی</h2>
                  <p className="text-xs text-slate-500">
                    پرسنل: <strong className="text-slate-800">{reportEmp.name}</strong> — بازه شمسی: {' '}
                    <strong className="font-mono text-slate-800">{reportStart ? toJalaliDateString(reportStart) : 'ابتدا'}</strong>
                    {' '}تا{' '}
                    <strong className="font-mono text-slate-800">{reportEnd ? toJalaliDateString(reportEnd) : 'اکنون'}</strong>
                  </p>
                </div>
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={triggerReportPrint}
                  className="py-2.5 px-5 bg-emerald-700 hover:bg-emerald-800 text-white rounded-xl text-xs font-bold shadow-md transition-all"
                >
                  🖨️ چاپ گزارش (Print)
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setReportEmp(null);
                    setReportData(null);
                  }}
                  className="py-2.5 px-4 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-xl text-xs font-bold"
                >
                  بستن
                </button>
              </div>
            </div>

            {/* Jalali date range pickers */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 p-3 bg-amber-50/60 border border-amber-200/70 rounded-xl mb-5 print:hidden">
              <ShamsiDateTimePicker
                label="از تاریخ (شروع — شمسی):"
                includeTime={false}
                value={reportStart || null}
                onChange={handleReportStartChange}
              />
              <ShamsiDateTimePicker
                label="تا تاریخ (پایان — شمسی):"
                includeTime={false}
                value={reportEnd || null}
                onChange={handleReportEndChange}
              />
            </div>

            {loadingReport ? (
              <div className="py-12 text-center text-slate-400 text-xs">در حال دریافت گزارش...</div>
            ) : !reportData ? (
              <div className="py-12 text-center text-slate-400 text-xs bg-slate-50 rounded-xl border border-dashed border-slate-200">
                گزارشی برای این بازه یافت نشد یا در حال بارگذاری است.
              </div>
            ) : (
              <div className="space-y-5 font-vazir text-slate-900" dir="rtl">
                {/* Report header */}
                <div className="border-b-2 border-slate-900 pb-4 flex items-start justify-between gap-4">
                  <div>
                    <h1 className="text-lg font-black text-slate-950">گزارش فاکتورها و گردش حساب پرسنلی</h1>
                    <div className="text-xs text-slate-700 mt-1.5 space-y-0.5">
                      <div>
                        نام پرسنل: <strong>{reportData.employee.name}</strong>
                        {' '}(نقش: {getRoleLabel(reportData.employee.role)} — تلفن: <span className="font-mono" dir="ltr">{toPersianDigits(reportData.employee.phone)}</span>)
                      </div>
                      <div>
                        بازه زمانی (شمسی): <strong className="font-mono">{reportData.start_date_jalali ? toJalaliDateString(reportData.start_date_gregorian) : 'ابتدا'}</strong>
                        {' '}تا <strong className="font-mono">{reportData.end_date_jalali ? toJalaliDateString(reportData.end_date_gregorian) : 'اکنون'}</strong>
                      </div>
                    </div>
                  </div>
                  <div className="text-left text-[11px] font-mono space-y-1 shrink-0">
                    <div className="text-slate-500">تاریخ چاپ:</div>
                    <div className="font-bold">{toJalaliDisplay(new Date().toISOString(), true)}</div>
                  </div>
                </div>

                {/* Summary KPIs */}
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 bg-slate-50 border border-slate-200 rounded-xl p-3 text-xs">
                  <div>
                    <span className="text-slate-500 block text-[11px]">تعداد فاکتورهای پرسنل:</span>
                    <strong className="text-sm font-mono text-slate-900">{toPersianDigits(reportData.summary.invoices_count)} فاکتور</strong>
                  </div>
                  <div>
                    <span className="text-slate-500 block text-[11px]">مجموع مبلغ فاکتورها:</span>
                    <strong className="text-sm font-mono text-slate-900">{formatPrice(reportData.summary.invoices_total)}</strong>
                  </div>
                  <div>
                    <span className="text-slate-500 block text-[11px]">تعداد فعالیت‌های حساب:</span>
                    <strong className="text-sm font-mono text-slate-900">{toPersianDigits(reportData.summary.activities_count)} ردیف</strong>
                  </div>
                  <div>
                    <span className="text-slate-500 block text-[11px]">تعدیل‌ها (ویرایش‌ها):</span>
                    <strong className="text-sm font-mono text-purple-800">
                      {toPersianDigits(reportData.summary.adjustments_count)} مورد
                      {reportData.summary.adjustments_count > 0 && (
                        <span className="text-[10px] font-normal text-slate-500"> ({formatPrice(reportData.summary.adjustments_total)})</span>
                      )}
                    </strong>
                  </div>
                  <div>
                    <span className="text-slate-500 block text-[11px]">مانده ابتدای دوره:</span>
                    <strong className="text-sm font-mono text-slate-900">{formatPrice(reportData.summary.opening_balance)}</strong>
                  </div>
                  <div>
                    <span className="text-slate-500 block text-[11px]">خالص تغییر دوره:</span>
                    <strong className={`text-sm font-mono ${reportData.summary.net_change >= 0 ? 'text-rose-700' : 'text-emerald-700'}`}>
                      {reportData.summary.net_change >= 0 ? '+' : ''}{formatPrice(reportData.summary.net_change)}
                    </strong>
                  </div>
                  <div>
                    <span className="text-slate-500 block text-[11px]">مانده پایان دوره:</span>
                    <strong className="text-sm font-mono text-slate-900">{formatPrice(reportData.summary.closing_balance)}</strong>
                  </div>
                  <div>
                    <span className="text-slate-500 block text-[11px]">مانده فعلی حساب:</span>
                    <strong className="text-base font-mono font-black text-amber-900">{formatPrice(reportData.summary.current_balance)}</strong>
                  </div>
                </div>

                {/* Section 1: Related invoices */}
                <div>
                  <h3 className="text-sm font-black text-slate-900 mb-2 flex items-center gap-2">
                    <span>🧾</span> فاکتورهای مرتبط با پرسنل
                    <span className="text-[11px] font-normal text-slate-500">(تسویه‌شده در حساب پرسنلی در این بازه)</span>
                  </h3>
                  <div className="border border-slate-300 rounded-xl overflow-x-auto print:overflow-visible print:border-black print:rounded-none">
                    <table className="w-full text-right text-[11px] print:text-[8pt] border-collapse">
                      <thead className="bg-slate-100 border-b border-slate-400 print:border-black font-extrabold text-slate-800 print:text-black">
                        <tr>
                          <th className="p-1.5 print:p-1 text-center border-l border-slate-200 print:border-black">#</th>
                          <th className="p-1.5 print:p-1 text-center border-l border-slate-200 print:border-black">شماره فاکتور</th>
                          <th className="p-1.5 print:p-1 text-center border-l border-slate-200 print:border-black">تاریخ و ساعت</th>
                          <th className="p-1.5 print:p-1 text-center border-l border-slate-200 print:border-black">میز</th>
                          <th className="p-1.5 print:p-1 text-right border-l border-slate-200 print:border-black">بازی / طرف حساب</th>
                          <th className="p-1.5 print:p-1 text-left border-l border-slate-200 print:border-black">هزینه بازی ({currencyLabel()})</th>
                          <th className="p-1.5 print:p-1 text-left border-l border-slate-200 print:border-black">سفارشات ({currencyLabel()})</th>
                          <th className="p-1.5 print:p-1 text-left border-l border-slate-200 print:border-black">تخفیف ({currencyLabel()})</th>
                          <th className="p-1.5 print:p-1 text-left border-l border-slate-200 print:border-black">مبلغ نهایی ({currencyLabel()})</th>
                          <th className="p-1.5 print:p-1 text-center border-l border-slate-200 print:border-black">پرداخت</th>
                          <th className="p-1.5 print:p-1 text-center">وضعیت</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-200 print:divide-black">
                        {reportData.invoices.length === 0 ? (
                          <tr>
                            <td colSpan={11} className="p-4 text-center text-slate-400">فاکتوری مرتبط با این پرسنل در بازه انتخابی ثبت نشده است.</td>
                          </tr>
                        ) : (
                          reportData.invoices.map((inv, idx) => (
                            <tr key={inv.id} className={idx % 2 === 1 ? 'bg-slate-50/60' : 'bg-white'}>
                              <td className="p-1.5 print:p-1 text-center font-mono border-l border-slate-200 print:border-black">{toPersianDigits(idx + 1)}</td>
                              <td className="p-1.5 print:p-1 text-center font-mono font-bold border-l border-slate-200 print:border-black break-all">{inv.invoice_number}</td>
                              <td className="p-1.5 print:p-1 text-center font-mono text-[10px] border-l border-slate-200 print:border-black whitespace-nowrap">{toJalaliDisplay(inv.created_at, true)}</td>
                              <td className="p-1.5 print:p-1 text-center border-l border-slate-200 print:border-black">{inv.table_number != null ? toPersianDigits(inv.table_number) : '—'}</td>
                              <td className="p-1.5 print:p-1 text-right border-l border-slate-200 print:border-black">
                                {inv.boardgame_name ? <span className="font-bold">{inv.boardgame_name}</span> : null}
                                {inv.customer_name ? <span className="block text-[10px] text-slate-500">{inv.customer_name}</span> : (inv.boardgame_name ? null : '—')}
                              </td>
                              <td className="p-1.5 print:p-1 text-left font-mono border-l border-slate-200 print:border-black">{formatPrice(inv.game_service_fee)}</td>
                              <td className="p-1.5 print:p-1 text-left font-mono border-l border-slate-200 print:border-black">{formatPrice(inv.orders_fee)}</td>
                              <td className="p-1.5 print:p-1 text-left font-mono border-l border-slate-200 print:border-black">{formatPrice(inv.discount_amount)}</td>
                              <td className="p-1.5 print:p-1 text-left font-mono font-black border-l border-slate-200 print:border-black">{formatPrice(inv.final_amount)}</td>
                              <td className="p-1.5 print:p-1 text-center border-l border-slate-200 print:border-black">{reportPaymentLabel(inv.payment_method)}</td>
                              <td className="p-1.5 print:p-1 text-center">{reportInvoiceStatusLabel(inv.status, inv.payment_status)}</td>
                            </tr>
                          ))
                        )}
                      </tbody>
                      {reportData.invoices.length > 0 && (
                        <tfoot>
                          <tr className="bg-slate-100 print:bg-transparent font-black border-t-2 border-slate-400 print:border-black">
                            <td colSpan={8} className="p-1.5 print:p-1 text-left border-l border-slate-200 print:border-black">مجموع مبلغ فاکتورهای پرسنل:</td>
                            <td className="p-1.5 print:p-1 text-left font-mono border-l border-slate-200 print:border-black">{formatPrice(reportData.summary.invoices_total)}</td>
                            <td className="border-l border-slate-200 print:border-black" />
                            <td />
                          </tr>
                        </tfoot>
                      )}
                    </table>
                  </div>
                </div>

                {/* Section 2: Every account activity (settlements + audited edits) */}
                <div>
                  <h3 className="text-sm font-black text-slate-900 mb-2 flex items-center gap-2">
                    <span>📜</span> گردش کامل حساب پرسنلی
                    <span className="text-[11px] font-normal text-slate-500">(تمام فعالیت‌های حساب، شامل تعدیل‌ها/ویرایش‌های ثبت‌شده)</span>
                  </h3>
                  <div className="border border-slate-300 rounded-xl overflow-x-auto print:overflow-visible print:border-black print:rounded-none">
                    <table className="w-full text-right text-[11px] print:text-[8pt] border-collapse">
                      <thead className="bg-slate-100 border-b border-slate-400 print:border-black font-extrabold text-slate-800 print:text-black">
                        <tr>
                          <th className="p-1.5 print:p-1 text-center border-l border-slate-200 print:border-black">#</th>
                          <th className="p-1.5 print:p-1 text-center border-l border-slate-200 print:border-black">تاریخ و ساعت</th>
                          <th className="p-1.5 print:p-1 text-center border-l border-slate-200 print:border-black">نوع فعالیت</th>
                          <th className="p-1.5 print:p-1 text-left border-l border-slate-200 print:border-black">مبلغ تغییر ({currencyLabel()})</th>
                          <th className="p-1.5 print:p-1 text-left border-l border-slate-200 print:border-black">مانده قبل ({currencyLabel()})</th>
                          <th className="p-1.5 print:p-1 text-left border-l border-slate-200 print:border-black">مانده بعد ({currencyLabel()})</th>
                          <th className="p-1.5 print:p-1 text-center border-l border-slate-200 print:border-black">فاکتور</th>
                          <th className="p-1.5 print:p-1 text-right border-l border-slate-200 print:border-black">شرح / دلیل ویرایش</th>
                          <th className="p-1.5 print:p-1 text-center">ثبت‌کننده</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-200 print:divide-black">
                        {reportData.activities.length === 0 ? (
                          <tr>
                            <td colSpan={9} className="p-4 text-center text-slate-400">فعالیتی در حساب این پرسنل در بازه انتخابی ثبت نشده است.</td>
                          </tr>
                        ) : (
                          reportData.activities.map((tx, idx) => (
                            <tr key={tx.id} className={tx.is_edit ? 'bg-purple-50/50 print:bg-transparent' : idx % 2 === 1 ? 'bg-slate-50/60' : 'bg-white'}>
                              <td className="p-1.5 print:p-1 text-center font-mono border-l border-slate-200 print:border-black">{toPersianDigits(idx + 1)}</td>
                              <td className="p-1.5 print:p-1 text-center font-mono text-[10px] border-l border-slate-200 print:border-black whitespace-nowrap">{toJalaliDisplay(tx.created_at, true)}</td>
                              <td className="p-1.5 print:p-1 text-center border-l border-slate-200 print:border-black">
                                {tx.is_edit ? (
                                  <span className="font-bold text-purple-800">تعدیل / ویرایش</span>
                                ) : (
                                  <span className="font-bold text-amber-800">تسویه فاکتور</span>
                                )}
                              </td>
                              <td className={`p-1.5 print:p-1 text-left font-mono font-bold border-l border-slate-200 print:border-black ${tx.difference >= 0 ? 'text-rose-700' : 'text-emerald-700'}`}>
                                {tx.difference >= 0 ? '+' : ''}{formatPrice(tx.difference)}
                              </td>
                              <td className="p-1.5 print:p-1 text-left font-mono border-l border-slate-200 print:border-black">{formatPrice(tx.old_balance)}</td>
                              <td className="p-1.5 print:p-1 text-left font-mono font-black border-l border-slate-200 print:border-black">{formatPrice(tx.balance_after)}</td>
                              <td className="p-1.5 print:p-1 text-center font-mono border-l border-slate-200 print:border-black">{tx.invoice_number || '—'}</td>
                              <td className="p-1.5 print:p-1 text-right border-l border-slate-200 print:border-black">{tx.reason || '—'}</td>
                              <td className="p-1.5 print:p-1 text-center font-bold">{tx.actor_username}</td>
                            </tr>
                          ))
                        )}
                      </tbody>
                    </table>
                  </div>
                </div>

                {/* Signatures */}
                <div className="grid grid-cols-2 gap-8 pt-6 mt-2 border-t border-slate-200 text-xs print:break-inside-avoid">
                  <div>
                    <div className="text-slate-500 mb-8">مهر و امضای مدیرکل/مدیرکافه:</div>
                    <div className="border-b border-dashed border-slate-400 h-8" />
                  </div>
                  <div>
                    <div className="text-slate-500 mb-8">امضای پرسنل ({reportData.employee.name}):</div>
                    <div className="border-b border-dashed border-slate-400 h-8" />
                  </div>
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
