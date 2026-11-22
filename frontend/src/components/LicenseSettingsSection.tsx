'use client';

import { useState, useEffect, useCallback } from 'react';
import { api } from '@/lib/api';
import { LicenseAuditLogItem, LicenseStatus } from '@/types';
import { showToast } from '@/components/Toast';
import { toPersianDigits } from '@/lib/utils';

export default function LicenseSettingsSection() {
  const [license, setLicense] = useState<LicenseStatus | null>(null);
  const [auditLogs, setAuditLogs] = useState<LicenseAuditLogItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [licenseInput, setLicenseInput] = useState('');
  const [activating, setActivating] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [showAudit, setShowAudit] = useState(false);

  const loadLicense = useCallback(async () => {
    setLoading(true);
    try {
      const [statusData, logsData] = await Promise.all([
        api.license.getStatus(),
        api.license.getAudit(15).catch(() => []),
      ]);
      setLicense(statusData);
      setAuditLogs(Array.isArray(logsData) ? logsData : []);
    } catch (err: any) {
      setErrorMsg(err?.message || 'خطا در دریافت وضعیت لایسنس');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadLicense();
  }, [loadLicense]);

  async function handleActivate(e: React.FormEvent) {
    e.preventDefault();
    const cleaned = licenseInput.trim();
    if (!cleaned) {
      setErrorMsg('لطفاً رشته لایسنس امضاشده را وارد کنید');
      return;
    }
    setActivating(true);
    setErrorMsg(null);
    try {
      const res = await api.license.activate(cleaned);
      setLicense(res.license);
      setLicenseInput('');
      showToast('لایسنس با موفقیت ثبت و فعال‌سازی شد', 'success');
      window.dispatchEvent(new Event('license_updated'));
      await loadLicense();
    } catch (err: any) {
      const msg = err?.message || 'خطا در فعال‌سازی لایسنس';
      setErrorMsg(msg);
      showToast(msg, 'error');
    } finally {
      setActivating(false);
    }
  }

  function handleFileChange(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      const content = typeof reader.result === 'string' ? reader.result.trim() : '';
      if (content) setLicenseInput(content);
    };
    reader.readAsText(file, 'utf-8');
  }

  function copyInstallationId() {
    if (!license?.installation_id) return;
    try {
      navigator.clipboard.writeText(license.installation_id);
      showToast('شناسه نصب در کلیپ‌بورد کپی شد', 'success');
    } catch {
      showToast('امکان کپی خودکار وجود نداشت', 'info');
    }
  }

  const statusTone =
    license?.status === 'active'
      ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
      : license?.status === 'clock_tampered'
      ? 'bg-rose-50 border-rose-300 text-rose-800'
      : 'bg-amber-50 border-amber-200 text-amber-800';

  const badgeTone =
    license?.status === 'active'
      ? 'bg-emerald-100 text-emerald-800 border-emerald-300'
      : 'bg-rose-100 text-rose-800 border-rose-300';

  return (
    <div className="bg-white rounded-2xl border border-slate-200 shadow-xs p-5 space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-slate-100 pb-4">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-indigo-50 border border-indigo-200 text-indigo-700 flex items-center justify-center text-xl">
            🔐
          </div>
          <div>
            <h3 className="font-extrabold text-base text-slate-900">
              لایسنس سیستم (License)
            </h3>
            <p className="text-xs text-slate-500 mt-0.5">
              وضعیت اعتبار لایسنس امضاشده (Ed25519)، تاریخ انقضا، روزهای باقی‌مانده و تمدید
            </p>
          </div>
        </div>
        {license && (
          <span className={`px-3 py-1 rounded-full text-xs font-extrabold border self-start sm:self-center ${badgeTone}`}>
            {license.status_label_fa}
          </span>
        )}
      </div>

      {loading ? (
        <div className="py-6 text-center text-xs font-bold text-slate-400">
          در حال دریافت اطلاعات لایسنس...
        </div>
      ) : license ? (
        <div className="space-y-4">
          <div className={`rounded-xl border p-3.5 text-xs font-bold leading-relaxed ${statusTone}`}>
            {license.message}
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
            <div className="bg-slate-50 border border-slate-200/80 rounded-xl p-3 space-y-1">
              <div className="text-slate-500 font-semibold">شناسه نصب (Installation ID)</div>
              <button
                type="button"
                onClick={copyInstallationId}
                className="font-mono font-extrabold text-amber-800 hover:underline text-left"
                title="کلیک برای کپی"
              >
                {license.installation_id} 📋
              </button>
            </div>

            <div className="bg-slate-50 border border-slate-200/80 rounded-xl p-3 space-y-1">
              <div className="text-slate-500 font-semibold">دارنده لایسنس</div>
              <div className="font-extrabold text-slate-900">
                {license.customer_name || 'ثبت نشده'}
              </div>
            </div>

            <div className="bg-slate-50 border border-slate-200/80 rounded-xl p-3 space-y-1">
              <div className="text-slate-500 font-semibold">تاریخ انقضا (شمسی)</div>
              <div className="font-extrabold text-slate-900">
                {license.expires_at_jalali ? toPersianDigits(license.expires_at_jalali) : '—'}
              </div>
            </div>

            <div className="bg-slate-50 border border-slate-200/80 rounded-xl p-3 space-y-1">
              <div className="text-slate-500 font-semibold">روزهای باقی‌مانده</div>
              <div
                className={`font-extrabold text-base ${
                  (license.days_remaining ?? 0) <= 10 ? 'text-rose-600' : 'text-emerald-700'
                }`}
              >
                {toPersianDigits(license.days_remaining ?? 0)} روز
              </div>
            </div>
          </div>

          <form onSubmit={handleActivate} className="space-y-3 pt-2 border-t border-slate-100">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <label className="text-xs font-extrabold text-slate-800">
                فعال‌سازی / تمدید لایسنس جدید:
              </label>
              <label className="cursor-pointer text-xs font-bold text-indigo-700 hover:underline">
                <span>بارگذاری فایل لایسنس (.lic)</span>
                <input
                  type="file"
                  accept=".lic,.txt"
                  onChange={handleFileChange}
                  className="hidden"
                />
              </label>
            </div>
            <textarea
              dir="ltr"
              rows={3}
              value={licenseInput}
              onChange={(e) => setLicenseInput(e.target.value)}
              placeholder="رشته لایسنس امضاشده (BGC1....) را اینجا وارد کنید"
              className="w-full rounded-xl border border-slate-300 bg-slate-50 px-3.5 py-2.5 text-xs font-mono text-slate-800 focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
            {errorMsg && (
              <div className="p-2.5 rounded-xl bg-rose-50 border border-rose-200 text-xs font-bold text-rose-700">
                {errorMsg}
              </div>
            )}
            <div className="flex flex-wrap items-center justify-between gap-3">
              <button
                type="submit"
                disabled={activating}
                className="px-5 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 disabled:opacity-60 text-white text-xs font-extrabold transition-all shadow-xs"
              >
                {activating ? 'در حال اعتبارسنجی...' : 'فعال‌سازی / تمدید لایسنس'}
              </button>
              {auditLogs.length > 0 && (
                <button
                  type="button"
                  onClick={() => setShowAudit((v) => !v)}
                  className="text-xs font-bold text-slate-600 hover:text-slate-900 underline"
                >
                  {showAudit ? 'بستن تاریخچه رویدادهای لایسنس' : `مشاهده تاریخچه رویدادها (${toPersianDigits(auditLogs.length)})`}
                </button>
              )}
            </div>
          </form>

          {showAudit && auditLogs.length > 0 && (
            <div className="overflow-x-auto border border-slate-200 rounded-xl">
              <table className="w-full text-xs text-right">
                <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
                  <tr>
                    <th className="py-2 px-3 font-bold">زمان</th>
                    <th className="py-2 px-3 font-bold">رویداد</th>
                    <th className="py-2 px-3 font-bold">کاربر</th>
                    <th className="py-2 px-3 font-bold">جزئیات</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {auditLogs.map((log) => (
                    <tr key={log.id} className="hover:bg-slate-50/70">
                      <td className="py-2 px-3 whitespace-nowrap font-mono text-[11px] text-slate-600">
                        {log.created_at_jalali ? toPersianDigits(log.created_at_jalali) : '—'}
                      </td>
                      <td className="py-2 px-3 font-bold text-slate-800">{log.event_type}</td>
                      <td className="py-2 px-3 text-slate-600">{log.actor_username || 'سیستم'}</td>
                      <td className="py-2 px-3 text-slate-600">{log.details || '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      ) : null}
    </div>
  );
}
