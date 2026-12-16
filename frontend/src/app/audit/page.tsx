'use client';

import { confirmAction } from '@/components/ui/ConfirmDialog';

import { useState, useEffect } from 'react';
import { api } from '@/lib/api';
import { AuditLog } from '@/types';
import { toPersianDigits, formatDateTime } from '@/lib/utils';
import { canAccessManagement, getStoredUser } from '@/lib/auth';
import { showToast } from '@/components/Toast';
import { useNormalCafeMode } from '@/lib/cafeMode';
import KitchenReceiptHistorySection from '@/components/KitchenReceiptHistorySection';

export default function AuditPage() {
  const normalCafeMode = useNormalCafeMode();
  const [logs, setLogs] = useState<AuditLog[]>([]);
  const [loading, setLoading] = useState(true);
  const [usernameFilter, setUsernameFilter] = useState('');
  const [actionFilter, setActionFilter] = useState('');
  const [exporting, setExporting] = useState(false);
  const [clearing, setClearing] = useState(false);
  const [activeTab, setActiveTab] = useState<'EVENTS' | 'KITCHEN_RECEIPTS'>('EVENTS');

  const currentUser = getStoredUser();
  const isMgmt = canAccessManagement(currentUser?.role);

  useEffect(() => {
    loadLogs();
  }, [actionFilter]);

    async function handleExportLogs() {
    setExporting(true);
    try {
      await api.audit.exportCsv({
        username: usernameFilter || undefined,
        action: actionFilter || undefined,
      });
      showToast('فایل لاگ‌ها با موفقیت دانلود شد', 'success');
    } catch (err: any) {
      showToast(err.message || 'خطا در دانلود لاگ‌ها', 'error');
    } finally {
      setExporting(false);
    }
  }

  async function handleClearLogs() {
    if (!await confirmAction({
      title: 'پاک‌سازی لاگ‌های سیستم',
      description: 'تمام لاگ‌های ثبت‌شده از پایگاه داده حذف می‌شوند. این عملیات قابل بازگشت نیست.',
      confirmLabel: 'پاک‌سازی لاگ‌ها',
      tone: 'danger',
      requireText: 'پاک‌سازی',
    })) {
      return;
    }
    setClearing(true);
    try {
      const res = await api.audit.clear();
      showToast(res.message || 'لاگ‌های سیستم با موفقیت پاک‌سازی شدند', 'success');
      await loadLogs();
    } catch (err: any) {
      showToast(err.message || 'خطا در پاک‌سازی لاگ‌ها', 'error');
    } finally {
      setClearing(false);
    }
  }

  async function loadLogs() {
    setLoading(true);
    try {
      const data = await api.audit.list({
        username: usernameFilter || undefined,
        action: actionFilter || undefined,
      });
      setLogs(data);
    } catch {
      // Ignored
    } finally {
      setLoading(false);
    }
  }

  if (!isMgmt) {
    return (
      <div className="py-20 text-center bg-white rounded-2xl border border-slate-200">
        <h3 className="font-extrabold text-base text-rose-700">عدم دسترسی</h3>
        <p className="text-xs text-slate-500 mt-1">تنها مدیران کافه به تاریخچه لاگ‌های امنیتی دسترسی دارند.</p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
        <div>
          <h2 className="text-xl font-extrabold text-slate-800">لاگ وقایع و ردگیری عملیات (Audit Log)</h2>
          <p className="text-xs text-slate-500 mt-1">{normalCafeMode ? 'ثبت شفاف کلیه فعالیت‌های پرسنل (سفارشات، تسویه، تغییر عضویت، شیفت‌ها و رزرواسیون)' : 'ثبت شفاف کلیه فعالیت‌های پرسنل (شروع بازی، تسویه، تغییر عضویت، شیفت‌ها و رزرواسیون)'}</p>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          <button
            type="button"
            onClick={handleExportLogs}
            disabled={exporting}
            className="py-2 px-3.5 bg-slate-100 hover:bg-slate-200 text-slate-800 rounded-xl text-xs font-bold transition-all flex items-center gap-1.5 disabled:opacity-50"
            title="دانلود فایل خروجی تمام لاگ‌های سیستم"
          >
            <span>📥</span> {exporting ? 'در حال دریافت...' : 'دانلود لاگ‌ها (CSV)'}
          </button>
          <button
            type="button"
            onClick={handleClearLogs}
            disabled={clearing}
            className="py-2 px-3.5 bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 rounded-xl text-xs font-bold transition-all flex items-center gap-1.5 disabled:opacity-50"
            title="پاک‌سازی و خلوت کردن سرور از لاگ‌های قدیمی"
          >
            <span>🗑️</span> {clearing ? 'در حال پاک‌سازی...' : 'پاک‌سازی لاگ‌ها'}
          </button>
        </div>
      </div>

      {/* Tabs: System Event Logs vs Kitchen Receipt History & Resend */}
      <div className="flex bg-slate-100 p-1 rounded-xl w-fit text-xs font-extrabold gap-1">
        <button
          type="button"
          onClick={() => setActiveTab('EVENTS')}
          className={`px-4 py-2 rounded-lg transition-all ${
            activeTab === 'EVENTS' ? 'bg-white text-slate-900 shadow-2xs' : 'text-slate-600 hover:text-slate-900'
          }`}
        >
          📜 لاگ رویدادهای سیستم
        </button>
        <button
          type="button"
          onClick={() => setActiveTab('KITCHEN_RECEIPTS')}
          className={`px-4 py-2 rounded-lg transition-all ${
            activeTab === 'KITCHEN_RECEIPTS' ? 'bg-white text-amber-900 shadow-2xs' : 'text-slate-600 hover:text-slate-900'
          }`}
        >
          🧾 تاریخچه فیش‌های آشپزخانه و ارسال مجدد
        </button>
      </div>

      {activeTab === 'KITCHEN_RECEIPTS' ? (
        <KitchenReceiptHistorySection />
      ) : (
        <>
      {/* Filter and Search */}
      <div className="bg-white p-4 rounded-2xl border border-slate-200 shadow-xs flex flex-col sm:flex-row gap-3">
        <div className="flex-1 flex gap-2">
          <input
            type="text"
            placeholder="جستجوی نام کاربر یا پرسنل..."
            value={usernameFilter}
            onChange={(e) => setUsernameFilter(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && loadLogs()}
            className="w-full px-3 py-2 text-xs bg-slate-50 border border-slate-200 rounded-xl"
          />
          <button
            onClick={loadLogs}
            className="px-4 py-2 bg-slate-900 text-white text-xs font-bold rounded-xl"
          >
            جستجو
          </button>
        </div>
        <div className="w-full sm:w-60">
          <select
            value={actionFilter}
            onChange={(e) => setActionFilter(e.target.value)}
            className="w-full px-3 py-2 text-xs bg-slate-50 border border-slate-200 rounded-xl"
          >
            <option value="">همه انواع عملیات</option>
            {!normalCafeMode && <option value="START_SESSION">شروع بازی (START_SESSION)</option>}
            <option value="CHECKOUT_SESSION">تسویه فاکتور (CHECKOUT_SESSION)</option>
            {!normalCafeMode && <option value="CANCEL_SESSION">لغو بازی (CANCEL_SESSION)</option>}
            <option value="CREATE_CUSTOMER">ثبت مشتری (CREATE_CUSTOMER)</option>
            <option value="UPDATE_MEMBERSHIP_LEVEL">تغییر سطح عضویت (UPDATE_MEMBERSHIP)</option>
            <option value="CREATE_RESERVATION">ثبت رزرو (CREATE_RESERVATION)</option>
            <option value="CREATE_ORDER">ثبت سفارش کافه (CREATE_ORDER)</option>
            <option value="CLOCK_IN">ورود به شیفت (CLOCK_IN)</option>
            <option value="CLOCK_OUT">خروج از شیفت (CLOCK_OUT)</option>
          </select>
        </div>
      </div>

      {/* Audit Log Table */}
      <div className="bg-white rounded-2xl border border-slate-200 shadow-xs overflow-hidden">
        {loading ? (
          <div className="py-20 text-center text-slate-400 text-sm">در حال بارگذاری لاگ‌ها...</div>
        ) : logs.length === 0 ? (
          <div className="py-16 text-center text-slate-400 text-sm">هیچ رویدادی با این فیلتر ثبت نشده است</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-right text-xs">
              <thead className="bg-slate-50 text-slate-500 font-bold border-b border-slate-200">
                <tr>
                  <th className="py-3 px-4">کاربر</th>
                  <th className="py-3 px-4">عنوان اقدام</th>
                  <th className="py-3 px-4">موجودیت و شناسه</th>
                  <th className="py-3 px-4">شرح دقیق رویداد</th>
                  <th className="py-3 px-4">زمان ثبت</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {logs.map((log) => (
                  <tr key={log.id} className="hover:bg-slate-50/80 transition-colors">
                    <td className="py-3 px-4 font-black text-slate-900 flex items-center gap-1.5">
                      <span className="w-6 h-6 rounded-full bg-slate-100 flex items-center justify-center text-[10px]">
                        👤
                      </span>
                      <span>{log.username}</span>
                    </td>
                    <td className="py-3 px-4">
                      <span className="px-2 py-0.5 rounded-md font-mono text-[10px] font-bold bg-amber-50 text-amber-900 border border-amber-200/60">
                        {log.action}
                      </span>
                    </td>
                    <td className="py-3 px-4 font-mono text-slate-600">
                      {log.entity} #{toPersianDigits(log.entity_id || '')}
                    </td>
                    <td className="py-3 px-4 text-slate-800 font-medium">{log.details}</td>
                    <td className="py-3 px-4 text-slate-400 font-mono">
                      {formatDateTime(log.created_at)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
        </>
      )}
    </div>
  );
}
