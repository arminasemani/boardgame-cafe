'use client';

import { confirmAction } from '@/components/ui/ConfirmDialog';

import { useState, useEffect } from 'react';
import { api } from '@/lib/api';
import { toPersianDigits, formatPrice, formatDurationPersian, formatDateTime, useCurrencyMode, currencyLabel } from '@/lib/utils';
import { showToast } from '@/components/Toast';
import { useNormalCafeMode } from '@/lib/cafeMode';
import ShamsiDateFilter from '@/components/ShamsiDateFilter';

export default function ReportsPage() {
  useCurrencyMode();
  const normalCafeMode = useNormalCafeMode();
  const [activeTab, setActiveTab] = useState<'financial' | 'cafe_items' | 'boardgames' | 'tables' | 'customers'>('financial');

  useEffect(() => {
    if (normalCafeMode && activeTab === 'boardgames') {
      setActiveTab('financial');
    }
  }, [normalCafeMode, activeTab]);
  // Individual section date filter states (Requirement 3)
  const [finStart, setFinStart] = useState('');
  const [finEnd, setFinEnd] = useState('');
  const [finPreset, setFinPreset] = useState('ALL');
  const [loadingFin, setLoadingFin] = useState(false);

  const [cafeStart, setCafeStart] = useState('');
  const [cafeEnd, setCafeEnd] = useState('');
  const [cafePreset, setCafePreset] = useState('ALL');
  const [loadingCafe, setLoadingCafe] = useState(false);

  const [bgStart, setBgStart] = useState('');
  const [bgEnd, setBgEnd] = useState('');
  const [bgPreset, setBgPreset] = useState('ALL');
  const [loadingBg, setLoadingBg] = useState(false);

  const [tblStart, setTblStart] = useState('');
  const [tblEnd, setTblEnd] = useState('');
  const [tblPreset, setTblPreset] = useState('ALL');
  const [loadingTbl, setLoadingTbl] = useState(false);

  async function loadFinancialData(
    start: string = finStart,
    end: string = finEnd,
    preset: string = finPreset,
    daysParam: 7 | 30 = dailyDays,
    yearParam: number | undefined = selectedJalaliYear
  ) {
    setLoadingFin(true);
    setFinStart(start);
    setFinEnd(end);
    setFinPreset(preset);
    try {
      const data = await api.reports.getFinancial({
        start_date: start || undefined,
        end_date: end || undefined,
        days: daysParam,
        jalali_year: yearParam,
      });
      setFinancial(data);
    } catch (err: any) {
      showToast(err.message || 'خطا در بارگذاری گزارش مالی', 'error');
    } finally {
      setLoadingFin(false);
    }
  }

  async function loadCafeItemsData(start: string = cafeStart, end: string = cafeEnd, preset: string = cafePreset) {
    setLoadingCafe(true);
    setCafeStart(start);
    setCafeEnd(end);
    setCafePreset(preset);
    try {
      const data = await api.reports.getPopularCafeItems({
        start_date: start || undefined,
        end_date: end || undefined,
      });
      setCafeItems(data);
    } catch (err: any) {
      showToast(err.message || 'خطا در بارگذاری گزارش اقلام کافه', 'error');
    } finally {
      setLoadingCafe(false);
    }
  }

  async function loadBoardgamesData(start: string = bgStart, end: string = bgEnd, preset: string = bgPreset) {
    setLoadingBg(true);
    setBgStart(start);
    setBgEnd(end);
    setBgPreset(preset);
    try {
      const data = await api.reports.getBoardgames({
        start_date: start || undefined,
        end_date: end || undefined,
      });
      setBoardgames(data);
    } catch (err: any) {
      showToast(err.message || 'خطا در بارگذاری گزارش بردگیم‌ها', 'error');
    } finally {
      setLoadingBg(false);
    }
  }

  async function loadTablesData(start: string = tblStart, end: string = tblEnd, preset: string = tblPreset) {
    setLoadingTbl(true);
    setTblStart(start);
    setTblEnd(end);
    setTblPreset(preset);
    try {
      const data = await api.reports.getTables({
        start_date: start || undefined,
        end_date: end || undefined,
      });
      setTables(data);
    } catch (err: any) {
      showToast(err.message || 'خطا در بارگذاری گزارش میزها', 'error');
    } finally {
      setLoadingTbl(false);
    }
  }

  const [cafeItems, setCafeItems] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  const [financial, setFinancial] = useState<any>(null);
  const [dailyDays, setDailyDays] = useState<7 | 30>(7);
  const [selectedJalaliYear, setSelectedJalaliYear] = useState<number | undefined>(undefined);
  const [boardgames, setBoardgames] = useState<any>(null);
  const [tables, setTables] = useState<any>(null);
  const [customers, setCustomers] = useState<any>(null);
  // Completed Sessions State & Handlers
  const [showCompletedSessionsModal, setShowCompletedSessionsModal] = useState(false);
  const [completedSessions, setCompletedSessions] = useState<any[]>([]);
  const [loadingCompletedSessions, setLoadingCompletedSessions] = useState(false);
  const [deletingSessionId, setDeletingSessionId] = useState<number | null>(null);

  // Excel Export States
  const [exportingBgExcel, setExportingBgExcel] = useState(false);
  const [exportingCafeExcel, setExportingCafeExcel] = useState(false);
  const [exportingTablesExcel, setExportingTablesExcel] = useState(false);

  async function handleExportBoardgamesExcel() {
    setExportingBgExcel(true);
    try {
      const dateTag = new Date().toISOString().slice(0, 10);
      await api.reports.exportBoardgamesExcel({ start_date: bgStart || undefined, end_date: bgEnd || undefined }, `boardgames_report_${dateTag}.xlsx`);
      showToast("فایل اکسل نشست‌ها و ساعات بازی تمام بردگیم‌ها با موفقیت دانلود شد", "success");
    } catch (err: any) {
      showToast(err.message || "خطا در دریافت فایل اکسل بردگیم‌ها", "error");
    } finally {
      setExportingBgExcel(false);
    }
  }

  async function handleExportCafeItemsExcel() {
    setExportingCafeExcel(true);
    try {
      const dateTag = new Date().toISOString().slice(0, 10);
      await api.reports.exportCafeItemsExcel({ start_date: cafeStart || undefined, end_date: cafeEnd || undefined }, `popular_cafe_items_${dateTag}.xlsx`);
      showToast("فایل اکسل رتبه‌بندی، فروش و سهم بازار اقلام کافه با موفقیت دانلود شد", "success");
    } catch (err: any) {
      showToast(err.message || "خطا در دریافت فایل اکسل اقلام کافه", "error");
    } finally {
      setExportingCafeExcel(false);
    }
  }

  async function handleExportTablesExcel() {
    setExportingTablesExcel(true);
    try {
      const dateTag = new Date().toISOString().slice(0, 10);
      await api.reports.exportTablesExcel({ start_date: tblStart || undefined, end_date: tblEnd || undefined }, `tables_report_${dateTag}.xlsx`);
      showToast("فایل اکسل کارکرد و نشست‌های تمام میزها با موفقیت دانلود شد", "success");
    } catch (err: any) {
      showToast(err.message || "خطا در دریافت فایل اکسل کارکرد میزها", "error");
    } finally {
      setExportingTablesExcel(false);
    }
  }

  async function loadCompletedSessions() {
    setLoadingCompletedSessions(true);
    try {
      const data = await api.sessions.list({ status: "completed" });
      setCompletedSessions(data || []);
    } catch {
      // Ignored
    } finally {
      setLoadingCompletedSessions(false);
    }
  }

  async function handleDeleteCompletedSession(sessionId: number, bgName: string) {
    if (!await confirmAction(`آیا از حذف نشست شماره ${toPersianDigits(sessionId)} مربوط به بازی "${bgName}" اطمینان دارید؟\nاین نشست از آمار کل نشست‌ها و محبوبیت بردگیم‌ها و گردش میزها حذف خواهد شد.`)) {
      return;
    }
    setDeletingSessionId(sessionId);
    try {
      await api.sessions.delete(sessionId);
      showToast("نشست بازی با موفقیت حذف شد", "success");
      const [bgData, tblData, compSessions] = await Promise.all([
        api.reports.getBoardgames(),
        api.reports.getTables(),
        api.sessions.list({ status: "completed" })
      ]);
      setBoardgames(bgData);
      setTables(tblData);
      setCompletedSessions(compSessions || []);
    } catch (err: any) {
      showToast(err.message || "خطا در حذف نشست", "error");
    } finally {
      setDeletingSessionId(null);
    }
  }


  useEffect(() => {
    async function loadReports() {
      setLoading(true);
      try {
        const [fin, bg, tbl, cust, cafe] = await Promise.all([
          api.reports.getFinancial({ days: dailyDays, jalali_year: selectedJalaliYear }).catch(() => null),
          normalCafeMode ? Promise.resolve(null) : api.reports.getBoardgames().catch(() => null),
          api.reports.getTables().catch(() => null),
          api.reports.getCustomers().catch(() => null),
          api.reports.getPopularCafeItems().catch(() => null),
        ]);
        setFinancial(fin);
        setBoardgames(bg);
        setTables(tbl);
        setCustomers(cust);
        setCafeItems(cafe);
      } catch {
        // Ignored
      } finally {
        setLoading(false);
      }
    }
    loadReports();
  }, [normalCafeMode]);

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 bg-white p-5 rounded-2xl border border-slate-200 shadow-xs print:hidden">
        <div>
          <h2 className="text-xl font-extrabold text-slate-800">گزارش‌های تحلیلی و آماری کافه</h2>
          <p className="text-xs text-slate-500 mt-1">{normalCafeMode ? 'بررسی شاخص‌های کلیدی مالی، محبوبیت آیتم‌های کافه، بهره‌وری میزها و باشگاه مشتریان' : 'بررسی شاخص‌های کلیدی مالی، محبوبیت بازی‌ها، اشغال میزها و رفتار مشتریان'}</p>
        </div>
        <button
          type="button"
          onClick={() => window.print()}
          className="py-2.5 px-4 bg-amber-800 hover:bg-amber-900 text-white rounded-xl text-xs font-bold shadow-xs flex items-center gap-1.5 transition-all self-start sm:self-auto"
        >
          <span>🖨️</span> چاپ گزارش تحلیلی (PDF / A4)
        </button>
      </div>

      {/* Formal Print Header for Analytical Reports */}
      <div className="hidden print:flex items-center justify-between border-b-2 border-black pb-3 mb-4 text-black">
        <div>
          <div className="text-xs font-bold">{normalCafeMode ? 'سامانه مدیریت کافه — گزارش تحلیلی' : 'سامانه مدیریت هوشمند کافه بردگیم — گزارش تحلیلی'}</div>
          <h1 className="text-lg font-black mt-0.5">
            {activeTab === 'financial' && 'گزارش درآمد و شاخص‌های مالی'}
            {activeTab === 'cafe_items' && 'گزارش رتبه‌بندی و فروش اقلام کافه'}
            {activeTab === 'boardgames' && 'گزارش محبوبیت و ساعات بازی بردگیم‌ها'}
            {activeTab === 'tables' && 'گزارش بهره‌وری و کارکرد میزهای سالن'}
            {activeTab === 'customers' && 'گزارش باشگاه مشتریان و سطوح عضویت'}
          </h1>
        </div>
        <div className="text-left text-xs font-mono space-y-0.5">
          <div>تاریخ چاپ: {formatDateTime(new Date().toISOString())}</div>
        </div>
      </div>

      {/* Tabs */}
      <div className="flex items-center gap-2 overflow-x-auto pb-1 print:hidden">
        {[
          { id: 'financial', label: 'درآمد و گزارش مالی', icon: '💰' },
          { id: 'cafe_items', label: 'محبوبیت آیتم‌های کافه', icon: '☕' },
          ...(!normalCafeMode ? [
            { id: 'boardgames', label: 'محبوبیت بردگیم‌ها', icon: '🎲' },
          ] : []),
          { id: 'tables', label: 'بهره‌وری و کارکرد میزها', icon: '🪑' },
          { id: 'customers', label: 'باشگاه مشتریان و بازگشت', icon: '👥' },
        ].map((tab) => (
          <button
            key={tab.id}
            onClick={() => setActiveTab(tab.id as any)}
            className={`px-4 py-2.5 rounded-xl text-xs font-bold shrink-0 transition-all flex items-center gap-1.5 ${
              activeTab === tab.id
                ? 'bg-amber-800 text-white shadow-xs'
                : 'bg-white border border-slate-200 text-slate-600 hover:bg-slate-50'
            }`}
          >
            <span>{tab.icon}</span>
            <span>{tab.label}</span>
          </button>
        ))}
      </div>

      {loading ? (
        <div className="py-20 text-center text-slate-400 text-sm">در حال تجمیع آمار و ارقام...</div>
      ) : (
        <div className="space-y-6">
          {/* Financial Tab */}
          {activeTab === 'financial' && financial && (
            <div className="space-y-6">
              {/* Financial Tab Date Filter */}
              <ShamsiDateFilter
                startDate={finStart}
                endDate={finEnd}
                activePreset={finPreset}
                onChange={(start, end, preset) => loadFinancialData(start, end, preset)}
                title="فیلتر زمانی درآمد و گزارش مالی:"
              />
              {/* Metric Cards */}
              <div className={`grid grid-cols-1 ${normalCafeMode ? 'sm:grid-cols-3' : 'sm:grid-cols-2'} gap-4`}>
                <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
                  <div className="text-xs font-bold text-slate-500">
                    {normalCafeMode ? 'میانگین مبلغ هر فاکتور کافه' : 'میانگین هزینه کرد هر مشتری'}
                  </div>
                  <div className="text-2xl font-black text-slate-900 mt-2">
                    {formatPrice(financial.average_spend_per_customer)}
                  </div>
                  <p className="text-[11px] text-slate-400 mt-1">{normalCafeMode ? 'میانگین مبلغ هر فاکتور پرداخت‌شده کافه در بازه انتخابی' : 'مجموع فروش و تعداد بازیکنان پرداختی از فاکتورهای پرداخت‌شده'}</p>
                </div>

                <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
                  <div className="text-xs font-bold text-slate-500">{normalCafeMode ? 'مجموع فروش کافه (بازه انتخابی)' : 'تفکیک درآمد (بازی‌ها در برابر کافه)'}</div>
                  <div className="space-y-2 mt-3">
                    {financial.revenue_by_category?.map((c: any, idx: number) => (
                      <div key={idx} className="flex justify-between items-center text-xs">
                        <span className="font-bold text-slate-700">{c.category}:</span>
                        <span className="font-black text-amber-900 text-base">{formatPrice(c.revenue)}</span>
                      </div>
                    ))}
                  </div>
                </div>

                {normalCafeMode && (
                  <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
                    <div className="text-xs font-bold text-slate-500">
                      فروش {dailyDays === 30 ? '۳۰ روز اخیر' : '۷ روز اخیر'}
                    </div>
                    <div className="text-2xl font-black text-emerald-800 mt-2">
                      {formatPrice(
                        ((dailyDays === 30
                          ? (financial.daily_revenue_last_30_days || financial.daily_revenue || [])
                          : (financial.daily_revenue_last_7_days || [])) as any[]).reduce(
                          (acc: number, d: any) => acc + Number(d.revenue || 0),
                          0
                        )
                      )}
                    </div>
                    <p className="text-[11px] text-slate-400 mt-1">
                      تعداد فاکتور: {toPersianDigits(
                        ((dailyDays === 30
                          ? (financial.daily_revenue_last_30_days || financial.daily_revenue || [])
                          : (financial.daily_revenue_last_7_days || [])) as any[]).reduce(
                          (acc: number, d: any) => acc + Number(d.invoice_count || 0),
                          0
                        )
                      )} فاکتور
                    </p>
                  </div>
                )}
              </div>

              {/* Daily Revenue Chart / Visual Bars (7-day & 30-day toggle) */}
              <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
                <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
                  <h3 className="font-black text-sm text-slate-900">
                    درآمد روزانه ({dailyDays === 30 ? '۳۰ روز گذشته' : '۷ روز گذشته'})
                  </h3>
                  <div className="inline-flex rounded-xl bg-slate-100 p-1 text-xs font-bold">
                    <button
                      type="button"
                      onClick={() => {
                        setDailyDays(7);
                        loadFinancialData(finStart, finEnd, finPreset, 7, selectedJalaliYear);
                      }}
                      className={`px-3 py-1 rounded-lg transition-all ${
                        dailyDays === 7 ? 'bg-white text-amber-900 shadow-xs' : 'text-slate-600 hover:text-slate-900'
                      }`}
                    >
                      ۷ روز اخیر
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setDailyDays(30);
                        loadFinancialData(finStart, finEnd, finPreset, 30, selectedJalaliYear);
                      }}
                      className={`px-3 py-1 rounded-lg transition-all ${
                        dailyDays === 30 ? 'bg-white text-amber-900 shadow-xs' : 'text-slate-600 hover:text-slate-900'
                      }`}
                    >
                      ۳۰ روز اخیر
                    </button>
                  </div>
                </div>
                <div className="space-y-2.5 max-h-[420px] overflow-y-auto pl-1">
                  {(() => {
                    const series =
                      dailyDays === 30
                        ? (financial.daily_revenue_last_30_days || financial.daily_revenue || financial.daily_revenue_last_7_days || [])
                        : (financial.daily_revenue_last_7_days || []);
                    const maxVal = Math.max(1, ...series.map((x: any) => Number(x.revenue || 0)));
                    return series.map((d: any, idx: number) => {
                      const rev = Number(d.revenue || 0);
                      const pct = rev > 0 ? Math.min(100, Math.round((rev / maxVal) * 100)) : 0;
                      return (
                        <div key={idx} className="space-y-1">
                          <div className="flex justify-between text-xs">
                            <span className="font-bold text-slate-700 font-mono">
                              {toPersianDigits(d.jalali_date || d.date)}
                            </span>
                            <span className="font-black text-emerald-800">{formatPrice(rev)}</span>
                          </div>
                          <div className="w-full bg-slate-100 h-2.5 rounded-full overflow-hidden">
                            <div
                              className="bg-gradient-to-r from-amber-600 to-rose-500 h-full rounded-full transition-all duration-500"
                              style={{ width: `${rev > 0 ? Math.max(4, pct) : 0}%` }}
                            />
                          </div>
                        </div>
                      );
                    });
                  })()}
                </div>
              </div>

              {/* Monthly Income Report by Jalali/Shamsi Year (All 12 Months) */}
              <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
                <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
                  <div>
                    <h3 className="font-black text-sm text-slate-900">
                      گزارش درآمد ماهانه سال شمسی ({toPersianDigits(selectedJalaliYear || financial.selected_jalali_year || '')})
                    </h3>
                    <p className="text-[11px] text-slate-500 mt-0.5">
                      {normalCafeMode ? 'نمایش درآمد کافه به تفکیک هر ۱۲ ماه سال شمسی (شامل ماه‌های با درآمد صفر)' : 'نمایش درآمد کل، بازی و کافه به تفکیک هر ۱۲ ماه سال شمسی (شامل ماه‌های با درآمد صفر)'}
                    </p>
                  </div>
                  <div className="flex items-center gap-2 text-xs font-bold">
                    <span className="text-slate-600">انتخاب سال شمسی:</span>
                    <select
                      value={selectedJalaliYear || financial.selected_jalali_year || ''}
                      onChange={(e) => {
                        const yr = Number(e.target.value);
                        setSelectedJalaliYear(yr);
                        loadFinancialData(finStart, finEnd, finPreset, dailyDays, yr);
                      }}
                      className="px-3 py-1.5 bg-slate-50 border border-slate-200 rounded-xl font-mono font-bold text-slate-800"
                    >
                      {(financial.available_jalali_years || [financial.selected_jalali_year || 1405]).map((yr: number) => (
                        <option key={yr} value={yr}>
                          سال {toPersianDigits(yr)}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-right text-xs">
                    <thead className="bg-slate-50 text-slate-600 font-extrabold border-b border-slate-200">
                      <tr>
                        <th className="py-2.5 px-3">ماه شمسی</th>
                        <th className="py-2.5 px-3 text-center">تعداد فاکتور</th>
                        {!normalCafeMode && <th className="py-2.5 px-3 text-left">درآمد بازی</th>}
                        <th className="py-2.5 px-3 text-left">درآمد کافه</th>
                        <th className="py-2.5 px-3 text-left">جمع درآمد ماه</th>
                        <th className="py-2.5 px-3 w-36">نمودار</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {(() => {
                        const months = financial.monthly_revenue_jalali || [];
                        const maxM = Math.max(1, ...months.map((m: any) => Number(m.revenue || 0)));
                        return months.map((m: any) => {
                          const rev = Number(m.revenue || 0);
                          const pct = rev > 0 ? Math.min(100, Math.round((rev / maxM) * 100)) : 0;
                          return (
                            <tr key={m.month_number} className="hover:bg-slate-50/70">
                              <td className="py-2 px-3 font-bold text-slate-800">{m.month}</td>
                              <td className="py-2 px-3 text-center font-mono text-slate-600">
                                {toPersianDigits(m.invoice_count || 0)}
                              </td>
                              {!normalCafeMode && (
                                <td className="py-2 px-3 text-left font-mono text-slate-700">
                                  {formatPrice(m.game_revenue || 0)}
                                </td>
                              )}
                              <td className="py-2 px-3 text-left font-mono text-slate-700">
                                {formatPrice(m.cafe_revenue || 0)}
                              </td>
                              <td className={`py-2 px-3 text-left font-mono font-black ${rev > 0 ? 'text-emerald-800' : 'text-slate-400'}`}>
                                {formatPrice(rev)}
                              </td>
                              <td className="py-2 px-3">
                                <div className="w-full bg-slate-100 h-2 rounded-full overflow-hidden">
                                  <div
                                    className="bg-teal-600 h-full rounded-full"
                                    style={{ width: `${rev > 0 ? Math.max(5, pct) : 0}%` }}
                                  />
                                </div>
                              </td>
                            </tr>
                          );
                        });
                      })()}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          )}

          {/* Cafe Items Tab */}
          {activeTab === 'cafe_items' && cafeItems && (
            <div className="space-y-6">
              {/* Cafe Items Tab Date Filter */}
              <ShamsiDateFilter
                startDate={cafeStart}
                endDate={cafeEnd}
                activePreset={cafePreset}
                onChange={(start, end, preset) => loadCafeItemsData(start, end, preset)}
                title="فیلتر زمانی محبوبیت آیتم‌های کافه:"
              />
              {/* Summary Metric Cards */}
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs text-center">
                  <div className="text-xs text-slate-500 font-bold">کل اقلام فروخته‌شده (فاکتورهای تاییدشده)</div>
                  <div className="text-2xl font-black text-slate-900 mt-1">
                    {toPersianDigits(cafeItems.total_items_sold)} عدد
                  </div>
                  <p className="text-[10px] text-slate-400 mt-1">مستخرج از فاکتورهای پرداخت‌شده</p>
                </div>
                <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs text-center">
                  <div className="text-xs text-slate-500 font-bold">مجموع درآمد ناخالص کافه</div>
                  <div className="text-2xl font-black text-emerald-800 mt-1">
                    {formatPrice(cafeItems.total_cafe_revenue)}
                  </div>
                  <p className="text-[10px] text-emerald-600 font-medium mt-1">بدون احتساب فاکتورهای ابطالی/لغوشده</p>
                </div>
                <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs text-center">
                  <div className="text-xs text-slate-500 font-bold">تنوع اقلام به فروش رفته</div>
                  <div className="text-2xl font-black text-amber-900 mt-1">
                    {toPersianDigits(cafeItems.total_distinct_items)} قلم کالا
                  </div>
                  <p className="text-[10px] text-slate-400 mt-1">اقلام دارای حداقل یک فروش موفق</p>
                </div>
                <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs text-center">
                  <div className="text-xs text-slate-500 font-bold">پرفروش‌ترین آیتم کافه</div>
                  <div className="text-xl font-black text-amber-950 mt-1 truncate">
                    {cafeItems.top_selling_items?.[0]?.title || '—'}
                  </div>
                  {cafeItems.top_selling_items?.[0] && (
                    <p className="text-[10px] text-amber-800 font-bold mt-1">
                      {toPersianDigits(cafeItems.top_selling_items[0].quantity)} سفارش • {formatPrice(cafeItems.top_selling_items[0].revenue)}
                    </p>
                  )}
                </div>
              </div>

              {/* Category Breakdown Cards */}
              {cafeItems.top_categories && cafeItems.top_categories.length > 0 && (
                <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
                  <h3 className="font-black text-sm text-slate-900 mb-3 flex items-center gap-1.5">
                    <span>📊</span> سهم فروش دسته‌بندی‌های منو کافه (فاکتورهای تاییدشده)
                  </h3>
                  <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-4 gap-3">
                    {cafeItems.top_categories.map((c: any, idx: number) => (
                      <div key={idx} className="bg-slate-50 p-3.5 rounded-xl border border-slate-200 space-y-1.5">
                        <div className="flex justify-between items-center text-xs font-bold text-slate-800">
                          <span>{c.category}</span>
                          <span className="text-amber-900 font-mono">{toPersianDigits(c.percentage)}٪</span>
                        </div>
                        <div className="w-full bg-slate-200 h-2 rounded-full overflow-hidden">
                          <div
                            className="bg-amber-700 h-full rounded-full transition-all"
                            style={{ width: `${Math.max(4, c.percentage)}%` }}
                          />
                        </div>
                        <div className="flex justify-between text-[11px] text-slate-500 pt-1">
                          <span>{toPersianDigits(c.quantity)} سفارش</span>
                          <span className="font-bold text-slate-700">{formatPrice(c.revenue)}</span>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Popular Cafe Items Table */}
              <div className="bg-white rounded-2xl border border-slate-200 shadow-xs overflow-hidden">
                <div className="p-4 border-b border-slate-100 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                  <div>
                    <h3 className="font-black text-sm text-slate-900 flex items-center gap-1.5">
                      <span>☕</span> رتبه‌بندی محبوبیت اقلام کافه (استخراج‌شده از فاکتورهای قطعی)
                    </h3>
                    <p className="text-[11px] text-slate-400 mt-0.5">
                      این جدول صرفاً بر مبنای فاکتورهای تسویه و تاییدشده محاسبه شده و فاکتورهای لغو/ابطال در آن تاثیری ندارند.
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={handleExportCafeItemsExcel}
                    disabled={exportingCafeExcel}
                    className="py-2 px-3.5 bg-teal-700 hover:bg-teal-800 text-white rounded-xl text-xs font-bold transition-all shadow-xs flex items-center gap-1.5 shrink-0 disabled:opacity-50"
                    title="دانلود فایل اکسل رتبه‌بندی کامل اقلام با تعداد سفارش، مجموع درآمد و سهم کل از فروش"
                  >
                    <span>📥</span>
                    <span>{exportingCafeExcel ? "در حال صدور اکسل..." : "دانلود اکسل رتبه‌بندی و فروش اقلام کافه"}</span>
                  </button>
                </div>
                <div className="overflow-x-auto">
                  <table className="print-table w-full text-right text-xs border-collapse" style={{ tableLayout: 'fixed', width: '100%' }}>
                    <thead className="bg-slate-50 text-slate-500 font-bold border-b border-slate-200">
                      <tr>
                        <th className="py-3 px-4 text-center">رتبه</th>
                        <th className="py-3 px-4">نام آیتم کافه</th>
                        <th className="py-3 px-4">دسته‌بندی منو</th>
                        <th className="py-3 px-4">قیمت واحد</th>
                        <th className="py-3 px-4 text-center">تعداد سفارش / فروش</th>
                        <th className="py-3 px-4">مجموع درآمد ({currencyLabel()})</th>
                        <th className="py-3 px-4">سهم از کل فروش</th>
                        <th className="py-3 px-4 text-center">وضعیت</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {cafeItems.top_selling_items?.map((item: any, idx: number) => {
                        const rankMedal = idx === 0 ? '🥇' : idx === 1 ? '🥈' : idx === 2 ? '🥉' : `#${toPersianDigits(idx + 1)}`;
                        return (
                          <tr key={idx} className="hover:bg-slate-50/80 transition-colors">
                            <td className="py-3 px-4 text-center font-black text-slate-700">{rankMedal}</td>
                            <td className="py-3 px-4 font-black text-slate-900">{item.title}</td>
                            <td className="py-3 px-4">
                              <span className="px-2 py-0.5 bg-slate-100 text-slate-700 rounded-md text-[11px] font-bold">
                                {item.category || 'عمومی'}
                              </span>
                            </td>
                            <td className="py-3 px-4 font-mono text-slate-600">{formatPrice(item.price)}</td>
                            <td className="py-3 px-4 text-center font-bold text-amber-950 font-mono text-sm">
                              {toPersianDigits(item.quantity)} عدد
                            </td>
                            <td className="py-3 px-4 font-black text-emerald-800 font-mono text-sm">
                              {formatPrice(item.revenue)}
                            </td>
                            <td className="py-3 px-4">
                              <div className="flex items-center gap-2">
                                <div className="w-16 bg-slate-100 h-2 rounded-full overflow-hidden">
                                  <div
                                    className="bg-teal-600 h-full rounded-full"
                                    style={{ width: `${Math.max(5, item.percentage_of_cafe_sales || 0)}%` }}
                                  />
                                </div>
                                <span className="font-mono text-[11px] text-slate-600 font-bold">
                                  {toPersianDigits(item.percentage_of_cafe_sales || 0)}٪
                                </span>
                              </div>
                            </td>
                            <td className="py-3 px-4 text-center">
                              {item.is_available ? (
                                <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-teal-50 text-emerald-700 border border-emerald-200">
                                  موجود
                                </span>
                              ) : (
                                <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-slate-100 text-slate-500">
                                  ناموجود
                                </span>
                              )}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          )}

          {/* Boardgames Tab */}
          {activeTab === 'boardgames' && boardgames && (
            <div className="space-y-6">
              {/* Boardgames Tab Date Filter */}
              <ShamsiDateFilter
                startDate={bgStart}
                endDate={bgEnd}
                activePreset={bgPreset}
                onChange={(start, end, preset) => loadBoardgamesData(start, end, preset)}
                title="فیلتر زمانی محبوبیت بردگیم‌ها:"
              />
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs text-center">
                  <div className="text-xs text-slate-500 font-bold">کل نشست‌های بازی تکمیل‌شده</div>
                  <div className="text-2xl font-black text-slate-900 mt-1">
                    {toPersianDigits(boardgames.total_sessions)} نشست
                  </div>
                </div>
                <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs text-center">
                  <div className="text-xs text-slate-500 font-bold">مجموع ساعات بازی مشتریان</div>
                  <div className="text-2xl font-black text-amber-900 mt-1">
                    {toPersianDigits(boardgames.total_play_hours)} ساعت
                  </div>
                </div>
                <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs text-center">
                  <div className="text-xs text-slate-500 font-bold">بازی‌های هم‌اکنون در حال استفاده</div>
                  <div className="text-2xl font-black text-rose-700 mt-1">
                    {toPersianDigits(boardgames.currently_in_use)} بازی
                  </div>
                </div>
              </div>

              {/* Top Games Table */}
              <div className="bg-white rounded-2xl border border-slate-200 shadow-xs overflow-hidden">
                <div className="p-4 border-b border-slate-100 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                  <div>
                    <h3 className="font-black text-sm text-slate-900">۱۰ بردگیم پرطرفدار و بیشترین دفعات بازی</h3>
                    <p className="text-[11px] text-slate-500 mt-0.5">محاسبه‌شده بر اساس نشست‌های تکمیل‌شده و معتبر</p>
                  </div>
                  <div className="flex items-center gap-2 flex-wrap">
                    <button
                      type="button"
                      onClick={handleExportBoardgamesExcel}
                      disabled={exportingBgExcel}
                      className="py-2 px-3.5 bg-teal-700 hover:bg-teal-800 text-white rounded-xl text-xs font-bold transition-all shadow-xs flex items-center gap-1.5 shrink-0 disabled:opacity-50"
                      title="دانلود فایل اکسل لیست کامل نشست‌ها و مجموع ساعات بازی شده تمام بردگیم‌ها"
                    >
                      <span>📥</span>
                      <span>{exportingBgExcel ? "در حال صدور اکسل..." : "دانلود اکسل نشست‌ها و ساعات بازی بردگیم‌ها"}</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setShowCompletedSessionsModal(true);
                        loadCompletedSessions();
                      }}
                      className="py-2 px-3.5 bg-amber-800 hover:bg-amber-900 text-white rounded-xl text-xs font-bold transition-all shadow-xs flex items-center gap-1.5 shrink-0"
                    >
                      <span>📋</span> مشاهده تمام نشست‌های تکمیل‌شده
                    </button>
                  </div>
                </div>
                <div className="overflow-x-auto">
                  <table className="print-table w-full text-right text-xs border-collapse" style={{ tableLayout: 'fixed', width: '100%' }}>
                    <thead className="bg-slate-50 text-slate-500 font-bold border-b border-slate-200">
                      <tr>
                        <th className="py-3 px-4">رتبه</th>
                        <th className="py-3 px-4">نام بردگیم</th>
                        <th className="py-3 px-4">دسته‌بندی</th>
                        <th className="py-3 px-4">دفعات بازی شده</th>
                        <th className="py-3 px-4">مجموع ساعات بازی</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {boardgames.top_played_games?.map((g: any, idx: number) => (
                        <tr key={g.id} className="hover:bg-slate-50/80">
                          <td className="py-3 px-4 font-black text-slate-400">#{toPersianDigits(idx + 1)}</td>
                          <td className="py-3 px-4 font-black text-slate-900">{g.persian_name}</td>
                          <td className="py-3 px-4 text-slate-600">{g.category}</td>
                          <td className="py-3 px-4 font-bold text-amber-900">
                            {toPersianDigits(g.times_played)} بار
                          </td>
                          <td className="py-3 px-4 font-bold text-slate-700">
                            {toPersianDigits(g.play_hours)} ساعت
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          )}

          {/* Tables Tab */}
          {activeTab === 'tables' && tables && (
            <div className="space-y-6">
              {/* Tables Tab Date Filter */}
              <ShamsiDateFilter
                startDate={tblStart}
                endDate={tblEnd}
                activePreset={tblPreset}
                onChange={(start, end, preset) => loadTablesData(start, end, preset)}
                title="فیلتر زمانی بهره‌وری و کارکرد میزها:"
              />
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs text-center">
                  <div className="text-xs text-slate-500 font-bold">درصد اشغال لحظه‌ای سالن</div>
                  <div className="text-3xl font-black text-amber-900 mt-2">
                    {toPersianDigits(tables.overall_utilization_percentage)}٪
                  </div>
                </div>
                <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs text-center">
                  <div className="text-xs text-slate-500 font-bold">
                    {normalCafeMode ? 'میانگین مبلغ هر فاکتور میز' : 'میانگین مدت زمان هر نشست بازی'}
                  </div>
                  <div className="text-3xl font-black text-slate-900 mt-2">
                    {normalCafeMode
                      ? formatPrice(tables.average_session_duration_minutes || 0)
                      : `${toPersianDigits(tables.average_session_duration_minutes)} دقیقه`}
                  </div>
                </div>
              </div>

              <div className="bg-white rounded-2xl border border-slate-200 shadow-xs overflow-hidden">
                <div className="p-4 border-b border-slate-100 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                  <div>
                    <h3 className="font-black text-sm text-slate-900">آمار کارکرد و گردش میزها</h3>
                    <p className="text-[11px] text-slate-500 mt-0.5">
                      {normalCafeMode
                        ? 'تحلیل جامع بهره‌وری سالن (فقط میزهای واقعی)، تعداد سرویس‌های ثبت‌شده و مجموع فروش کافه هر میز'
                        : 'تحلیل جامع بهره‌وری سالن (فقط میزهای واقعی)، تعداد بازی‌های انجام‌شده و مجموع ساعات اشغال هر میز'}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={handleExportTablesExcel}
                    disabled={exportingTablesExcel}
                    className="py-2 px-3.5 bg-teal-700 hover:bg-teal-800 text-white rounded-xl text-xs font-bold transition-all shadow-xs flex items-center gap-1.5 shrink-0 disabled:opacity-50"
                    title={normalCafeMode ? "دانلود فایل اکسل کارکرد و فروش میزهای کافه" : "دانلود لیست اکسل تمام میزها به همراه نشست‌های تکمیل‌شده و مجموع ساعات بازی شده"}
                  >
                    <span>📥</span>
                    <span>{exportingTablesExcel ? "در حال صدور اکسل..." : (normalCafeMode ? "دانلود اکسل کارکرد میزهای کافه" : "دانلود اکسل کارکرد و نشست‌های میزها")}</span>
                  </button>
                </div>
                <div className="overflow-x-auto">
                  <table className="print-table w-full text-right text-xs border-collapse" style={{ tableLayout: 'fixed', width: '100%' }}>
                    <thead className="bg-slate-50 text-slate-500 font-bold border-b border-slate-200">
                      <tr>
                        <th className="py-3 px-4">شماره میز</th>
                        <th className="py-3 px-4">{normalCafeMode ? 'تعداد سرویس / فاکتور' : 'تعداد کل بازی‌های انجام‌شده'}</th>
                        <th className="py-3 px-4">{normalCafeMode ? 'مجموع فروش کافه' : 'مجموع ساعت اشغال میز'}</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {tables.sessions_per_table?.map((t: any) => (
                        <tr key={t.table_number} className="hover:bg-slate-50/80">
                          <td className="py-3 px-4 font-black text-slate-900">
                            میز شماره {toPersianDigits(t.table_number)}
                          </td>
                          <td className="py-3 px-4 font-bold text-slate-700">
                            {toPersianDigits(t.sessions_count)} {normalCafeMode ? 'فاکتور' : 'نشست'}
                          </td>
                          <td className="py-3 px-4 font-bold text-emerald-800">
                            {normalCafeMode ? formatPrice(t.total_revenue || 0) : `${toPersianDigits(t.total_hours)} ساعت`}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          )}

          {/* Customers Tab */}
          {activeTab === 'customers' && customers && (
            <div className="space-y-6">
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs text-center">
                  <div className="text-xs text-slate-500 font-bold">کل اعضای باشگاه</div>
                  <div className="text-2xl font-black text-slate-900 mt-1">
                    {toPersianDigits(customers.total_customers)} نفر
                  </div>
                </div>
                <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs text-center">
                  <div className="text-xs text-slate-500 font-bold">عضویت جدید ۳۰ روز اخیر</div>
                  <div className="text-2xl font-black text-emerald-700 mt-1">
                    {toPersianDigits(customers.new_customers_30d)} نفر
                  </div>
                </div>
                <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs text-center">
                  <div className="text-xs text-slate-500 font-bold">مشتریان وفادار (بیش از ۱ بار مراجعه)</div>
                  <div className="text-2xl font-black text-amber-900 mt-1">
                    {toPersianDigits(customers.returning_customers_count)} نفر
                  </div>
                </div>
              </div>

              {/* Membership Distribution */}
              <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
                <h3 className="font-black text-sm text-slate-900 mb-4">توزیع مشتریان در سطوح عضویت</h3>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                  {customers.membership_distribution?.map((lvl: any, idx: number) => (
                    <div key={idx} className="bg-slate-50 p-4 rounded-xl border border-slate-200 text-center">
                      <div className="text-xs font-bold text-slate-600">سطح {lvl.persian_name}</div>
                      <div className="text-xl font-black text-slate-900 mt-1">
                        {toPersianDigits(lvl.count)} نفر
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Completed Sessions Modal */}
      {showCompletedSessionsModal && (
        <div className="print-modal-root fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-fadeIn print:p-0 print:bg-transparent print:static">
          <div className="printable-modal-box bg-white rounded-2xl shadow-2xl max-w-4xl w-full p-6 border border-slate-100 flex flex-col max-h-[85vh] print:max-w-none print:w-full print:p-0 print:border-none print:shadow-none">
            <div className="flex items-center justify-between pb-3 border-b border-slate-100 shrink-0">
              <div>
                <h3 className="font-extrabold text-base text-slate-900 flex items-center gap-2">
                  <span>🎲</span> فهرست تمام نشست‌های تکمیل‌شده بازی‌ها
                </h3>
                <p className="text-xs text-slate-500 mt-0.5">
                  نمایش نشست‌های مؤثر در آمار محبوبیت بردگیم‌ها با امکان حذف موردی
                </p>
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={handleExportBoardgamesExcel}
                  disabled={exportingBgExcel}
                  className="py-1.5 px-3 bg-teal-700 hover:bg-teal-800 text-white rounded-xl text-xs font-bold transition-all shadow-xs flex items-center gap-1.5 shrink-0 disabled:opacity-50"
                  title="دانلود فایل اکسل لیست کامل نشست‌ها و مجموع ساعات بازی شده تمام بردگیم‌ها"
                >
                  <span>📥</span>
                  <span>{exportingBgExcel ? "در حال صدور..." : "دانلود اکسل نشست‌ها"}</span>
                </button>
                <button
                  type="button"
                  onClick={() => setShowCompletedSessionsModal(false)}
                  className="p-1.5 text-slate-400 hover:text-slate-700 rounded-lg hover:bg-slate-100"
                >
                  ✕
                </button>
              </div>
            </div>

            <div className="overflow-y-auto flex-1 my-3">
              {loadingCompletedSessions ? (
                <div className="py-12 text-center text-xs text-slate-400">در حال بارگذاری نشست‌های تکمیل‌شده...</div>
              ) : completedSessions.length === 0 ? (
                <div className="py-12 text-center text-xs text-slate-400">هیچ نشست تکمیل‌شده‌ای یافت نشد</div>
              ) : (
                <table className="print-table w-full text-right text-xs border-collapse" style={{ tableLayout: 'fixed', width: '100%' }}>
                  <thead className="bg-slate-50 text-slate-500 font-bold border-b border-slate-200 sticky top-0">
                    <tr>
                      <th className="py-2.5 px-3">کد نشست</th>
                      <th className="py-2.5 px-3">شماره میز</th>
                      <th className="py-2.5 px-3">بردگیم بازی‌شده</th>
                      <th className="py-2.5 px-3">تعداد بازیکنان</th>
                      <th className="py-2.5 px-3">شروع و پایان</th>
                      <th className="py-2.5 px-3">مدت زمان</th>
                      <th className="py-2.5 px-3">یادداشت / انتقال</th>
                      <th className="py-2.5 px-3 text-center print:hidden">عملیات</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {completedSessions.map((s) => (
                      <tr key={s.id} className="hover:bg-slate-50/80 transition-colors">
                        <td className="py-2.5 px-3 font-mono font-bold text-slate-700">#{toPersianDigits(s.id)}</td>
                        <td className="py-2.5 px-3 font-bold text-slate-900">
                          میز {toPersianDigits(s.table?.table_number || s.table_id)}
                        </td>
                        <td className="py-2.5 px-3 font-black text-amber-950">
                          {s.boardgame?.persian_name || "نامشخص"}
                        </td>
                        <td className="py-2.5 px-3">{toPersianDigits(s.number_of_players || 0)} نفر</td>
                        <td className="py-2.5 px-3 font-mono text-[11px] text-slate-600">
                          <div>{s.start_time ? formatDateTime(s.start_time) : "—"}</div>
                          <div className="text-slate-400">{s.end_time ? formatDateTime(s.end_time) : "—"}</div>
                        </td>
                        <td className="py-2.5 px-3">
                          <span className="font-bold text-amber-900 bg-amber-50 px-2 py-0.5 rounded border border-amber-200/50">
                            {formatDurationPersian(s.duration_minutes || 0)}
                          </span>
                        </td>
                        <td className="py-2.5 px-3 text-slate-500 max-w-xs truncate text-[11px]">
                          {s.notes || "—"}
                        </td>
                        <td className="py-2.5 px-3 text-center print:hidden">
                          <button
                            type="button"
                            disabled={deletingSessionId === s.id}
                            onClick={() => handleDeleteCompletedSession(s.id, s.boardgame?.persian_name || "")}
                            className="py-1 px-2.5 bg-rose-50 hover:bg-rose-100 text-rose-700 rounded-lg text-xs font-bold border border-rose-200 transition-colors disabled:opacity-50 flex items-center justify-center gap-1 mx-auto"
                            title="حذف نشست از آمار و سیستم"
                          >
                            <span>🗑️</span> {deletingSessionId === s.id ? "در حال حذف..." : "حذف نشست"}
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>

            <div className="pt-3 border-t border-slate-100 flex justify-between items-center text-xs text-slate-500 shrink-0 print:hidden">
              <span>مجموع نشست‌های بازیابی‌شده: {toPersianDigits(completedSessions.length)}</span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => window.print()}
                  className="py-2 px-4 bg-amber-800 hover:bg-amber-900 text-white font-bold rounded-xl flex items-center gap-1.5"
                >
                  <span>🖨️</span> چاپ فهرست نشست‌ها
                </button>
                <button
                  type="button"
                  onClick={() => setShowCompletedSessionsModal(false)}
                  className="py-2 px-4 bg-slate-100 hover:bg-slate-200 text-slate-700 font-bold rounded-xl"
                >
                  بستن
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Formal Print Signature Footer */}
      <div className="hidden print:flex items-center justify-between border-t border-black pt-6 mt-8 text-xs text-black">
        <div>تهیه‌کننده گزارش: .......................................</div>
        <div>تأیید مدیریت کافه: .......................................</div>
      </div>
    </div>
  );
}
