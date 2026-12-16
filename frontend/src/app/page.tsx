'use client';

import { confirmAction } from '@/components/ui/ConfirmDialog';

import { useState, useEffect } from 'react';
import { useRouter } from 'next/navigation';
import dynamic from 'next/dynamic';
import { api } from '@/lib/api';
import { getStoredUser, canRemoveTableItems, isSalonRole, isSuperAdmin } from '@/lib/auth';
import { useNormalCafeMode } from '@/lib/cafeMode';
import { useSettingsContext } from '@/lib/settingsContext';
import { useVisibilityPolling } from '@/lib/useVisibilityPolling';
import { DashboardStats, TableVisual, TableGroup } from '@/types';
import { toPersianDigits, formatPrice, tableStatusLabels, getTableStatusConfig, useCurrencyMode } from '@/lib/utils';
import LiveTimer from '@/components/LiveTimer';
import Link from 'next/link';
import { Boardgame } from '@/types';
import { showToast } from '@/components/Toast';

// Modals are only needed after a user action, so keep them out of the initial
// dashboard chunk (the QR scanner drags in the whole decoder).
const StartSessionModal = dynamic(() => import('@/components/StartSessionModal'), { ssr: false });
const ResumeGameModal = dynamic(() => import('@/components/ResumeGameModal'), { ssr: false });
const CheckoutModal = dynamic(() => import('@/components/CheckoutModal'), { ssr: false });
const QrScannerModal = dynamic(() => import('@/components/QrScannerModal'), { ssr: false });
const TableCafeOrdersModal = dynamic(() => import('@/components/TableCafeOrdersModal'), { ssr: false });
const TableGameServicesModal = dynamic(() => import('@/components/TableGameServicesModal'), { ssr: false });

export default function DashboardPage() {
  const router = useRouter();
  useCurrencyMode();
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [tables, setTables] = useState<TableVisual[]>([]);
  const [nowTick, setNowTick] = useState<number>(() => Date.now());
  const [clubCustomers, setClubCustomers] = useState<any[]>([]);
  const [savingNbgCustTableId, setSavingNbgCustTableId] = useState<number | null>(null);
  const [tableGroups, setTableGroups] = useState<TableGroup[]>([]);
  const [activeGroupTab, setActiveGroupTab] = useState<number | 'ALL' | 'ACTIVE' | 'UNASSIGNED'>('ALL');
  const [tableSearch, setTableSearch] = useState('');
  const [preInvoicePrinterModal, setPreInvoicePrinterModal] = useState<{
    isOpen: boolean;
    table: TableVisual | null;
    printers: any[];
    printing: boolean;
  }>({ isOpen: false, table: null, printers: [], printing: false });
  const [cafeName, setCafeName] = useState<string>("کافه بردگیم");
  const settingsContext = useSettingsContext();
  const [loading, setLoading] = useState(true);

  // Modals state
  const [startSessionTable, setStartSessionTable] = useState<TableVisual | null>(null);
  const [resumeGameTable, setResumeGameTable] = useState<TableVisual | null>(null);
  const [checkoutSessionId, setCheckoutSessionId] = useState<number | null>(null);
  const [checkoutTable, setCheckoutTable] = useState<TableVisual | null>(null);

  async function executeProvisionalPrint(table: TableVisual, printerId?: number) {
    try {
      const res = await api.tables.printProvisionalDefault(table.id, printerId);
      if (res?.browser_print) {
        await api.tables.openProvisionalInvoicePrint(table.id);
        if (res?.error) {
          showToast(res.message || 'خطا در چاپگر سخت‌افزاری؛ پیش‌فاکتور در مرورگر باز شد', 'info');
        }
      } else if (res?.success === false) {
        showToast(res?.message || 'خطا در چاپ پیش‌فاکتور روی چاپگر انتخاب‌شده', 'error');
      } else {
        showToast(res?.message || `پیش‌فاکتور میز ${toPersianDigits(table.table_number)} چاپ شد`, 'success');
      }
    } catch (err: any) {
      showToast(err?.message || 'خطا در چاپ پیش‌فاکتور میز', 'error');
    }
  }

  async function handlePrintProvisionalInvoice(table: TableVisual) {
    try {
      const allPrinters = await api.printers.list({ active_only: true });
      const thermalInvoicePrinters = (allPrinters || []).filter(
        (p: any) => p.is_active && p.is_invoice_selected && p.connection_type !== 'browser'
      );
      if (thermalInvoicePrinters.length > 1) {
        setPreInvoicePrinterModal({
          isOpen: true,
          table,
          printers: thermalInvoicePrinters,
          printing: false,
        });
        return;
      }
      if (thermalInvoicePrinters.length === 1) {
        await executeProvisionalPrint(table, thermalInvoicePrinters[0].id);
        return;
      }
      await executeProvisionalPrint(table);
    } catch {
      await executeProvisionalPrint(table);
    }
  }

  async function handleOccupyNonBoardgame(table: TableVisual) {
    try {
      await api.tables.occupyNonBoardgame(table.id);
      showToast(normalCafeMode ? `میز شماره ${toPersianDigits(table.table_number)} باز شد` : `میز شماره ${toPersianDigits(table.table_number)} به حالت غیر بردگیم تغییر یافت`, 'success');
      await loadData();
    } catch (err: any) {
      showToast(err.message || 'خطا در اشغال میز', 'error');
    }
  }

  // Quick QR Scan
  const [quickQrOpen, setQuickQrOpen] = useState(false);
  const [preselectedGameForStart, setPreselectedGameForStart] = useState<Boardgame | null>(null);
  const [tablePickerGame, setTablePickerGame] = useState<Boardgame | null>(null);

  const [cafeOrdersModalTable, setCafeOrdersModalTable] = useState<TableVisual | null>(null);
  const [gameServicesModalTable, setGameServicesModalTable] = useState<TableVisual | null>(null);

  // Transfer Table Modal State
  const [transferSourceTable, setTransferSourceTable] = useState<TableVisual | null>(null);
  const [transferTargetId, setTransferTargetId] = useState<number | ''>('');
  const [transferNotes, setTransferNotes] = useState('');
  const [transferNotifyKitchen, setTransferNotifyKitchen] = useState(false);
  const [submittingTransfer, setSubmittingTransfer] = useState(false);

  function openTransferModal(table: TableVisual) {
    setTransferSourceTable(table);
    setTransferNotes("");
    setTransferNotifyKitchen(false);
    const available = tables.filter((t) => t.status === "Available" && t.id !== table.id);
    if (available.length > 0) {
      setTransferTargetId(available[0].id);
    } else {
      setTransferTargetId("");
    }
  }

  async function handleConfirmTransfer(e: React.FormEvent) {
    e.preventDefault();
    if (!transferSourceTable || !transferTargetId) {
      showToast("لطفاً میز مقصد آماده را انتخاب کنید", "error");
      return;
    }

    setSubmittingTransfer(true);
    try {
      const res = await api.tables.transfer(
        transferSourceTable.id,
        Number(transferTargetId),
        transferNotes.trim() || undefined,
        transferNotifyKitchen
      );
      showToast(res.message || "نشست با موفقیت به میز مقصد منتقل شد", "success");
      if (res?.kitchen_dispatch && res.kitchen_dispatch.printers_failed > 0) {
        showToast(res.kitchen_dispatch.message || "ارسال فیش انتقال به برخی چاپگرها ناموفق بود", "error");
      } else if (res?.kitchen_dispatch && res.kitchen_dispatch.printers_succeeded > 0) {
        showToast(res.kitchen_dispatch.message, "info");
      }
      setTransferSourceTable(null);
      await loadData();
    } catch (err: any) {
      showToast(err.message || "خطا در انتقال میز", "error");
    } finally {
      setSubmittingTransfer(false);
    }
  }


  async function handleResumeGame(table: TableVisual) {
    try {
      if (table.current_session_id) {
        await api.sessions.resumeGame(table.current_session_id);
      } else {
        await api.tables.resumeGame(table.id);
      }
      showToast(`بازی میز شماره ${table.table_number} با موفقیت ادامه یافت`, 'success');
      await loadData();
    } catch (err: any) {
      showToast(err.message || 'خطا در ادامه بازی', 'error');
    }
  }


  async function handleAssignNonBoardgameCustomer(tableId: number, customerIdStr: string) {
    setSavingNbgCustTableId(tableId);
    try {
      const cid = customerIdStr ? Number(customerIdStr) : null;
      await api.tables.setNonBoardgameCustomer(tableId, cid);
      showToast(normalCafeMode ? (cid ? 'مشتری باشگاه به میز متصل شد (نام مشتری در فاکتور درج می‌شود)' : 'مشتری میز حذف شد') : (cid ? 'مشتری باشگاه به میز غیربردگیم متصل شد (نام مشتری در فاکتور درج می‌شود)' : 'مشتری میز غیربردگیم حذف شد'), 'success');
      loadData();
    } catch (err: any) {
      showToast(err.message || (normalCafeMode ? 'خطا در تنظیم مشتری میز' : 'خطا در تنظیم مشتری میز غیربردگیم'), 'error');
    } finally {
      setSavingNbgCustTableId(null);
    }
  }

  async function handleStopGame(table: TableVisual) {
    if (!await confirmAction(`آیا از توقف بازی روی میز شماره ${toPersianDigits(table.table_number)} اطمینان دارید؟ زمان بازی بازیکنان متوقف شده و بردگیم به قفسه بازمی‌گردد اما میز تا تسویه نهایی باز خواهد ماند.`)) {
      return;
    }
    try {
      await api.tables.stopGame(table.id);
      showToast("بازی روی میز متوقف شد و بردگیم به قفسه بازگشت. میز جهت تسویه باز ماند.", "success");
      await loadData();
    } catch (err: any) {
      showToast(err.message || "خطا در توقف بازی", "error");
    }
  }

  async function handleCancelSession(table: TableVisual) {
    const confirmMsg = table.current_session_id
      ? `آیا از لغو این نشست و بستن میز شماره ${toPersianDigits(table.table_number)} بدون تسویه حساب اطمینان دارید؟`
      : `آیا از آزادسازی میز شماره ${toPersianDigits(table.table_number)} و حذف سفارشات تسویه‌نشده آن اطمینان دارید؟`;
    if (!await confirmAction(confirmMsg)) return;

    const hasOrders = Number(table.unpaid_orders_count || 0) > 0;
    const notifyKitchen = hasOrders ? await confirmAction('آیا مایل به ارسال فیش لغو سفارش به چاپگرهای آشپزخانه هستید؟') : false;
    try {
      let res: any;
      if (table.current_session_id && !notifyKitchen) {
        res = await api.sessions.cancel(table.current_session_id);
      } else {
        res = await api.tables.cancel(table.id, notifyKitchen);
      }
      showToast(`میز شماره ${table.table_number} با موفقیت لغو و آزاد شد`, 'success');
      if (res?.kitchen_dispatch && res.kitchen_dispatch.printers_failed > 0) {
        showToast(res.kitchen_dispatch.message || 'ارسال فیش لغو به چاپگر آشپزخانه ناموفق بود', 'error');
      } else if (res?.kitchen_dispatch && res.kitchen_dispatch.printers_succeeded > 0) {
        showToast(res.kitchen_dispatch.message, 'info');
      }
      await loadData();
    } catch (err: any) {
      showToast(err.message || 'خطا در لغو میز', 'error');
    }
  }

  function handleGameScanned(game: Boardgame) {
    const availableTables = tables.filter((t) => t.status === 'Available');
    if (availableTables.length === 0) {
      showToast(`بردگیم "${game.persian_name}" شناسایی شد اما در حال حاضر هیچ میز خالی وجود ندارد`, 'error');
      return;
    }
    if (availableTables.length === 1) {
      setPreselectedGameForStart(game);
      setStartSessionTable(availableTables[0]);
    } else {
      setTablePickerGame(game);
    }
  }

  function handleSelectTableForScannedGame(tbl: TableVisual) {
    if (!tablePickerGame) return;
    setPreselectedGameForStart(tablePickerGame);
    setStartSessionTable(tbl);
    setTablePickerGame(null);
  }

  useEffect(() => {
    const user = getStoredUser();
    if (!user) {
      router.push('/login');
      return;
    }
    loadData();
    api.customers.list({ limit: 500 }).then((c) => setClubCustomers(c || [])).catch(() => {});
  }, []);

  // Poll only while the dashboard tab is visible; resume immediately on focus.
  useVisibilityPolling(loadData, 20000);
  useVisibilityPolling(() => setNowTick(Date.now()), 15000);

  async function loadData() {
    try {
      const cached = localStorage.getItem('cafe_name');
      if (cached) setCafeName(cached);
    } catch (_) {}

    try {
      const [statsData, tablesData, groupsData] = await Promise.all([
        api.reports.getDashboard(),
        api.tables.getSummary(),
        api.tableGroups.list().catch(() => []),
      ]);
      setStats(statsData);
      setTables(tablesData);
      setTableGroups(groupsData || []);
    } catch {
      // Ignored
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    const name = settingsContext?.settings?.cafe_name;
    if (name) setCafeName(name);
  }, [settingsContext?.settings?.cafe_name]);

  const cafeRate = stats?.boardgame_team_cafe_share_rate ?? 0.15;
  const gameRate = stats?.boardgame_team_game_share_rate ?? 0.80;

  const normalCafeMode = useNormalCafeMode();
  const currentUserRole = getStoredUser()?.role;
  const isSalon = isSalonRole(currentUserRole);
  const isAdmin = isSuperAdmin(currentUserRole);

  const kpis = [
    { label: normalCafeMode ? 'میزهای فعال' : 'میزهای در حال بازی', val: stats?.active_tables_count, total: stats?.total_tables_count, icon: normalCafeMode ? '☕' : '🔥', color: 'from-rose-500 to-amber-600', sub: 'میز فعال' },
    { label: 'میزهای خالی و آماده', val: stats?.available_tables_count, total: stats?.total_tables_count, icon: '🟢', color: 'from-emerald-500 to-teal-600', sub: 'آماده پذیرش' },
    ...(!isSalon
      ? [
          {
            label: 'فروش کل امروز',
            val: formatPrice(stats?.today_revenue || 0),
            icon: '💰',
            color: 'from-amber-600 to-yellow-500',
            isCurrency: true,
            sub: normalCafeMode ? 'فروش امروز کافه' : `کافه: ${formatPrice(stats?.today_cafe_sales || 0)} • بازی: ${formatPrice(stats?.today_game_sales || 0)}`,
          },
        ]
      : []),
    ...(isAdmin && !normalCafeMode
      ? [
          {
            label: 'دریافتی تیم بردگیم',
            val: formatPrice(stats?.boardgame_team_share || 0),
            icon: '🎯',
            color: 'from-emerald-600 to-teal-600',
            isCurrency: true,
            sub: `کافه × ${toPersianDigits(cafeRate)} + بازی × ${toPersianDigits(gameRate)}`,
            highlight: true,
          },
        ]
      : []),
    { label: 'ورودی مشتریان امروز', val: stats?.today_visits_count, icon: '👥', color: 'from-blue-600 to-indigo-600', sub: 'نفر / گروه' },
    { label: 'پرسنل حاضر در شیفت', val: stats?.on_duty_employees_count, icon: '👔', color: 'from-slate-700 to-slate-900', sub: 'نفر فعال' },
  ];

  return (
    <div className="space-y-6">
      {/* Top Welcome & Quick Actions */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 bg-[var(--bg-surface)] p-4 sm:p-5 rounded-xl border border-[var(--border-default)]">
        <div>
          <h2 className="font-display font-bold text-2xl text-[var(--text-primary)] tracking-tight">داشبورد زنده {cafeName}</h2>
          <p className="text-xs text-[var(--text-muted)] mt-1">وضعیت لحظه‌ای میزها، نشست‌های فعال و پذیرش مشتریان</p>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          <Link
            href="/orders"
            className="px-3.5 py-2 bg-[var(--bg-subtle)] hover:bg-[var(--bg-muted)] border border-[var(--border-default)] text-[var(--text-secondary)] rounded-lg text-xs font-semibold transition-all flex items-center gap-1.5"
          >
            <span>☕</span> ثبت سفارش کافه
          </Link>
          <Link
            href="/reservations"
            className="px-3.5 py-2 bg-[var(--bg-subtle)] hover:bg-[var(--bg-muted)] border border-[var(--border-default)] text-[var(--text-secondary)] rounded-lg text-xs font-semibold transition-all flex items-center gap-1.5"
          >
            <span>📅</span> ثبت رزرو جدید
          </Link>
          <Link
            href="/customers"
            className="px-3.5 py-2 bg-[var(--brand-primary)] hover:bg-[var(--brand-primary-hover)] text-white rounded-lg text-xs font-semibold transition-all shadow-2xs flex items-center gap-1.5"
          >
            <span>➕</span> عضویت مشتری
          </Link>
        </div>
      </div>

      {/* KPI Cards Grid */}
      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
        {kpis.map((kpi, idx) => (
          <div
            key={idx}
            className={`p-3.5 rounded-xl border relative overflow-hidden flex flex-col justify-between transition-all ${
              (kpi as any).highlight
                ? 'bg-[var(--brand-surface)] border-[var(--brand-border)] ring-1 ring-[var(--brand-border)]'
                : 'bg-[var(--bg-surface)] border-[var(--border-default)]'
            }`}
          >
            <div className="flex items-center justify-between mb-2">
              <span className={`text-xs font-bold ${(kpi as any).highlight ? 'text-amber-900' : 'text-slate-500'}`}>
                {kpi.label}
              </span>
              <span className="text-lg">{kpi.icon}</span>
            </div>
            <div className="mt-1">
              <div className={`text-lg md:text-xl font-black ${(kpi as any).highlight ? 'text-amber-950 font-mono' : 'text-slate-900'}`}>
                {kpi.isCurrency ? kpi.val : toPersianDigits(kpi.val ?? 0)}
                {kpi.total !== undefined && (
                  <span className="text-xs text-slate-400 font-normal mr-1">
                    / {toPersianDigits(kpi.total)}
                  </span>
                )}
              </div>
              {kpi.sub && (
                <div className={`text-[10px] mt-1 font-medium ${(kpi as any).highlight ? 'text-amber-800/90' : 'text-slate-400'}`}>
                  {kpi.sub}
                </div>
              )}
            </div>
          </div>
        ))}
      </div>

      {/* Today Sales & Boardgame Team Share Breakdown Bar */}
      {!isSalon && !normalCafeMode && (
      <div className="bg-[var(--surface-dark)] text-white rounded-xl p-4 sm:p-5 border border-[var(--border-strong)] flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div className="space-y-1">
          <div className="flex items-center gap-2">
            <span className="text-xl">💰</span>
            <span className="font-display font-medium text-base text-[#ecc8b8]">{isAdmin ? 'تحلیل مالی فروش و سهم تیم بردگیم امروز' : 'خلاصه فروش امروز'}</span>
          </div>
          <p className="text-xs text-slate-300">
            مجموع فروش امروز: <strong className="text-white font-mono">{formatPrice(stats?.today_revenue || 0)}</strong>
            {' '}(شامل <span className="text-amber-300 font-mono">{formatPrice(stats?.today_cafe_sales || 0)}</span> فروش کافه + <span className="text-amber-300 font-mono">{formatPrice(stats?.today_game_sales || 0)}</span> خدمات بازی)
          </p>
        </div>

{isAdmin && (
        <div className="bg-white/10 backdrop-blur-xs rounded-xl p-3 border border-white/15 flex items-center justify-between md:justify-end gap-5">
          <div className="text-right">
            <div className="text-[11px] font-bold text-amber-300 flex items-center gap-1">
              <span>🎯</span> دریافتی تیم بردگیم:
            </div>
            <div className="text-[10px] text-slate-300 mt-0.5 font-mono">
              (کافه × {toPersianDigits(cafeRate)} + بازی × {toPersianDigits(gameRate)})
            </div>
          </div>
          <div className="text-xl sm:text-2xl font-black text-amber-400 font-mono">
            {formatPrice(stats?.boardgame_team_share || 0)}
          </div>
          <Link
            href="/settings"
            className="p-2 rounded-lg bg-white/10 hover:bg-white/20 text-slate-200 hover:text-white transition-colors text-sm"
            title="تغییر ضرایب سهم تیم بردگیم در تنظیمات"
          >
            ⚙️
          </Link>
        </div>
        )}
      </div>
      )}

      {/* Visual Tables Section */}
      <div>
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-3">
          <div className="flex items-center gap-2">
            <h3 className="font-display font-medium text-lg text-[var(--text-primary)]">چیدمان سالن و وضعیت میزها</h3>
            <span className="text-xs px-2 py-0.5 bg-[var(--bg-muted)] rounded-full font-semibold text-[var(--text-tertiary)]">
              {toPersianDigits(tables.length)} میز
            </span>
          </div>
          <div className="flex items-center gap-3">
            {!normalCafeMode && (
              <button
                onClick={() => setQuickQrOpen(true)}
                className="py-1.5 px-3 bg-amber-500 hover:bg-amber-600 text-white rounded-xl text-xs font-bold transition-all shadow-xs flex items-center gap-1.5"
              >
                <span>📷</span> شروع بازی با اسکن QR
              </button>
            )}
            <div className="hidden md:flex items-center gap-3 text-xs text-slate-500 font-medium">
              <span className="flex items-center gap-1">
                <span className="w-2.5 h-2.5 rounded-full bg-teal-500" /> خالی
              </span>
              {!normalCafeMode && (
                <span className="flex items-center gap-1">
                  <span className="w-2.5 h-2.5 rounded-full bg-rose-500 animate-pulse" /> بازی فعال
                </span>
              )}
              <span className="flex items-center gap-1">
                <span className="w-2.5 h-2.5 rounded-full bg-indigo-500" /> {normalCafeMode ? 'میز فعال' : 'غیر بردگیم'}
              </span>
              <span className="flex items-center gap-1">
                <span className="w-2.5 h-2.5 rounded-full bg-amber-500" /> رزرو
              </span>
            </div>
          </div>
        </div>

        {/* Table Group Tabs Bar */}
        <div className="flex flex-wrap items-center justify-between gap-2 bg-white p-3 rounded-2xl border border-slate-200 shadow-xs mb-3">
          <div className="flex items-center gap-1.5 flex-wrap">
            <button
              type="button"
              onClick={() => setActiveGroupTab('ALL')}
              className={`px-3 py-1.5 rounded-xl text-xs font-bold transition-all ${
                activeGroupTab === 'ALL'
                  ? 'bg-amber-800 text-white shadow-xs'
                  : 'bg-slate-100 hover:bg-slate-200 text-slate-700'
              }`}
            >
              همه میزها ({toPersianDigits(tables.length)})
            </button>

            <button
              type="button"
              onClick={() => setActiveGroupTab('ACTIVE')}
              className={`px-3 py-1.5 rounded-xl text-xs font-bold transition-all ${
                activeGroupTab === 'ACTIVE'
                  ? 'bg-rose-700 text-white shadow-xs'
                  : 'bg-rose-50 hover:bg-rose-100 text-rose-800 border border-rose-200'
              }`}
            >
              میزهای مشغول ({toPersianDigits(tables.filter((t) => t.status === 'Occupied' || t.status === 'Non-boardgame' || t.status === 'غیر بردگیم').length)})
            </button>

            {tableGroups.map((grp) => {
              const countInGroup = tables.filter((t) => t.group_id === grp.id).length;
              return (
                <button
                  key={grp.id}
                  type="button"
                  onClick={() => setActiveGroupTab(grp.id)}
                  className={`px-3 py-1.5 rounded-xl text-xs font-bold transition-all ${
                    activeGroupTab === grp.id
                      ? 'bg-amber-800 text-white shadow-xs'
                      : 'bg-slate-100 hover:bg-slate-200 text-slate-700'
                  }`}
                >
                  {grp.name} ({toPersianDigits(countInGroup)})
                </button>
              );
            })}

            {tables.some((t) => !t.group_id) && tableGroups.length > 0 && (
              <button
                type="button"
                onClick={() => setActiveGroupTab('UNASSIGNED')}
                className={`px-3 py-1.5 rounded-xl text-xs font-bold transition-all ${
                  activeGroupTab === 'UNASSIGNED'
                    ? 'bg-amber-800 text-white shadow-xs'
                    : 'bg-slate-100 hover:bg-slate-200 text-slate-500'
                }`}
              >
                بدون دسته‌بندی ({toPersianDigits(tables.filter((t) => !t.group_id).length)})
              </button>
            )}
          </div>

          <div className="flex items-center gap-2">
            <input
              type="text"
              value={tableSearch}
              onChange={(e) => setTableSearch(e.target.value)}
              placeholder="جستجوی میز، مشتری یا بازی..."
              className="px-3 py-1.5 bg-slate-50 border border-slate-200 rounded-xl text-xs w-48 focus:outline-none focus:ring-2 focus:ring-amber-500/30"
            />
            <div className="text-[11px] text-slate-400 font-medium whitespace-nowrap">
              تعداد کل میزها: {toPersianDigits(tables.length)}
            </div>
          </div>
        </div>

        {loading ? (
          <div className="py-20 text-center text-slate-400 text-sm">در حال بارگذاری میزها...</div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
            {tables
              .filter((t) => {
                const isBusy = t.status === 'Occupied' || t.status === 'Non-boardgame' || t.status === 'غیر بردگیم';
                if (activeGroupTab === 'ACTIVE' && !isBusy) return false;
                if (activeGroupTab === 'UNASSIGNED' && t.group_id) return false;
                if (typeof activeGroupTab === 'number' && t.group_id !== activeGroupTab) return false;
                const q = tableSearch.trim().toLowerCase();
                if (q) {
                  const hay = [
                    String(t.table_number),
                    t.name || '',
                    t.current_customer_name || '',
                    t.current_boardgame_name || '',
                  ]
                    .join(' ')
                    .toLowerCase();
                  if (!hay.includes(q)) return false;
                }
                return true;
              })
              .map((t) => {
              const isOccupied = t.status === 'Occupied';
              const isNonBoardgame = t.status === 'Non-boardgame' || t.status === 'غیر بردگیم';
              const upRes = t.upcoming_reservation;
              const isPendingOrConfirmedRes = Boolean(
                upRes && (upRes.status === 'Pending' || upRes.status === 'Confirmed')
              );
              const liveMinsUntil = isPendingOrConfirmedRes && upRes?.start_time
                ? Math.round((new Date(upRes.start_time).getTime() - nowTick) / 60000)
                : null;
              const isBeforeResEnd = isPendingOrConfirmedRes && upRes?.end_time
                ? nowTick <= new Date(upRes.end_time).getTime()
                : false;
              const inAlertWindow = Boolean(
                (t.reservation_alert_state === 'occupied_warning' || t.reservation_alert_state === 'empty_reserved') ||
                (isPendingOrConfirmedRes && liveMinsUntil !== null && liveMinsUntil <= 30 && isBeforeResEnd)
              );
              const isOccupiedResAlert = inAlertWindow && (isOccupied || isNonBoardgame);
              const isEmptyResAlert = inAlertWindow && !isOccupied && !isNonBoardgame;
              const effectiveStatus = isEmptyResAlert ? 'Reserved' : t.status;
              const statusCfg = getTableStatusConfig(effectiveStatus, normalCafeMode);

              return (
                <div
                  key={t.id}
                  data-reservation-alert={isOccupiedResAlert ? 'occupied_warning' : isEmptyResAlert ? 'empty_reserved' : 'none'}
                  className={`rounded-2xl border transition-all relative overflow-hidden p-4 shadow-xs flex flex-col justify-between ${
                    isOccupiedResAlert
                      ? 'animate-reservation-warning bg-amber-50/70 border-amber-500 ring-2 ring-amber-400/35'
                      : isEmptyResAlert
                      ? 'bg-amber-50/60 border-amber-400 ring-2 ring-amber-400/25'
                      : isOccupied
                      ? 'bg-white border-rose-300 ring-2 ring-rose-500/10'
                      : isNonBoardgame
                      ? 'bg-white border-purple-300 ring-2 ring-purple-500/10'
                      : 'bg-white border-slate-200 hover:border-slate-300'
                  }`}
                >
                  {/* Table Header */}
                  <div>
                    <div className="flex items-center justify-between mb-2">
                      <div className="flex items-center gap-2">
                        <span className="w-8 h-8 rounded-xl bg-slate-900 text-white flex items-center justify-center font-black text-sm">
                          {toPersianDigits(t.table_number)}
                        </span>
                        <div>
                          <div className="font-extrabold text-sm text-slate-800 flex items-center gap-1.5 flex-wrap">
                            <span>{t.name ? `${t.name} (میز ${toPersianDigits(t.table_number)})` : `میز شماره ${toPersianDigits(t.table_number)}`}</span>
                            {t.group_name && (
                              <span className="text-[10px] font-bold px-1.5 py-0.2 rounded bg-slate-100 text-slate-600 border border-slate-200 font-normal">
                                {t.group_name}
                              </span>
                            )}
                          </div>
                          <div className="text-[10px] text-slate-400">
                            ظرفیت {toPersianDigits(t.capacity)} نفر
                          </div>
                        </div>
                      </div>
                      <span
                        className={`text-[11px] font-bold px-2 py-0.5 rounded-md flex items-center gap-1.5 ${statusCfg.bg} ${statusCfg.text}`}
                      >
                        <span className={`w-1.5 h-1.5 rounded-full ${statusCfg.dot}`} />
                        {statusCfg.label}
                      </span>
                    </div>

                    {/* 30-Minute Upcoming Reservation Alert Banner */}
                    {inAlertWindow && upRes && (
                      <div
                        className={`mt-2 px-2.5 py-1.5 rounded-xl border text-[11px] font-bold flex items-center justify-between gap-2 ${
                          isOccupiedResAlert
                            ? 'bg-amber-100/90 border-amber-400 text-amber-950'
                            : 'bg-amber-100/70 border-amber-300 text-amber-900'
                        }`}
                      >
                        <span className="truncate">
                          ⏰ رزرو {upRes.customer_name} ({toPersianDigits(upRes.number_of_people)} نفر)
                        </span>
                        <span className="shrink-0 font-mono text-[10px] px-1.5 py-0.5 rounded bg-white/80 text-amber-950">
                          {liveMinsUntil !== null && liveMinsUntil > 0
                            ? `${toPersianDigits(liveMinsUntil)} دقیقه دیگر`
                            : 'زمان رزرو رسیده'}
                        </span>
                      </div>
                    )}

                    {/* Occupied State Details */}
                    {isOccupied && (
                      <div className="mt-3 p-3 bg-rose-50/70 rounded-xl border border-rose-100 text-xs space-y-1.5">
                        <div className="flex justify-between items-center">
                          <span className="text-slate-500 font-medium">بردگیم:</span>
                          <span className="font-extrabold text-rose-950 text-sm">
                            {t.current_boardgame_name || 'در حال بازی'}
                          </span>
                        </div>
                        <div className="flex justify-between items-center">
                          <span className="text-slate-500 font-medium">بازیکنان:</span>
                          <span className="font-bold text-slate-800">
                            {toPersianDigits(t.current_players || 0)} نفر
                          </span>
                        </div>
                        {t.current_customer_name && (
                          <div className="flex justify-between items-center">
                            <span className="text-slate-500 font-medium">مشتری:</span>
                            <span className="font-bold text-slate-800">{t.current_customer_name}</span>
                          </div>
                        )}
                        {/* Live Timer */}
                        <div className="pt-2 border-t border-rose-200/60 flex justify-between items-center">
                          <span className="text-rose-900 font-bold flex items-center gap-1">
                            <span className="animate-spin text-xs">⏱️</span> زمان گذشته:
                          </span>
                          <LiveTimer
                            startTime={t.session_start_time || ''}
                            className="text-rose-700 text-sm font-black"
                          />
                        </div>

                        {t.unpaid_orders_count > 0 && (
                          <div className="pt-1 text-[11px] text-amber-800 font-bold flex justify-between">
                            <span>سفارشات باز کافه:</span>
                            <span>{formatPrice(t.unpaid_orders_total)} ({toPersianDigits(t.unpaid_orders_count)} قلم)</span>
                          </div>
                        )}
                        {t.is_game_stopped && (
                          <div className="pt-1 text-[11px] text-amber-900 font-bold flex items-center justify-center gap-1 border-t border-rose-200/50 bg-amber-100/60 p-1 rounded-lg">
                            <span>⏹</span> بازی متوقف‌شده (در انتظار تسویه نهایی)
                          </div>
                        )}

                        {/* Game Services badge if any */}
                        {(t.game_services_count || 0) > 0 && (
                          <div className="pt-1 text-[11px] text-purple-900 font-bold flex justify-between">
                            <span>خدمات مافیا/ایونت:</span>
                            <span>{formatPrice(t.game_services_total || 0)} ({toPersianDigits(t.game_services_count || 0)} مورد)</span>
                          </div>
                        )}
                        {/* Order, Transfer, Services & Stop Game Quick Buttons */}
                        <div className="grid grid-cols-4 gap-1 pt-2 border-t border-rose-200/50">
                          <button
                            type="button"
                            onClick={() => setGameServicesModalTable(t)}
                            className="py-1 px-1 bg-indigo-50 hover:bg-indigo-100 text-purple-950 border border-purple-200 rounded-lg text-[9px] font-bold transition-all flex items-center justify-center gap-0.5 shadow-2xs"
                            title="ثبت خدمات بردگیم، ورودی مافیا یا ایونت"
                          >
                            <span>🎭</span> خدمات
                          </button>
                          <button
                            type="button"
                            onClick={() => setCafeOrdersModalTable(t)}
                            className="py-1 px-1.5 bg-amber-100/80 hover:bg-amber-200 text-amber-950 border border-amber-300 rounded-lg text-[10px] font-bold transition-all flex items-center justify-center gap-0.5 shadow-2xs"
                            title="مشاهده و ویرایش اقلام سفارش کافه برای این میز"
                          >
                            <span>☕</span> کافه ({toPersianDigits(t.unpaid_orders_count)})
                          </button>
                          <button
                            type="button"
                            onClick={() => openTransferModal(t)}
                            className="py-1 px-1.5 bg-indigo-50 hover:bg-indigo-100 text-purple-950 border border-purple-300 rounded-lg text-[10px] font-bold transition-all flex items-center justify-center gap-0.5 shadow-2xs"
                            title="انتقال اطلاعات جاری نشست به یک میز آماده دیگر"
                          >
                            <span>🔄</span> انتقال
                          </button>
                          {!t.is_game_stopped ? (
                            <button
                              type="button"
                              onClick={() => handleStopGame(t)}
                              className="py-1 px-1.5 bg-white hover:bg-rose-50 text-slate-800 hover:text-rose-900 border border-slate-300 rounded-lg text-[10px] font-bold transition-all flex items-center justify-center gap-0.5 shadow-2xs"
                              title="توقف بازی بازیکنان و آزادسازی بردگیم"
                            >
                              <span>⏹</span> توقف
                            </button>
                          ) : (
                            <button
                              type="button"
                              onClick={() => setResumeGameTable(t)}
                              className="py-1 px-1.5 bg-teal-50 hover:bg-teal-100 text-emerald-900 border border-emerald-300 rounded-lg text-[10px] font-bold transition-all flex items-center justify-center gap-0.5 shadow-2xs"
                              title="ادامه بازی روی میز و از سرگیری تایمر"
                            >
                              <span>▶️</span> ادامه بازی
                            </button>
                          )}
                        </div>
                      </div>
                    )}

                    {/* Non-boardgame State Details */}
                    {isNonBoardgame && (
                      <div className="mt-3 p-3 bg-indigo-50/70 rounded-xl border border-purple-200 text-xs space-y-2">
                        <div className="flex justify-between items-center">
                          <span className="text-slate-600 font-semibold flex items-center gap-1">
                            <span>☕</span> وضعیت میز:
                          </span>
                          <span className="font-extrabold text-purple-950 bg-white px-2 py-0.5 rounded-lg border border-purple-200">
                            {normalCafeMode ? 'میز فعال کافه' : 'پذیرش کافه (غیر بردگیم)'}
                          </span>
                        </div>
                        <div className="text-[11px] text-slate-500">
                          {normalCafeMode ? 'امکان ثبت سفارشات کافه و تسویه مستقل میز' : 'بدون سرویس بازی • امکان ثبت سفارشات کافه و تسویه مستقل'}
                        </div>

                        <div className="pt-1.5 border-t border-purple-200/60 space-y-1">
                          <label className="block text-[10px] font-bold text-purple-900">
                            👤 مشتری باشگاه (درج در فاکتور، بدون محاسبه در سطوح حضور محور):
                          </label>
                          <select
                            value={t.non_boardgame_customer_id ? String(t.non_boardgame_customer_id) : ''}
                            disabled={savingNbgCustTableId === t.id}
                            onChange={(e) => handleAssignNonBoardgameCustomer(t.id, e.target.value)}
                            className="w-full px-2 py-1.5 bg-white border border-purple-200 rounded-lg text-[11px] font-bold text-slate-800"
                          >
                            <option value="">مشتری مهمان (بدون اتصال به باشگاه)</option>
                            {clubCustomers.map((c) => (
                              <option key={c.id} value={String(c.id)}>
                                {c.name}{c.phone ? ` (${toPersianDigits(c.phone)})` : ''}
                              </option>
                            ))}
                          </select>
                        </div>

                        {t.unpaid_orders_count > 0 ? (
                          <div className="pt-1.5 border-t border-purple-200/60 text-[11px] text-purple-950 font-bold flex justify-between items-center">
                            <span>سفارشات باز کافه:</span>
                            <span className="font-mono text-emerald-800 text-xs font-black">
                              {formatPrice(t.unpaid_orders_total)} ({toPersianDigits(t.unpaid_orders_count)} قلم)
                            </span>
                          </div>
                        ) : (
                          <div className="pt-1.5 border-t border-purple-200/60 text-[11px] text-slate-400">
                            هنوز سفارشی برای این میز ثبت نشده است.
                          </div>
                        )}

                        {/* Order & Transfer Quick Buttons */}
                        <div className="grid grid-cols-2 gap-1.5 pt-2 border-t border-purple-200/50">
                          <button
                            type="button"
                            onClick={() => setCafeOrdersModalTable(t)}
                            className="py-1.5 px-2 bg-amber-100/90 hover:bg-amber-200 text-amber-950 border border-amber-300 rounded-lg text-xs font-bold transition-all flex items-center justify-center gap-1 shadow-2xs"
                            title="مشاهده و ثبت سفارشات کافه برای این میز"
                          >
                            <span>☕</span> سفارشات کافه ({toPersianDigits(t.unpaid_orders_count)})
                          </button>
                          <button
                            type="button"
                            onClick={() => openTransferModal(t)}
                            className="py-1.5 px-2 bg-white hover:bg-indigo-100 text-purple-900 border border-purple-300 rounded-lg text-xs font-bold transition-all flex items-center justify-center gap-1 shadow-2xs"
                            title="انتقال اطلاعات این میز به یک میز آماده دیگر"
                          >
                            <span>🔄</span> انتقال میز
                          </button>
                        </div>
                      </div>
                    )}

                    {/* Reserved State */}
                    {t.status === 'Reserved' && (
                      <div className="mt-3 p-3 bg-amber-50 rounded-xl border border-amber-200 text-xs text-amber-900 font-medium">
                        این میز دارای رزرو فعال برای شیفت جاری می‌باشد.
                      </div>
                    )}
                  </div>

                  {/* Table Action Buttons */}
                  <div className="mt-4 pt-3 border-t border-slate-100 flex gap-2">
                    {t.status === 'Available' ? (
                      <div className="w-full flex gap-2">
                        {!normalCafeMode && (
                        <button
                          onClick={() => setStartSessionTable(t)}
                          className="flex-1 py-2.5 px-3 bg-teal-600 hover:bg-teal-700 text-white rounded-xl text-xs font-extrabold transition-all shadow-xs flex items-center justify-center gap-1.5"
                          title="شروع بازی جدید روی این میز"
                        >
                          <span>▶</span> شروع بازی
                        </button>
                        )}
                        <button
                          type="button"
                          onClick={() => handleOccupyNonBoardgame(t)}
                          className="py-2.5 px-3.5 bg-indigo-600 hover:bg-indigo-700 text-white rounded-xl text-xs font-extrabold transition-all shadow-xs flex items-center justify-center gap-1.5 shrink-0"
                          title={normalCafeMode ? "باز کردن میز و پذیرش سفارش کافه" : "اشغال میز در حالت غیر بردگیم (پذیرش کافه بدون بازی)"}
                        >
                          <span>☕</span> اشغال میز
                        </button>
                      </div>
                    ) : isOccupied ? (
                      <div className="w-full flex flex-wrap gap-2">
                        <button
                          onClick={() => t.current_session_id && setCheckoutSessionId(t.current_session_id)}
                          className="flex-1 py-2.5 px-3 bg-rose-600 hover:bg-rose-700 text-white rounded-xl text-xs font-extrabold transition-all shadow-xs flex items-center justify-center gap-1.5"
                        >
                          <span>🧾</span> تسویه و فاکتور
                        </button>
                        <button
                          type="button"
                          onClick={() => handlePrintProvisionalInvoice(t)}
                          className="py-2.5 px-3 bg-amber-50 hover:bg-amber-100 text-amber-900 border border-amber-200 rounded-xl text-xs font-extrabold transition-all flex items-center justify-center gap-1"
                          title="چاپ پیش‌فاکتور موقت قبل از تسویه (بدون بستن میز)"
                        >
                          <span>🖨️</span> چاپ فاکتور
                        </button>
                        <button
                          type="button"
                          onClick={() => handleCancelSession(t)}
                          className="py-2.5 px-3 bg-slate-100 hover:bg-rose-50 text-slate-700 hover:text-rose-700 border border-slate-200 hover:border-rose-200 rounded-xl text-xs font-bold transition-all flex items-center justify-center gap-1"
                          title="بستن و لغو میز بدون تسویه"
                        >
                          <span>❌</span> لغو
                        </button>
                      </div>
                    ) : isNonBoardgame ? (
                      <div className="w-full space-y-2">
                        <div className="flex gap-2">
                          {!normalCafeMode && (
                          <button
                            type="button"
                            onClick={() => setStartSessionTable(t)}
                            className="flex-1 py-2.5 px-3 bg-teal-600 hover:bg-teal-700 text-white rounded-xl text-xs font-extrabold transition-all shadow-xs flex items-center justify-center gap-1.5"
                            title="شروع بازی جدید روی این میز (اقلام کافه به عنوان سفارش مشترک حفظ می‌شوند)"
                          >
                            <span>▶</span> شروع بازی
                          </button>
                          )}
                          <button
                            type="button"
                            onClick={() => {
                              setCheckoutTable(t);
                              setCheckoutSessionId(t.current_session_id || 0);
                            }}
                            className="flex-1 py-2.5 px-3 bg-indigo-700 hover:bg-indigo-800 text-white rounded-xl text-xs font-extrabold transition-all shadow-xs flex items-center justify-center gap-1.5"
                            title="تسویه فاکتور اقلام کافه و بستن میز"
                          >
                            <span>🧾</span> تسویه کافه
                          </button>
                        </div>
                        <button
                          type="button"
                          onClick={() => handlePrintProvisionalInvoice(t)}
                          className="w-full py-2 px-3 bg-amber-50 hover:bg-amber-100 text-amber-900 border border-amber-200 rounded-xl text-xs font-extrabold transition-all flex items-center justify-center gap-1.5"
                          title="چاپ پیش‌فاکتور موقت قبل از تسویه (بدون بستن میز)"
                        >
                          <span>🖨️</span> چاپ پیش‌فاکتور
                        </button>
                        {canRemoveTableItems(getStoredUser()?.role) && (
                        <button
                          type="button"
                          onClick={() => handleCancelSession(t)}
                          className="w-full py-1.5 px-2 bg-slate-100 hover:bg-rose-50 text-slate-600 hover:text-rose-700 border border-slate-200 rounded-xl text-[11px] font-bold transition-all flex items-center justify-center gap-1"
                          title="آزادسازی میز و حذف سفارشات تسویه‌نشده"
                        >
                          <span>❌</span> آزادسازی و لغو میز
                        </button>
                        )}
                      </div>
                    ) : (
                      <button
                        onClick={async () => {
                          await api.tables.update(t.id, { status: 'Available' });
                          loadData();
                        }}
                        className="w-full py-2 px-3 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-xl text-xs font-bold transition-all"
                      >
                        تغییر وضعیت به خالی و آماده
                      </button>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Start Session Modal */}
      {startSessionTable && (
        <StartSessionModal
          table={startSessionTable}
          isOpen={!!startSessionTable}
          onClose={() => {
            setStartSessionTable(null);
            setPreselectedGameForStart(null);
          }}
          onSuccess={loadData}
          preselectedGame={preselectedGameForStart}
        />
      )}

      {/* Resume Game Modal */}
      {resumeGameTable && (
        <ResumeGameModal
          table={resumeGameTable}
          isOpen={!!resumeGameTable}
          onClose={() => setResumeGameTable(null)}
          onSuccess={loadData}
        />
      )}

      {/* Global Quick QR Scanner Modal */}
            {/* Table Cafe Orders Modal */}
      {cafeOrdersModalTable && (
        <TableCafeOrdersModal
          table={cafeOrdersModalTable}
          isOpen={!!cafeOrdersModalTable}
          onClose={() => setCafeOrdersModalTable(null)}
          onSuccess={loadData}
        />
      )}

      {/* Table Game Services Modal */}
      {gameServicesModalTable && (
        <TableGameServicesModal
          table={gameServicesModalTable}
          isOpen={!!gameServicesModalTable}
          onClose={() => setGameServicesModalTable(null)}
          onSuccess={loadData}
        />
      )}

      <QrScannerModal
        isOpen={quickQrOpen}
        onClose={() => setQuickQrOpen(false)}
        onScanSuccess={handleGameScanned}
        title="اسکن QR کد بردگیم جهت شروع بازی روی میز"
      />

      {/* Table Picker for Scanned Game */}
      {tablePickerGame && (
        <div className="fixed inset-0 z-60 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-fadeIn">
          <div className="bg-white rounded-2xl shadow-2xl max-w-md w-full p-6 border border-slate-100">
            <div className="flex items-center justify-between pb-3 border-b border-slate-100 mb-4">
              <div className="flex items-center gap-2">
                <span className="text-2xl">🎲</span>
                <div>
                  <h3 className="font-extrabold text-sm text-slate-900">
                    بازی «{tablePickerGame.persian_name}» اسکن شد
                  </h3>
                  <p className="text-xs text-slate-500">لطفاً میز مورد نظر را برای شروع بازی انتخاب نمایید:</p>
                </div>
              </div>
              <button
                onClick={() => setTablePickerGame(null)}
                className="p-1.5 text-slate-400 hover:text-slate-700 rounded-lg"
              >
                ✕
              </button>
            </div>

            <div className="grid grid-cols-2 gap-3 max-h-60 overflow-y-auto p-1">
              {tables
                .filter((t) => t.status === 'Available')
                .map((t) => (
                  <button
                    key={t.id}
                    onClick={() => handleSelectTableForScannedGame(t)}
                    className="p-3.5 bg-slate-50 hover:bg-amber-50 hover:border-amber-400 border border-slate-200 rounded-xl text-right transition-all flex flex-col justify-between"
                  >
                    <div className="font-black text-sm text-slate-900">
                      میز شماره {toPersianDigits(t.table_number)}
                    </div>
                    <div className="text-[11px] text-slate-500 mt-1">
                      ظرفیت: {toPersianDigits(t.capacity)} نفر {t.notes ? `• ${t.notes}` : ''}
                    </div>
                  </button>
                ))}
            </div>

            <div className="mt-4 pt-3 border-t border-slate-100 flex justify-end">
              <button
                type="button"
                onClick={() => setTablePickerGame(null)}
                className="py-2 px-4 bg-slate-100 hover:bg-slate-200 text-slate-600 rounded-xl text-xs font-bold"
              >
                انصراف
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Checkout Modal */}
      {(checkoutSessionId !== null || checkoutTable !== null) && (
        <CheckoutModal
          sessionId={checkoutSessionId || (checkoutTable?.current_session_id || 0)}
          table={checkoutTable || undefined}
          tableId={checkoutTable?.id}
          isOpen={checkoutSessionId !== null || checkoutTable !== null}
          onClose={() => {
            setCheckoutSessionId(null);
            setCheckoutTable(null);
          }}
          onSuccess={async () => {
            setCheckoutSessionId(null);
            setCheckoutTable(null);
            await loadData();
          }}
        />
      )}

      {/* Transfer Table Modal Component */}
      {/* Pre-Invoice Thermal Printer Selection Dialog */}
      {preInvoicePrinterModal.isOpen && preInvoicePrinterModal.table && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs">
          <div className="bg-white rounded-2xl shadow-2xl max-w-md w-full p-5 border border-slate-200 space-y-4 text-xs">
            <div className="flex items-center justify-between pb-2 border-b border-slate-100">
              <h3 className="font-black text-sm text-slate-900">
                انتخاب چاپگر برای چاپ پیش‌فاکتور
              </h3>
              <button
                type="button"
                onClick={() => setPreInvoicePrinterModal({ isOpen: false, table: null, printers: [], printing: false })}
                className="p-1 text-slate-400 hover:text-slate-700"
              >
                ✕
              </button>
            </div>
            <p className="text-slate-600">
              چند چاپگر حرارتی فاکتور فعال است. چاپگر مورد نظر برای چاپ پیش‌فاکتور میز{' '}
              <strong>{toPersianDigits(preInvoicePrinterModal.table.table_number)}</strong> را انتخاب کنید:
            </p>
            <div className="space-y-2">
              {preInvoicePrinterModal.printers.map((pr: any) => (
                <button
                  key={pr.id}
                  type="button"
                  disabled={preInvoicePrinterModal.printing}
                  onClick={async () => {
                    const tbl = preInvoicePrinterModal.table!;
                    setPreInvoicePrinterModal((prev) => ({ ...prev, printing: true }));
                    await executeProvisionalPrint(tbl, pr.id);
                    setPreInvoicePrinterModal({ isOpen: false, table: null, printers: [], printing: false });
                  }}
                  className="w-full p-3 rounded-xl border border-slate-200 hover:border-amber-400 hover:bg-amber-50/60 flex items-center justify-between transition-all text-right"
                >
                  <div>
                    <div className="font-bold text-slate-900">{pr.name}</div>
                    <div className="text-[10px] text-slate-500 mt-0.5">
                      نوع اتصال: {pr.connection_type === 'os' ? `سیستم‌عامل (${pr.os_printer_name || ''})` : pr.connection_type === 'usb' ? 'USB' : `شبکه (${pr.ip_address || ''})`}
                    </div>
                  </div>
                  <span className="px-2 py-0.5 rounded-full bg-teal-100 text-emerald-800 text-[10px] font-bold">
                    آماده چاپ
                  </span>
                </button>
              ))}
            </div>
            <div className="flex justify-end pt-1">
              <button
                type="button"
                onClick={() => setPreInvoicePrinterModal({ isOpen: false, table: null, printers: [], printing: false })}
                className="px-4 py-1.5 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-xl font-bold"
              >
                انصراف
              </button>
            </div>
          </div>
        </div>
      )}

      {transferSourceTable && (
        <div className="fixed inset-0 z-60 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-fadeIn">
          <div className="bg-white rounded-2xl shadow-2xl max-w-md w-full p-6 border border-slate-100 text-xs space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-slate-100">
              <h3 className="font-extrabold text-sm text-slate-900 flex items-center gap-2">
                <span>🔄</span> انتقال نشست میز شماره {toPersianDigits(transferSourceTable.table_number)}
              </h3>
              <button
                type="button"
                onClick={() => setTransferSourceTable(null)}
                className="p-1 text-slate-400 hover:text-slate-700"
              >
                ✕
              </button>
            </div>

            <div className="bg-indigo-50/80 border border-purple-200/80 rounded-xl p-3 text-slate-700 space-y-1.5">
              {!normalCafeMode && (
                <div className="font-bold text-purple-950 flex items-center gap-1.5">
                  <span>🎲</span> بازی جاری: {transferSourceTable.current_boardgame_name || 'ثبت‌نشده'}
                </div>
              )}
              <div className="text-[11px] text-purple-900">
                {!normalCafeMode && (
                  <>
                    تعداد بازیکنان: <strong>{toPersianDigits(transferSourceTable.current_players || 0)} نفر</strong>
                    {' • '}
                  </>
                )}
                سفارشات باز: <strong>{toPersianDigits(transferSourceTable.unpaid_orders_count || 0)} قلم ({formatPrice(transferSourceTable.unpaid_orders_total || 0)})</strong>
              </div>
              <p className="text-[10px] text-slate-500 pt-1 border-t border-purple-200/50">
                {normalCafeMode
                  ? 'با انتقال میز، کلیه سفارشات کافه و صورت‌حساب باز به صورت یکپارچه به میز مقصد منتقل شده و میز فعلی به وضعیت «خالی و آماده» تغییر می‌یابد.'
                  : 'با انتقال میز، کلیه سوابق زمانی، بازیکنان، سفارشات کافه و صورت‌حساب باز به صورت یکپارچه به میز مقصد منتقل شده و میز فعلی به وضعیت «خالی و آماده» تغییر می‌یابد.'}
              </p>
            </div>

            {tables.filter((t) => t.status === 'Available' && t.id !== transferSourceTable.id).length === 0 ? (
              <div className="p-4 bg-rose-50 border border-rose-200 text-rose-800 rounded-xl text-center font-bold">
                ⚠️ در حال حاضر هیچ میز خالی و آماده‌ای برای انتقال وجود ندارد.
              </div>
            ) : (
              <form onSubmit={handleConfirmTransfer} className="space-y-3.5">
                <div>
                  <label className="block font-bold text-slate-700 mb-1.5">
                    انتخاب میز مقصد آماده:
                  </label>
                  <select
                    value={transferTargetId}
                    onChange={(e) => setTransferTargetId(Number(e.target.value))}
                    required
                    className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl text-xs font-bold text-slate-800"
                  >
                    {tables
                      .filter((t) => t.status === 'Available' && t.id !== transferSourceTable.id)
                      .map((t) => (
                        <option key={t.id} value={t.id}>
                          میز شماره {toPersianDigits(t.table_number)} (ظرفیت {toPersianDigits(t.capacity)} نفر)
                          {t.notes ? ` • ${t.notes}` : ''}
                        </option>
                      ))}
                  </select>
                </div>

                <label className="flex items-center gap-2 p-2.5 bg-amber-50/70 border border-amber-200 rounded-xl cursor-pointer">
                  <input
                    type="checkbox"
                    checked={transferNotifyKitchen}
                    onChange={(e) => setTransferNotifyKitchen(e.target.checked)}
                    className="w-4 h-4 rounded text-amber-800"
                  />
                  <span className="font-bold text-amber-950">اطلاع‌رسانی به آشپزخانه (ارسال فیش انتقال میز به چاپگرها)</span>
                </label>

                <div>
                  <label className="block font-bold text-slate-700 mb-1">
                    دلیل یا یادداشت انتقال (اختیاری):
                  </label>
                  <input
                    type="text"
                    placeholder="مثلاً: جابجایی به میز بزرگتر، درخواست مشتری، جابجایی سالن..."
                    value={transferNotes}
                    onChange={(e) => setTransferNotes(e.target.value)}
                    className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl text-xs"
                  />
                </div>

                <div className="flex gap-2 pt-2 border-t border-slate-100">
                  <button
                    type="button"
                    onClick={() => setTransferSourceTable(null)}
                    className="flex-1 py-2 font-bold text-slate-600 bg-slate-100 hover:bg-slate-200 rounded-xl"
                  >
                    انصراف
                  </button>
                  <button
                    type="submit"
                    disabled={submittingTransfer}
                    className="flex-1 py-2 font-bold text-white bg-indigo-700 hover:bg-indigo-800 rounded-xl shadow-2xs transition-all disabled:opacity-50"
                  >
                    {submittingTransfer ? 'در حال انتقال...' : 'تایید و انتقال میز'}
                  </button>
                </div>
              </form>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
