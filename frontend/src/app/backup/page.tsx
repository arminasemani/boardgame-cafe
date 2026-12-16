'use client';

import { confirmAction } from '@/components/ui/ConfirmDialog';

import { useEffect, useState } from 'react';
import { api } from '@/lib/api';
import { showToast } from '@/components/Toast';
import { canAccessManagement, getStoredUser } from '@/lib/auth';
import { toPersianDigits, formatDate, formatDateTime } from '@/lib/utils';

export default function BackupPage() {
  const user = getStoredUser();
  const isMgmt = canAccessManagement(user?.role);

  const [activeTab, setActiveTab] = useState<'export' | 'import'>('export');
  const [backupDir, setBackupDir] = useState('');

  // Export State
  const [exportPath, setExportPath] = useState('');
  const [exporting, setExporting] = useState(false);
  const [lastExportResult, setLastExportResult] = useState<any>(null);

  // Import State
  const [importPath, setImportPath] = useState('');
  const [wipeExisting, setWipeExisting] = useState(true);
  const [importing, setImporting] = useState(false);
  const [lastImportResult, setLastImportResult] = useState<any>(null);

  // Upload State
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);

  // Dry-run / validation preview
  const [validating, setValidating] = useState(false);
  const [previewResult, setPreviewResult] = useState<any>(null);

  useEffect(() => {
    if (!isMgmt) return;
    api.backup
      .status()
      .then((res) => setBackupDir(res.backup_dir || ''))
      .catch(() => {});
  }, [isMgmt]);

  // 1. Handle Export to Server Path
  async function handleExportToServer(e: React.FormEvent) {
    e.preventDefault();
    if (!exportPath.trim()) {
      showToast('لطفاً مسیر ذخیره‌سازی را مشخص کنید', 'error');
      return;
    }

    setExporting(true);
    try {
      const res = await api.backup.export(exportPath.trim());
      setLastExportResult(res);
      showToast(res.message || 'پشتیبان‌گیری در مسیر سرور با موفقیت انجام شد', 'success');
    } catch (err: any) {
      showToast(err.message || 'خطا در پشتیبان‌گیری', 'error');
    } finally {
      setExporting(false);
    }
  }

  // 2. Handle Browser Download
  async function handleDownloadBackup() {
    setExporting(true);
    try {
      showToast('در حال آماده‌سازی و دانلود فایل پشتیبان...', 'info');
      const blob = await api.backup.downloadBlob();
      const blobUrl = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = blobUrl;
      a.download = `boardgame_cafe_backup_${new Date().toISOString().slice(0, 10)}.json`;
      document.body.appendChild(a);
      a.click();
      window.URL.revokeObjectURL(blobUrl);
      document.body.removeChild(a);
      showToast('فایل پشتیبان دیتابیس با موفقیت دانلود شد', 'success');
    } catch (err: any) {
      showToast(err.message || 'خطا در دانلود فایل پشتیبان', 'error');
    } finally {
      setExporting(false);
    }
  }

  // 3. Handle Import from Server Path
  async function handleImportFromServer(e: React.FormEvent) {
    e.preventDefault();
    if (!importPath.trim()) {
      showToast('لطفاً مسیر فایل پشتیبان در سرور را وارد کنید', 'error');
      return;
    }

    const confirmMsg = wipeExisting
      ? 'آیا از بازیابی اطلاعات اطمینان دارید؟ تمامی داده‌های فعلی پاک و با محتوای این فایل جایگزین خواهند شد.'
      : 'آیا از بازیابی اطلاعات اطمینان دارید؟';
    if (!await confirmAction({
      title: 'بازیابی پشتیبان',
      description: confirmMsg,
      confirmLabel: wipeExisting ? 'پاک‌سازی و بازیابی' : 'بازیابی',
      tone: wipeExisting ? 'danger' : 'warning',
      requireText: wipeExisting ? 'بازیابی' : undefined,
    })) return;

    setImporting(true);
    try {
      const res = await api.backup.import({
        file_path: importPath.trim(),
        wipe_existing: wipeExisting,
      });
      setLastImportResult(res);
      showToast(res.message || 'اطلاعات دیتابیس با موفقیت بازیابی شد', 'success');
    } catch (err: any) {
      showToast(err.message || 'خطا در بازیابی اطلاعات', 'error');
    } finally {
      setImporting(false);
    }
  }

  // 4. Handle File Upload Import
  async function handleUploadBackup(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedFile) {
      showToast('لطفاً یک فایل پشتیبان با پسوند .json انتخاب کنید', 'error');
      return;
    }

    const confirmMsg = wipeExisting
      ? 'آیا از بارگذاری و بازیابی این فایل اطمینان دارید؟ تمامی داده‌های فعلی پاک و اطلاعات این فایل جایگزین خواهند شد.'
      : 'آیا از بارگذاری و بازیابی اطلاعات این فایل اطمینان دارید؟';
    if (!await confirmAction({
      title: 'بازیابی فایل پشتیبان',
      description: confirmMsg,
      confirmLabel: wipeExisting ? 'پاک‌سازی و بازیابی' : 'بازیابی',
      tone: wipeExisting ? 'danger' : 'warning',
      requireText: wipeExisting ? 'بازیابی' : undefined,
    })) return;

    setUploading(true);
    try {
      showToast('در حال بررسی فایل و بازیابی اطلاعات پایگاه داده...', 'info');

      // 1. Read and parse JSON client-side first
      const fileContent = await selectedFile.text();
      let backupData: any = null;
      try {
        backupData = JSON.parse(fileContent);
      } catch (parseErr: any) {
        throw new Error('فایل انتخاب‌شده یک فایل JSON معتبر نیست. لطفاً فایل خروجی پشتیبان را انتخاب نمایید.');
      }

      // 2. Primary method: send parsed JSON directly via api.backup.import
      try {
        const res = await api.backup.import({
          backup_data: backupData,
          wipe_existing: wipeExisting,
        });
        setLastImportResult(res);
        showToast(res.message || 'فایل پشتیبان با موفقیت بازیابی شد', 'success');
        setSelectedFile(null);
        return;
      } catch (importErr: any) {
        console.warn('Direct JSON import error, falling back to upload endpoint:', importErr);
        // 3. Fallback method: send multipart file to api.backup.upload
        const res = await api.backup.upload(selectedFile, wipeExisting);
        setLastImportResult(res);
        showToast(res.message || 'فایل پشتیبان با موفقیت بازیابی شد', 'success');
        setSelectedFile(null);
      }
    } catch (err: any) {
      showToast(err.message || 'خطا در بارگذاری و بازیابی فایل پشتیبان', 'error');
    } finally {
      setUploading(false);
    }
  }

  // 5. Dry-run validation (no data is written)
  async function handleValidateFromServer() {
    if (!importPath.trim()) {
      showToast('لطفاً مسیر فایل پشتیبان در سرور را وارد کنید', 'error');
      return;
    }
    setValidating(true);
    setPreviewResult(null);
    try {
      const res = await api.backup.validate({ file_path: importPath.trim(), wipe_existing: wipeExisting });
      setPreviewResult(res.restore_report);
      showToast(res.message || 'فایل پشتیبان معتبر است', 'success');
    } catch (err: any) {
      showToast(err.message || 'فایل پشتیبان معتبر نیست', 'error');
    } finally {
      setValidating(false);
    }
  }

  async function handleValidateUpload() {
    if (!selectedFile) {
      showToast('لطفاً یک فایل پشتیبان با پسوند .json انتخاب کنید', 'error');
      return;
    }
    setValidating(true);
    setPreviewResult(null);
    try {
      const fileContent = await selectedFile.text();
      const backupData = JSON.parse(fileContent);
      const res = await api.backup.validate({ backup_data: backupData, wipe_existing: wipeExisting });
      setPreviewResult(res.restore_report);
      showToast(res.message || 'فایل پشتیبان معتبر است', 'success');
    } catch (err: any) {
      showToast(err.message || 'فایل پشتیبان معتبر نیست', 'error');
    } finally {
      setValidating(false);
    }
  }

  const tableLabels: Record<string, string> = {
    users: 'کاربران سیستم',
    employees: 'پرسنل و کارمندان',
    employee_shifts: 'شیفت‌های کاری پرسنل',
    membership_levels: 'سطوح و اشتراک‌های باشگاه مشتریان',
    table_groups: 'بخش‌ها و تب‌های میزها (سالن‌ها و فضاها)',
    cafe_tables: 'میزهای کافه و نام‌های نمایشی',
    customers: 'مشتریان و اعضا',
    customer_points_transactions: 'تراکنش‌های امتیاز وفاداری',
    customer_visits: 'سوابق مراجعه مشتریان',
    shelves: 'قفسه‌های سالن',
    shelf_positions: 'جایگاه‌های بازی‌ها',
    boardgames: 'آرشیو بردگیم‌ها',
    boardgame_personnel: 'پرسنل آموزش‌دهنده بردگیم‌ها',
    google_sheets_sync_queue: 'صف همگام‌سازی گوگل شیت',
    game_sessions: 'نشست‌های بازی',
    game_session_segments: 'سگمنت‌های بازی در نشست‌ها',
    session_participants: 'بازیکنان و مراجعین نشست‌ها',
    checkouts: 'سوابق تسویه گذشته',
    reservations: 'رزرواسیون‌ها',
    products: 'منوی کافه و کالاها',
    inventory_items: 'اقلام انبار و مواد اولیه',
    stock_receipts: 'رسیدهای ورود به انبار',
    stock_receipt_lines: 'ردیف‌های ورود کالا',
    inventory_batches: 'بچ‌ها و پارت‌های موجودی انبار',
    recipes: 'رسپی‌ها و فرمول ساخت',
    recipe_ingredients: 'مواد اولیه رسپی‌ها',
    shopping_list_entries: 'لیست خرید انبار',
    inventory_discrepancies: 'مغایرت‌ها و انبارگردانی',
    game_service_items: 'تعرفه‌های خدمات بازی',
    session_game_services: 'خدمات بازی نشست‌ها',
    orders: 'سفارشات ثبت‌شده کافه',
    order_items: 'اقلام سفارشات کافه',
    invoices: 'فاکتورهای مالی',
    invoice_items: 'اقلام فاکتورها',
    invoice_inventory_processings: 'پردازش خروج انبار فاکتورها',
    inventory_batch_allocations: 'تخصیص بچ‌های انبار',
    payments: 'پرداخت‌ها و تراکنش‌ها',
    payment_methods: 'روش‌ها و شیوه‌های پرداخت',
    kitchen_printers: 'چاپگرهای متصل آشپزخانه',
    product_printers: 'مسیریابی محصول به چاپگر',
    kitchen_tickets: 'فیش‌های سفارش آشپزخانه',
    kitchen_ticket_dispatches: 'ارسال‌های فیش به چاپگرها',
    inventory_transactions: 'تراکنش‌های کاردکس انبار',
    staff_account_transactions: 'تراکنش‌های حساب پرسنلی',
    license_state: 'وضعیت لایسنس نصب',
    license_audit_logs: 'لاگ ممیزی لایسنس',
    settings: 'تنظیمات پایه و عمومی سامانه',
    audit_logs: 'لاگ‌های امنیتی و رویدادها',
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4">
        <div>
          <h2 className="text-xl font-extrabold text-slate-800 flex items-center gap-2">
            <span>💾</span> پشتیبان‌گیری و بازیابی داده‌ها (Backup & Restore)
          </h2>
          <p className="text-xs text-slate-500 mt-1">
            تهیه خروجی کامل از کلیه دیتابیس‌ها در مسیر دلخواه سرور یا فایل دانلودی، و بازیابی اطلاعات از مسیر دلخواه یا فایل بارگذاری‌شده.
          </p>
        </div>

        {/* Tab Switcher */}
        <div className="flex bg-slate-100 p-1 rounded-xl">
          <button
            onClick={() => setActiveTab('export')}
            className={`px-4 py-2 rounded-lg text-xs font-bold transition-all ${
              activeTab === 'export' ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-500 hover:text-slate-700'
            }`}
          >
            📤 تهیه پشتیبان (Export)
          </button>
          <button
            onClick={() => setActiveTab('import')}
            className={`px-4 py-2 rounded-lg text-xs font-bold transition-all ${
              activeTab === 'import' ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-500 hover:text-slate-700'
            }`}
          >
            📥 بازیابی اطلاعات (Restore)
          </button>
        </div>
      </div>

      {/* Access Guard */}
      {!isMgmt && (
        <div className="bg-amber-50 border border-amber-200 text-amber-800 rounded-2xl p-4 text-xs font-bold">
          ⚠️ توجه: عملیات پشتیبان‌گیری و بازیابی تنها برای مدیران سیستم (مدیر ارشد و مدیر شیفت) مجاز است.
        </div>
      )}

      {/* EXPORT TAB */}
      {activeTab === 'export' && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Main Export Card */}
          <div className="lg:col-span-2 space-y-6">
            <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-xs space-y-6">
              <div>
                <h3 className="text-base font-extrabold text-slate-900 mb-1">
                  روش اول: ذخیره فایل پشتیبان در مسیر دلخواه سرور
                </h3>
                <p className="text-xs text-slate-500">
                  می‌توانید فایل JSON حاوی اطلاعات کامل تمامی بخش‌های دیتابیس (میزها، تب‌ها، پرینترها، شیوه‌های پرداخت، فاکتورها، سفارشات و تنظیمات) را مستقیماً در یک مسیر مشخص از سرور ذخیره نمایید.
                </p>
              </div>

              <form onSubmit={handleExportToServer} className="space-y-4">
                <div>
                  <label className="block text-xs font-bold text-slate-700 mb-1.5">
                    مسیر کامل فایل مقصد روی سرور:
                  </label>
                  <input
                    type="text"
                    value={exportPath}
                    onChange={(e) => setExportPath(e.target.value)}
                    placeholder={backupDir ? `${backupDir}/cafe_backup_2026.json` : '/tmp/cafe_backup_2026.json'}
                    className="w-full px-4 py-2.5 text-xs bg-slate-50 border border-slate-200 rounded-xl focus:bg-white focus:outline-hidden focus:ring-2 focus:ring-amber-500 font-mono text-left"
                    dir="ltr"
                  />
                  <span className="text-[11px] text-slate-400 mt-1 block">
                    پوشه مجاز سرور: <code className="text-amber-800" dir="ltr">{backupDir || 'backups/'}</code>
                  </span>
                </div>

                <button
                  type="submit"
                  disabled={exporting || !isMgmt}
                  className="py-2.5 px-5 bg-amber-800 hover:bg-amber-900 text-white rounded-xl text-xs font-bold shadow-md transition-all flex items-center gap-2 disabled:opacity-50"
                >
                  <span>{exporting ? '⏳' : '💾'}</span>
                  {exporting ? 'در حال تهیه پشتیبان...' : 'ذخیره در مسیر مشخص‌شده'}
                </button>
              </form>

              <hr className="border-slate-100" />

              <div>
                <h3 className="text-base font-extrabold text-slate-900 mb-1">
                  روش دوم: دانلود مستقیم فایل پشتیبان روی دستگاه شما
                </h3>
                <p className="text-xs text-slate-500 mb-4">
                  دانلود یک کپی استاندارد از کل داده‌های دیتابیس در قالب فایل استاندارد JSON بر روی کامپیوتر یا موبایل.
                </p>

                <button
                  type="button"
                  onClick={handleDownloadBackup}
                  disabled={!isMgmt || exporting}
                  className="py-2.5 px-5 bg-slate-800 hover:bg-slate-900 text-white rounded-xl text-xs font-bold shadow-md transition-all flex items-center gap-2 disabled:opacity-50"
                >
                  <span>⬇️</span> {exporting ? 'در حال آماده‌سازی و دریافت...' : 'دانلود مستقیم فایل کامل پشتیبان (JSON)'}
                </button>
              </div>
            </div>

            {/* Last Export Result */}
            {lastExportResult && (
              <div className="bg-teal-50 border border-emerald-200 rounded-2xl p-5 space-y-3">
                <div className="flex items-center gap-2 text-emerald-900 font-bold text-xs">
                  <span>✅</span> {lastExportResult.message}
                </div>
                {lastExportResult.file_path && (
                  <div className="text-xs text-emerald-800 font-mono bg-white/80 p-2.5 rounded-xl border border-emerald-100" dir="ltr">
                    مسیر فایل: {lastExportResult.file_path}
                  </div>
                )}
                <div className="text-[11px] text-emerald-700">
                  زمان ثبت: {formatDateTime(lastExportResult.timestamp)}
                </div>

                {lastExportResult.counts && (
                  <div className="pt-2">
                    <div className="text-xs font-bold text-emerald-950 mb-2">تعداد رکوردهای ذخیره‌شده:</div>
                    <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
                      {Object.entries(lastExportResult.counts).map(([tbl, cnt]: any) => (
                        <div key={tbl} className="bg-white p-2 rounded-lg border border-emerald-100 text-[11px] flex justify-between">
                          <span className="text-slate-600 truncate">{tableLabels[tbl] || tbl}:</span>
                          <span className="font-bold text-slate-900">{toPersianDigits(cnt)}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>

          {/* Sidebar / Info Card */}
          <div className="space-y-4">
            <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs space-y-3">
              <h4 className="font-extrabold text-sm text-slate-900">محتوای بسته پشتیبان</h4>
              <p className="text-xs text-slate-500 leading-relaxed">
                نسخه پشتیبان شامل تمامی داده‌های ساختاری و عملیاتی سامانه با حفظ دقیق کلیدها و روابط خارجی است:
              </p>
              <ul className="text-xs text-slate-600 space-y-1.5 list-disc list-inside">
                <li>کاربران، پرسنل و سوابق شیفت‌ها</li>
                <li>بخش‌ها و تب‌های میزها، میزها و نام‌های نمایشی</li>
                <li>تنظیمات چاپگرهای متصل آشپزخانه و فیش‌های ارسالی</li>
                <li>روش‌ها و شیوه‌های پرداخت و تنظیمات مالی</li>
                <li>قفسه‌ها، جایگاه‌ها و ۹۸ بازی بردگیم</li>
                <li>منوی کافه، اقلام انبار، پارت‌ها/بچ‌ها و رسپی‌ها</li>
                <li>مشتریان و سطوح وفاداری باشگاه (امتیازی/خریدنی)</li>
                <li>نشست‌های بازی، سگمنت‌ها و بازیکنان</li>
                <li>سفارشات کافه، فاکتورها و پرداخت‌ها</li>
                <li>رزرواسیون‌ها و تنظیمات پایه سامانه</li>
              </ul>
            </div>
          </div>
        </div>
      )}

      {/* IMPORT / RESTORE TAB */}
      {activeTab === 'import' && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="lg:col-span-2 space-y-6">
            <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-xs space-y-6">
              {/* Wipe Checkbox */}
              <div className="bg-amber-50/80 border border-amber-200 rounded-xl p-3.5 flex items-center gap-3">
                <input
                  type="checkbox"
                  id="wipeExistingCheck"
                  checked={wipeExisting}
                  onChange={(e) => setWipeExisting(e.target.checked)}
                  className="w-4 h-4 text-amber-800 rounded-sm focus:ring-amber-500"
                />
                <label htmlFor="wipeExistingCheck" className="text-xs font-bold text-amber-900 cursor-pointer">
                  پاک‌سازی کامل دیتابیس قبل از بازیابی داده‌های جدید (توصیه‌شده جهت جلوگیری از تکرار داده‌ها)
                </label>
              </div>

              {/* Option A: Import from Server File Path */}
              <div>
                <h3 className="text-base font-extrabold text-slate-900 mb-1">
                  روش اول: بازیابی از مسیر دلخواه در سرور
                </h3>
                <p className="text-xs text-slate-500 mb-3">
                  مسیر فایل پشتیبان JSON موجود در سرور را وارد نمایید:
                </p>

                <form onSubmit={handleImportFromServer} className="space-y-4">
                  <div>
                    <input
                      type="text"
                      value={importPath}
                      onChange={(e) => setImportPath(e.target.value)}
                      placeholder={backupDir ? `${backupDir}/cafe_backup_2026.json` : '/tmp/cafe_backup_2026.json'}
                      className="w-full px-4 py-2.5 text-xs bg-slate-50 border border-slate-200 rounded-xl focus:bg-white focus:outline-hidden focus:ring-2 focus:ring-rose-500 font-mono text-left"
                      dir="ltr"
                    />
                  </div>

                  <div className="flex flex-wrap gap-2">
                    <button
                      type="submit"
                      disabled={importing || validating || !isMgmt}
                      className="py-2.5 px-5 bg-rose-700 hover:bg-rose-800 text-white rounded-xl text-xs font-bold shadow-md transition-all flex items-center gap-2 disabled:opacity-50"
                    >
                      <span>{importing ? '⏳' : '📥'}</span>
                      {importing ? 'در حال بازیابی اطلاعات...' : 'بازیابی از مسیر سرور'}
                    </button>
                    <button
                      type="button"
                      onClick={handleValidateFromServer}
                      disabled={importing || validating || !isMgmt}
                      className="py-2.5 px-4 bg-white border border-slate-300 hover:bg-slate-50 text-slate-700 rounded-xl text-xs font-bold transition-all flex items-center gap-2 disabled:opacity-50"
                    >
                      <span>{validating ? '⏳' : '🔍'}</span>
                      پیش‌نمایش و اعتبارسنجی
                    </button>
                  </div>
                </form>
              </div>

              <hr className="border-slate-100" />

              {/* Option B: Upload file from computer */}
              <div>
                <h3 className="text-base font-extrabold text-slate-900 mb-1">
                  روش دوم: بارگذاری فایل پشتیبان از دستگاه شما
                </h3>
                <p className="text-xs text-slate-500 mb-3">
                  فایل پشتیبان <code className="text-slate-800 font-bold">.json</code> را انتخاب و بارگذاری نمایید:
                </p>

                <form onSubmit={handleUploadBackup} className="space-y-4">
                  <div>
                    <input
                      type="file"
                      accept=".json"
                      onChange={(e) => setSelectedFile(e.target.files?.[0] || null)}
                      className="text-xs text-slate-600 file:mr-0 file:ml-4 file:py-2 file:px-4 file:rounded-xl file:border-0 file:text-xs file:font-bold file:bg-slate-100 file:text-slate-700 hover:file:bg-slate-200 cursor-pointer"
                    />
                  </div>

                  <div className="flex flex-wrap gap-2">
                    <button
                      type="submit"
                      disabled={uploading || validating || !selectedFile || !isMgmt}
                      className="py-2.5 px-5 bg-rose-700 hover:bg-rose-800 text-white rounded-xl text-xs font-bold shadow-md transition-all flex items-center gap-2 disabled:opacity-50"
                    >
                      <span>{uploading ? '⏳' : '📤'}</span>
                      {uploading ? 'در حال بارگذاری و بازیابی...' : 'بارگذاری و بازیابی دیتابیس'}
                    </button>
                    <button
                      type="button"
                      onClick={handleValidateUpload}
                      disabled={uploading || validating || !selectedFile || !isMgmt}
                      className="py-2.5 px-4 bg-white border border-slate-300 hover:bg-slate-50 text-slate-700 rounded-xl text-xs font-bold transition-all flex items-center gap-2 disabled:opacity-50"
                    >
                      <span>{validating ? '⏳' : '🔍'}</span>
                      پیش‌نمایش و اعتبارسنجی
                    </button>
                  </div>
                </form>
              </div>
            </div>

            {/* Dry-run Preview Result */}
            {previewResult && (
              <div className="bg-sky-50 border border-sky-200 rounded-2xl p-5 space-y-2 text-xs">
                <div className="font-bold text-sky-900 flex items-center gap-2">
                  <span>🔍</span> پیش‌نمایش بازیابی (بدون تغییر داده‌ها)
                </div>
                <div className="text-sky-800">
                  نسخه فرمت: <b>{previewResult.bundle_format_version}</b> · وضعیت checksum:{' '}
                  <b>{previewResult.checksum_verified ? 'تأیید شد' : 'ندارد / تأیید نشد'}</b>
                </div>
                {previewResult.absent_in_bundle?.length > 0 && (
                  <div className="text-sky-800">
                    جداول غایب در فایل (خالی بازیابی می‌شوند): {previewResult.absent_in_bundle.length} جدول
                  </div>
                )}
                {previewResult.ignored_unknown_tables?.length > 0 && (
                  <div className="text-amber-800">
                    جداول ناشناخته نادیده گرفته می‌شوند: {previewResult.ignored_unknown_tables.join('، ')}
                  </div>
                )}
                {(() => {
                  const tables = previewResult.tables || {};
                  const skipped = Object.entries(tables).filter(([, s]: any) => s.skipped > 0);
                  const nullified = Object.entries(tables).filter(([, s]: any) => s.nullified_fk > 0);
                  const inserted: number = (Object.values(tables) as any[]).reduce(
                    (acc: number, s: any) => acc + (s.inserted || 0),
                    0
                  );
                  return (
                    <>
                      <div className="text-sky-900 font-bold">رکوردهای قابل بازیابی: {toPersianDigits(inserted)}</div>
                      {skipped.length > 0 && (
                        <div className="text-amber-800">
                          ردیف‌های ردشده: {skipped.map(([t, s]: [string, any]) => `${tableLabels[t] || t} (${s.skipped})`).join('، ')}
                        </div>
                      )}
                      {nullified.length > 0 && (
                        <div className="text-amber-800">
                          ارجاع‌های خالی‌شده: {nullified.map(([t, s]: any) => `${tableLabels[t] || t} (${s.nullified_fk})`).join('، ')}
                        </div>
                      )}
                    </>
                  );
                })()}
              </div>
            )}

            {/* Last Import Result */}
            {lastImportResult && (
              <div className="bg-teal-50 border border-emerald-200 rounded-2xl p-5 space-y-3">
                <div className="flex items-center gap-2 text-emerald-900 font-bold text-xs">
                  <span>🎉</span> {lastImportResult.message}
                </div>

                {lastImportResult.restored_counts && (
                  <div className="pt-2">
                    <div className="text-xs font-bold text-emerald-950 mb-2">رکوردهای با موفقیت بازیابی‌شده:</div>
                    <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
                      {Object.entries(lastImportResult.restored_counts).map(([tbl, cnt]: any) => (
                        <div key={tbl} className="bg-white p-2 rounded-lg border border-emerald-100 text-[11px] flex justify-between">
                          <span className="text-slate-600 truncate">{tableLabels[tbl] || tbl}:</span>
                          <span className="font-bold text-slate-900">{toPersianDigits(cnt)}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {lastImportResult.restore_report?.pre_restore_backup && (
                  <div className="text-[11px] text-emerald-800 font-mono bg-white/80 p-2.5 rounded-xl border border-emerald-100" dir="ltr">
                    نسخه پشتیبان ایمنی پیش از بازیابی: {lastImportResult.restore_report.pre_restore_backup}
                  </div>
                )}

                {(() => {
                  const tables = lastImportResult.restore_report?.tables || {};
                  const skipped = Object.entries(tables).filter(([, s]: any) => s.skipped > 0);
                  const nullified = Object.entries(tables).filter(([, s]: any) => s.nullified_fk > 0);
                  if (skipped.length === 0 && nullified.length === 0) return null;
                  return (
                    <div className="text-[11px] text-amber-800 space-y-1 pt-1">
                      {skipped.length > 0 && (
                        <div>ردشده: {skipped.map(([t, s]: any) => `${tableLabels[t] || t} (${s.skipped})`).join('، ')}</div>
                      )}
                      {nullified.length > 0 && (
                        <div>ارجاع خالی‌شده: {nullified.map(([t, s]: any) => `${tableLabels[t] || t} (${s.nullified_fk})`).join('، ')}</div>
                      )}
                    </div>
                  );
                })()}
              </div>
            )}
          </div>

          {/* Safety Notice */}
          <div className="space-y-4">
            <div className="bg-rose-50 border border-rose-200 p-5 rounded-2xl shadow-xs space-y-2.5">
              <h4 className="font-black text-sm text-rose-900 flex items-center gap-1.5">
                <span>⚠️</span> احتیاط در بازیابی
              </h4>
              <p className="text-xs text-rose-800 leading-relaxed">
                فرآیند بازیابی، ساختار داده‌های دیتابیس را به حالت زمان تهیه فایل بازمی‌گرداند. پیش از انجام بازیابی در محیط عملیاتی، توصیه می‌شود از داده‌های فعلی یک نسخه پشتیبان جدید تهیه فرمایید.
              </p>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
