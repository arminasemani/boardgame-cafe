'use client';

import { useEffect, useState } from 'react';
import { api } from '@/lib/api';
import { StaffAccountSummary, StaffAccountTransaction } from '@/types';
import { getStoredUser, isSuperAdmin, canAccessManagement, getRoleLabel } from '@/lib/auth';
import { toPersianDigits, formatPrice, toJalaliDisplay, useCurrencyMode, currencyLabel, toDisplay, toBase } from '@/lib/utils';
import { showToast } from '@/components/Toast';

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
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 bg-white p-5 rounded-2xl border border-slate-200 shadow-2xs">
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

      <div className="bg-white p-4 rounded-2xl border border-slate-200 shadow-2xs space-y-4">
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
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs">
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
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs">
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
    </div>
  );
}
