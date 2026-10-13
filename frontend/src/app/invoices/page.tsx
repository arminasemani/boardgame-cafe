'use client';

import { useState, useEffect } from 'react';
import { api } from '@/lib/api';
import { Invoice, CafeTable, Boardgame, Product } from '@/types';
import { toPersianDigits, formatPrice, formatDateTime, formatDateShamsi, formatTime, toDatetimeLocalString, fromDatetimeLocalString, JALALI_MONTH_NAMES, toJalaliParts, fromJalaliParts, getDaysInJalaliMonth, toJalaliDisplay, toJalaliDateString } from '@/lib/utils';
import ShamsiDateFilter from '@/components/ShamsiDateFilter';
import { showToast } from '@/components/Toast';
import { canAccessManagement, getStoredUser } from '@/lib/auth';

export default function InvoicesPage() {
  const [invoices, setInvoices] = useState<Invoice[]>([]);
  const [settings, setSettings] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [user, setUser] = useState<any>(null);

  // View mode (Active vs Soft-deleted)
  const [viewMode, setViewMode] = useState<'ACTIVE' | 'DELETED'>('ACTIVE');

  // Filters
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [paymentMethodFilter, setPaymentMethodFilter] = useState('ALL');
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [datePreset, setDatePreset] = useState<'ALL' | 'TODAY' | 'YESTERDAY' | 'WEEK' | 'MONTH'>('ALL');

  // Multi-selection for receipt slips printing
  const [selectedIds, setSelectedIds] = useState<number[]>([]);
  const [showReceiptPrintModal, setShowReceiptPrintModal] = useState(false);

  // Table Print Modal
  const [showTablePrintModal, setShowTablePrintModal] = useState(false);

  // Modals
  const [viewInvoice, setViewInvoice] = useState<Invoice | null>(null);
  const [editInvoice, setEditInvoice] = useState<Invoice | null>(null);
  const [editDiscount, setEditDiscount] = useState<number>(0);
  const [editNotes, setEditNotes] = useState('');
  const [editPaymentMethod, setEditPaymentMethod] = useState('card');
  const [editCreatedAt, setEditCreatedAt] = useState('');
  const [savingEdit, setSavingEdit] = useState(false);

  // Extended state for editing cafe items, player numbers, and time
  const [editCafeItems, setEditCafeItems] = useState<Array<{
    id?: number;
    product_id?: number;
    title: string;
    quantity: number;
    unit_price: number;
    total_price: number;
  }>>([]);
  const [editPlayerNumbers, setEditPlayerNumbers] = useState<number>(0);
  const [editGameDuration, setEditGameDuration] = useState<number>(60);
  const [editHourlyRate, setEditHourlyRate] = useState<number>(80000);
  const [newCafeProductId, setNewCafeProductId] = useState<number | ''>('');
  const [newCafeQuantity, setNewCafeQuantity] = useState<number>(1);

  // Void/Cancel Modal
  const [voidingInvoice, setVoidingInvoice] = useState<Invoice | null>(null);
  const [voidReason, setVoidReason] = useState('');
  const [submittingVoid, setSubmittingVoid] = useState(false);

  // Advanced Filter Options (Tables, Boardgames, Cafe Products)
  const [tablesList, setTablesList] = useState<CafeTable[]>([]);
  const [boardgamesList, setBoardgamesList] = useState<Boardgame[]>([]);
  const [productsList, setProductsList] = useState<Product[]>([]);

  // Advanced Filters (Committed)
  const [filterTableId, setFilterTableId] = useState<number | 'ALL'>('ALL');
  const [filterBoardgameIds, setFilterBoardgameIds] = useState<number[]>([]);
  const [filterProductIds, setFilterProductIds] = useState<number[]>([]);

  // Advanced Filter Modal State (Draft)
  const [showFilterModal, setShowFilterModal] = useState(false);
  const [modalTableId, setModalTableId] = useState<number | 'ALL'>('ALL');
  const [modalBoardgameIds, setModalBoardgameIds] = useState<number[]>([]);
  const [modalProductIds, setModalProductIds] = useState<number[]>([]);
  const [modalBoardgameSearch, setModalBoardgameSearch] = useState('');
  const [modalBoardgameCategory, setModalBoardgameCategory] = useState('ALL');
  const [modalProductSearch, setModalProductSearch] = useState('');
  const [modalProductCategory, setModalProductCategory] = useState('ALL');
  // Excel Export State & Handlers
  const [exportingExcel, setExportingExcel] = useState(false);

  async function handleExportExcel(exportType: 'all' | 'invoices' | 'items' = 'all') {
    setExportingExcel(true);
    try {
      const params: any = { export_type: exportType };
      if (startDate) params.start_date = startDate;
      if (endDate) params.end_date = endDate;
      if (statusFilter && statusFilter !== 'ALL') params.status = statusFilter;
      if (paymentMethodFilter && paymentMethodFilter !== 'ALL') params.payment_method = paymentMethodFilter;
      if (search) params.search = search;
      if (filterBoardgameIds.length > 0) {
        params.boardgame_ids = filterBoardgameIds.join(',');
      }
      if (selectedIds.length > 0) {
        params.invoice_ids = selectedIds.join(',');
      } else if (filteredInvoices.length !== invoices.length) {
        params.invoice_ids = filteredInvoices.map((inv) => inv.id).join(',');
      }
      if (viewMode === 'DELETED') params.only_deleted = true;

      const dateTag = new Date().toISOString().slice(0, 10);
      const filename = exportType === 'invoices'
        ? `tblInvoices_${dateTag}.xlsx`
        : exportType === 'items'
        ? `tblItems_${dateTag}.xlsx`
        : `invoices_complete_${dateTag}.xlsx`;

      await api.invoices.exportExcel(params, filename);
      showToast('فایل اکسل با موفقیت ایجاد و دانلود شد', 'success');
    } catch (err: any) {
      showToast(err.message || 'خطا در صدور فایل اکسل', 'error');
    } finally {
      setExportingExcel(false);
    }
  }

  async function handleExportSingleInvoiceExcel(inv: Invoice) {
    try {
      await api.invoices.exportExcel({ invoice_ids: String(inv.id) }, `${inv.invoice_number}.xlsx`);
      showToast(`فایل اکسل فاکتور ${inv.invoice_number} با موفقیت دانلود شد`, 'success');
    } catch (err: any) {
      showToast(err.message || 'خطا در صدور فایل اکسل', 'error');
    }
  }


  useEffect(() => {
    setUser(getStoredUser());
    loadInvoices();
  }, []);

  async function loadInvoices(mode: 'ACTIVE' | 'DELETED' = viewMode) {
    setLoading(true);
    try {
      const [data, sett, tList, bgList, pList] = await Promise.all([
        api.invoices.list(mode === 'DELETED' ? { only_deleted: true } : {}),
        api.settings.get().catch(() => null),
        api.tables.list().catch(() => []),
        api.boardgames.list().catch(() => []),
        api.products.list().catch(() => [])
      ]);
      setInvoices(data);
      setSelectedIds([]);
      if (sett) setSettings(sett);
      if (tList) setTablesList(tList);
      if (bgList) setBoardgamesList(bgList);
      if (pList) setProductsList(pList);
    } catch (err: any) {
      showToast(err.message || 'خطا در بارگذاری لیست فاکتورها', 'error');
    } finally {
      setLoading(false);
    }
  }

  function switchViewMode(mode: 'ACTIVE' | 'DELETED') {
    setViewMode(mode);
    loadInvoices(mode);
  }

  function handleDatePresetChange(preset: 'ALL' | 'TODAY' | 'YESTERDAY' | 'WEEK' | 'MONTH') {
    setDatePreset(preset);
    const now = new Date();
    if (preset === 'ALL') {
      setStartDate('');
      setEndDate('');
    } else if (preset === 'TODAY') {
      const todayStr = now.toISOString().slice(0, 10);
      setStartDate(todayStr);
      setEndDate(todayStr);
    } else if (preset === 'YESTERDAY') {
      const y = new Date(now);
      y.setDate(y.getDate() - 1);
      const yStr = y.toISOString().slice(0, 10);
      setStartDate(yStr);
      setEndDate(yStr);
    } else if (preset === 'WEEK') {
      const endStr = now.toISOString().slice(0, 10);
      const w = new Date(now);
      w.setDate(w.getDate() - 7);
      setStartDate(w.toISOString().slice(0, 10));
      setEndDate(endStr);
    } else if (preset === 'MONTH') {
      const endStr = now.toISOString().slice(0, 10);
      const m = new Date(now);
      m.setDate(m.getDate() - 30);
      setStartDate(m.toISOString().slice(0, 10));
      setEndDate(endStr);
    }
  }

  function toggleSelectInvoice(id: number) {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((i) => i !== id) : [...prev, id]
    );
  }

  function toggleSelectAll() {
    if (selectedIds.length === filteredInvoices.length) {
      setSelectedIds([]);
    } else {
      setSelectedIds(filteredInvoices.map((inv) => inv.id));
    }
  }

  function handlePrintReceiptSlips() {
    if (selectedIds.length === 0) {
      showToast('لطفاً حداقل یک فاکتور را برای چاپ رسید انتخاب فرمایید', 'error');
      return;
    }
    setShowReceiptPrintModal(true);
  }

  function handlePrintTableReport() {
    if (filteredInvoices.length === 0) {
      showToast('هیچ فاکتوری در این بازه زمانی جهت چاپ وجود ندارد', 'error');
      return;
    }
    setShowTablePrintModal(true);
  }

  function triggerBrowserPrint() {
    window.print();
  }


  async function handleViewInvoice(inv: Invoice) {
    try {
      const detailed = await api.invoices.get(inv.id);
      setViewInvoice(detailed);
    } catch {
      setViewInvoice(inv);
    }
  }

  async function handlePrintSingleInvoice(inv: Invoice) {
    try {
      const detailed = await api.invoices.get(inv.id);
      setSelectedIds([detailed.id]);
      setInvoices((prev) => prev.map((item) => (item.id === detailed.id ? detailed : item)));
      setShowReceiptPrintModal(true);
    } catch {
      setSelectedIds([inv.id]);
      setShowReceiptPrintModal(true);
    }
  }

  
function safeIsoString(val?: any): string {
  if (!val) return new Date().toISOString();
  try {
    if (val instanceof Date) {
      return isNaN(val.getTime()) ? new Date().toISOString() : val.toISOString();
    }
    let s = String(val).trim();
    if (!s) return new Date().toISOString();
    if (s.includes(' ') && !s.includes('T')) {
      s = s.replace(' ', 'T');
    }
    if (!s.endsWith('Z') && !/[+-]\d{2}:?\d{2}$/.test(s)) {
      s += 'Z';
    }
    const d = new Date(s);
    if (!isNaN(d.getTime())) return d.toISOString();
    const d2 = new Date(String(val));
    if (!isNaN(d2.getTime())) return d2.toISOString();
  } catch {}
  return new Date().toISOString();
}

  async function openEditModal(inv: Invoice) {
    try {
      setEditInvoice(inv);
      setEditDiscount(inv.discount_amount || 0);
      setEditNotes(inv.notes || '');
      setEditPaymentMethod(inv.payment_method || 'card');
      setEditCreatedAt(safeIsoString(inv.created_at));

      let detailedInv: Invoice = inv;
      try {
        detailedInv = await api.invoices.get(inv.id);
      } catch {
        // fallback to inv
      }

      const items = detailedInv.items || [];
      const prodItems = items.filter((it) => it.item_type === 'product');
      const gsItems = items.filter((it) => it.item_type === 'game_service');

      setEditCafeItems(
        prodItems.map((it) => ({
          id: it.id,
          product_id: it.product_id || undefined,
          title: it.title || '',
          quantity: it.quantity || 1,
          unit_price: it.unit_price || 0,
          total_price: it.total_price || ((it.quantity || 1) * (it.unit_price || 0)),
        }))
      );

      const pCount = gsItems.length > 0 ? gsItems.length : ((detailedInv.session as any)?.number_of_players || (detailedInv.is_non_boardgame ? 0 : 1));
      setEditPlayerNumbers(pCount || 0);

      const firstGs = gsItems[0];
      const dur = firstGs?.actual_minutes || firstGs?.billable_minutes || (detailedInv.session as any)?.duration_minutes || 60;
      setEditGameDuration(dur || 60);

      const rate = firstGs?.unit_price || settings?.game_service_hourly_price_per_person || 80000;
      setEditHourlyRate(rate || 80000);

      setNewCafeProductId('');
      setNewCafeQuantity(1);
    } catch (err: any) {
      console.error('Error opening edit modal:', err);
    }
  }

  function handleAddCafeItemToEdit() {
    if (!newCafeProductId || newCafeProductId === '') {
      showToast('لطفاً ابتدا یک کالا از منو انتخاب کنید', 'error');
      return;
    }
    const prod = productsList.find((p) => p.id === Number(newCafeProductId));
    if (!prod) return;

    const qty = Math.max(1, Number(newCafeQuantity));
    const unitP = Number(prod.price || 0);
    const totP = qty * unitP;

    setEditCafeItems((prev) => [
      ...prev,
      {
        product_id: prod.id,
        title: prod.persian_name || prod.name,
        quantity: qty,
        unit_price: unitP,
        total_price: totP,
      },
    ]);
    setNewCafeProductId('');
    setNewCafeQuantity(1);
  }

  function handleUpdateCafeItemQty(index: number, delta: number) {
    setEditCafeItems((prev) => {
      const copy = [...prev];
      const item = { ...copy[index] };
      const newQ = item.quantity + delta;
      if (newQ <= 0) {
        copy.splice(index, 1);
      } else {
        item.quantity = newQ;
        item.total_price = newQ * item.unit_price;
        copy[index] = item;
      }
      return copy;
    });
  }

  function handleRemoveCafeItem(index: number) {
    setEditCafeItems((prev) => prev.filter((_, idx) => idx !== index));
  }

  async function handleSaveEdit(e: React.FormEvent) {
    e.preventDefault();
    if (!editInvoice) return;

    setSavingEdit(true);
    try {
      await api.invoices.update(editInvoice.id, {
        discount_amount: Number(editDiscount),
        notes: editNotes.trim() || undefined,
        payment_method: editPaymentMethod,
        created_at: editCreatedAt ? safeIsoString(editCreatedAt) : undefined,
        cafe_items: editCafeItems.map((it) => ({
          product_id: it.product_id,
          title: it.title,
          quantity: Number(it.quantity),
          unit_price: Number(it.unit_price),
          total_price: Number(it.quantity) * Number(it.unit_price),
        })),
        player_numbers: Number(editPlayerNumbers),
        game_duration_minutes: Number(editGameDuration),
        hourly_rate: Number(editHourlyRate),
      });
      showToast('فاکتور با موفقیت ویرایش شد و آمار درآمد و مراجعین مجدداً محاسبه گردید', 'success');
      setEditInvoice(null);
      await loadInvoices();
    } catch (err: any) {
      showToast(err.message || 'خطا در ویرایش فاکتور', 'error');
    } finally {
      setSavingEdit(false);
    }
  }

  async function handleConfirmVoid(e: React.FormEvent) {
    e.preventDefault();
    if (!voidingInvoice) return;

    setSubmittingVoid(true);
    try {
      await api.invoices.void(voidingInvoice.id, { reason: voidReason.trim() || undefined });
      showToast('فاکتور با موفقیت ابطال شد و مبالغ و امتیازات وابسته کسر گردید', 'success');
      setVoidingInvoice(null);
      setVoidReason('');
      await loadInvoices();
    } catch (err: any) {
      showToast(err.message || 'خطا در ابطال فاکتور', 'error');
    } finally {
      setSubmittingVoid(false);
    }
  }

  async function handleDeleteInvoice(inv: Invoice) {
    if (!confirm(`آیا از انتقال فاکتور شماره ${inv.invoice_number} به سطل زباله اطمینان دارید؟`)) return;
    try {
      await api.invoices.delete(inv.id);
      showToast('فاکتور به سطل زباله (فاکتورهای حذف‌شده) منتقل شد', 'success');
      await loadInvoices(viewMode);
    } catch (err: any) {
      showToast(err.message || 'خطا در حذف فاکتور', 'error');
    }
  }

  async function handleRestoreInvoice(inv: Invoice) {
    if (!confirm(`آیا از بازیابی فاکتور شماره ${inv.invoice_number} اطمینان دارید؟`)) return;
    try {
      await api.invoices.restore(inv.id);
      showToast(`فاکتور ${inv.invoice_number} با موفقیت بازیابی شد`, 'success');
      await loadInvoices(viewMode);
    } catch (err: any) {
      showToast(err.message || 'خطا در بازیابی فاکتور', 'error');
    }
  }

  async function handlePermanentDeleteInvoice(inv: Invoice) {
    if (!confirm(`⚠️ هشدار قطعی: آیا از حذف کامل و دائمی فاکتور شماره ${inv.invoice_number} به همراه تمام اقلام، پرداخت‌ها، گردش امتیاز و وابستگان آن اطمینان دارید؟ این عملیات به هیچ عنوان قابل بازگشت نیست.`)) return;
    try {
      await api.invoices.permanentDelete(inv.id);
      showToast(`فاکتور ${inv.invoice_number} و کلیه وابستگان با موفقیت بصورت دائمی حذف شدند`, 'success');
      await loadInvoices(viewMode);
    } catch (err: any) {
      showToast(err.message || 'خطا در حذف دائمی فاکتور', 'error');
    }
  }

  function openFilterModal() {
    setModalTableId(filterTableId);
    setModalBoardgameIds([...filterBoardgameIds]);
    setModalProductIds([...filterProductIds]);
    setModalBoardgameSearch('');
    setModalBoardgameCategory('ALL');
    setModalProductSearch('');
    setModalProductCategory('ALL');
    setShowFilterModal(true);
  }

  function handleApplyFilters() {
    setFilterTableId(modalTableId);
    setFilterBoardgameIds([...modalBoardgameIds]);
    setFilterProductIds([...modalProductIds]);
    setShowFilterModal(false);
    showToast('فیلترهای انتخابی با موفقیت اعمال شدند', 'success');
  }

  function handleResetModalFilters() {
    setModalTableId('ALL');
    setModalBoardgameIds([]);
    setModalProductIds([]);
  }

  function clearAllAdvancedFilters() {
    setFilterTableId('ALL');
    setFilterBoardgameIds([]);
    setFilterProductIds([]);
    showToast('فیلترهای پیشرفته پاکسازی شدند', 'info');
  }

  function toggleModalBoardgameId(id: number) {
    setModalBoardgameIds((prev) =>
      prev.includes(id) ? prev.filter((b) => b !== id) : [...prev, id]
    );
  }

  function selectAllCurrentCategoryBoardgames(category: string) {
    const bgsInCat = boardgamesList.filter(
      (b) => (category === 'ALL' || b.category === category) &&
        (!modalBoardgameSearch.trim() ||
          (b.persian_name || b.name || '').toLowerCase().includes(modalBoardgameSearch.toLowerCase()))
    );
    const newIds = Array.from(new Set([...modalBoardgameIds, ...bgsInCat.map((b) => b.id)]));
    setModalBoardgameIds(newIds);
  }

  function toggleModalProductId(id: number) {
    setModalProductIds((prev) =>
      prev.includes(id) ? prev.filter((p) => p !== id) : [...prev, id]
    );
  }

  function selectAllCurrentCategoryProducts(category: string) {
    const prodsInCat = productsList.filter(
      (p) => (category === 'ALL' || p.category === category) &&
        (!modalProductSearch.trim() || (p.persian_name || p.name).toLowerCase().includes(modalProductSearch.toLowerCase()))
    );
    const newIds = Array.from(new Set([...modalProductIds, ...prodsInCat.map((p) => p.id)]));
    setModalProductIds(newIds);
  }

  const activeAdvancedFilterCount =
    (filterTableId !== 'ALL' ? 1 : 0) +
    (filterBoardgameIds.length > 0 ? 1 : 0) +
    (filterProductIds.length > 0 ? 1 : 0);

  const isMgmt = canAccessManagement(user?.role);

  // Filtered Invoices according to all active criteria
  const filteredInvoices = invoices.filter((inv) => {
    const rawStatus = (inv.status || inv.payment_status || '').toUpperCase();
    if (statusFilter !== 'ALL' && rawStatus !== statusFilter.toUpperCase()) return false;
    if (paymentMethodFilter !== 'ALL' && inv.payment_method !== paymentMethodFilter) return false;

    if (startDate) {
      const invDate = inv.created_at ? inv.created_at.slice(0, 10) : '';
      if (invDate < startDate) return false;
    }
    if (endDate) {
      const invDate = inv.created_at ? inv.created_at.slice(0, 10) : '';
      if (invDate > endDate) return false;
    }

    if (search.trim()) {
      const q = search.toLowerCase();
      const matchNum = inv.invoice_number?.toLowerCase().includes(q);
      const matchCust = inv.customer?.name?.toLowerCase().includes(q) || inv.customer?.phone?.includes(q);
      const matchTable = inv.table?.table_number?.toString().includes(q);
      if (!matchNum && !matchCust && !matchTable) return false;
    }

    // 1 Table filter
    if (filterTableId !== 'ALL') {
      const targetTableId = Number(filterTableId);
      const invTableId = inv.table_id || inv.table?.id;
      if (invTableId !== targetTableId) return false;
    }

    // Multiple Boardgames filter
    if (filterBoardgameIds.length > 0) {
      const matchBg =
        (inv.boardgame_id && filterBoardgameIds.includes(Number(inv.boardgame_id))) ||
        ((inv as any).session?.boardgame_id && filterBoardgameIds.includes(Number((inv as any).session.boardgame_id))) ||
        inv.items?.some((it: any) => it.item_type === 'game_service' && it.boardgame_id && filterBoardgameIds.includes(Number(it.boardgame_id)));
      if (!matchBg) return false;
    }

    // 1 or more Cafe Items filter
    if (filterProductIds.length > 0) {
      const hasProduct = inv.items?.some((it: any) =>
        it.product_id && filterProductIds.includes(Number(it.product_id))
      );
      if (!hasProduct) return false;
    }

    return true;
  });

  // Calculate totals on filtered set
  const validInvoices = filteredInvoices.filter(
    (inv) => !inv.is_voided && inv.status !== 'VOID' && inv.status !== 'CANCELLED'
  );
  const totalFilteredNetRevenue = validInvoices.reduce((sum, inv) => sum + (inv.final_amount || 0), 0);
  const totalFilteredGameFees = validInvoices.reduce((sum, inv) => sum + (inv.game_service_fee || 0), 0);
  const totalFilteredOrdersFees = validInvoices.reduce((sum, inv) => sum + (inv.orders_fee || 0), 0);
  const totalFilteredDiscounts = validInvoices.reduce((sum, inv) => sum + (inv.discount_amount || 0), 0);

  // Non-boardgame cafe sales are strictly excluded from boardgame team share
  const totalFilteredBoardgameCafeFees = validInvoices
    .filter((inv) => !inv.is_non_boardgame && inv.session_id)
    .reduce((sum, inv) => sum + (inv.orders_fee || 0), 0);
  const totalFilteredNonBoardgameCafeFees = validInvoices
    .filter((inv) => inv.is_non_boardgame || !inv.session_id)
    .reduce((sum, inv) => sum + (inv.orders_fee || 0), 0);

  // Requirement 4: Boardgame team share = (boardgame cafe sales * cafe share rate) + (game sales * game share rate)
  const cafeShareRate = settings?.boardgame_team_cafe_share_rate ?? 0.15;
  const gameShareRate = settings?.boardgame_team_game_share_rate ?? 0.80;
  const boardgameTeamShare = Math.round((totalFilteredBoardgameCafeFees * cafeShareRate) + (totalFilteredGameFees * gameShareRate));
  const voidedInvoicesCount = filteredInvoices.filter(
    (inv) => inv.is_voided || inv.status === 'VOID' || inv.status === 'CANCELLED'
  ).length;

  const selectedInvoicesList = invoices.filter((inv) => selectedIds.includes(inv.id));

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 bg-white p-6 rounded-2xl border border-slate-200 shadow-xs print:hidden">
        <div className="flex items-center gap-3">
          <span className="text-3xl">🧾</span>
          <div>
            <h1 className="text-xl font-extrabold text-slate-900">مدیریت فاکتورها و تسویه‌ها</h1>
            <p className="text-xs text-slate-500">
              سوابق مالی، چاپ جدولی فاکتورها در بازه زمانی دلخواه، ابطال فاکتور و اعمال کسر از درآمد
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2 self-start sm:self-auto flex-wrap">
                    {/* Export Excel Button */}
          <button
            onClick={() => handleExportExcel('all')}
            disabled={exportingExcel}
            className="py-2.5 px-4 bg-emerald-700 hover:bg-emerald-800 text-white text-xs font-bold rounded-xl flex items-center gap-1.5 shadow-xs transition-all disabled:opacity-50"
            title="دانلود فایل اکسل شامل جداول tblInvoices و tblItems با فرمول‌ها"
          >
            <span>📥</span> {exportingExcel ? 'در حال صدور...' : 'خروجی اکسل (Excel)'}
          </button>

          {/* Print Table Button */}
          <button
            onClick={handlePrintTableReport}
            className="py-2.5 px-4 bg-amber-800 hover:bg-amber-900 text-white text-xs font-bold rounded-xl flex items-center gap-1.5 shadow-sm transition-all"
          >
            <span>📊</span> چاپ جدول فاکتورها
          </button>

          {/* Print Selected Slips Button */}
          {selectedIds.length > 0 && (
            <button
              onClick={handlePrintReceiptSlips}
              className="py-2.5 px-4 bg-slate-800 hover:bg-slate-900 text-white text-xs font-bold rounded-xl flex items-center gap-1.5 shadow-xs transition-all"
            >
              <span>🧾</span> چاپ رسیدهای انتخابی ({toPersianDigits(selectedIds.length)})
            </button>
          )}

          <button
            onClick={loadInvoices}
            disabled={loading}
            className="py-2.5 px-4 bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-bold rounded-xl flex items-center justify-center gap-2"
          >
            <span>🔄</span> به‌روزرسانی
          </button>
        </div>
      </div>

      {/* View Mode Tabs (Active vs Deleted Invoices) */}
      <div className="flex flex-col sm:flex-row items-center justify-between gap-3 bg-white p-4 rounded-2xl border border-slate-200 shadow-xs print:hidden">
        <div className="flex items-center gap-2 w-full sm:w-auto">
          <button
            type="button"
            onClick={() => switchViewMode('ACTIVE')}
            className={`flex-1 sm:flex-none py-2 px-4 rounded-xl text-xs font-black transition-all flex items-center justify-center gap-2 ${
              viewMode === 'ACTIVE'
                ? 'bg-amber-800 text-white shadow-xs'
                : 'bg-slate-100 hover:bg-slate-200 text-slate-700'
            }`}
          >
            <span>📋</span> فاکتورهای فعال و جاری
          </button>
          <button
            type="button"
            onClick={() => switchViewMode('DELETED')}
            className={`flex-1 sm:flex-none py-2 px-4 rounded-xl text-xs font-black transition-all flex items-center justify-center gap-2 ${
              viewMode === 'DELETED'
                ? 'bg-rose-600 text-white shadow-xs'
                : 'bg-rose-50 hover:bg-rose-100 text-rose-800 border border-rose-200'
            }`}
          >
            <span>🗑️</span> فاکتورهای حذف‌شده (سطل زباله)
          </button>
        </div>
        {viewMode === 'DELETED' && (
          <div className="text-xs font-bold text-rose-800 bg-rose-50 px-3 py-1.5 rounded-xl border border-rose-200 flex items-center gap-2">
            <span>⚠️</span>
            <span>در این بخش می‌توانید فاکتورها را بصورت دائمی و کامل به همراه تمام وابستگان حذف کنید یا در صورت تمایل بازیابی نمایید.</span>
          </div>
        )}
      </div>

      {/* Date Range & Filter Controls */}
      <div className="space-y-4 print:hidden">
        {/* Shamsi Date Filter Component */}
        <ShamsiDateFilter
          startDate={startDate}
          endDate={endDate}
          activePreset={datePreset}
          onChange={(start, end, preset) => {
            setStartDate(start);
            setEndDate(end);
            setDatePreset(preset as any);
          }}
          title="فیلتر بازه زمانی فاکتورها (شمسی):"
        />

        {/* Secondary Filter Controls Card */}
        <div className="bg-white p-4 sm:p-5 rounded-2xl border border-slate-200 shadow-xs space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-3">
            <span className="text-xs font-bold text-slate-600">فیلترهای تکمیلی و پیشرفته:</span>
            <button
              type="button"
              onClick={openFilterModal}
              className={`py-1.5 px-4 rounded-xl text-xs font-bold flex items-center gap-2 transition-all border ${
                activeAdvancedFilterCount > 0
                  ? 'bg-amber-600 hover:bg-amber-700 text-white border-amber-700 shadow-xs'
                  : 'bg-amber-50 hover:bg-amber-100 text-amber-900 border-amber-300 shadow-2xs'
              }`}
            >
              <span>🎛️</span>
              <span>فیلتر پیشرفته (میز، بردگیم و کافه)</span>
              {activeAdvancedFilterCount > 0 && (
                <span className="bg-white text-amber-800 text-[10px] font-black px-1.5 py-0.5 rounded-full mr-1">
                  {toPersianDigits(activeAdvancedFilterCount)}
                </span>
              )}
            </button>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <label className="block text-xs font-bold text-slate-700 mb-1">جستجو:</label>
              <input
                type="text"
                placeholder="شماره فاکتور، مشتری، میز..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                className="w-full px-3 py-2 text-xs bg-slate-50 border border-slate-200 rounded-xl focus:bg-white font-medium"
              />
            </div>

            <div>
              <label className="block text-xs font-bold text-slate-700 mb-1">وضعیت فاکتور:</label>
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="w-full px-3 py-2 text-xs bg-slate-50 border border-slate-200 rounded-xl focus:bg-white font-medium"
              >
                <option value="ALL">همه وضعیت‌ها</option>
                <option value="PAID">پرداخت شده (PAID)</option>
                <option value="OPEN">باز / در جریان (OPEN)</option>
                <option value="PARTIALLY_PAID">تسویه جزئی (PARTIALLY_PAID)</option>
                <option value="VOID">باطل شده (VOID)</option>
                <option value="CANCELLED">لغو شده (CANCELLED)</option>
              </select>
            </div>

            <div>
              <label className="block text-xs font-bold text-slate-700 mb-1">روش پرداخت:</label>
              <select
                value={paymentMethodFilter}
                onChange={(e) => setPaymentMethodFilter(e.target.value)}
                className="w-full px-3 py-2 text-xs bg-slate-50 border border-slate-200 rounded-xl focus:bg-white font-medium"
              >
                <option value="ALL">همه روش‌ها</option>
                <option value="card">کارت‌خوان</option>
                <option value="cash">وجه نقد</option>
                <option value="points">امتیاز باشگاه</option>
              </select>
            </div>
          </div>

        {/* Active Filters Badge Bar */}
        {activeAdvancedFilterCount > 0 && (
          <div className="flex items-center gap-2 flex-wrap bg-amber-50/80 border border-amber-200/90 p-2.5 rounded-xl text-xs">
            <span className="font-extrabold text-amber-950 flex items-center gap-1">
              <span>🔍</span> فیلترهای پیشرفته فعال:
            </span>
            {filterTableId !== 'ALL' && (
              <span className="inline-flex items-center gap-1.5 bg-white border border-amber-300 text-amber-950 px-2.5 py-1 rounded-lg text-xs font-bold shadow-2xs">
                <span>🪑 میز:</span>
                <span className="text-amber-800">
                  {tablesList.find((t) => t.id === filterTableId)
                    ? `میز ${toPersianDigits(tablesList.find((t) => t.id === filterTableId)?.table_number)}`
                    : filterTableId}
                </span>
                <button
                  type="button"
                  onClick={() => setFilterTableId('ALL')}
                  className="hover:text-rose-600 mr-1 text-[12px] font-black"
                  title="حذف فیلتر میز"
                >
                  ✕
                </button>
              </span>
            )}
            {filterBoardgameIds.length > 0 && (
              <span className="inline-flex items-center gap-1.5 bg-white border border-amber-300 text-amber-950 px-2.5 py-1 rounded-lg text-xs font-bold shadow-2xs">
                <span>🎲 بردگیم‌ها ({toPersianDigits(filterBoardgameIds.length)} بازی):</span>
                <span className="text-amber-800 truncate max-w-[220px]">
                  {boardgamesList
                    .filter((b) => filterBoardgameIds.includes(b.id))
                    .slice(0, 2)
                    .map((b) => b.persian_name || b.name)
                    .join('، ')}
                  {filterBoardgameIds.length > 2 && ` و ${toPersianDigits(filterBoardgameIds.length - 2)} بازی دیگر`}
                </span>
                <button
                  type="button"
                  onClick={() => setFilterBoardgameIds([])}
                  className="hover:text-rose-600 mr-1 text-[12px] font-black"
                  title="حذف فیلتر بردگیم‌ها"
                >
                  ✕
                </button>
              </span>
            )}
            {filterProductIds.length > 0 && (
              <span className="inline-flex items-center gap-1.5 bg-white border border-amber-300 text-amber-950 px-2.5 py-1 rounded-lg text-xs font-bold shadow-2xs">
                <span>☕ اقلام کافه ({toPersianDigits(filterProductIds.length)} قلم):</span>
                <span className="text-amber-800 truncate max-w-[220px]">
                  {productsList
                    .filter((p) => filterProductIds.includes(p.id))
                    .slice(0, 2)
                    .map((p) => p.persian_name || p.name)
                    .join('، ')}
                  {filterProductIds.length > 2 && ` و ${toPersianDigits(filterProductIds.length - 2)} قلم دیگر`}
                </span>
                <button
                  type="button"
                  onClick={() => setFilterProductIds([])}
                  className="hover:text-rose-600 mr-1 text-[12px] font-black"
                  title="حذف فیلتر اقلام کافه"
                >
                  ✕
                </button>
              </span>
            )}
            <button
              type="button"
              onClick={clearAllAdvancedFilters}
              className="mr-auto text-[11px] text-rose-700 hover:underline font-bold"
            >
              پاکسازی همه فیلترهای پیشرفته
            </button>
          </div>
        )}

        {/* Live Filter Summary Bar */}
        <div className="bg-amber-50/70 border border-amber-200/80 rounded-xl p-3 flex flex-wrap items-center justify-between gap-3 text-xs">
          <div className="flex items-center gap-3 text-amber-950 font-bold">
            <span>تعداد فاکتورها: <strong>{toPersianDigits(filteredInvoices.length)}</strong></span>
            <span>•</span>
            <span className="text-emerald-800">معتبر: <strong>{toPersianDigits(validInvoices.length)}</strong></span>
            {voidedInvoicesCount > 0 && (
              <>
                <span>•</span>
                <span className="text-rose-700">باطل‌شده: <strong>{toPersianDigits(voidedInvoicesCount)}</strong></span>
              </>
            )}
          </div>
          <div className="flex flex-wrap items-center gap-3 font-mono">
            <span className="text-slate-600">فروش بردگیم: <strong>{formatPrice(totalFilteredGameFees)}</strong></span>
            <span className="text-slate-400">•</span>
            <span className="text-slate-600">فروش کافه: <strong>{formatPrice(totalFilteredOrdersFees)}</strong></span>
            <span className="text-slate-400">•</span>
            <span className="bg-amber-100/95 text-amber-950 font-extrabold px-3 py-1 rounded-lg border border-amber-300 shadow-2xs">
              سهم تیم بردگیم ({toPersianDigits(Math.round(gameShareRate * 100))}٪ بازی + {toPersianDigits(Math.round(cafeShareRate * 100))}٪ کافه): {formatPrice(boardgameTeamShare)}
            </span>
            <span className="text-slate-400">•</span>
            <span className="text-emerald-900 font-extrabold text-sm">
              درآمد خالص: {formatPrice(totalFilteredNetRevenue)}
            </span>
          </div>
        </div>
      </div>
      </div>

      {/* Invoices List Table */}
      <div className="bg-white rounded-2xl border border-slate-200 shadow-xs overflow-hidden print:hidden">
        {loading ? (
          <div className="py-16 text-center text-xs text-slate-400">در حال بارگذاری فاکتورها...</div>
        ) : filteredInvoices.length === 0 ? (
          <div className="py-16 text-center text-xs text-slate-400">فاکتوری با مشخصات انتخابی یافت نشد.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-right text-xs">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 font-extrabold">
                <tr>
                  <th className="p-3.5 text-center w-10">
                    <input
                      type="checkbox"
                      checked={selectedIds.length === filteredInvoices.length && filteredInvoices.length > 0}
                      onChange={toggleSelectAll}
                      className="rounded border-slate-300 text-amber-800 focus:ring-amber-500 w-4 h-4 cursor-pointer"
                      title="انتخاب همه فاکتورها"
                    />
                  </th>
                  <th className="p-3.5">شماره فاکتور</th>
                  <th className="p-3.5">میز</th>
                  <th className="p-3.5">مشتری / طرف حساب</th>
                  <th className="p-3.5">هزینه بازی</th>
                  <th className="p-3.5">سفارشات</th>
                  <th className="p-3.5">مبلغ نهایی</th>
                  <th className="p-3.5">روش پرداخت</th>
                  <th className="p-3.5">وضعیت</th>
                  <th className="p-3.5">تاریخ و ساعت</th>
                  <th className="p-3.5 text-center">عملیات</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredInvoices.map((inv) => {
                  const isSelected = selectedIds.includes(inv.id);
                  const isVoid = inv.is_voided || inv.status === 'VOID' || inv.status === 'CANCELLED';
                  const isPaid = inv.status === 'PAID' || inv.payment_status === 'paid';
                  const isOpenStatus = inv.status === 'OPEN' || inv.payment_status === 'unpaid';

                  return (
                    <tr
                      key={inv.id}
                      className={`hover:bg-slate-50/80 transition-colors ${
                        isSelected ? 'bg-amber-50/60' : ''
                      } ${isVoid ? 'opacity-65 bg-slate-50/40' : ''}`}
                    >
                      <td className="p-3.5 text-center">
                        <input
                          type="checkbox"
                          checked={isSelected}
                          onChange={() => toggleSelectInvoice(inv.id)}
                          className="rounded border-slate-300 text-amber-800 focus:ring-amber-500 w-4 h-4 cursor-pointer"
                        />
                      </td>
                      <td className="p-3.5 font-mono font-bold text-slate-900">
                        <span className={isVoid ? 'line-through text-slate-400' : ''}>{inv.invoice_number}</span>
                      </td>
                      <td className="p-3.5 font-bold text-slate-700">
                        {inv.table ? `میز ${toPersianDigits(inv.table.table_number)}` : 'بیرون‌بر'}
                      </td>
                      <td className="p-3.5">
                        {inv.customer ? (
                          <div>
                            <span className="font-bold text-slate-900">{inv.customer.name}</span>
                            {inv.customer.phone && (
                              <span className="text-slate-400 block text-[10px] font-mono">{toPersianDigits(inv.customer.phone)}</span>
                            )}
                          </div>
                        ) : (
                          <span className="text-slate-400">مهمان عادی</span>
                        )}
                      </td>
                      <td className="p-3.5 font-mono">{formatPrice(inv.game_service_fee || 0)}</td>
                      <td className="p-3.5 font-mono">{formatPrice(inv.orders_fee || 0)}</td>
                      <td className="p-3.5 font-mono font-black text-slate-900 text-sm">
                        <span className={isVoid ? 'line-through text-slate-400' : ''}>
                          {formatPrice(inv.final_amount)}
                        </span>
                      </td>
                      <td className="p-3.5">
                        <span className="px-2 py-0.5 rounded-md text-[10px] font-bold bg-slate-100 text-slate-700">
                          {inv.payment_method === 'card' ? '💳 کارت' : inv.payment_method === 'cash' ? '💵 نقد' : '⭐ امتیاز'}
                        </span>
                      </td>
                      <td className="p-3.5">
                        {inv.is_deleted ? (
                          <span className="px-2 py-0.5 rounded-md text-[10px] font-bold bg-rose-200 text-rose-900 border border-rose-300">
                            حذف‌شده (سطل زباله)
                          </span>
                        ) : isVoid ? (
                          <span className="px-2 py-0.5 rounded-md text-[10px] font-bold bg-rose-100 text-rose-800">
                            {inv.status === 'CANCELLED' ? 'لغو شده' : 'باطل شده'}
                          </span>
                        ) : isPaid ? (
                          <span className="px-2 py-0.5 rounded-md text-[10px] font-bold bg-emerald-100 text-emerald-800">
                            پرداخت شده
                          </span>
                        ) : isOpenStatus ? (
                          <span className="px-2 py-0.5 rounded-md text-[10px] font-bold bg-amber-100 text-amber-800 animate-pulse">
                            جاری / باز
                          </span>
                        ) : (
                          <span className="px-2 py-0.5 rounded-md text-[10px] font-bold bg-sky-100 text-sky-800">
                            {inv.status}
                          </span>
                        )}
                      </td>
                      <td className="p-3.5 text-xs text-slate-600 whitespace-nowrap">
                        <div className="font-bold text-slate-800">{formatDateShamsi(inv.created_at)}</div>
                        <div className="text-[11px] text-slate-400 font-mono mt-0.5">{formatTime(inv.created_at)}</div>
                      </td>
                      <td className="p-3.5">
                        <div className="flex items-center justify-center gap-1.5">
                          <button
                            type="button"
                            onClick={() => handleViewInvoice(inv)}
                            className="p-1.5 text-slate-600 hover:text-slate-900 hover:bg-slate-100 rounded-lg text-xs"
                            title="مشاهده جزئیات فاکتور"
                          >
                            👁️
                          </button>
                          <button
                            type="button"
                            onClick={() => handlePrintSingleInvoice(inv)}
                            className="p-1.5 text-slate-600 hover:text-amber-800 hover:bg-amber-50 rounded-lg text-xs"
                            title="چاپ و ذخیره فاکتور بصورت فایل PDF"
                          >
                            🖨️
                          </button>
                          <button
                            type="button"
                            onClick={() => handleExportSingleInvoiceExcel(inv)}
                            className="p-1.5 text-emerald-700 hover:text-emerald-900 hover:bg-emerald-50 rounded-lg text-xs"
                            title="خروجی اکسل این فاکتور (شامل tblInvoices و tblItems)"
                          >
                            📥
                          </button>
                          {isMgmt && !isVoid && (
                            <button
                              type="button"
                              onClick={() => openEditModal(inv)}
                              className="p-1.5 text-slate-600 hover:text-amber-800 hover:bg-amber-50 rounded-lg text-xs"
                              title="ویرایش فاکتور"
                            >
                              ✏️
                            </button>
                          )}
                          {isMgmt && !isVoid && (
                            <button
                              type="button"
                              onClick={() => setVoidingInvoice(inv)}
                              className="p-1.5 text-slate-600 hover:text-rose-600 hover:bg-rose-50 rounded-lg text-xs"
                              title="ابطال فاکتور (کسر از درآمد و آمار)"
                            >
                              🚫
                            </button>
                          )}
                          {viewMode === 'DELETED' ? (
                            isMgmt && (
                              <>
                                <button
                                  type="button"
                                  onClick={() => handleRestoreInvoice(inv)}
                                  className="py-1 px-2 text-emerald-700 bg-emerald-50 hover:bg-emerald-100 border border-emerald-200 rounded-lg text-[11px] font-bold transition-all flex items-center gap-1 shadow-2xs"
                                  title="بازیابی فاکتور به لیست فعال"
                                >
                                  <span>🔄</span> بازیابی
                                </button>
                                <button
                                  type="button"
                                  onClick={() => handlePermanentDeleteInvoice(inv)}
                                  className="py-1 px-2 text-white bg-rose-600 hover:bg-rose-700 rounded-lg text-[11px] font-bold shadow-2xs transition-all flex items-center gap-1"
                                  title="حذف کامل و دائمی به همراه تمام وابستگان"
                                >
                                  <span>🗑️</span> حذف دائمی
                                </button>
                              </>
                            )
                          ) : (
                            isMgmt && (
                              <button
                                type="button"
                                onClick={() => handleDeleteInvoice(inv)}
                                className="p-1.5 text-slate-400 hover:text-rose-600 hover:bg-rose-50 rounded-lg text-xs"
                                title="انتقال به سطل زباله (حذف نرم)"
                              >
                                🗑️
                              </button>
                            )
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* ========================================================================= */}
      {/* 1. TABLE REPORT PRINT MODAL (Requirement Section 2) */}
      {/* ========================================================================= */}
      {showTablePrintModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-2 sm:p-4 bg-slate-950/80 backdrop-blur-xs overflow-y-auto">
          <div className="bg-white rounded-3xl shadow-2xl max-w-5xl w-full p-6 sm:p-8 border border-slate-200 my-4 max-h-[92vh] overflow-y-auto">
            {/* Top Toolbar (Hidden during print) */}
            <div className="flex items-center justify-between pb-4 border-b border-slate-200 mb-6 print:hidden">
              <div className="flex items-center gap-2.5">
                <span className="text-2xl">📊</span>
                <div>
                  <h2 className="font-black text-lg text-slate-900">پیش‌نمایش چاپ جدولی صورت‌حساب‌ها</h2>
                  <p className="text-xs text-slate-500">
                    گزارش جامع {toPersianDigits(filteredInvoices.length)} فاکتور در بازه زمانی تعیین‌شده آماده چاپ رسمی
                  </p>
                </div>
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={triggerBrowserPrint}
                  className="py-2.5 px-5 bg-amber-800 hover:bg-amber-900 text-white rounded-xl text-xs font-bold shadow-md transition-all flex items-center gap-2"
                >
                  <span>🖨️</span> چاپ جدول فاکتورها (Print)
                </button>
                <button
                  type="button"
                  onClick={() => setShowTablePrintModal(false)}
                  className="py-2.5 px-4 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-xl text-xs font-bold"
                >
                  بستن
                </button>
              </div>
            </div>

            {/* Printable Report Document (Rendered for both preview & print) */}
            <div className="space-y-5 print:space-y-4 font-vazir text-slate-900" dir="rtl">
              {/* Header Box */}
              <div className="border-b-2 border-slate-900 pb-4 flex items-center justify-between">
                <div>
                  <h1 className="text-xl font-black text-slate-950">🎲 {settings?.cafe_name || "کافه بردگیم"}</h1>
                  <h2 className="text-sm font-bold text-slate-700 mt-1">گزارش آماری و جدولی صورت‌حساب‌های فروش</h2>
                </div>
                <div className="text-left text-xs font-mono space-y-1">
                  <div>
                    بازه زمانی: <strong>{startDate ? toJalaliDateString(startDate) : 'ابتدا'}</strong> تا <strong>{endDate ? toJalaliDateString(endDate) : 'اکنون'}</strong>
                  </div>
                  <div className="text-[11px] text-slate-500">
                    تاریخ چاپ: {formatDateTime(new Date().toISOString())}
                  </div>
                </div>
              </div>

              {/* Summary KPIs Strip */}
              <div className="grid grid-cols-2 sm:grid-cols-5 gap-2.5 bg-slate-50 border border-slate-200 rounded-xl p-3 text-xs">
                <div>
                  <span className="text-slate-500 block text-[11px]">تعداد فاکتورهای معتبر:</span>
                  <strong className="text-sm font-mono text-slate-900">{toPersianDigits(validInvoices.length)} فاکتور</strong>
                  {voidedInvoicesCount > 0 && (
                    <span className="text-[10px] text-rose-600 block">({toPersianDigits(voidedInvoicesCount)} باطل‌شده)</span>
                  )}
                </div>
                <div>
                  <span className="text-slate-500 block text-[11px]">مجموع خدمات بردگیم:</span>
                  <strong className="text-sm font-mono text-slate-900">{formatPrice(totalFilteredGameFees)}</strong>
                </div>
                <div>
                  <span className="text-slate-500 block text-[11px]">مجموع سفارشات کافه:</span>
                  <strong className="text-sm font-mono text-slate-900">{formatPrice(totalFilteredOrdersFees)}</strong>
                  {totalFilteredNonBoardgameCafeFees > 0 && (
                    <span className="text-[10px] text-purple-700 block font-medium">({formatPrice(totalFilteredNonBoardgameCafeFees)} غیر بردگیم)</span>
                  )}
                </div>
                <div>
                  <span className="text-amber-900 block text-[11px] font-bold">سهم بردگیم ({toPersianDigits(Math.round(gameShareRate * 100))}٪ بازی + {toPersianDigits(Math.round(cafeShareRate * 100))}٪ کافه):</span>
                  <strong className="text-sm font-mono text-amber-950 font-black">{formatPrice(boardgameTeamShare)}</strong>
                </div>
                <div>
                  <span className="text-slate-500 block text-[11px]">مجموع درآمد خالص:</span>
                  <strong className="text-base font-black font-mono text-emerald-800">{formatPrice(totalFilteredNetRevenue)}</strong>
                </div>
              </div>

              {/* Main Invoices Table (Natural Flow & Anti-Overflow) */}
              <div className="table-report-print-wrapper border border-slate-300 rounded-xl overflow-x-auto print:overflow-visible print:border-black print:rounded-none">
                <table className="invoices-report-table w-full text-right text-[11px] print:text-[8pt] border-collapse">
                  <thead className="bg-slate-100 border-b-2 border-slate-400 print:border-black text-slate-800 print:text-black font-extrabold text-[11px] print:text-[8pt]">
                    <tr>
                      <th className="p-2 print:p-1 text-center font-extrabold border-l border-slate-200 print:border-black w-8">#</th>
                      <th className="p-2 print:p-1 text-center font-extrabold border-l border-slate-200 print:border-black">شماره فاکتور</th>
                      <th className="p-2 print:p-1 text-center font-extrabold border-l border-slate-200 print:border-black">تاریخ و ساعت</th>
                      <th className="p-2 print:p-1 text-center font-extrabold border-l border-slate-200 print:border-black">میز</th>
                      <th className="p-2 print:p-1 text-right font-extrabold border-l border-slate-200 print:border-black">طرف حساب / مشتری</th>
                      <th className="p-2 print:p-1 text-left font-extrabold border-l border-slate-200 print:border-black">هزینه بازی</th>
                      <th className="p-2 print:p-1 text-left font-extrabold border-l border-slate-200 print:border-black">سفارشات</th>
                      <th className="p-2 print:p-1 text-left font-extrabold border-l border-slate-200 print:border-black">تخفیف</th>
                      <th className="p-2 print:p-1 text-left font-extrabold border-l border-slate-200 print:border-black">مبلغ نهایی</th>
                      <th className="p-2 print:p-1 text-center font-extrabold border-l border-slate-200 print:border-black">پرداخت</th>
                      <th className="p-2 print:p-1 text-center font-extrabold">وضعیت</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-200 print:divide-black">
                    {filteredInvoices.map((inv, idx) => {
                      const isVoid = inv.is_voided || inv.status === 'VOID' || inv.status === 'CANCELLED';
                      return (
                        <tr
                          key={inv.id}
                          className={`table-row-avoid-break print:break-inside-avoid ${isVoid ? 'bg-rose-50/40 text-slate-400 print:text-black' : idx % 2 === 1 ? 'bg-slate-50/50' : 'bg-white'}`}
                          style={{ pageBreakInside: 'avoid', breakInside: 'avoid' }}
                        >
                          <td className="p-2 print:p-1 text-center font-mono text-[10px] print:text-[7.5pt] border-l border-slate-200 print:border-black">{toPersianDigits(idx + 1)}</td>
                          <td className="p-2 print:p-1 text-center font-mono font-bold text-slate-900 print:text-black border-l border-slate-200 print:border-black">
                            <span className={isVoid ? 'line-through text-slate-400 print:text-black' : ''}>{inv.invoice_number}</span>
                          </td>
                          <td className="p-2 print:p-1 text-center font-mono text-[10px] print:text-[7.5pt] border-l border-slate-200 print:border-black">{formatDateTime(inv.created_at)}</td>
                          <td className="p-2 print:p-1 text-center font-bold border-l border-slate-200 print:border-black">
                            {inv.table ? `میز ${toPersianDigits(inv.table.table_number)}` : 'بیرون‌بر'}
                            {inv.is_non_boardgame && (
                              <span className="mr-1 text-[9px] px-1 py-0.5 rounded bg-purple-100 text-purple-800 font-bold print:border print:border-black print:bg-transparent print:text-black">
                                غیر بردگیم
                              </span>
                            )}
                          </td>
                          <td className="p-2 print:p-1 text-right font-medium border-l border-slate-200 print:border-black">{inv.customer ? inv.customer.name : 'مشتری مهمان'}</td>
                          <td className="p-2 print:p-1 font-mono text-left border-l border-slate-200 print:border-black">{formatPrice(inv.game_service_fee || 0)}</td>
                          <td className="p-2 print:p-1 font-mono text-left border-l border-slate-200 print:border-black">{formatPrice(inv.orders_fee || 0)}</td>
                          <td className="p-2 print:p-1 font-mono text-left text-emerald-800 print:text-black border-l border-slate-200 print:border-black">
                            {inv.discount_amount > 0 ? `- ${formatPrice(inv.discount_amount)}` : '۰'}
                          </td>
                          <td className="p-2 print:p-1 font-mono font-black text-slate-950 print:text-black border-l border-slate-200 print:border-black">
                            <span className={isVoid ? 'line-through text-slate-400 print:text-black' : ''}>{formatPrice(inv.final_amount)}</span>
                          </td>
                          <td className="p-2 print:p-1 text-center font-medium border-l border-slate-200 print:border-black">
                            {inv.payment_method === 'card' ? 'کارت' : inv.payment_method === 'cash' ? 'نقد' : 'امتیاز'}
                          </td>
                          <td className="p-2 print:p-1 text-center">
                            {isVoid ? (
                              <span className="px-1.5 py-0.5 rounded text-[10px] print:text-[7.5pt] font-bold bg-rose-100 text-rose-800 print:border print:border-black print:bg-transparent print:text-black">باطل</span>
                            ) : inv.status === 'PAID' || inv.payment_status === 'paid' ? (
                              <span className="px-1.5 py-0.5 rounded text-[10px] print:text-[7.5pt] font-bold bg-emerald-100 text-emerald-800 print:border print:border-black print:bg-transparent print:text-black">تسویه</span>
                            ) : (
                              <span className="px-1.5 py-0.5 rounded text-[10px] print:text-[7.5pt] font-bold bg-amber-100 text-amber-800 print:border print:border-black print:bg-transparent print:text-black">{inv.status}</span>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                  {/* Totals Summary Footer */}
                  <tfoot
                    className="bg-slate-100 border-t-2 border-slate-400 print:border-black font-extrabold text-slate-900 print:text-black text-[11px] print:text-[8pt]"
                    style={{ pageBreakInside: 'avoid', breakInside: 'avoid' }}
                  >
                    <tr>
                      <td colSpan={5} className="p-2.5 print:p-1 text-right font-black border-l border-slate-300 print:border-black">
                        جمع کل فاکتورهای معتبر ({toPersianDigits(validInvoices.length)} فاکتور):
                      </td>
                      <td className="p-2.5 print:p-1 font-mono text-left border-l border-slate-300 print:border-black">{formatPrice(totalFilteredGameFees)}</td>
                      <td className="p-2.5 print:p-1 font-mono text-left border-l border-slate-300 print:border-black">{formatPrice(totalFilteredOrdersFees)}</td>
                      <td className="p-2.5 print:p-1 font-mono text-left text-emerald-800 print:text-black border-l border-slate-300 print:border-black">- {formatPrice(totalFilteredDiscounts)}</td>
                      <td className="p-2.5 print:p-1 font-mono font-black text-sm print:text-[8.5pt] text-emerald-950 print:text-black text-left border-l border-slate-300 print:border-black">
                        {formatPrice(totalFilteredNetRevenue)}
                      </td>
                      <td colSpan={2} className="p-2.5 print:p-1 text-center text-slate-500 print:text-black font-medium">
                        تومان
                      </td>
                    </tr>
                  </tfoot>
                </table>
              </div>
              {/* Signatures Footer */}
              <div className="pt-6 flex justify-between items-end text-xs border-t border-slate-200 mt-6">
                <div>
                  <div className="font-bold text-slate-800">مسئول گزارش‌گیری / صندوق‌دار:</div>
                  <div className="text-slate-500 mt-1">{user?.full_name || user?.username || 'مدیر سیستم'}</div>
                </div>
                <div className="text-left">
                  <div className="font-bold text-slate-800">امضا و تایید مدیریت کافه:</div>
                  <div className="h-10 border-b border-dashed border-slate-300 w-44 mt-2"></div>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* ========================================================================= */}
      {/* 2. RECEIPT SLIPS PRINT PREVIEW MODAL */}
      {/* ========================================================================= */}
      {showReceiptPrintModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-3 sm:p-4 bg-slate-900/60 backdrop-blur-xs animate-fadeIn print:p-0 print:bg-transparent print:static">
          <div className="printable-modal-box bg-white rounded-2xl shadow-2xl max-w-xl sm:max-w-2xl w-full max-h-[90vh] flex flex-col border border-slate-200 overflow-hidden print:max-w-none print:w-full print:border-none print:shadow-none print:m-0 print:overflow-visible">
            
            {/* Sticky Header: ALWAYS visible regardless of scroll */}
            <div className="p-3.5 sm:p-4 border-b border-slate-200 bg-white z-20 flex items-center justify-between shrink-0 print:hidden shadow-2xs">
              <div className="flex items-center gap-2">
                <span className="text-xl">🖨️</span>
                <div>
                  <h2 className="font-extrabold text-sm sm:text-base text-slate-900 flex items-center gap-2">
                    <span>پیش‌نمایش چاپ رسیدها</span>
                    <span className="text-[11px] font-bold px-2 py-0.5 rounded-full bg-amber-100 text-amber-900 border border-amber-200">
                      {toPersianDigits(selectedInvoicesList.length)} رسید انتخاب‌شده
                    </span>
                  </h2>
                  <p className="text-[11px] text-slate-500 mt-0.5 hidden sm:block">
                    طراحی استاندارد فاکتور و رسید مشتری جهت چاپ مستقیم یا ذخیره فایل
                  </p>
                </div>
              </div>
              
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={triggerBrowserPrint}
                  className="py-2 px-3 sm:px-4 bg-amber-800 hover:bg-amber-900 text-white rounded-xl text-xs font-bold shadow-xs flex items-center gap-1.5 transition-all"
                >
                  <span>🖨️</span>
                  <span>چاپ رسیدها</span>
                </button>
                <button
                  type="button"
                  onClick={() => setShowReceiptPrintModal(false)}
                  className="py-2 px-3 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-xl text-xs font-bold transition-all"
                  title="بستن پنجره"
                >
                  ✕ بستن
                </button>
              </div>
            </div>

            {/* Scrollable Receipts Container (Compact on-screen preview, full-page print) */}
            <div id="receipts-print-container" className="flex-1 overflow-y-auto p-3 sm:p-5 space-y-4 bg-slate-100/70 print:bg-white print:p-0 print:space-y-0 print:overflow-visible" dir="rtl">
              {selectedInvoicesList.map((inv, idx) => (
                <div
                  key={inv.id}
                  className={`print-receipt-item max-w-md mx-auto p-4 sm:p-5 bg-white border border-slate-300 rounded-xl shadow-xs text-xs font-vazir relative print:max-w-none print:shadow-none print:border-black print:rounded-none print:p-4 print:m-0 ${
                    idx < selectedInvoicesList.length - 1 ? 'break-after-page print:break-after-page mb-4 print:mb-0' : ''
                  }`}
                  style={{
                    pageBreakAfter: idx < selectedInvoicesList.length - 1 ? 'always' : 'auto',
                    breakAfter: idx < selectedInvoicesList.length - 1 ? 'page' : 'auto',
                    pageBreakInside: 'avoid',
                    breakInside: 'avoid'
                  }}
                >
                  {/* Header */}
                  <div className="text-center border-b-2 border-slate-800 print:border-black pb-2.5 mb-2.5">
                    <h3 className="text-base sm:text-lg font-black text-slate-900 print:text-black">{settings?.cafe_name || 'کافه بردگیم'}</h3>
                    <p className="text-[10px] text-slate-500 print:text-black">رسید الکترونیک مشتری / فاکتور تسویه حساب</p>
                    <div className="grid grid-cols-3 gap-1 mt-2 text-[10px] text-slate-700 print:text-black font-mono pt-1.5 border-t border-dashed border-slate-300 print:border-black">
                      <span className="text-right">فاکتور: <strong>{inv.invoice_number}</strong></span>
                      <span className="text-center">میز: <strong>{inv.table ? `میز ${toPersianDigits(inv.table.table_number)}` : 'بیرون‌بر'}</strong></span>
                      <span className="text-left font-sans">{toJalaliDisplay(inv.created_at, true)}</span>
                    </div>
                  </div>

                  {/* Customer Meta */}
                  <div className="bg-slate-50 print:bg-transparent p-2 rounded-lg border border-slate-200 print:border-black mb-2.5 flex justify-between items-center text-[10px] print:text-black">
                    <div>
                      <span className="text-slate-500 print:text-black">طرف حساب: </span>
                      <strong className="text-slate-900 print:text-black">{inv.customer ? inv.customer.name : 'مشتری مهمان'}</strong>
                      {inv.customer?.phone && (
                        <span className="font-mono text-slate-500 mr-1.5">({toPersianDigits(inv.customer.phone)})</span>
                      )}
                    </div>
                    <div>
                      <span className="text-slate-500 print:text-black">پرداخت: </span>
                      <strong>{inv.payment_method === 'card' ? 'کارت‌خوان' : inv.payment_method === 'cash' ? 'وجه نقد' : 'امتیاز'}</strong>
                    </div>
                  </div>

                  {/* Table of items */}
                  <table className="w-full text-right text-[11px] mb-2.5 border-collapse">
                    <thead>
                      <tr className="border-b border-slate-300 print:border-black text-slate-700 print:text-black font-bold">
                        <th className="py-1">شرح کالا / خدمات</th>
                        <th className="py-1 text-center w-24">تعداد / مدت</th>
                        <th className="py-1 text-left w-24">مبلغ (تومان)</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 print:divide-black">
                      {inv.items && inv.items.length > 0 ? (
                        inv.items.map((it) => (
                          <tr key={it.id}>
                            <td className="py-1">{it.title}</td>
                            <td className="py-1 text-center font-mono">
                              {it.item_type === 'game_service' && it.billable_minutes
                                ? `${toPersianDigits(it.billable_minutes)} دقیقه`
                                : toPersianDigits(it.quantity)}
                            </td>
                            <td className="py-1 text-left font-mono font-medium">{formatPrice(it.total_price)}</td>
                          </tr>
                        ))
                      ) : (
                        <tr>
                          <td className="py-1">خدمات استفاده از بردگیم</td>
                          <td className="py-1 text-center font-mono">—</td>
                          <td className="py-1 text-left font-mono font-medium">{formatPrice(inv.game_service_fee)}</td>
                        </tr>
                      )}
                    </tbody>
                  </table>

                  {/* Totals Summary */}
                  <div className="border-t-2 border-slate-800 print:border-black pt-1.5 space-y-1 text-[11px]">
                    <div className="flex justify-between text-slate-600 print:text-black">
                      <span>جمع خدمات بازی:</span>
                      <span className="font-mono">{formatPrice(inv.game_service_fee || 0)}</span>
                    </div>
                    <div className="flex justify-between text-slate-600 print:text-black">
                      <span>جمع سفارشات بوفه:</span>
                      <span className="font-mono">{formatPrice(inv.orders_fee || 0)}</span>
                    </div>
                    {inv.discount_amount > 0 && (
                      <div className="flex justify-between text-emerald-800 print:text-black font-bold">
                        <span>تخفیف اعمال‌شده:</span>
                        <span className="font-mono">- {formatPrice(inv.discount_amount)}</span>
                      </div>
                    )}
                    <div className="flex justify-between items-center text-xs sm:text-sm font-black text-slate-900 print:text-black pt-1 border-t border-slate-200 print:border-black">
                      <span>مبلغ قابل پرداخت نهایی:</span>
                      <span className="font-mono text-sm sm:text-base font-black">{formatPrice(inv.final_amount)}</span>
                    </div>
                  </div>

                  <div className="text-center text-[10px] text-slate-400 print:text-black mt-3 border-t border-dashed border-slate-200 print:border-black pt-1.5">
                    از همراهی و انتخاب شما سپاسگزاریم • {settings?.cafe_name || 'کافه بردگیم'}
                  </div>
                </div>
              ))}
            </div>

            {/* Sticky Bottom Actions Bar */}
            <div className="p-3 border-t border-slate-200 bg-slate-50 flex items-center justify-between text-xs print:hidden shrink-0">
              <span className="text-[11px] text-slate-500 font-medium hidden sm:inline">
                پیش‌نمایش بهینه جهت چاپ رول و کاغذ فاکتور
              </span>
              <div className="flex items-center gap-2 w-full sm:w-auto justify-end">
                <button
                  type="button"
                  onClick={() => setShowReceiptPrintModal(false)}
                  className="py-1.5 px-4 bg-white border border-slate-200 hover:bg-slate-100 text-slate-700 rounded-xl text-xs font-bold transition-all"
                >
                  بستن
                </button>
                <button
                  type="button"
                  onClick={triggerBrowserPrint}
                  className="py-1.5 px-5 bg-amber-800 hover:bg-amber-900 text-white rounded-xl text-xs font-bold shadow-xs flex items-center gap-1.5 transition-all"
                >
                  <span>🖨️</span> چاپ همه رسیدها
                </button>
              </div>
            </div>

          </div>
        </div>
      )}

      {/* Single Detail Modal */}
      {viewInvoice && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-fadeIn">
          <div className="bg-white rounded-2xl shadow-2xl max-w-lg w-full p-6 border border-slate-100 max-h-[90vh] overflow-y-auto text-xs space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-slate-100">
              <div className="flex items-center gap-2">
                <span className="text-2xl">🧾</span>
                <div>
                  <h2 className="font-black text-base text-slate-900">
                    فاکتور شماره {viewInvoice.invoice_number}
                  </h2>
                  <p className="text-slate-500 font-mono text-[11px]">{formatDateTime(viewInvoice.created_at)}</p>
                </div>
              </div>
              <button onClick={() => setViewInvoice(null)} className="p-1.5 text-slate-400 hover:text-slate-700 rounded-lg">
                ✕
              </button>
            </div>

            {(viewInvoice.is_voided || viewInvoice.status === 'VOID' || viewInvoice.status === 'CANCELLED') && (
              <div className="p-3 bg-rose-50 border border-rose-200 rounded-xl text-rose-900 space-y-1">
                <div className="font-extrabold flex items-center gap-1">
                  <span>🚫</span> این فاکتور ابطال یا لغو گردیده است:
                </div>
                <div>دلیل: {viewInvoice.void_reason || '—'}</div>
                <div className="text-[10px] text-rose-700 font-mono">تاریخ ابطال: {formatDateTime(viewInvoice.voided_at || '')}</div>
              </div>
            )}

            {/* Items */}
            <div className="space-y-2">
              <div className="font-extrabold text-slate-800">اقلام و خدمات فاکتور:</div>
              <div className="divide-y divide-slate-100 border border-slate-200 rounded-xl overflow-hidden bg-slate-50/50">
                {viewInvoice.items?.map((item) => (
                  <div key={item.id} className="p-2.5 flex justify-between items-center text-[11px]">
                    <div>
                      <span className="font-bold text-slate-900">{item.title}</span>
                      {item.actual_minutes !== undefined && item.actual_minutes !== null && (
                        <span className="text-slate-500 mr-1.5">
                          ({toPersianDigits(item.actual_minutes)} دقیقه حضور ← {toPersianDigits(item.billable_minutes || 0)} دقیقه مشمول)
                        </span>
                      )}
                    </div>
                    <div className="text-left font-mono font-bold text-slate-800">
                      {formatPrice(item.total_price)}
                    </div>
                  </div>
                ))}
              </div>
            </div>

            {/* Calculations Summary */}
            <div className="space-y-2 bg-slate-50 p-3 rounded-xl border border-slate-200 text-[11px]">
              <div className="flex justify-between text-slate-600">
                <span>جمع هزینه خدمات بازی:</span>
                <span className="font-mono">{formatPrice(viewInvoice.game_service_fee || 0)}</span>
              </div>
              <div className="flex justify-between text-slate-600">
                <span>جمع سفارشات کافه:</span>
                <span className="font-mono">{formatPrice(viewInvoice.orders_fee || 0)}</span>
              </div>
              {viewInvoice.discount_amount > 0 && (
                <div className="flex justify-between text-emerald-700 font-bold">
                  <span>تخفیف اعمال‌شده:</span>
                  <span className="font-mono">- {formatPrice(viewInvoice.discount_amount)}</span>
                </div>
              )}
              <div className="flex justify-between text-slate-900 font-black text-sm pt-2 border-t border-slate-200">
                <span>مبلغ نهایی پرداختی:</span>
                <span className="font-mono text-rose-700">{formatPrice(viewInvoice.final_amount)}</span>
              </div>
            </div>

            {viewInvoice.notes && (
              <div className="p-2.5 bg-slate-50 rounded-xl text-slate-600 text-[11px]">
                <strong>یادداشت:</strong> {viewInvoice.notes}
              </div>
            )}

            <div className="pt-2 flex justify-between items-center border-t border-slate-100">
              <button
                type="button"
                onClick={() => {
                  const target = viewInvoice;
                  setViewInvoice(null);
                  handlePrintSingleInvoice(target);
                }}
                className="py-2 px-4 bg-amber-800 hover:bg-amber-900 text-white rounded-xl font-bold text-xs flex items-center gap-1.5 shadow-2xs"
              >
                <span>🖨️</span> چاپ / ذخیره فایل PDF
              </button>
              <button
                type="button"
                onClick={() => handleExportSingleInvoiceExcel(viewInvoice)}
                className="py-2 px-4 bg-emerald-700 hover:bg-emerald-800 text-white rounded-xl font-bold text-xs flex items-center gap-1.5 shadow-2xs"
                title="دانلود فایل اکسل این فاکتور شامل tblInvoices و tblItems"
              >
                <span>📥</span> خروجی اکسل
              </button>
              <button
                type="button"
                onClick={() => setViewInvoice(null)}
                className="py-2 px-5 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-xl font-bold text-xs"
              >
                بستن
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Edit Modal */}
      {editInvoice && (() => {
        const calcInterval = settings?.billing_interval_minutes || 30;
        const calcBillableMins = editGameDuration > 0 ? Math.ceil(editGameDuration / calcInterval) * calcInterval : 0;
        const calcBillableHours = calcBillableMins / 60;
        const calcGameServiceFee = editPlayerNumbers > 0 ? editPlayerNumbers * Math.round(calcBillableHours * editHourlyRate) : 0;
        const calcOrdersFee = (editCafeItems || []).reduce((acc, it) => acc + (it.total_price || ((it.quantity || 1) * (it.unit_price || 0)) || 0), 0);
        const calcSubtotal = calcGameServiceFee + calcOrdersFee;
        const calcFinalAmount = Math.max(0, calcSubtotal - (editDiscount || 0));

        return (
          <div className="fixed inset-0 z-50 flex items-center justify-center p-3 sm:p-4 bg-slate-900/60 backdrop-blur-xs animate-fadeIn">
            <form onSubmit={handleSaveEdit} className="bg-white rounded-2xl shadow-2xl max-w-2xl w-full p-5 sm:p-6 border border-slate-100 text-xs space-y-4 max-h-[92vh] overflow-y-auto">
              <div className="flex items-center justify-between pb-3 border-b border-slate-100">
                <div>
                  <div className="font-black text-sm text-slate-900 flex items-center gap-2">
                    <span>✏️ ویرایش فاکتور</span>
                    <span className="font-mono text-amber-800">{editInvoice.invoice_number}</span>
                  </div>
                  <p className="text-[11px] text-slate-500 mt-0.5">
                    امکان تغییر اقلام کافه، تعداد بازیکنان، مدت زمان بازی، تخفیف و محاسبه مجدد درآمد و مراجعین
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => setEditInvoice(null)}
                  className="text-slate-400 hover:text-slate-600 text-lg leading-none"
                >
                  ✕
                </button>
              </div>

              {/* 1. General & Payment Info */}
              <div className="bg-slate-50 p-3.5 rounded-xl border border-slate-200/80 space-y-2.5">
                <div className="font-bold text-slate-800 text-[11px] flex items-center gap-1.5">
                  <span>⚙️ اطلاعات عمومی و روش پرداخت</span>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                  <div>
                    <ShamsiDateTimePicker
                      label="تاریخ و زمان صدور فاکتور (شمسی):"
                      value={editCreatedAt}
                      onChange={(iso) => setEditCreatedAt(iso)}
                    />
                  </div>
                  <div>
                    <label className="block text-[11px] font-bold text-slate-700 mb-1">روش پرداخت:</label>
                    <select
                      value={editPaymentMethod}
                      onChange={(e) => setEditPaymentMethod(e.target.value)}
                      className="w-full px-2.5 py-1.5 bg-white border border-slate-200 rounded-lg font-medium"
                    >
                      <option value="card">💳 کارت‌خوان</option>
                      <option value="cash">💵 وجه نقد</option>
                      <option value="points">⭐ کسر امتیاز</option>
                    </select>
                  </div>
                  <div>
                    <label className="block text-[11px] font-bold text-slate-700 mb-1">مبلغ تخفیف (تومان):</label>
                    <input
                      type="number"
                      min="0"
                      value={editDiscount}
                      onChange={(e) => setEditDiscount(Number(e.target.value))}
                      className="w-full px-2.5 py-1.5 bg-white border border-slate-200 rounded-lg text-left font-mono"
                    />
                  </div>
                  <div>
                    <label className="block text-[11px] font-bold text-slate-700 mb-1">یادداشت:</label>
                    <input
                      type="text"
                      value={editNotes}
                      onChange={(e) => setEditNotes(e.target.value)}
                      className="w-full px-2.5 py-1.5 bg-white border border-slate-200 rounded-lg"
                      placeholder="یادداشت اختیاری فاکتور..."
                    />
                  </div>
                </div>
              </div>

              {/* 2. Boardgame Players & Time */}
              <div className="bg-amber-50/50 p-3.5 rounded-xl border border-amber-200/70 space-y-2.5">
                <div className="flex items-center justify-between">
                  <div className="font-bold text-amber-900 text-[11px] flex items-center gap-1.5">
                    <span>🎲 خدمات بازی بردگیم و مدت زمان حضور</span>
                  </div>
                  <span className="text-[10px] text-amber-800 font-mono font-bold">
                    سهم بازی: {formatPrice(calcGameServiceFee)}
                  </span>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                  <div>
                    <label className="block text-[11px] font-bold text-slate-700 mb-1">تعداد بازیکنان (نفر):</label>
                    <input
                      type="number"
                      min="0"
                      max="50"
                      value={editPlayerNumbers}
                      onChange={(e) => setEditPlayerNumbers(Math.max(0, Number(e.target.value)))}
                      className="w-full px-2.5 py-1.5 bg-white border border-slate-200 rounded-lg text-left font-mono font-bold"
                    />
                  </div>
                  <div>
                    <label className="block text-[11px] font-bold text-slate-700 mb-1">
                      مدت زمان بازی (دقیقه):
                      {editGameDuration > 0 && (
                        <span className="text-amber-800 text-[10px] font-normal mr-1">
                          ({toPersianDigits(Math.floor(editGameDuration / 60))}س و {toPersianDigits(Math.round(editGameDuration % 60))}د)
                        </span>
                      )}
                    </label>
                    <input
                      type="number"
                      min="0"
                      step="5"
                      value={editGameDuration}
                      onChange={(e) => setEditGameDuration(Math.max(0, Number(e.target.value)))}
                      className="w-full px-2.5 py-1.5 bg-white border border-slate-200 rounded-lg text-left font-mono font-bold"
                    />
                  </div>
                  <div>
                    <label className="block text-[11px] font-bold text-slate-700 mb-1">نرخ ساعتی هر نفر (تومان):</label>
                    <input
                      type="number"
                      min="0"
                      step="1000"
                      value={editHourlyRate}
                      onChange={(e) => setEditHourlyRate(Math.max(0, Number(e.target.value)))}
                      className="w-full px-2.5 py-1.5 bg-white border border-slate-200 rounded-lg text-left font-mono"
                    />
                  </div>
                </div>
              </div>

              {/* 3. Cafe Items */}
              <div className="bg-slate-50 p-3.5 rounded-xl border border-slate-200/80 space-y-2.5">
                <div className="flex items-center justify-between">
                  <div className="font-bold text-slate-800 text-[11px] flex items-center gap-1.5">
                    <span>🍽️ اقلام بوفه و کافه فاکتور</span>
                  </div>
                  <span className="text-[10px] text-slate-600 font-mono font-bold">
                    جمع سفارشات کافه: {formatPrice(calcOrdersFee)}
                  </span>
                </div>

                {/* Existing Cafe items */}
                {editCafeItems.length === 0 ? (
                  <div className="py-3 text-center text-slate-400 bg-white rounded-lg border border-dashed border-slate-200 text-[11px]">
                    هیچ آیتم کافه‌ای در این فاکتور ثبت نشده است. از فرم زیر برای افزودن کالا استفاده کنید.
                  </div>
                ) : (
                  <div className="space-y-1.5 max-h-40 overflow-y-auto">
                    {editCafeItems.map((item, idx) => (
                      <div
                        key={idx}
                        className="bg-white p-2.5 rounded-lg border border-slate-200 flex items-center justify-between gap-2 text-[11px]"
                      >
                        <div className="font-bold text-slate-800 flex-1 truncate">{item.title}</div>
                        <div className="text-slate-500 font-mono text-[10px] shrink-0">
                          فی: {formatPrice(item.unit_price)}
                        </div>
                        <div className="flex items-center border border-slate-200 rounded-md bg-slate-50 overflow-hidden shrink-0">
                          <button
                            type="button"
                            onClick={() => handleUpdateCafeItemQty(idx, -1)}
                            className="px-2 py-0.5 text-slate-600 hover:bg-slate-200 font-bold"
                          >
                            -
                          </button>
                          <span className="px-2 font-mono font-bold">{toPersianDigits(item.quantity)}</span>
                          <button
                            type="button"
                            onClick={() => handleUpdateCafeItemQty(idx, 1)}
                            className="px-2 py-0.5 text-slate-600 hover:bg-slate-200 font-bold"
                          >
                            +
                          </button>
                        </div>
                        <div className="font-mono font-bold text-slate-900 shrink-0 min-w-16 text-left">
                          {formatPrice(item.total_price || item.quantity * item.unit_price)}
                        </div>
                        <button
                          type="button"
                          onClick={() => handleRemoveCafeItem(idx)}
                          className="text-rose-500 hover:text-rose-700 p-1 font-bold shrink-0"
                          title="حذف قلم"
                        >
                          ✕
                        </button>
                      </div>
                    ))}
                  </div>
                )}

                {/* Add new cafe item */}
                <div className="pt-2 border-t border-slate-200/60 grid grid-cols-1 sm:grid-cols-12 gap-2 items-end">
                  <div className="sm:col-span-7">
                    <label className="block text-[10px] font-bold text-slate-600 mb-0.5">افزودن کالا از منو:</label>
                    <select
                      value={newCafeProductId}
                      onChange={(e) => setNewCafeProductId(e.target.value ? Number(e.target.value) : '')}
                      className="w-full px-2 py-1.5 bg-white border border-slate-200 rounded-lg text-xs font-medium"
                    >
                      <option value="">بدون آیتم (انتخاب کنید)</option>
                      {(productsList || [])
                        .filter((p) => p && p.is_available)
                        .map((p) => (
                          <option key={p.id} value={p.id}>
                            {p.persian_name} — {formatPrice(p.price)}
                          </option>
                        ))}
                    </select>
                  </div>
                  <div className="sm:col-span-2">
                    <label className="block text-[10px] font-bold text-slate-600 mb-0.5">تعداد:</label>
                    <input
                      type="number"
                      min="1"
                      value={newCafeQuantity}
                      onChange={(e) => setNewCafeQuantity(Math.max(1, Number(e.target.value)))}
                      className="w-full px-2 py-1.5 bg-white border border-slate-200 rounded-lg text-left font-mono"
                    />
                  </div>
                  <div className="sm:col-span-3">
                    <button
                      type="button"
                      disabled={!newCafeProductId}
                      onClick={handleAddCafeItemToEdit}
                      className="w-full py-1.5 px-3 bg-emerald-600 hover:bg-emerald-700 text-white rounded-lg font-bold disabled:opacity-50 transition-all text-xs"
                    >
                      + افزودن کالا
                    </button>
                  </div>
                </div>
              </div>

              {/* 4. Live Financial Summary Card */}
              <div className="bg-slate-900 text-white p-3.5 rounded-xl border border-slate-800 space-y-2">
                <div className="text-[11px] font-bold text-amber-400 flex items-center justify-between">
                  <span>📊 خلاصه صورت‌حساب پس از ویرایش:</span>
                  <span className="text-[10px] text-slate-400">آمار مراجعین و درآمد خودکار بازتولید می‌شود</span>
                </div>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-[11px] pt-1">
                  <div>
                    <span className="text-slate-400 block text-[10px]">سهم بازی:</span>
                    <span className="font-mono font-bold text-amber-200">{formatPrice(calcGameServiceFee)}</span>
                  </div>
                  <div>
                    <span className="text-slate-400 block text-[10px]">سفارشات کافه:</span>
                    <span className="font-mono font-bold text-emerald-200">{formatPrice(calcOrdersFee)}</span>
                  </div>
                  <div>
                    <span className="text-slate-400 block text-[10px]">تخفیف:</span>
                    <span className="font-mono font-bold text-rose-300">{formatPrice(editDiscount)}</span>
                  </div>
                  <div>
                    <span className="text-slate-400 block text-[10px]">مبلغ نهایی فاکتور:</span>
                    <span className="font-mono font-black text-amber-400 text-sm">{formatPrice(calcFinalAmount)}</span>
                  </div>
                </div>
              </div>

              {/* Footer buttons */}
              <div className="flex gap-2 pt-2 border-t border-slate-100">
                <button
                  type="button"
                  onClick={() => setEditInvoice(null)}
                  className="flex-1 py-2 px-3 bg-slate-100 hover:bg-slate-200 text-slate-600 rounded-xl font-bold"
                >
                  انصراف
                </button>
                <button
                  type="submit"
                  disabled={savingEdit}
                  className="flex-1 py-2 px-3 bg-amber-800 hover:bg-amber-900 text-white rounded-xl font-bold disabled:opacity-50 shadow-xs"
                >
                  {savingEdit ? 'در حال محاسبه و ذخیره...' : '💾 ذخیره تغییرات و محاسبه مجدد آمار'}
                </button>
              </div>
            </form>
          </div>
        );
      })()}

      {/* Void Modal */}
      {voidingInvoice && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-fadeIn">
          <form onSubmit={handleConfirmVoid} className="bg-white rounded-2xl shadow-2xl max-w-sm w-full p-5 border border-slate-100 text-xs space-y-3">
            <div className="font-black text-sm text-rose-600 pb-2 border-b border-slate-100">
              🚫 ابطال / لغو فاکتور {voidingInvoice.invoice_number}
            </div>
            <p className="text-slate-600 leading-relaxed">
              با ابطال این فاکتور، مبالغ آن بلافاصله از <strong>فروش کل روز، دریافتی تیم بردگیم و گزارشات مالی تحلیلی</strong> کسر شده و امتیازات اعطا شده مشتری معکوس می‌گردد.
            </p>
            <div>
              <label className="block text-[11px] font-bold text-slate-700 mb-1">دلیل ابطال (اختیاری):</label>
              <textarea
                rows={3}
                placeholder="دلیل ابطال، اشتباه صندوق، مرجوعی و..."
                value={voidReason}
                onChange={(e) => setVoidReason(e.target.value)}
                className="w-full px-2.5 py-1.5 bg-slate-50 border border-slate-200 rounded-lg"
              />
            </div>

            <div className="flex gap-2 pt-2 border-t border-slate-100">
              <button
                type="button"
                onClick={() => setVoidingInvoice(null)}
                className="flex-1 py-1.5 px-3 bg-slate-100 hover:bg-slate-200 text-slate-600 rounded-lg font-bold"
              >
                انصراف
              </button>
              <button
                type="submit"
                disabled={submittingVoid}
                className="flex-1 py-1.5 px-3 bg-rose-600 hover:bg-rose-700 text-white rounded-lg font-bold disabled:opacity-50"
              >
                {submittingVoid ? 'در حال ابطال...' : 'تایید ابطال فاکتور'}
              </button>
            </div>
          </form>
        </div>
      )}

      {/* ========================================================================= */}
      {/* 5. ADVANCED FILTER MODAL (1 Table, 1 Boardgame, 1+ Cafe Items) */}
      {/* ========================================================================= */}
      {showFilterModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-fadeIn">
          <div className="bg-white rounded-2xl shadow-2xl max-w-3xl w-full p-6 border border-slate-100 max-h-[90vh] overflow-y-auto text-xs space-y-5">
            {/* Modal Header */}
            <div className="flex items-center justify-between pb-3 border-b border-slate-100">
              <div className="flex items-center gap-2">
                <span className="text-2xl">🎛️</span>
                <div>
                  <h2 className="font-black text-base text-slate-900">
                    پنجره فیلتر پیشرفته فاکتورها
                  </h2>
                  <p className="text-slate-500 text-[11px]">
                    امکان فیلتر همزمان بر اساس ۱ میز، چند نوع بردگیم و ۱ یا چند قلم از منوی کافه
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setShowFilterModal(false)}
                className="p-1.5 text-slate-400 hover:text-slate-700 rounded-lg hover:bg-slate-100"
              >
                ✕
              </button>
            </div>

            {/* Filter 1: 1 Table */}
            <div className="bg-slate-50 p-4 rounded-xl border border-slate-200 space-y-2">
              <div className="flex items-center justify-between">
                <label className="font-extrabold text-slate-900 flex items-center gap-1.5">
                  <span>🪑</span>
                  <span>فیلتر میز (۱ میز):</span>
                </label>
                {modalTableId !== 'ALL' && (
                  <button
                    type="button"
                    onClick={() => setModalTableId('ALL')}
                    className="text-[11px] text-amber-800 hover:underline font-bold"
                  >
                    حذف فیلتر میز
                  </button>
                )}
              </div>
              <p className="text-[11px] text-slate-500">
                یک میز مشخص را جهت مشاهده منحصراً فاکتورهای مربوط به آن میز انتخاب فرمایید:
              </p>
              <div className="flex flex-wrap gap-1.5 pt-1">
                <button
                  type="button"
                  onClick={() => setModalTableId('ALL')}
                  className={`px-3 py-1.5 rounded-lg border text-xs font-bold transition-all ${
                    modalTableId === 'ALL'
                      ? 'bg-amber-800 text-white border-amber-900 shadow-2xs'
                      : 'bg-white text-slate-700 border-slate-200 hover:bg-slate-100'
                  }`}
                >
                  همه میزها (بدون فیلتر)
                </button>
                {tablesList.map((t) => {
                  const isSel = modalTableId === t.id;
                  return (
                    <button
                      key={t.id}
                      type="button"
                      onClick={() => setModalTableId(t.id)}
                      className={`px-3 py-1.5 rounded-lg border text-xs font-bold transition-all ${
                        isSel
                          ? 'bg-amber-800 text-white border-amber-900 shadow-2xs'
                          : 'bg-white text-slate-700 border-slate-200 hover:bg-slate-100'
                      }`}
                    >
                      میز {toPersianDigits(t.table_number)} ({toPersianDigits(t.capacity)} نفره)
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Filter 2: Multiple Boardgames */}
            <div className="bg-slate-50 p-4 rounded-xl border border-slate-200 space-y-2.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <label className="font-extrabold text-slate-900 flex items-center gap-1.5">
                  <span>🎲</span>
                  <span>فیلتر بردگیم‌ها (۱ یا چند نوع بازی رومیزی):</span>
                  {modalBoardgameIds.length > 0 && (
                    <span className="bg-amber-800 text-white text-[10px] font-bold px-2 py-0.5 rounded-full">
                      {toPersianDigits(modalBoardgameIds.length)} بازی انتخاب شده
                    </span>
                  )}
                </label>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => selectAllCurrentCategoryBoardgames(modalBoardgameCategory)}
                    className="text-[11px] text-amber-800 hover:underline font-bold"
                  >
                    انتخاب همه موارد این دسته
                  </button>
                  <span className="text-slate-300">|</span>
                  <button
                    type="button"
                    onClick={() => setModalBoardgameIds([])}
                    className="text-[11px] text-rose-700 hover:underline font-bold"
                  >
                    پاکسازی انتخاب‌های بردگیم
                  </button>
                </div>
              </div>
              <p className="text-[11px] text-slate-500">
                یک یا چند بازی رومیزی را تیک بزنید تا فاکتورهای دارای حداقل یکی از این بازی‌ها نمایش داده شوند:
              </p>

              {/* Boardgames Search & Category Pills */}
              <div className="space-y-2 pt-1">
                <input
                  type="text"
                  placeholder="🔍 جستجو در نام بردگیم‌ها (فارسی یا انگلیسی)..."
                  value={modalBoardgameSearch}
                  onChange={(e) => setModalBoardgameSearch(e.target.value)}
                  className="w-full px-3 py-2 bg-white border border-slate-200 rounded-lg text-xs"
                />

                <div className="flex flex-wrap gap-1 max-h-20 overflow-y-auto p-1 bg-white/60 rounded-lg border border-slate-200">
                  <button
                    type="button"
                    onClick={() => setModalBoardgameCategory('ALL')}
                    className={`px-2 py-1 rounded text-[11px] font-bold transition-all ${
                      modalBoardgameCategory === 'ALL'
                        ? 'bg-amber-800 text-white'
                        : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                    }`}
                  >
                    همه دسته‌ها
                  </button>
                  {Array.from(new Set(boardgamesList.map((b) => b.category).filter(Boolean))).map((cat) => (
                    <button
                      key={cat}
                      type="button"
                      onClick={() => setModalBoardgameCategory(cat)}
                      className={`px-2 py-1 rounded text-[11px] font-bold transition-all ${
                        modalBoardgameCategory === cat
                          ? 'bg-amber-800 text-white'
                          : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                      }`}
                    >
                      {cat}
                    </button>
                  ))}
                </div>
              </div>

              {/* Boardgames Checkbox Grid */}
              <div className="max-h-56 overflow-y-auto grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-2 p-2 bg-white rounded-xl border border-slate-200">
                {boardgamesList
                  .filter((b) => {
                    if (modalBoardgameCategory !== 'ALL' && b.category !== modalBoardgameCategory) return false;
                    if (modalBoardgameSearch.trim()) {
                      const s = modalBoardgameSearch.toLowerCase();
                      const matchPersian = (b.persian_name || '').toLowerCase().includes(s);
                      const matchEng = (b.name || '').toLowerCase().includes(s);
                      if (!matchPersian && !matchEng) return false;
                    }
                    return true;
                  })
                  .map((b) => {
                    const isChecked = modalBoardgameIds.includes(b.id);
                    return (
                      <label
                        key={b.id}
                        className={`flex items-start gap-2 p-2 rounded-lg border transition-all cursor-pointer select-none ${
                          isChecked
                            ? 'bg-amber-50/80 border-amber-300 text-amber-950 font-bold shadow-2xs'
                            : 'bg-slate-50/50 border-slate-200/80 hover:bg-slate-100/80 text-slate-700'
                        }`}
                      >
                        <input
                          type="checkbox"
                          checked={isChecked}
                          onChange={() => toggleModalBoardgameId(b.id)}
                          className="mt-0.5 rounded text-amber-800 focus:ring-amber-500 w-3.5 h-3.5"
                        />
                        <div className="min-w-0 flex-1">
                          <div className="font-extrabold truncate text-xs text-slate-900">
                            {b.persian_name || b.name}
                          </div>
                          {b.name && b.persian_name && (
                            <div className="text-[10px] text-slate-400 font-mono truncate">
                              {b.name}
                            </div>
                          )}
                          <div className="flex items-center gap-1.5 text-[10px] text-slate-500 mt-0.5">
                            {b.category && <span className="bg-slate-200/70 px-1 py-0.2 rounded">{b.category}</span>}
                            {(b.min_players || b.max_players) && (
                              <span>
                                {toPersianDigits(b.min_players || 1)}-{toPersianDigits(b.max_players || 4)} نفر
                              </span>
                            )}
                          </div>
                        </div>
                      </label>
                    );
                  })}
              </div>
            </div>

            {/* Filter 3: 1 or More Cafe Items */}
            <div className="bg-slate-50 p-4 rounded-xl border border-slate-200 space-y-2.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <label className="font-extrabold text-slate-900 flex items-center gap-1.5">
                  <span>☕</span>
                  <span>فیلتر اقلام کافه (۱ یا چند نوع آیتم):</span>
                  {modalProductIds.length > 0 && (
                    <span className="bg-amber-800 text-white text-[10px] font-bold px-2 py-0.5 rounded-full">
                      {toPersianDigits(modalProductIds.length)} قلم انتخاب شده
                    </span>
                  )}
                </label>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => selectAllCurrentCategoryProducts(modalProductCategory)}
                    className="text-[11px] text-amber-800 hover:underline font-bold"
                  >
                    انتخاب همه موارد این دسته
                  </button>
                  <span className="text-slate-300">|</span>
                  <button
                    type="button"
                    onClick={() => setModalProductIds([])}
                    className="text-[11px] text-rose-700 hover:underline font-bold"
                  >
                    پاکسازی انتخاب‌های کافه
                  </button>
                </div>
              </div>
              <p className="text-[11px] text-slate-500">
                یک یا چند آیتم از منوی کافه را تیک بزنید تا فاکتورهای دارای حداقل یکی از این اقلام نمایش داده شوند:
              </p>

              {/* Cafe Search & Category Pills */}
              <div className="space-y-2 pt-1">
                <input
                  type="text"
                  placeholder="🔍 جستجو در منوی کافه (مثلاً اسپرسو، پیتزا، کیک...)"
                  value={modalProductSearch}
                  onChange={(e) => setModalProductSearch(e.target.value)}
                  className="w-full px-3 py-2 bg-white border border-slate-200 rounded-lg text-xs"
                />

                <div className="flex flex-wrap gap-1 max-h-20 overflow-y-auto p-1 bg-white/60 rounded-lg border border-slate-200">
                  <button
                    type="button"
                    onClick={() => setModalProductCategory('ALL')}
                    className={`px-2 py-1 rounded text-[11px] font-bold transition-all ${
                      modalProductCategory === 'ALL'
                        ? 'bg-amber-800 text-white'
                        : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                    }`}
                  >
                    همه دسته‌ها
                  </button>
                  {Array.from(new Set(productsList.map((p) => p.category).filter(Boolean))).map((cat) => (
                    <button
                      key={cat}
                      type="button"
                      onClick={() => setModalProductCategory(cat)}
                      className={`px-2 py-1 rounded text-[11px] font-bold transition-all ${
                        modalProductCategory === cat
                          ? 'bg-amber-800 text-white'
                          : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                      }`}
                    >
                      {cat}
                    </button>
                  ))}
                </div>
              </div>

              {/* Items Checkbox Grid */}
              <div className="max-h-56 overflow-y-auto grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-2 p-2 bg-white rounded-xl border border-slate-200">
                {productsList
                  .filter((p) => {
                    if (modalProductCategory !== 'ALL' && p.category !== modalProductCategory) return false;
                    if (modalProductSearch.trim()) {
                      const s = modalProductSearch.toLowerCase();
                      const matchName = (p.persian_name || p.name).toLowerCase().includes(s);
                      if (!matchName) return false;
                    }
                    return true;
                  })
                  .map((prod) => {
                    const isChecked = modalProductIds.includes(prod.id);
                    return (
                      <label
                        key={prod.id}
                        className={`flex items-center justify-between p-2 rounded-lg cursor-pointer border text-xs transition-all ${
                          isChecked
                            ? 'bg-amber-50 border-amber-300 text-amber-950 font-bold shadow-2xs'
                            : 'bg-slate-50/50 border-slate-200 text-slate-700 hover:bg-slate-100'
                        }`}
                      >
                        <div className="flex items-center gap-2 overflow-hidden">
                          <input
                            type="checkbox"
                            checked={isChecked}
                            onChange={() => toggleModalProductId(prod.id)}
                            className="w-4 h-4 rounded text-amber-800 focus:ring-amber-500 cursor-pointer shrink-0"
                          />
                          <span className="truncate">{prod.persian_name || prod.name}</span>
                        </div>
                        <span className="text-[10px] text-slate-400 font-mono shrink-0 mr-1">
                          {formatPrice(prod.price)}
                        </span>
                      </label>
                    );
                  })}
              </div>
            </div>

            {/* Modal Actions Footer */}
            <div className="flex flex-wrap items-center justify-between gap-3 pt-3 border-t border-slate-100">
              <button
                type="button"
                onClick={handleResetModalFilters}
                className="py-2 px-4 text-xs font-bold text-slate-600 hover:text-rose-700 hover:bg-rose-50 rounded-xl transition-all"
              >
                پاکسازی همه انتخاب‌ها
              </button>

              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => setShowFilterModal(false)}
                  className="py-2 px-4 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-xl font-bold transition-all text-xs"
                >
                  انصراف
                </button>
                <button
                  type="button"
                  onClick={handleApplyFilters}
                  className="py-2 px-5 bg-amber-800 hover:bg-amber-900 text-white rounded-xl font-black shadow-xs transition-all text-xs flex items-center gap-1.5"
                >
                  <span>✓</span>
                  <span>اعمال فیلترها</span>
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

    </div>
  );
}



function ShamsiDateTimePicker({
  value,
  onChange,
  label,
  required = false,
  includeTime = true,
  className = '',
}: {
  value?: string | Date | null;
  onChange: (isoString: string) => void;
  label?: string;
  required?: boolean;
  includeTime?: boolean;
  className?: string;
}) {
  const initialParts = toJalaliParts(value || new Date());
  const [year, setYear] = useState<number>(initialParts?.jy || 1405);
  const [month, setMonth] = useState<number>(initialParts?.jm || 1);
  const [day, setDay] = useState<number>(initialParts?.jd || 1);
  const [hour, setHour] = useState<number>(initialParts?.hour ?? 12);
  const [minute, setMinute] = useState<number>(initialParts?.minute ?? 0);

  useEffect(() => {
    if (value) {
      try {
        const p = toJalaliParts(value);
        if (p && !isNaN(p.jy)) {
          setYear(p.jy);
          setMonth(p.jm);
          setDay(p.jd);
          setHour(p.hour ?? 12);
          setMinute(p.minute ?? 0);
        }
      } catch (err) {
        console.error('Error parsing value in ShamsiDateTimePicker:', err);
      }
    }
  }, [value]);

  const safeYear = Number(year) || 1405;
  const safeMonth = Math.max(1, Math.min(12, Number(month) || 1));
  const daysInMonth = Math.max(1, Math.min(31, getDaysInJalaliMonth(safeYear, safeMonth) || 30));
  const effectiveDay = Math.max(1, Math.min(daysInMonth, Number(day) || 1));

  function emitChange(y: number, m: number, d: number, h: number, min: number) {
    try {
      const sY = Number(y) || 1405;
      const sM = Math.max(1, Math.min(12, Number(m) || 1));
      const maxD = Math.max(1, Math.min(31, getDaysInJalaliMonth(sY, sM) || 30));
      const sD = Math.max(1, Math.min(maxD, Number(d) || 1));
      const sH = Math.max(0, Math.min(23, Number(h) || 0));
      const sMin = Math.max(0, Math.min(59, Number(min) || 0));
      const targetDate = fromJalaliParts(sY, sM, sD, includeTime ? sH : 12, includeTime ? sMin : 0);
      if (targetDate && !isNaN(targetDate.getTime())) {
        onChange(targetDate.toISOString());
      }
    } catch (err) {
      console.error('Error emitting Shamsi datetime change:', err);
    }
  }

  function handleSetNow() {
    try {
      const now = new Date();
      const p = toJalaliParts(now);
      setYear(p.jy);
      setMonth(p.jm);
      setDay(p.jd);
      setHour(p.hour);
      setMinute(p.minute);
      onChange(now.toISOString());
    } catch (err) {
      console.error('Error setting now in ShamsiDateTimePicker:', err);
    }
  }

  let currentJy = 1405;
  try {
    currentJy = toJalaliParts(new Date()).jy;
  } catch {}
  const yearsSet = new Set<number>();
  for (let y = currentJy - 5; y <= currentJy + 5; y++) {
    yearsSet.add(y);
  }
  if (safeYear) {
    yearsSet.add(safeYear);
  }
  const years = Array.from(yearsSet).sort((a, b) => a - b);

  let displayString: string | null = null;
  if (value) {
    if (typeof value === 'string' && value.trim()) {
      displayString = value;
    } else if (value instanceof Date && !isNaN(value.getTime())) {
      displayString = value.toISOString();
    }
  }

  return (
    <div className={'space-y-1.5 text-xs ' + className}>
      {label && (
        <div className="flex items-center justify-between">
          <label className="block font-bold text-slate-700 dark:text-slate-300">
            {label} {required && <span className="text-rose-500">*</span>}
          </label>
          <button
            type="button"
            onClick={handleSetNow}
            className="text-[10px] text-amber-700 hover:text-amber-800 dark:text-amber-400 font-bold hover:underline flex items-center gap-0.5"
          >
            <span>⏱️</span> اکنون
          </button>
        </div>
      )}

      <div className="grid grid-cols-3 gap-1.5">
        <div>
          <select
            value={effectiveDay}
            onChange={(e) => {
              const newD = Number(e.target.value);
              setDay(newD);
              emitChange(safeYear, safeMonth, newD, hour, minute);
            }}
            className="w-full px-2 py-1.5 bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-lg text-slate-800 dark:text-slate-100 font-bold text-center"
          >
            {Array.from({ length: Math.max(1, daysInMonth) }, (_, i) => i + 1).map((d) => (
              <option key={d} value={d}>
                {toPersianDigits(d)}
              </option>
            ))}
          </select>
        </div>

        <div>
          <select
            value={safeMonth}
            onChange={(e) => {
              const newM = Number(e.target.value);
              setMonth(newM);
              emitChange(safeYear, newM, effectiveDay, hour, minute);
            }}
            className="w-full px-2 py-1.5 bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-lg text-slate-800 dark:text-slate-100 font-bold text-center"
          >
            {JALALI_MONTH_NAMES.map((mName, idx) => (
              <option key={idx + 1} value={idx + 1}>
                {mName}
              </option>
            ))}
          </select>
        </div>

        <div>
          <select
            value={safeYear}
            onChange={(e) => {
              const newY = Number(e.target.value);
              setYear(newY);
              emitChange(newY, safeMonth, effectiveDay, hour, minute);
            }}
            className="w-full px-2 py-1.5 bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-lg text-slate-800 dark:text-slate-100 font-bold text-center font-mono"
          >
            {years.map((y) => (
              <option key={y} value={y}>
                {toPersianDigits(y)}
              </option>
            ))}
          </select>
        </div>
      </div>

      {includeTime && (
        <div className="flex items-center gap-1.5 pt-0.5">
          <span className="text-[11px] text-slate-500 font-medium">ساعت:</span>
          <div className="flex items-center gap-1 font-mono text-center flex-1" dir="ltr">
            <select
              value={hour}
              onChange={(e) => {
                const newH = Number(e.target.value);
                setHour(newH);
                emitChange(safeYear, safeMonth, effectiveDay, newH, minute);
              }}
              className="flex-1 px-2 py-1 bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-lg text-slate-800 dark:text-slate-100 font-bold text-center"
            >
              {Array.from({ length: 24 }, (_, i) => i).map((h) => (
                <option key={h} value={h}>
                  {String(h).padStart(2, '0')}
                </option>
              ))}
            </select>
            <span className="text-slate-400 font-bold">:</span>
            <select
              value={minute}
              onChange={(e) => {
                const newMin = Number(e.target.value);
                setMinute(newMin);
                emitChange(safeYear, safeMonth, effectiveDay, hour, newMin);
              }}
              className="flex-1 px-2 py-1 bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-lg text-slate-800 dark:text-slate-100 font-bold text-center"
            >
              {Array.from({ length: 60 }, (_, i) => i).map((m) => (
                <option key={m} value={m}>
                  {String(m).padStart(2, '0')}
                </option>
              ))}
            </select>
          </div>
        </div>
      )}

      {displayString && (
        <div className="text-[10px] text-slate-500 dark:text-slate-400 bg-amber-50/60 dark:bg-amber-950/30 px-2 py-1 rounded-md border border-amber-200/60 flex items-center justify-between">
          <span>📅 شمسی:</span>
          <strong className="text-amber-900 dark:text-amber-300">
            {toJalaliDisplay(displayString, includeTime)}
          </strong>
        </div>
      )}
    </div>
  );
}
