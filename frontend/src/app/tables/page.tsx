'use client';

import { confirmAction } from '@/components/ui/ConfirmDialog';

import { useState, useEffect } from 'react';
import dynamic from 'next/dynamic';
import { api } from '@/lib/api';
import { TableVisual, TableGroup } from '@/types';
import { toPersianDigits, formatPrice, formatDateTime, tableStatusLabels, useCurrencyMode, currencyLabel, toDisplay, toBase, formatNumber } from '@/lib/utils';
import { showToast } from '@/components/Toast';
import { canAccessManagement, getStoredUser } from '@/lib/auth';
import LiveTimer from '@/components/LiveTimer';
import { Boardgame } from '@/types';
import { useSettingsContext } from '@/lib/settingsContext';

// Loaded on first open instead of in the initial tables-page bundle.
const StartSessionModal = dynamic(() => import('@/components/StartSessionModal'), { ssr: false });
const ResumeGameModal = dynamic(() => import('@/components/ResumeGameModal'), { ssr: false });
const CheckoutModal = dynamic(() => import('@/components/CheckoutModal'), { ssr: false });
const TablePlayersModal = dynamic(() => import('@/components/TablePlayersModal'), { ssr: false });
const ChangeGameModal = dynamic(() => import('@/components/ChangeGameModal'), { ssr: false });
const QrScannerModal = dynamic(() => import('@/components/QrScannerModal'), { ssr: false });
const TableCafeOrdersModal = dynamic(() => import('@/components/TableCafeOrdersModal'), { ssr: false });
const TableGameServicesModal = dynamic(() => import('@/components/TableGameServicesModal'), { ssr: false });

export default function TablesPage() {
  useCurrencyMode();
  const settingsContext = useSettingsContext();
  const [tables, setTables] = useState<TableVisual[]>([]);
  const [tableGroups, setTableGroups] = useState<TableGroup[]>([]);
  const [activeGroupTab, setActiveGroupTab] = useState<number | 'ALL' | 'UNASSIGNED'>('ALL');
  const [manageTabsOpen, setManageTabsOpen] = useState(false);
  const [newTabName, setNewTabName] = useState('');
  const [savingTab, setSavingTab] = useState(false);
  const [loading, setLoading] = useState(true);
  const [statusFilter, setStatusFilter] = useState('ALL');

  // Add Table Modal
  const [isAddOpen, setIsAddOpen] = useState(false);
  const [newTableNum, setNewTableNum] = useState('');
  const [newTableName, setNewTableName] = useState('');
  const [newGroupId, setNewGroupId] = useState<number | ''>('');
  const [newCapacity, setNewCapacity] = useState('4');
  const [newNotes, setNewNotes] = useState('');
  const [newIsReal, setNewIsReal] = useState(true);

  // Edit Table Modal
  const [editingTable, setEditingTable] = useState<TableVisual | null>(null);
  const [editTableNum, setEditTableNum] = useState('');
  const [editTableName, setEditTableName] = useState('');
  const [editGroupId, setEditGroupId] = useState<number | ''>('');
  const [editCapacity, setEditCapacity] = useState('4');
  const [editNotes, setEditNotes] = useState('');
  const [editIsReal, setEditIsReal] = useState(true);
  const [savingEdit, setSavingEdit] = useState(false);

  // Modals for Table Actions
  const [startSessionTable, setStartSessionTable] = useState<TableVisual | null>(null);
  const [resumeGameTable, setResumeGameTable] = useState<TableVisual | null>(null);
  const [checkoutSessionId, setCheckoutSessionId] = useState<number | null>(null);
  const [checkoutTable, setCheckoutTable] = useState<TableVisual | null>(null);

  async function handleOccupyNonBoardgame(table: TableVisual) {
    try {
      await api.tables.occupyNonBoardgame(table.id);
      showToast(`میز شماره ${toPersianDigits(table.table_number)} به حالت غیر بردگیم تغییر یافت`, 'success');
      await loadTables();
    } catch (err: any) {
      showToast(err.message || 'خطا در اشغال میز', 'error');
    }
  }
  const [playersModalTable, setPlayersModalTable] = useState<TableVisual | null>(null);
  const [changeGameTable, setChangeGameTable] = useState<TableVisual | null>(null);
  const [cafeOrdersModalTable, setCafeOrdersModalTable] = useState<TableVisual | null>(null);
  const [gameServicesModalTable, setGameServicesModalTable] = useState<TableVisual | null>(null);
  const [newCustomRate, setNewCustomRate] = useState<string>('');
  const [editCustomRate, setEditCustomRate] = useState<string>('');

  // Table Hourly Rate Modal State
  const [rateModalTable, setRateModalTable] = useState<TableVisual | null>(null);
  const [tableRateInput, setTableRateInput] = useState<string>('');
  const [savingTableRate, setSavingTableRate] = useState(false);
  const [defaultHourlyRate, setDefaultHourlyRate] = useState<number>(80000);
  const [maxBillableHours, setMaxBillableHours] = useState<number | null>(null);

  // Transfer Table Modal State
  const [transferSourceTable, setTransferSourceTable] = useState<TableVisual | null>(null);
  const [transferTargetId, setTransferTargetId] = useState<number | ''>('');
  const [transferNotes, setTransferNotes] = useState('');
  const [submittingTransfer, setSubmittingTransfer] = useState(false);

  // Quick QR Scan for Game Start
  const [quickQrOpen, setQuickQrOpen] = useState(false);
  const [preselectedGameForStart, setPreselectedGameForStart] = useState<Boardgame | null>(null);
  const [tablePickerGame, setTablePickerGame] = useState<Boardgame | null>(null);

  function handleGameScanned(game: Boardgame) {
    const availableTables = tables.filter((t) => t.status === 'Available');
    if (availableTables.length === 0) {
      showToast(`بردگیم "${game.persian_name}" شناسایی شد اما در حال حاضر هیچ میز خالی و آماده‌ای وجود ندارد`, 'error');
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

  const currentUser = getStoredUser();
  const isMgmt = canAccessManagement(currentUser?.role);

  useEffect(() => {
    loadTables();
  }, []);

  async function loadTables() {
    setLoading(true);
    try {
      const [data, settingsData, groupsData] = await Promise.all([
        api.tables.getVisual(),
        (settingsContext?.getSettings() ?? Promise.resolve(null)).catch(() => null),
        api.tableGroups.list().catch(() => []),
      ]);
      setTables(data);
      setTableGroups(groupsData || []);
      if (settingsData) {
        setDefaultHourlyRate(settingsData.game_service_hourly_price_per_person || settingsData.hourly_rate_per_person || 80000);
        if (settingsData.max_billable_hours_per_person) {
          setMaxBillableHours(settingsData.max_billable_hours_per_person);
        } else if (settingsData.max_game_service_hours) {
          setMaxBillableHours(settingsData.max_game_service_hours);
        }
      }
    } catch {
      // Ignored
    } finally {
      setLoading(false);
    }
  }

  function openRateModal(t: TableVisual) {
    setRateModalTable(t);
    setTableRateInput(t.custom_hourly_rate !== null && t.custom_hourly_rate !== undefined && t.custom_hourly_rate >= 0 ? String(toDisplay(t.custom_hourly_rate)) : '');
  }

  async function handleSaveTableRate(e: React.FormEvent) {
    e.preventDefault();
    if (!rateModalTable) return;
    setSavingTableRate(true);
    try {
      const parsed = tableRateInput.trim() !== '' ? toBase(Number(tableRateInput)) : null;
      await api.tables.updateHourlyRate(rateModalTable.id, parsed);
      showToast(`نرخ بازی میز شماره ${toPersianDigits(rateModalTable.table_number)} با موفقیت بروزرسانی شد و محاسبات به روز گردید`, 'success');
      setRateModalTable(null);
      await loadTables();
    } catch (err: any) {
      showToast(err.message || 'خطا در بروزرسانی نرخ ساعتی میز', 'error');
    } finally {
      setSavingTableRate(false);
    }
  }

  function openTransferModal(table: TableVisual) {
    setTransferSourceTable(table);
    setTransferNotes('');
    const available = tables.filter((t) => t.status === 'Available' && t.id !== table.id);
    if (available.length > 0) {
      setTransferTargetId(available[0].id);
    } else {
      setTransferTargetId('');
    }
  }

  async function handleConfirmTransfer(e: React.FormEvent) {
    e.preventDefault();
    if (!transferSourceTable || !transferTargetId) {
      showToast('لطفاً میز مقصد آماده را انتخاب کنید', 'error');
      return;
    }

    setSubmittingTransfer(true);
    try {
      const res = await api.tables.transfer(transferSourceTable.id, Number(transferTargetId), transferNotes.trim() || undefined);
      showToast(res.message || 'نشست با موفقیت به میز مقصد منتقل شد', 'success');
      setTransferSourceTable(null);
      await loadTables();
    } catch (err: any) {
      showToast(err.message || 'خطا در انتقال میز', 'error');
    } finally {
      setSubmittingTransfer(false);
    }
  }

  async function handleCreateTab(e: React.FormEvent) {
    e.preventDefault();
    if (!newTabName.trim()) return;
    setSavingTab(true);
    try {
      await api.tableGroups.create({
        name: newTabName.trim(),
        display_order: tableGroups.length + 1,
      });
      showToast(`بخش / تب «${newTabName.trim()}» با موفقیت ایجاد شد`, 'success');
      setNewTabName('');
      const grps = await api.tableGroups.list();
      setTableGroups(grps || []);
    } catch (err: any) {
      showToast(err.message || 'خطا در ایجاد تب', 'error');
    } finally {
      setSavingTab(false);
    }
  }

  async function handleDeleteTab(grp: TableGroup) {
    const assignedCount = tables.filter((t) => t.group_id === grp.id).length;
    let msg = `آیا از حذف بخش / تب «${grp.name}» اطمینان دارید؟`;
    if (assignedCount > 0) {
      msg = `این بخش دارای ${assignedCount} میز است. با حذف آن، میزها پاک نمی‌شوند و به حالت «بدون دسته‌بندی» منتقل می‌گردند. آیا اطمینان دارید؟`;
    }
    if (!await confirmAction(msg)) return;
    try {
      await api.tableGroups.delete(grp.id);
      showToast(`بخش «${grp.name}» با موفقیت حذف شد`, 'success');
      if (activeGroupTab === grp.id) setActiveGroupTab('ALL');
      await loadTables();
    } catch (err: any) {
      showToast(err.message || 'خطا در حذف تب', 'error');
    }
  }

  async function handleMoveTab(index: number, direction: 'up' | 'down') {
    const targetIdx = direction === 'up' ? index - 1 : index + 1;
    if (targetIdx < 0 || targetIdx >= tableGroups.length) return;
    const items = [...tableGroups];
    const temp = items[index];
    items[index] = items[targetIdx];
    items[targetIdx] = temp;

    const reorderPayload = items.map((it, idx) => ({ id: it.id, display_order: idx + 1 }));
    try {
      const updated = await api.tableGroups.reorder(reorderPayload);
      setTableGroups(updated || []);
      showToast('ترتیب تب‌ها بروزرسانی شد', 'success');
    } catch (err: any) {
      showToast(err.message || 'خطا در تغییر ترتیب تب‌ها', 'error');
    }
  }

  async function handleBulkSetReal(groupId: number, isReal: boolean) {
    const groupTables = tables.filter((t) => t.group_id === groupId);
    if (groupTables.length === 0) {
      showToast('این تب هیچ میزی ندارد', 'info');
      return;
    }
    try {
      await Promise.all(groupTables.map((t) => api.tables.update(t.id, { is_real: isReal })));
      showToast(
        `همه میزهای این تب ${isReal ? 'واقعی' : 'غیرواقعی'} شدند`,
        'success'
      );
      await loadTables();
    } catch (err: any) {
      showToast(err.message || 'خطا در تغییر وضعیت واقعی بودن میزها', 'error');
    }
  }

  async function handleCreateTable(e: React.FormEvent) {
    e.preventDefault();
    if (!newTableNum) return;
    try {
      await api.tables.create({
        table_number: parseInt(newTableNum),
        name: newTableName.trim() || undefined,
        group_id: newGroupId !== '' ? Number(newGroupId) : undefined,
        capacity: parseInt(newCapacity),
        status: 'Available',
        custom_hourly_rate: newCustomRate.trim() !== '' ? toBase(Number(newCustomRate)) : undefined,
        notes: newNotes || undefined,
        is_real: newIsReal,
      });
      showToast(`میز ${newTableName.trim() ? newTableName.trim() + ' (شماره ' + newTableNum + ')' : 'شماره ' + newTableNum} با موفقیت ایجاد شد`, 'success');
      setIsAddOpen(false);
      setNewTableNum('');
      setNewTableName('');
      setNewGroupId('');
      setNewCapacity('4');
      setNewCustomRate('');
      setNewNotes('');
      setNewIsReal(true);
      loadTables();
    } catch (err: any) {
      showToast(err.message || 'خطا در ایجاد میز', 'error');
    }
  }

  function openEditModal(t: TableVisual) {
    setEditingTable(t);
    setEditTableNum(String(t.table_number));
    setEditTableName(t.name || '');
    setEditGroupId(t.group_id !== undefined && t.group_id !== null ? t.group_id : '');
    setEditCapacity(String(t.capacity));
    setEditCustomRate(t.custom_hourly_rate !== null && t.custom_hourly_rate !== undefined && t.custom_hourly_rate >= 0 ? String(toDisplay(t.custom_hourly_rate)) : '');
    setEditNotes(t.notes || '');
    setEditIsReal(t.is_real !== false);
  }

  async function handleSaveEdit(e: React.FormEvent) {
    e.preventDefault();
    if (!editingTable || !editTableNum) return;
    setSavingEdit(true);
    try {
      await api.tables.update(editingTable.id, {
        table_number: parseInt(editTableNum),
        name: editTableName.trim() || null,
        group_id: editGroupId !== '' ? Number(editGroupId) : null,
        capacity: parseInt(editCapacity),
        custom_hourly_rate: editCustomRate.trim() !== '' ? toBase(Number(editCustomRate)) : null,
        notes: editNotes || undefined,
        is_real: editIsReal,
      });
      showToast(`مشخصات میز ${editTableName.trim() || 'شماره ' + editTableNum} بروزرسانی شد`, 'success');
      setEditingTable(null);
      loadTables();
    } catch (err: any) {
      showToast(err.message || 'خطا در ویرایش میز', 'error');
    } finally {
      setSavingEdit(false);
    }
  }

  async function handleCancelSession(table: TableVisual) {
    const confirmMsg = table.current_session_id
      ? `آیا از لغو این نشست و بستن میز شماره ${toPersianDigits(table.table_number)} بدون تسویه حساب اطمینان دارید؟`
      : `آیا از آزادسازی میز شماره ${toPersianDigits(table.table_number)} و حذف سفارشات تسویه‌نشده آن اطمینان دارید؟`;
    if (!await confirmAction(confirmMsg)) return;

    try {
      if (table.current_session_id) {
        await api.sessions.cancel(table.current_session_id);
      } else {
        await api.tables.cancel(table.id);
      }
      showToast(`میز شماره ${table.table_number} بدون تسویه لغو و آزاد گردید`, "success");
      await loadTables();
    } catch (err: any) {
      showToast(err.message || "خطا در لغو میز", "error");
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
      await loadTables();
    } catch (err: any) {
      showToast(err.message || 'خطا در ادامه بازی', 'error');
    }
  }

  async function handleStopGame(table: TableVisual) {
    if (!await confirmAction(`آیا از توقف بازی روی میز شماره ${toPersianDigits(table.table_number)} اطمینان دارید؟ زمان بازی بازیکنان متوقف شده و بردگیم به قفسه بازمی‌گردد اما میز تا تسویه نهایی باز خواهد ماند.`)) {
      return;
    }
    try {
      await api.tables.stopGame(table.id);
      showToast('بازی روی میز متوقف شد و بردگیم به قفسه بازگشت. میز جهت تسویه باز ماند.', 'success');
      await loadTables();
    } catch (err: any) {
      showToast(err.message || 'خطا در توقف بازی', 'error');
    }
  }

  async function handleDeleteTable(tableId: number, tableNumber: number, isOccupied: boolean) {
    if (isOccupied) {
      showToast('نمی‌توان میزی که دارای بازی فعال است را حذف کرد. ابتدا بازی را تسویه کنید.', 'error');
      return;
    }
    if (!await confirmAction(`آیا از حذف میز شماره ${tableNumber} اطمینان دارید؟`)) return;
    try {
      await api.tables.delete(tableId);
      showToast(`میز شماره ${tableNumber} با موفقیت حذف شد`, 'info');
      loadTables();
    } catch (err: any) {
      showToast(err.message || 'خطا در حذف میز', 'error');
    }
  }

  async function handleStatusChange(tableId: number, newStatus: string) {
    try {
      await api.tables.update(tableId, { status: newStatus });
      showToast('وضعیت میز بروزرسانی شد', 'success');
      loadTables();
    } catch (err: any) {
      showToast(err.message || 'خطا در تغییر وضعیت میز', 'error');
    }
  }

  const filteredTables = tables.filter((t) => {
    if (statusFilter !== 'ALL' && t.status !== statusFilter) return false;
    if (activeGroupTab === 'ALL') return true;
    if (activeGroupTab === 'UNASSIGNED') return !t.group_id;
    return t.group_id === activeGroupTab;
  });

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
        <div>
          <h2 className="text-xl font-extrabold text-slate-800">مدیریت بصری میزهای کافه</h2>
          <p className="text-xs text-slate-500 mt-1">
            کنترل لحظه‌ای نشست‌های فعال، مدیریت و ورود بازیکنان، تغییر بردگیم، و تسویه بر مبنای حضور هر نفر
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => setQuickQrOpen(true)}
            className="py-2.5 px-4 bg-amber-500 hover:bg-amber-600 text-white rounded-xl text-xs font-bold transition-all shadow-xs flex items-center gap-2"
          >
            <span>📷</span> شروع بازی با اسکن QR
          </button>
          {isMgmt && (
            <button
              onClick={() => setIsAddOpen(true)}
              className="py-2.5 px-4 bg-amber-800 hover:bg-amber-900 text-white rounded-xl text-xs font-bold transition-all shadow-xs flex items-center gap-2"
            >
              <span>➕</span> افزودن میز جدید
            </button>
          )}
        </div>
      </div>

      {/* Table Groups / Custom Tabs Bar */}
      <div className="flex flex-wrap items-center justify-between gap-2 bg-white p-3.5 rounded-2xl border border-slate-200 shadow-xs">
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
            همه بخش‌ها ({toPersianDigits(tables.length)})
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

        {isMgmt && (
          <button
            type="button"
            onClick={() => setManageTabsOpen(true)}
            className="py-1.5 px-3 bg-amber-50 hover:bg-amber-100 text-amber-900 border border-amber-200 rounded-xl text-xs font-bold flex items-center gap-1.5"
          >
            <span>🏷️</span> مدیریت تب‌ها / بخش‌ها
          </button>
        )}
      </div>

      {/* Filter Tabs */}
      <div className="flex items-center gap-2 overflow-x-auto pb-2">
        {[
          { id: 'ALL', label: 'همه میزها' },
          { id: 'Available', label: 'خالی و آماده' },
          { id: 'Occupied', label: 'در حال بازی' },
          { id: 'Non-boardgame', label: 'غیر بردگیم' },
          { id: 'Reserved', label: 'رزرو شده' },
          { id: 'Cleaning', label: 'در حال نظافت' },
          { id: 'Out of service', label: 'خارج از سرویس' },
        ].map((f) => (
          <button
            key={f.id}
            onClick={() => setStatusFilter(f.id)}
            className={`px-4 py-2 rounded-xl text-xs font-bold shrink-0 transition-all ${
              statusFilter === f.id
                ? 'bg-amber-800 text-white shadow-xs'
                : 'bg-white border border-slate-200 text-slate-600 hover:bg-slate-50'
            }`}
          >
            {f.label}
          </button>
        ))}
      </div>

      {/* Tables Grid */}
      {loading ? (
        <div className="py-20 text-center text-slate-400 text-sm">در حال بارگذاری...</div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-5">
          {filteredTables.map((t) => {
            const statusCfg = tableStatusLabels[t.status] || tableStatusLabels.Available;
            const isOccupied = t.status === 'Occupied';
            const isNonBoardgame = t.status === 'Non-boardgame' || t.status === 'غیر بردگیم';
            const activeParticipants = t.participants?.filter((p) => p.is_active) || [];

            return (
              <div
                key={t.id}
                className={`rounded-2xl border bg-white p-5 shadow-xs flex flex-col justify-between transition-all ${
                  isOccupied
                    ? 'border-amber-400 ring-2 ring-amber-500/10'
                    : isNonBoardgame
                    ? 'border-purple-400 ring-2 ring-purple-500/10'
                    : 'border-slate-200 hover:border-slate-300'
                }`}
              >
                <div>
                  {/* Table Header */}
                  <div className="flex items-center justify-between mb-3 pb-3 border-b border-slate-100">
                    <div className="flex items-center gap-3">
                      <span className="w-10 h-10 rounded-xl bg-slate-900 text-white flex items-center justify-center font-black text-base shadow-xs">
                        {toPersianDigits(t.table_number)}
                      </span>
                      <div>
                        <div className="font-extrabold text-base text-slate-800 flex items-center gap-2 flex-wrap">
                          <span>{t.name ? `${t.name} (میز ${toPersianDigits(t.table_number)})` : `میز ${toPersianDigits(t.table_number)}`}</span>
                          {t.group_name && (
                            <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-slate-100 text-slate-600 border border-slate-200 font-normal">
                              {t.group_name}
                            </span>
                          )}
                          <span
                            className={`text-[10px] font-bold px-2 py-0.5 rounded-full border ${
                              t.is_real === false
                                ? 'bg-rose-50 text-rose-700 border-rose-200'
                                : 'bg-emerald-50 text-emerald-700 border-emerald-200'
                            }`}
                          >
                            {t.is_real === false ? 'غیرواقعی' : 'واقعی'}
                          </span>
                          {isMgmt && (
                            <div className="flex items-center gap-0.5">
                              <button
                                onClick={() => openEditModal(t)}
                                className="p-1 text-slate-400 hover:text-amber-800 rounded transition-colors text-xs"
                                title="ویرایش شماره میز و ظرفیت"
                              >
                                ✏️
                              </button>
                              <button
                                onClick={() => handleDeleteTable(t.id, t.table_number, isOccupied)}
                                className="p-1 text-slate-400 hover:text-rose-600 rounded transition-colors text-xs"
                                title="حذف میز"
                              >
                                🗑️
                              </button>
                            </div>
                          )}
                        </div>
                        <div className="text-[11px] text-slate-400">
                          ظرفیت {toPersianDigits(t.capacity)} نفر {t.notes ? `• ${t.notes}` : ''}
                        </div>
                        <div className="flex items-center gap-1.5 mt-1.5 flex-wrap">
                          <span className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-lg text-[10px] font-bold ${
                            t.custom_hourly_rate !== null && t.custom_hourly_rate !== undefined && t.custom_hourly_rate >= 0
                              ? 'bg-blue-50 text-blue-800 border border-blue-200'
                              : 'bg-slate-50 text-slate-600 border border-slate-200'
                          }`}>
                            <span>💰</span>
                            <span>
                              {t.custom_hourly_rate !== null && t.custom_hourly_rate !== undefined && t.custom_hourly_rate >= 0
                                ? `نرخ اختصاصی: ${formatPrice(t.custom_hourly_rate)}/ساعت`
                                : `نرخ عمومی: ${formatPrice(defaultHourlyRate)}/ساعت`}
                            </span>
                          </span>
                          {isMgmt && (
                            <button
                              type="button"
                              onClick={() => openRateModal(t)}
                              className="px-2 py-0.5 bg-amber-50 hover:bg-amber-100 text-amber-900 border border-amber-200 rounded-lg text-[10px] font-extrabold transition-all"
                              title="تغییر نرخ خدمات بردگیم برای این میز"
                            >
                              تغییر قیمت بازی
                            </button>
                          )}
                        </div>
                      </div>
                    </div>

                    {isOccupied ? (
                      <span className={`text-xs font-bold px-3 py-1 rounded-full ${statusCfg.bg} ${statusCfg.text} border border-amber-300`}>
                        {statusCfg.label}
                      </span>
                    ) : isNonBoardgame ? (
                      <span className="text-xs font-bold px-3 py-1 rounded-full bg-indigo-100 text-purple-900 border border-purple-300">
                        غیر بردگیم
                      </span>
                    ) : (
                      <select
                        value={t.status}
                        onChange={(e) => handleStatusChange(t.id, e.target.value)}
                        className={`text-xs font-bold px-2.5 py-1 rounded-lg border bg-white cursor-pointer ${statusCfg.text}`}
                      >
                        <option value="Available">خالی و آماده</option>
                        <option value="Reserved">رزرو شده</option>
                        <option value="Cleaning">نظافت</option>
                        <option value="Out of service">خارج از سرویس</option>
                      </select>
                    )}
                  </div>

                  {/* Active Game Session Card */}
                  {isOccupied && (
                    <div className="space-y-3.5 my-2">
                      {/* Current Game & Live Timer */}
                      <div className="p-3 bg-amber-50/80 rounded-xl border border-amber-200 text-xs space-y-2">
                        <div className="flex justify-between items-start gap-2">
                          <span className="text-slate-600 font-semibold flex items-center gap-1.5 shrink-0 mt-0.5">
                            <span>🎲</span> {t.game_segments && t.game_segments.filter(s => s.is_active).length > 1 ? 'بازی‌های جاری:' : 'بازی جاری:'}
                          </span>
                          <div className="flex flex-wrap items-center justify-end gap-1.5">
                            {t.game_segments && t.game_segments.filter(s => s.is_active).length > 0 ? (
                              t.game_segments.filter(s => s.is_active).map(seg => (
                                <span key={seg.id} className="inline-flex items-center gap-1 font-bold text-amber-950 text-[11px] bg-white px-2 py-0.5 rounded-lg border border-amber-300 shadow-2xs">
                                  <span>🎲</span> {seg.boardgame_name}
                                </span>
                              ))
                            ) : (
                              <span className="font-black text-amber-950 text-xs bg-white px-2 py-0.5 rounded-lg border border-amber-200">
                                {t.current_boardgame_name || 'نامشخص'}
                              </span>
                            )}
                          </div>
                        </div>

                        {t.is_game_stopped && (
                          <div className="p-2 bg-amber-100/80 border border-amber-300 rounded-lg text-amber-950 font-extrabold text-[11px] text-center flex items-center justify-center gap-1.5">
                            <span>⏹</span> بازی متوقف‌شده (بردگیم آزاد شد • در انتظار تسویه نهایی)
                          </div>
                        )}
                        <div className="flex justify-between items-center text-slate-600">
                          <span className="font-semibold">شروع میز:</span>
                          <span className="font-mono font-bold text-slate-800">
                            {t.session_start_time ? formatDateTime(t.session_start_time) : '-'}
                          </span>
                        </div>

                        <div className="pt-2 border-t border-amber-200/60 flex justify-between items-center">
                          <span className="text-amber-900 font-bold flex items-center gap-1">
                            <span className="animate-spin text-xs">⏱️</span> زمان گذشته میز:
                          </span>
                          <LiveTimer startTime={t.session_start_time || ''} className="text-amber-800 text-sm font-black" />
                        </div>

                        {t.unpaid_orders_count > 0 && (
                          <div className="pt-1 text-[11px] text-emerald-800 font-bold flex justify-between border-t border-amber-200/50">
                            <span>سفارشات باز کافه:</span>
                            <span>{formatPrice(t.unpaid_orders_total)}</span>
                          </div>
                        )}
                      </div>

                      {/* Active Players List (Requirement 28) */}
                      <div className="rounded-xl border border-slate-200 p-3 bg-slate-50/50 text-xs">
                        <div className="flex items-center justify-between font-bold text-slate-700 mb-2">
                          <span className="flex items-center gap-1">
                            <span>👥</span> بازیکنان میز ({toPersianDigits(activeParticipants.length)} نفر فعال):
                          </span>
                          <button
                            type="button"
                            onClick={() => setPlayersModalTable(t)}
                            className="text-amber-800 hover:underline text-[11px] font-extrabold"
                          >
                            مدیریت و ویرایش
                          </button>
                        </div>

                        <div className="space-y-1.5 max-h-36 overflow-y-auto">
                          {t.participants && t.participants.length > 0 ? (
                            t.participants.map((p) => {
                              const isActive = p.is_active;
                              return (
                                <div
                                  key={p.id}
                                  className={`p-2 rounded-lg flex items-center justify-between text-[11px] ${
                                    isActive
                                      ? 'bg-white border border-slate-200 font-medium'
                                      : 'bg-slate-100 text-slate-400'
                                  }`}
                                >
                                  <div className="flex items-center gap-2">
                                    <span className={`w-2 h-2 rounded-full ${isActive ? 'bg-teal-500' : 'bg-slate-400'}`} />
                                    <span className="font-bold text-slate-800">{p.name}</span>
                                    {p.customer_id && (
                                      <span className="text-[9px] bg-amber-100 text-amber-900 px-1.5 py-0.5 rounded-full font-bold">
                                        عضو
                                      </span>
                                    )}
                                  </div>
                                  <div className="flex items-center gap-2 font-mono text-[10px] text-slate-500">
                                    <span>
                                      ورود: {formatDateTime(p.join_time)}
                                    </span>
                                    {isActive ? (
                                      <span className="text-emerald-700 font-bold bg-teal-50 px-1 rounded">
                                        فعال
                                      </span>
                                    ) : (
                                      <span className="text-slate-500">
                                        خروج: {p.leave_time ? formatDateTime(p.leave_time) : ''}
                                      </span>
                                    )}
                                  </div>
                                </div>
                              );
                            })
                          ) : (
                            <div className="text-slate-400 text-center py-2 text-[11px]">بازیکنی ثبت نشده</div>
                          )}
                        </div>
                      </div>

                      {/* Game Segments History (Requirement 30) */}
                      {t.game_segments && t.game_segments.length > 0 && (
                        <div className="rounded-xl border border-slate-200 p-2.5 bg-slate-50 text-[11px]">
                          <div className="font-bold text-slate-700 mb-1.5 flex items-center gap-1">
                            <span>📜</span> تاریخچه بازی‌های میز:
                          </div>
                          <div className="space-y-1">
                            {t.game_segments.map((seg) => (
                              <div key={seg.id} className="flex justify-between items-center text-slate-600 bg-white px-2 py-1 rounded border border-slate-100">
                                <span className="font-bold">🎲 {seg.boardgame_name}</span>
                                <span className="font-mono text-[10px]">
                                  {formatDateTime(seg.start_time)}
                                  {' '}–{' '}
                                  {seg.end_time ? formatDateTime(seg.end_time) : 'اکنون'}
                                </span>
                              </div>
                            ))}
                          </div>
                        </div>
                      )}

                      {/* Touch-Friendly Action Buttons (Requirements 5, 9, 28, 36) */}
                      <div className="grid grid-cols-2 gap-2 pt-1">
                        <button
                          type="button"
                          onClick={() => setGameServicesModalTable(t)}
                          className="py-2 px-3 bg-white hover:bg-indigo-50 text-purple-900 border border-purple-300 rounded-xl text-xs font-bold transition-all flex items-center justify-center gap-1.5 shadow-2xs"
                          title="ثبت خدمات بازی، ورودی مافیا و ایونت‌ها"
                        >
                          <span>🎭</span> خدمات مافیا/ایونت ({toPersianDigits(t.game_services_count || 0)})
                        </button>
                        <button
                          type="button"
                          onClick={() => setCafeOrdersModalTable(t)}
                          className="py-2 px-3 bg-white hover:bg-teal-50 text-emerald-900 border border-emerald-300 rounded-xl text-xs font-bold transition-all flex items-center justify-center gap-1.5 shadow-2xs"
                          title="ویرایش و افزودن اقلام سفارش کافه برای این میز"
                        >
                          <span>☕</span> اقلام کافه ({toPersianDigits(t.unpaid_orders_count)})
                        </button>

                        {!t.is_game_stopped ? (
                          <button
                            type="button"
                            onClick={() => handleStopGame(t)}
                            className="py-2 px-3 bg-white hover:bg-rose-50 text-rose-900 border border-rose-300 rounded-xl text-xs font-bold transition-all flex items-center justify-center gap-1.5 shadow-2xs"
                            title="توقف بازی بازیکنان و آزادسازی بردگیم"
                          >
                            <span>⏹</span> توقف بازی
                          </button>
                        ) : (
                          <button
                            type="button"
                            onClick={() => setResumeGameTable(t)}
                            className="py-2 px-3 bg-teal-50 hover:bg-teal-100 text-emerald-900 border border-emerald-300 rounded-xl text-xs font-bold transition-all flex items-center justify-center gap-1.5 shadow-2xs"
                            title="ادامه بازی روی میز و از سرگیری تایمر"
                          >
                            <span>▶️</span> ادامه بازی
                          </button>
                        )}

                        <button
                          type="button"
                          onClick={() => setPlayersModalTable(t)}
                          className="py-2 px-3 bg-white hover:bg-amber-50 text-amber-900 border border-amber-300 rounded-xl text-xs font-bold transition-all flex items-center justify-center gap-1.5 shadow-2xs"
                        >
                          <span>➕</span> افزودن بازیکن
                        </button>
                        <button
                          type="button"
                          onClick={() => setChangeGameTable(t)}
                          className="py-2 px-3 bg-white hover:bg-blue-50 text-blue-900 border border-blue-300 rounded-xl text-xs font-bold transition-all flex items-center justify-center gap-1.5 shadow-2xs"
                          title="تغییر بازی یا افزودن بازی همزمان دیگر به میز"
                        >
                          <span>🎲</span> تغییر / افزودن بازی
                        </button>
                        <button
                          type="button"
                          onClick={() => openRateModal(t)}
                          className="col-span-2 py-2 px-3 bg-amber-50/70 hover:bg-amber-100 text-amber-900 border border-amber-300 rounded-xl text-xs font-bold transition-all flex items-center justify-center gap-1.5 shadow-2xs"
                          title="تغییر قیمت خدمات بازی برای این میز و به‌روزرسانی آنی محاسبات"
                        >
                          <span>💰</span> تغییر قیمت بازی میز ({t.custom_hourly_rate !== null && t.custom_hourly_rate !== undefined && t.custom_hourly_rate >= 0 ? `${formatPrice(t.custom_hourly_rate)}/ساعت` : `پیش‌فرض: ${formatPrice(defaultHourlyRate)}/ساعت`})
                        </button>
                        <button
                          type="button"
                          onClick={() => openTransferModal(t)}
                          className="col-span-2 py-2 px-3 bg-white hover:bg-indigo-50 text-purple-900 border border-purple-300 rounded-xl text-xs font-bold transition-all flex items-center justify-center gap-1.5 shadow-2xs"
                          title="انتقال تمام اطلاعات جاری نشست به یک میز آماده دیگر"
                        >
                          <span>🔄</span> انتقال میز به میز آماده دیگر
                        </button>
                        <button
                          type="button"
                          onClick={() => setPlayersModalTable(t)}
                          className="col-span-2 py-2 px-3 bg-white hover:bg-slate-100 text-slate-700 border border-slate-300 rounded-xl text-xs font-bold transition-all flex items-center justify-center gap-1.5 shadow-2xs"
                        >
                          <span>👥</span> مدیریت بازیکنان و ویرایش زمان‌ها
                        </button>
                      </div>
                    </div>
                  )}
                </div>

                  {/* Non-boardgame Cafe Session Card */}
                  {isNonBoardgame && (
                    <div className="space-y-3.5 my-2">
                      <div className="p-3 bg-indigo-50/80 rounded-xl border border-purple-200 text-xs space-y-2">
                        <div className="flex justify-between items-center">
                          <span className="text-slate-600 font-semibold flex items-center gap-1.5">
                            <span>☕</span> وضعیت میز:
                          </span>
                          <span className="font-black text-purple-950 text-xs bg-white px-2 py-0.5 rounded-lg border border-purple-200">
                            سرویس کافه (بدون بردگیم)
                          </span>
                        </div>
                        <div className="flex justify-between items-center text-[11px] text-purple-900 pt-1 border-t border-purple-200/60">
                          <span>اقلام سفارش کافه:</span>
                          <span className="font-extrabold">
                            {toPersianDigits(t.unpaid_orders_count || 0)} قلم ({formatPrice(t.unpaid_orders_total || 0)})
                          </span>
                        </div>
                      </div>

                      <div className="grid grid-cols-2 gap-2 pt-1">
                        <button
                          type="button"
                          onClick={() => setCafeOrdersModalTable(t)}
                          className="py-2 px-3 bg-white hover:bg-teal-50 text-emerald-900 border border-emerald-300 rounded-xl text-xs font-bold transition-all flex items-center justify-center gap-1.5 shadow-2xs"
                          title="ویرایش و افزودن اقلام سفارش کافه برای این میز"
                        >
                          <span>☕</span> اقلام کافه ({toPersianDigits(t.unpaid_orders_count || 0)})
                        </button>
                        <button
                          type="button"
                          onClick={() => setStartSessionTable(t)}
                          className="py-2 px-3 bg-teal-600 hover:bg-teal-700 text-white rounded-xl text-xs font-bold transition-all flex items-center justify-center gap-1.5 shadow-2xs"
                          title="تبدیل میز به بردگیم و شروع بازی"
                        >
                          <span>▶</span> شروع بازی
                        </button>
                        <button
                          type="button"
                          onClick={() => openTransferModal(t)}
                          className="col-span-2 py-2 px-3 bg-white hover:bg-indigo-50 text-purple-900 border border-purple-300 rounded-xl text-xs font-bold transition-all flex items-center justify-center gap-1.5 shadow-2xs"
                          title="انتقال تمام اطلاعات جاری این میز به یک میز آماده دیگر"
                        >
                          <span>🔄</span> انتقال میز به میز آماده دیگر
                        </button>
                      </div>
                    </div>
                  )}

                {/* Primary Action Button (Start / Checkout Table) */}
                <div className="mt-4 pt-3 border-t border-slate-100">
                  {t.status === 'Available' ? (
                    <div className="flex gap-2">
                      <button
                        onClick={() => setStartSessionTable(t)}
                        className="flex-1 py-3 px-3 bg-teal-600 hover:bg-teal-700 text-white rounded-xl text-xs font-extrabold shadow-xs transition-all flex items-center justify-center gap-1.5"
                      >
                        <span>▶</span> شروع بازی جدید
                      </button>
                      <button
                        type="button"
                        onClick={() => handleOccupyNonBoardgame(t)}
                        className="py-3 px-3 bg-indigo-600 hover:bg-indigo-700 text-white rounded-xl text-xs font-extrabold shadow-xs transition-all flex items-center justify-center gap-1.5"
                        title="اشغال میز برای سرویس کافه بدون بردگیم"
                      >
                        <span>🪑</span> اشغال میز
                      </button>
                    </div>
                  ) : isNonBoardgame ? (
                    <div className="flex gap-2">
                      <button
                        onClick={() => {
                          setCheckoutTable(t);
                          setCheckoutSessionId(t.current_session_id || -t.id);
                        }}
                        className="flex-1 py-3 px-4 bg-indigo-600 hover:bg-indigo-700 text-white rounded-xl text-xs font-extrabold shadow-xs transition-all flex items-center justify-center gap-2"
                      >
                        <span>🧾</span> تسویه فاکتور کافه
                      </button>
                      <button
                        type="button"
                        onClick={() => handleCancelSession(t)}
                        className="py-3 px-3 bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-300 rounded-xl text-xs font-bold transition-all flex items-center justify-center gap-1 shadow-2xs"
                        title="آزادسازی میز و حذف سفارشات تسویه‌نشده"
                      >
                        <span>❌</span> لغو میز
                      </button>
                    </div>
                  ) : isOccupied ? (
                    <div className="flex gap-2">
                      <button
                        onClick={() => {
                          setCheckoutTable(t);
                          setCheckoutSessionId(t.current_session_id);
                        }}
                        className="flex-1 py-3 px-4 bg-rose-600 hover:bg-rose-700 text-white rounded-xl text-xs font-extrabold shadow-xs transition-all flex items-center justify-center gap-2"
                      >
                        <span>🧾</span> پایان میز و صدور فاکتور
                      </button>
                      <button
                        type="button"
                        onClick={() => handleCancelSession(t)}
                        className="py-3 px-3 bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-300 rounded-xl text-xs font-bold transition-all flex items-center justify-center gap-1 shadow-2xs"
                        title="بستن و لغو میز بدون تسویه"
                      >
                        <span>❌</span> لغو میز
                      </button>
                    </div>
                  ) : (
                    <button
                      onClick={() => handleStatusChange(t.id, 'Available')}
                      className="w-full py-2.5 px-3 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-xl text-xs font-bold transition-all"
                    >
                      آماده‌سازی برای بازی
                    </button>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Add Table Modal */}
      {isAddOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs">
          <div className="bg-white rounded-2xl shadow-xl max-w-sm w-full p-6 border border-slate-100">
            <h3 className="font-extrabold text-base text-slate-800 mb-4">افزودن میز جدید</h3>
            <form onSubmit={handleCreateTable} className="space-y-4">
              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1">شماره میز:</label>
                <input
                  type="number"
                  min="1"
                  required
                  value={newTableNum}
                  onChange={(e) => setNewTableNum(e.target.value)}
                  placeholder="مثلاً: 11"
                  className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-xl"
                />
              </div>
              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1">نام نمایشی میز (اختیاری):</label>
                <input
                  type="text"
                  placeholder="مثلاً: میز شاه‌نشین، VIP، کنار پنجره"
                  value={newTableName}
                  onChange={(e) => setNewTableName(e.target.value)}
                  className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-xl"
                />
              </div>
              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1">بخش / تب میز:</label>
                <select
                  value={newGroupId}
                  onChange={(e) => setNewGroupId(e.target.value ? Number(e.target.value) : '')}
                  className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-xl font-medium"
                >
                  <option value="">بدون دسته‌بندی</option>
                  {tableGroups.map((g) => (
                    <option key={g.id} value={g.id}>{g.name}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1">ظرفیت پیش‌فرض (نفر):</label>
                <input
                  type="number"
                  min="1"
                  max="20"
                  required
                  value={newCapacity}
                  onChange={(e) => setNewCapacity(e.target.value)}
                  className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-xl"
                />
              </div>
              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1">نرخ ساعتی اختصاصی بازی ({currencyLabel()} به ازای هر نفر - اختیاری):</label>
                <input
                  type="number"
                  min="0"
                  step="5000"
                  placeholder={`پیش‌فرض سامانه: ${formatPrice(defaultHourlyRate)}`}
                  value={newCustomRate}
                  onChange={(e) => setNewCustomRate(e.target.value)}
                  className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-xl"
                />
                <span className="text-[10px] text-slate-400 mt-0.5 block">خالی = استفاده از نرخ پیش‌فرض سامانه ({formatPrice(defaultHourlyRate)})</span>
              </div>
              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1">یادداشت و موقعیت میز (اختیاری):</label>
                <input
                  type="text"
                  placeholder="مثلاً: کنار پنجره، بخش VIP"
                  value={newNotes}
                  onChange={(e) => setNewNotes(e.target.value)}
                  className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-xl"
                />
              </div>
              <label className="flex items-start gap-2 p-2.5 bg-slate-50 border border-slate-200 rounded-xl cursor-pointer">
                <input
                  type="checkbox"
                  checked={newIsReal}
                  onChange={(e) => setNewIsReal(e.target.checked)}
                  className="mt-0.5"
                />
                <span>
                  <span className="block text-xs font-bold text-slate-700">میز واقعی در سالن</span>
                  <span className="block text-[10px] text-slate-400 mt-0.5">
                    میزهای غیرواقعی در آمار داشبورد و گزارش میزها شمرده نمی‌شوند.
                  </span>
                </span>
              </label>
              <div className="flex gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setIsAddOpen(false)}
                  className="flex-1 py-2 text-xs font-bold text-slate-600 bg-slate-100 rounded-xl"
                >
                  انصراف
                </button>
                <button
                  type="submit"
                  className="flex-1 py-2 text-xs font-bold text-white bg-amber-800 rounded-xl hover:bg-amber-900"
                >
                  افزودن میز
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Edit Table Modal */}
      {editingTable && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs">
          <div className="bg-white rounded-2xl shadow-xl max-w-sm w-full p-6 border border-slate-100">
            <h3 className="font-extrabold text-base text-slate-800 mb-1">ویرایش مشخصات میز</h3>
            <p className="text-xs text-slate-500 mb-4">میز فعلی: شماره {toPersianDigits(editingTable.table_number)}</p>

            <form onSubmit={handleSaveEdit} className="space-y-4">
              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1">شماره میز جدید:</label>
                <input
                  type="number"
                  min="1"
                  required
                  value={editTableNum}
                  onChange={(e) => setEditTableNum(e.target.value)}
                  className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-xl"
                />
              </div>
              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1">نام نمایشی میز (اختیاری):</label>
                <input
                  type="text"
                  placeholder="مثلاً: میز شاه‌نشین، VIP"
                  value={editTableName}
                  onChange={(e) => setEditTableName(e.target.value)}
                  className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-xl"
                />
              </div>
              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1">بخش / تب میز:</label>
                <select
                  value={editGroupId}
                  onChange={(e) => setEditGroupId(e.target.value ? Number(e.target.value) : '')}
                  className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-xl font-medium"
                >
                  <option value="">بدون دسته‌بندی</option>
                  {tableGroups.map((g) => (
                    <option key={g.id} value={g.id}>{g.name}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1">ظرفیت میز (نفر):</label>
                <input
                  type="number"
                  min="1"
                  max="20"
                  required
                  value={editCapacity}
                  onChange={(e) => setEditCapacity(e.target.value)}
                  className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-xl"
                />
              </div>
              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1">نرخ ساعتی اختصاصی بازی ({currencyLabel()} به ازای هر نفر - اختیاری):</label>
                <input
                  type="number"
                  min="0"
                  step="5000"
                  placeholder={`پیش‌فرض سامانه: ${formatPrice(defaultHourlyRate)}`}
                  value={editCustomRate}
                  onChange={(e) => setEditCustomRate(e.target.value)}
                  className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-xl"
                />
                <span className="text-[10px] text-slate-400 mt-0.5 block">در صورت تغییر نرخ، محاسبات بازیکنان فعال این میز فوراً به‌روزرسانی می‌شود.</span>
              </div>
              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1">یادداشت و موقعیت:</label>
                <input
                  type="text"
                  placeholder="توضیحات موقعیت میز"
                  value={editNotes}
                  onChange={(e) => setEditNotes(e.target.value)}
                  className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-xl"
                />
              </div>
              <label className="flex items-start gap-2 p-2.5 bg-slate-50 border border-slate-200 rounded-xl cursor-pointer">
                <input
                  type="checkbox"
                  checked={editIsReal}
                  onChange={(e) => setEditIsReal(e.target.checked)}
                  className="mt-0.5"
                />
                <span>
                  <span className="block text-xs font-bold text-slate-700">میز واقعی در سالن</span>
                  <span className="block text-[10px] text-slate-400 mt-0.5">
                    میزهای غیرواقعی در آمار داشبورد و گزارش میزها شمرده نمی‌شوند.
                  </span>
                </span>
              </label>

              <div className="flex gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setEditingTable(null)}
                  className="flex-1 py-2 text-xs font-bold text-slate-600 bg-slate-100 rounded-xl"
                >
                  انصراف
                </button>
                <button
                  type="submit"
                  disabled={savingEdit}
                  className="flex-1 py-2 text-xs font-bold text-white bg-amber-800 rounded-xl hover:bg-amber-900 disabled:opacity-50"
                >
                  {savingEdit ? 'در حال ثبت...' : 'ذخیره تغییرات'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Start Session Modal */}
      {startSessionTable && (
        <StartSessionModal
          table={startSessionTable}
          isOpen={!!startSessionTable}
          onClose={() => {
            setStartSessionTable(null);
            setPreselectedGameForStart(null);
          }}
          onSuccess={loadTables}
          preselectedGame={preselectedGameForStart}
        />
      )}

      {/* Resume Game Modal */}
      {resumeGameTable && (
        <ResumeGameModal
          table={resumeGameTable}
          isOpen={!!resumeGameTable}
          onClose={() => setResumeGameTable(null)}
          onSuccess={loadTables}
        />
      )}

      {/* Table Cafe Orders Modal (Requirement 9) */}
      {cafeOrdersModalTable && (
        <TableCafeOrdersModal
          table={cafeOrdersModalTable}
          isOpen={!!cafeOrdersModalTable}
          onClose={() => setCafeOrdersModalTable(null)}
          onSuccess={loadTables}
        />
      )}

      {/* Table Game Services Modal */}
      {gameServicesModalTable && (
        <TableGameServicesModal
          table={gameServicesModalTable}
          isOpen={!!gameServicesModalTable}
          onClose={() => setGameServicesModalTable(null)}
          onSuccess={loadTables}
        />
      )}

      {/* Global Quick QR Scanner Modal */}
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
                  <p className="text-xs text-slate-500">لطفاً میز خالی مورد نظر را برای شروع بازی انتخاب کنید:</p>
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
      {(checkoutSessionId || checkoutTable) && (
        <CheckoutModal
          sessionId={checkoutSessionId || undefined}
          tableId={checkoutTable?.id}
          table={checkoutTable || undefined}
          isOpen={!!(checkoutSessionId || checkoutTable)}
          onClose={() => {
            setCheckoutSessionId(null);
            setCheckoutTable(null);
          }}
          onSuccess={() => {
            setCheckoutSessionId(null);
            setCheckoutTable(null);
            loadTables();
          }}
        />
      )}

      {/* Table Players Modal */}
      {playersModalTable && (
        <TablePlayersModal
          table={playersModalTable}
          isOpen={!!playersModalTable}
          onClose={() => setPlayersModalTable(null)}
          onSuccess={loadTables}
        />
      )}

      {/* Change Table Rate Modal */}
      {rateModalTable && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs">
          <div className="bg-white rounded-2xl shadow-xl max-w-md w-full p-6 border border-slate-100 space-y-4">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <div className="flex items-center gap-2.5">
                <span className="w-10 h-10 rounded-xl bg-amber-500/10 text-amber-900 flex items-center justify-center font-black text-lg">
                  💰
                </span>
                <div>
                  <h3 className="font-extrabold text-base text-slate-900">
                    تغییر قیمت بازی میز {toPersianDigits(rateModalTable.table_number)}
                  </h3>
                  <p className="text-xs text-slate-400">
                    تنظیم قیمت خدمات بردگیم در هر ساعت به ازای هر نفر
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setRateModalTable(null)}
                className="text-slate-400 hover:text-slate-600 text-lg font-bold p-1"
              >
                ✕
              </button>
            </div>

            <form onSubmit={handleSaveTableRate} className="space-y-4">
              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1">
                  نرخ هر ساعت بازی برای هر نفر ({currencyLabel()}):
                </label>
                <div className="flex items-center gap-2">
                  <input
                    type="number"
                    step="5000"
                    min="0"
                    placeholder={`نرخ پیش‌فرض سامانه (${formatPrice(defaultHourlyRate)})`}
                    value={tableRateInput}
                    onChange={(e) => setTableRateInput(e.target.value)}
                    className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-xl font-mono font-bold text-slate-900 text-left"
                  />
                  <span className="text-xs text-slate-500 font-bold shrink-0">{currencyLabel()}</span>
                </div>
              </div>

              {/* Quick Preset Buttons */}
              <div className="space-y-1.5">
                <div className="text-[11px] font-bold text-slate-500">گزینه‌های آماده:</div>
                <div className="flex flex-wrap gap-1.5 text-xs">
                  <button
                    type="button"
                    onClick={() => setTableRateInput('')}
                    className="px-2.5 py-1 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700 font-bold transition-colors text-[11px]"
                  >
                    🔄 پیش‌فرض ({formatPrice(defaultHourlyRate)})
                  </button>
                  <button
                    type="button"
                    onClick={() => setTableRateInput(String(toDisplay(80000)))}
                    className="px-2.5 py-1 rounded-lg bg-amber-50 hover:bg-amber-100 text-amber-900 border border-amber-200 font-bold transition-colors text-[11px]"
                  >
                    {formatNumber(80000)}
                  </button>
                  <button
                    type="button"
                    onClick={() => setTableRateInput(String(toDisplay(100000)))}
                    className="px-2.5 py-1 rounded-lg bg-amber-50 hover:bg-amber-100 text-amber-900 border border-amber-200 font-bold transition-colors text-[11px]"
                  >
                    {formatNumber(100000)}
                  </button>
                  <button
                    type="button"
                    onClick={() => setTableRateInput(String(toDisplay(120000)))}
                    className="px-2.5 py-1 rounded-lg bg-amber-50 hover:bg-amber-100 text-amber-900 border border-amber-200 font-bold transition-colors text-[11px]"
                  >
                    {formatNumber(120000)}
                  </button>
                  <button
                    type="button"
                    onClick={() => setTableRateInput('0')}
                    className="px-2.5 py-1 rounded-lg bg-rose-50 hover:bg-rose-100 text-rose-800 border border-rose-200 font-bold transition-colors text-[11px]"
                  >
                    رایگان (۰)
                  </button>
                </div>
              </div>

              <div className="p-3 bg-amber-50/70 rounded-xl border border-amber-200 text-[11px] text-amber-950 space-y-1.5 leading-relaxed">
                <div className="font-extrabold text-amber-900 flex items-center gap-1">
                  <span>⚡</span> به‌روزرسانی آنی محاسبات:
                </div>
                <div>
                  در صورت تغییر نرخ این میز، هزینه زمان بازی بازیکنان فعال بلافاصله بر مبنای نرخ جدید محاسبه و به‌روزرسانی می‌شود و در پیش‌نمایش و تسویه فاکتور اعمال خواهد شد.
                </div>
                {maxBillableHours !== null && maxBillableHours > 0 && (
                  <div className="text-blue-800 font-bold pt-1 border-t border-amber-200/60">
                    سقف سراسری محاسبه بازی در تنظیمات: حداکثر {toPersianDigits(maxBillableHours)} ساعت برای هر نفر محاسبه می‌شود.
                  </div>
                )}
              </div>

              <div className="flex gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setRateModalTable(null)}
                  className="flex-1 py-2.5 text-xs font-bold text-slate-600 bg-slate-100 rounded-xl hover:bg-slate-200 transition-colors"
                >
                  انصراف
                </button>
                <button
                  type="submit"
                  disabled={savingTableRate}
                  className="flex-1 py-2.5 text-xs font-bold text-white bg-amber-800 rounded-xl hover:bg-amber-900 transition-colors disabled:opacity-50"
                >
                  {savingTableRate ? 'در حال ثبت...' : 'ثبت و به‌روزرسانی محاسبات'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Change Game Modal */}
      {changeGameTable && (
        <ChangeGameModal
          table={changeGameTable}
          isOpen={!!changeGameTable}
          onClose={() => setChangeGameTable(null)}
          onSuccess={loadTables}
        />
      )}

      {/* Transfer Table Modal Component */}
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
              <div className="font-bold text-purple-950 flex items-center gap-1.5">
                <span>🎲</span> بازی جاری: {transferSourceTable.current_boardgame_name || 'ثبت‌نشده'}
              </div>
              <div className="text-[11px] text-purple-900">
                تعداد بازیکنان: <strong>{toPersianDigits(transferSourceTable.current_players || 0)} نفر</strong>
                {' • '}
                سفارشات باز: <strong>{toPersianDigits(transferSourceTable.unpaid_orders_count || 0)} قلم ({formatPrice(transferSourceTable.unpaid_orders_total || 0)})</strong>
              </div>
              <p className="text-[10px] text-slate-500 pt-1 border-t border-purple-200/50">
                با انتقال میز، کلیه سوابق زمانی، بازیکنان، سفارشات کافه و صورت‌حساب باز به صورت یکپارچه به میز مقصد منتقل شده و میز فعلی به وضعیت «خالی و آماده» تغییر می‌یابد.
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

      {/* Manage Table Groups / Tabs Modal */}
      {manageTabsOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-fadeIn">
          <div className="bg-white rounded-2xl shadow-2xl max-w-lg w-full p-6 border border-slate-100 text-xs space-y-4 max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between pb-3 border-b border-slate-100">
              <h3 className="font-extrabold text-sm text-slate-900 flex items-center gap-2">
                <span>🏷️</span>
                <span>مدیریت تب‌ها و بخش‌های میزها (Table Groups)</span>
              </h3>
              <button
                type="button"
                onClick={() => setManageTabsOpen(false)}
                className="p-1 text-slate-400 hover:text-slate-700"
              >
                ✕
              </button>
            </div>

            {/* Create new tab form */}
            <form onSubmit={handleCreateTab} className="flex gap-2">
              <input
                type="text"
                required
                placeholder="نام بخش جدید (مثلاً: طبقه بالا، فضای باز، سالن اصلی...)"
                value={newTabName}
                onChange={(e) => setNewTabName(e.target.value)}
                className="flex-1 px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
              />
              <button
                type="submit"
                disabled={savingTab || !newTabName.trim()}
                className="py-2 px-4 bg-amber-800 hover:bg-amber-900 text-white rounded-xl font-bold shadow-xs transition-all disabled:opacity-50 shrink-0"
              >
                {savingTab ? 'در حال ایجاد...' : '+ ایجاد تب'}
              </button>
            </form>

            {/* List of tabs */}
            <div className="space-y-2 pt-2">
              <div className="text-[11px] font-bold text-slate-500">تب‌های تعریف‌شده:</div>
              {tableGroups.length === 0 ? (
                <div className="p-4 bg-slate-50 border border-dashed border-slate-200 rounded-xl text-center text-slate-400">
                  هنوز هیچ بخشی تعریف نشده است. می‌توانید با افزودن بخش، میزها را دسته‌بندی فرمایید.
                </div>
              ) : (
                <div className="space-y-2">
                  {tableGroups.map((grp, idx) => {
                    const assignedCount = tables.filter((t) => t.group_id === grp.id).length;
                    const realCount = tables.filter((t) => t.group_id === grp.id && t.is_real !== false).length;
                    return (
                      <div
                        key={grp.id}
                        className="flex flex-wrap items-center justify-between gap-2 p-3 bg-slate-50 rounded-xl border border-slate-200"
                      >
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-slate-400 font-bold">{toPersianDigits(idx + 1)}.</span>
                          <span className="font-black text-slate-900 text-xs">{grp.name}</span>
                          <span className="text-[10px] text-slate-500 bg-white px-2 py-0.5 rounded border border-slate-200">
                            {toPersianDigits(assignedCount)} میز
                          </span>
                          <span className="text-[10px] text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded border border-emerald-200">
                            {toPersianDigits(realCount)} واقعی
                          </span>
                        </div>

                        <div className="flex items-center gap-1.5 flex-wrap">
                          <button
                            type="button"
                            onClick={() => handleBulkSetReal(grp.id, true)}
                            className="py-1 px-2 bg-emerald-50 hover:bg-emerald-100 text-emerald-700 rounded-lg text-[11px] font-bold"
                            title="علامت‌گذاری همه میزهای این تب به‌عنوان واقعی"
                          >
                            همه واقعی
                          </button>
                          <button
                            type="button"
                            onClick={() => handleBulkSetReal(grp.id, false)}
                            className="py-1 px-2 bg-rose-50 hover:bg-rose-100 text-rose-700 rounded-lg text-[11px] font-bold"
                            title="علامت‌گذاری همه میزهای این تب به‌عنوان غیرواقعی"
                          >
                            همه غیرواقعی
                          </button>
                          <button
                            type="button"
                            disabled={idx === 0}
                            onClick={() => handleMoveTab(idx, 'up')}
                            className="p-1 text-slate-500 hover:text-slate-800 disabled:opacity-30"
                            title="انتقال به بالا"
                          >
                            ▲
                          </button>
                          <button
                            type="button"
                            disabled={idx === tableGroups.length - 1}
                            onClick={() => handleMoveTab(idx, 'down')}
                            className="p-1 text-slate-500 hover:text-slate-800 disabled:opacity-30"
                            title="انتقال به پایین"
                          >
                            ▼
                          </button>
                          <button
                            type="button"
                            onClick={() => handleDeleteTab(grp)}
                            className="py-1 px-2.5 bg-rose-50 hover:bg-rose-100 text-rose-700 rounded-lg text-[11px] font-bold"
                          >
                            حذف تب
                          </button>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>

            <div className="pt-3 border-t border-slate-100 flex justify-end">
              <button
                type="button"
                onClick={() => setManageTabsOpen(false)}
                className="py-2 px-5 bg-slate-100 hover:bg-slate-200 text-slate-700 font-bold rounded-xl"
              >
                بستن
              </button>
            </div>
          </div>
        </div>
      )}

    </div>
  );
}
