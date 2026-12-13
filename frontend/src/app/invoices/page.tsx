'use client';

import { useState, useEffect } from 'react';
import { api } from '@/lib/api';
import { Invoice, InvoicePlayerEntry, CafeTable, Boardgame, Product, PaymentMethod, Customer, GameServiceItem } from '@/types';
import ShamsiDateTimePicker from '@/components/ShamsiDateTimePicker';
import { toPersianDigits, formatPrice, formatNumber, formatDateTime, formatDateShamsi, formatTime, toDatetimeLocalString, fromDatetimeLocalString, JALALI_MONTH_NAMES, toJalaliParts, fromJalaliParts, getDaysInJalaliMonth, toJalaliDisplay, toJalaliDateString, useCurrencyMode, currencyLabel, toDisplay, toBase } from '@/lib/utils';
import { groupDisplayInvoiceItems } from '@/lib/orderGrouping';
import ShamsiDateFilter from '@/components/ShamsiDateFilter';
import { showToast } from '@/components/Toast';
import { useNormalCafeMode } from '@/lib/cafeMode';
import { useSettingsContext } from '@/lib/settingsContext';
import { canAccessManagement, getStoredUser } from '@/lib/auth';

function calculatePlayerFinalAmount(p: {
  duration: number;
  durationUnit: 'minutes' | 'hours';
  hourlyRate: number | '';
  discountType: 'percent' | 'fixed';
  discount: number;
}): number {
  const dur = Math.max(0, Number(p.duration || 0));
  const hours = p.durationUnit === 'hours' ? dur : dur / 60;
  const rate = Math.max(0, Number(p.hourlyRate === '' ? 0 : p.hourlyRate));
  const gross = Math.round(hours * rate);
  const discVal = Math.max(0, Number(p.discount || 0));
  const discAmt =
    p.discountType === 'percent'
      ? Math.round(gross * (Math.min(100, discVal) / 100))
      : Math.round(discVal);
  return Math.max(0, gross - discAmt);
}

function extractPlayersFromInvoice(inv: Invoice, defaultNonMemberRate: number = 80000): InvoicePlayerEntry[] {
  if (Array.isArray(inv.players) && inv.players.length > 0) {
    return inv.players.map((p: any, idx: number) => {
      const entry: InvoicePlayerEntry = {
        name: p.name ?? `بازیکن ${idx + 1}`,
        membershipStatus: p.membershipStatus === 'member' ? 'member' : 'non_member',
        membershipId: p.membershipId || '',
        duration: Number(p.duration || 60),
        durationUnit: p.durationUnit === 'hours' ? 'hours' : 'minutes',
        hourlyRate: p.hourlyRate !== undefined && p.hourlyRate !== null ? Number(p.hourlyRate) : defaultNonMemberRate,
        discountType: p.discountType === 'fixed' ? 'fixed' : 'percent',
        discount: Number(p.discount || 0),
        finalAmount: 0,
      };
      entry.finalAmount =
        p.finalAmount !== undefined && p.finalAmount !== null
          ? Number(p.finalAmount)
          : calculatePlayerFinalAmount(entry);
      return entry;
    });
  }

  const gsItems = (inv.items || []).filter(
    (it) => it.item_type === 'game_service' && !(it.notes && it.notes.includes('[EXTRA_SERVICE]'))
  );
  for (const it of gsItems) {
    if (it.notes && (it.notes.trim().startsWith('{') || it.notes.trim().startsWith('['))) {
      try {
        const parsed = JSON.parse(it.notes);
        const list = Array.isArray(parsed) ? parsed : parsed?.players;
        if (Array.isArray(list) && list.length > 0) {
          return list.map((p: any, idx: number) => {
            const entry: InvoicePlayerEntry = {
              name: p.name ?? `بازیکن ${idx + 1}`,
              membershipStatus: p.membershipStatus === 'member' ? 'member' : 'non_member',
              membershipId: p.membershipId || '',
              duration: Number(p.duration || 60),
              durationUnit: p.durationUnit === 'hours' ? 'hours' : 'minutes',
              hourlyRate: p.hourlyRate !== undefined && p.hourlyRate !== null ? Number(p.hourlyRate) : defaultNonMemberRate,
              discountType: p.discountType === 'fixed' ? 'fixed' : 'percent',
              discount: Number(p.discount || 0),
              finalAmount: 0,
            };
            entry.finalAmount =
              p.finalAmount !== undefined && p.finalAmount !== null
                ? Number(p.finalAmount)
                : calculatePlayerFinalAmount(entry);
            return entry;
          });
        }
      } catch {}
    }
  }

  if (gsItems.length > 0) {
    return gsItems.map((it, idx) => {
      const dur = Number(it.actual_minutes || it.billable_minutes || 60);
      const rate = Number(it.unit_price || defaultNonMemberRate);
      return {
        name: (it.title || '').replace('سرویس بازی', '').replace('ورودی بردگیم', '').replace(/[()-]/g, '').trim() || `بازیکن ${idx + 1}`,
        membershipStatus: 'non_member',
        membershipId: '',
        duration: dur,
        durationUnit: 'minutes',
        hourlyRate: rate,
        discountType: 'percent',
        discount: 0,
        finalAmount: Number(it.total_price || Math.round((dur / 60) * rate)),
      };
    });
  }

  return [];
}


function extractExtraGameServicesFromInvoice(inv: Invoice): Array<{
  id?: number;
  game_service_id?: number;
  title: string;
  quantity: number;
  unit_price: number;
  total_price: number;
  notes?: string;
}> {
  return (inv.items || [])
    .filter((it) => it.item_type === 'game_service' && it.notes && it.notes.includes('[EXTRA_SERVICE]'))
    .map((it) => ({
      id: it.id,
      game_service_id: it.game_service_id,
      title: it.title || 'خدمت بردگیم',
      quantity: Number(it.quantity || 1),
      unit_price: Number(it.price_at_time_of_invoice ?? it.unit_price ?? 0),
      total_price: Number(it.total_price || (Number(it.quantity || 1) * Number(it.unit_price || 0))),
      notes: (it.notes || '').replace('[EXTRA_SERVICE]', '').trim(),
    }));
}

function getTableDisplayName(table?: CafeTable | null) {
  if (!table) return 'سفارش ثبت‌شده قبلی (بدون میز)';
  if (table.name && table.name.trim()) {
    return `${table.name.trim()} (میز ${toPersianDigits(table.table_number)})`;
  }
  return `میز ${toPersianDigits(table.table_number)}`;
}

const INVOICE_FETCH_PAGE_SIZE = 500;

async function fetchAllInvoices(params: Record<string, any> = {}): Promise<Invoice[]> {
  const allInvoices: Invoice[] = [];
  let skip = 0;

  while (true) {
    const page = await api.invoices.list({
      ...params,
      skip,
      limit: INVOICE_FETCH_PAGE_SIZE,
    });
    allInvoices.push(...page);
    if (page.length < INVOICE_FETCH_PAGE_SIZE) break;
    skip += INVOICE_FETCH_PAGE_SIZE;
  }

  return allInvoices;
}

export default function InvoicesPage() {
  useCurrencyMode();
  const normalCafeMode = useNormalCafeMode();
  const settingsContext = useSettingsContext();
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
  const [editPlayers, setEditPlayers] = useState<InvoicePlayerEntry[]>([]);
  const [newCafeProductId, setNewCafeProductId] = useState<number | ''>('');
  const [newCafeQuantity, setNewCafeQuantity] = useState<number>(1);

  // Void/Cancel Modal
  const [voidingInvoice, setVoidingInvoice] = useState<Invoice | null>(null);
  const [voidReason, setVoidReason] = useState('');
  const [submittingVoid, setSubmittingVoid] = useState(false);

  // Advanced Filter Options (Tables, Boardgames, Cafe Products, Payment Methods)
  const [tablesList, setTablesList] = useState<CafeTable[]>([]);
  const [boardgamesList, setBoardgamesList] = useState<Boardgame[]>([]);
  const [productsList, setProductsList] = useState<Product[]>([]);
  const [paymentMethodsList, setPaymentMethodsList] = useState<PaymentMethod[]>([]);
  const [customersList, setCustomersList] = useState<Customer[]>([]);
  const [gameServicesList, setGameServicesList] = useState<GameServiceItem[]>([]);

  // Extended Edit Modal state for extra game services & manual tax
  const [editGameServices, setEditGameServices] = useState<Array<{
    id?: number;
    game_service_id?: number;
    title: string;
    quantity: number;
    unit_price: number;
    total_price: number;
  }>>([]);
  const [newEditServiceId, setNewEditServiceId] = useState<number | ''>('');
  const [newEditServiceTitle, setNewEditServiceTitle] = useState('');
  const [newEditServicePrice, setNewEditServicePrice] = useState<number | ''>('');
  const [newEditServiceQty, setNewEditServiceQty] = useState<number>(1);
  const [newCafeCustomTitle, setNewCafeCustomTitle] = useState('');
  const [newCafeCustomPrice, setNewCafeCustomPrice] = useState<number | ''>('');
  const [editTaxEnabled, setEditTaxEnabled] = useState<boolean>(false);
  const [editTaxMode, setEditTaxMode] = useState<'percent' | 'fixed'>('percent');
  const [editTaxRate, setEditTaxRate] = useState<number>(0);
  const [editTaxAmount, setEditTaxAmount] = useState<number>(0);
  const [editClubSearchRow, setEditClubSearchRow] = useState<number | null>(null);
  const [editClubQuery, setEditClubQuery] = useState<string>('');

  // ============================================================================
  // Manual / Historical Invoice Modal State (ثبت فاکتور دستی / قدیمی)
  // ============================================================================
  const [showManualModal, setShowManualModal] = useState(false);
  const [savingManual, setSavingManual] = useState(false);
  const [manualCreatedAt, setManualCreatedAt] = useState('');
  const [manualCheckoutTime, setManualCheckoutTime] = useState('');
  const [manualTableId, setManualTableId] = useState<number | ''>('');
  const [manualBoardgameId, setManualBoardgameId] = useState<number | ''>('');
  const [manualCustomerId, setManualCustomerId] = useState<number | ''>('');
  const [manualIsNonBoardgame, setManualIsNonBoardgame] = useState(false);
  const [manualPaymentMethod, setManualPaymentMethod] = useState('card');
  const [manualDiscount, setManualDiscount] = useState<number>(0);
  const [manualTaxEnabled, setManualTaxEnabled] = useState<boolean>(false);
  const [manualTaxMode, setManualTaxMode] = useState<'percent' | 'fixed'>('percent');
  const [manualTaxRate, setManualTaxRate] = useState<number>(9);
  const [manualTaxAmount, setManualTaxAmount] = useState<number>(0);
  const [manualDeductInventory, setManualDeductInventory] = useState<boolean>(false);
  const [manualNotes, setManualNotes] = useState('');
  const [manualPlayers, setManualPlayers] = useState<InvoicePlayerEntry[]>([]);
  const [manualClubSearchRow, setManualClubSearchRow] = useState<number | null>(null);
  const [manualClubQuery, setManualClubQuery] = useState<string>('');
  const [manualCafeItems, setManualCafeItems] = useState<Array<{
    product_id?: number;
    title: string;
    quantity: number;
    unit_price: number;
    total_price: number;
  }>>([]);
  const [manualNewCafeProdId, setManualNewCafeProdId] = useState<number | ''>('');
  const [manualNewCafeTitle, setManualNewCafeTitle] = useState('');
  const [manualNewCafePrice, setManualNewCafePrice] = useState<number | ''>('');
  const [manualNewCafeQty, setManualNewCafeQty] = useState<number>(1);
  const [manualGameServices, setManualGameServices] = useState<Array<{
    game_service_id?: number;
    title: string;
    quantity: number;
    unit_price: number;
    total_price: number;
  }>>([]);
  const [manualNewServiceId, setManualNewServiceId] = useState<number | ''>('');
  const [manualNewServiceTitle, setManualNewServiceTitle] = useState('');
  const [manualNewServicePrice, setManualNewServicePrice] = useState<number | ''>('');
  const [manualNewServiceQty, setManualNewServiceQty] = useState<number>(1);

  function getPaymentMethodDisplayName(code: string | undefined): string {
    if (!code) return '—';
    const match = paymentMethodsList.find(
      (pm) => pm.code.toLowerCase() === code.toLowerCase() || pm.name.toLowerCase() === code.toLowerCase()
    );
    if (match) return match.name;
    const c = code.toLowerCase();
    if (c === 'card') return 'کارت‌خوان';
    if (c === 'cash') return 'وجه نقد';
    if (c === 'points') return 'امتیاز باشگاه';
    return code;
  }

  function renderPaymentMethodBadge(code: string | undefined) {
    if (!code) return <span className="text-slate-400">—</span>;
    const name = getPaymentMethodDisplayName(code);
    const c = code.toLowerCase();
    let icon = '💳';
    if (c === 'cash' || c.includes('cash') || c.includes('نقد')) icon = '💵';
    else if (c === 'points' || c.includes('point') || c.includes('امتیاز')) icon = '⭐';
    else if (c.includes('bank') || c.includes('transfer') || c.includes('حواله') || c.includes('انتقال')) icon = '🏦';
    else if (c.includes('online') || c.includes('snapp') || c.includes('اینترنتی')) icon = '🌐';
    return `${icon} ${name}`;
  }

  // Kitchen Dispatch Confirmation Modal State
  const [kitchenConfirmModal, setKitchenConfirmModal] = useState<{
    isOpen: boolean;
    diffs: any[];
    dispatching: boolean;
  }>({ isOpen: false, diffs: [], dispatching: false });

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
      const [data, sett, tList, bgList, pList, pmList, cList, gsList] = await Promise.all([
        fetchAllInvoices(mode === 'DELETED' ? { only_deleted: true } : {}),
        (settingsContext?.getSettings() ?? Promise.resolve(null)).catch(() => null),
        api.tables.list().catch(() => []),
        normalCafeMode ? Promise.resolve([]) : api.boardgames.list().catch(() => []),
        api.products.list().catch(() => []),
        api.paymentMethods.list().catch(() => []),
        api.customers.list().catch(() => []),
        normalCafeMode ? Promise.resolve([]) : api.gameServices.list().catch(() => [])
      ]);
      setInvoices(data);
      setSelectedIds([]);
      if (sett) setSettings(sett);
      if (tList) setTablesList(tList);
      if (bgList) setBoardgamesList(bgList);
      if (pList) setProductsList(pList);
      if (pmList) setPaymentMethodsList(pmList);
      if (cList) setCustomersList(cList);
      if (gsList) setGameServicesList(gsList);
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

      const defaultNonMemberRate =
        settings?.non_member_hourly_rate ??
        settings?.game_service_hourly_price_per_person ??
        settings?.hourly_rate_per_person ??
        80000;

      const extractedPlayers = extractPlayersFromInvoice(detailedInv, defaultNonMemberRate);
      if (extractedPlayers.length > 0) {
        setEditPlayers(extractedPlayers);
      } else if (!detailedInv.is_non_boardgame) {
        const dur = Number((detailedInv.session as any)?.duration_minutes || 60);
        setEditPlayers([
          {
            name: 'بازیکن ۱',
            membershipStatus: 'non_member',
            membershipId: '',
            duration: dur > 0 ? dur : 60,
            durationUnit: 'minutes',
            hourlyRate: defaultNonMemberRate,
            discountType: 'percent',
            discount: 0,
            finalAmount: Math.round(((dur > 0 ? dur : 60) / 60) * defaultNonMemberRate),
          },
        ]);
      } else {
        setEditPlayers([]);
      }

      setEditGameServices(extractExtraGameServicesFromInvoice(detailedInv));
      setEditTaxEnabled(Boolean(detailedInv.tax_enabled));
      setEditTaxMode('percent');
      setEditTaxRate(Number(detailedInv.tax_rate ?? settings?.tax_percent ?? 9));
      setEditTaxAmount(Number(detailedInv.tax_amount ?? 0));
      setNewCafeProductId('');
      setNewCafeCustomTitle('');
      setNewCafeCustomPrice('');
      setNewCafeQuantity(1);
      setNewEditServiceId('');
      setNewEditServiceTitle('');
      setNewEditServicePrice('');
      setNewEditServiceQty(1);
    } catch (err: any) {
      console.error('Error opening edit modal:', err);
    }
  }

  function handleAddCafeItemToEdit() {
    const prod = newCafeProductId ? productsList.find((p) => p.id === Number(newCafeProductId)) : undefined;
    const title = (newCafeCustomTitle || '').trim() || (prod ? (prod.persian_name || prod.name) : '');
    if (!title) {
      showToast('لطفاً یک کالا از منو انتخاب کنید یا نام آیتم را وارد نمایید', 'error');
      return;
    }
    const qty = Math.max(1, Number(newCafeQuantity || 1));
    const unitP = newCafeCustomPrice !== '' ? Math.max(0, Number(newCafeCustomPrice)) : Number(prod?.price || 0);
    const totP = Math.round(qty * unitP);

    setEditCafeItems((prev) => [
      ...prev,
      {
        product_id: prod?.id,
        title,
        quantity: qty,
        unit_price: unitP,
        total_price: totP,
      },
    ]);
    setNewCafeProductId('');
    setNewCafeCustomTitle('');
    setNewCafeCustomPrice('');
    setNewCafeQuantity(1);
  }

  function handleUpdateCafeItemPrice(index: number, newPrice: number) {
    setEditCafeItems((prev) => {
      const copy = [...prev];
      const item = { ...copy[index] };
      item.unit_price = Math.max(0, Number(newPrice || 0));
      item.total_price = Math.round(item.quantity * item.unit_price);
      copy[index] = item;
      return copy;
    });
  }

  function handleAddEditGameService() {
    const gsObj = newEditServiceId ? gameServicesList.find((g) => g.id === Number(newEditServiceId)) : undefined;
    const title = (newEditServiceTitle || '').trim() || (gsObj ? gsObj.name : '');
    if (!title) {
      showToast('لطفاً خدمت بردگیم را انتخاب کنید یا عنوان خدمت (مثلاً اجاره بازی / حق سرویس) را بنویسید', 'error');
      return;
    }
    const qty = Math.max(1, Number(newEditServiceQty || 1));
    const unitP = newEditServicePrice !== '' ? Math.max(0, Number(newEditServicePrice)) : Number(gsObj?.price || 0);
    setEditGameServices((prev) => [
      ...prev,
      {
        game_service_id: gsObj?.id,
        title,
        quantity: qty,
        unit_price: unitP,
        total_price: Math.round(qty * unitP),
      },
    ]);
    setNewEditServiceId('');
    setNewEditServiceTitle('');
    setNewEditServicePrice('');
    setNewEditServiceQty(1);
  }

  function handleUpdateEditGameService(index: number, patch: Partial<{ title: string; quantity: number; unit_price: number }>) {
    setEditGameServices((prev) => {
      const copy = [...prev];
      const item = { ...copy[index], ...patch };
      item.quantity = Math.max(1, Number(item.quantity || 1));
      item.unit_price = Math.max(0, Number(item.unit_price || 0));
      item.total_price = Math.round(item.quantity * item.unit_price);
      copy[index] = item;
      return copy;
    });
  }

  function handleRemoveEditGameService(index: number) {
    setEditGameServices((prev) => prev.filter((_, idx) => idx !== index));
  }

  function handleLinkClubMemberToEditPlayer(index: number, cust: Customer) {
    const { memberRate, memberDiscountPct } = getSettingsRates();
    const tierDisc = cust.membership_level?.discount_percent ?? memberDiscountPct;
    setEditPlayers((prev) => {
      const copy = [...prev];
      const current: InvoicePlayerEntry = {
        ...copy[index],
        customer_id: cust.id,
        name: cust.name || copy[index].name,
        phone: cust.phone || '',
        membershipStatus: 'member',
        membershipId: cust.phone || cust.name,
        membershipLevelName: cust.membership_level?.persian_name || 'عضو باشگاه',
        hourlyRate: copy[index].hourlyRate || memberRate,
        discountType: 'percent',
        discount: Number(tierDisc || 0),
        finalAmount: 0,
      };
      current.finalAmount = calculatePlayerFinalAmount(current);
      copy[index] = current;
      return copy;
    });
    setEditClubSearchRow(null);
    setEditClubQuery('');
  }

  // ============================================================================
  // Manual / Historical Invoice Functions
  // ============================================================================
  function openManualInvoiceModal() {
    const nowIso = new Date().toISOString();
    const { nonMemberRate } = getSettingsRates();
    const defaultTaxEn = Boolean(settings?.tax_enabled);
    const defaultTaxRate = Number(settings?.tax_percent ?? settings?.tax_rate ?? 9);

    setManualCreatedAt(nowIso);
    setManualCheckoutTime(nowIso);
    setManualTableId(tablesList.length > 0 ? tablesList[0].id : '');
    setManualBoardgameId(boardgamesList.length > 0 ? boardgamesList[0].id : '');
    setManualCustomerId('');
    setManualIsNonBoardgame(false);
    setManualPaymentMethod(paymentMethodsList.length > 0 ? paymentMethodsList[0].code : 'card');
    setManualDiscount(0);
    setManualTaxEnabled(defaultTaxEn);
    setManualTaxMode('percent');
    setManualTaxRate(defaultTaxRate);
    setManualTaxAmount(0);
    setManualDeductInventory(false);
    setManualNotes('');
    setManualPlayers([
      {
        name: 'بازیکن ۱',
        membershipStatus: 'non_member',
        membershipId: '',
        duration: 60,
        durationUnit: 'minutes',
        hourlyRate: nonMemberRate,
        discountType: 'percent',
        discount: 0,
        finalAmount: nonMemberRate,
      },
    ]);
    setManualCafeItems([]);
    setManualGameServices([]);
    setManualNewCafeProdId('');
    setManualNewCafeTitle('');
    setManualNewCafePrice('');
    setManualNewCafeQty(1);
    setManualNewServiceId('');
    setManualNewServiceTitle('');
    setManualNewServicePrice('');
    setManualNewServiceQty(1);
    setShowManualModal(true);
  }

  function handleAddManualPlayerRow() {
    const { nonMemberRate } = getSettingsRates();
    setManualPlayers((prev) => {
      const nextIdx = prev.length + 1;
      const newRow: InvoicePlayerEntry = {
        name: `بازیکن ${toPersianDigits(nextIdx)}`,
        membershipStatus: 'non_member',
        membershipId: '',
        duration: 60,
        durationUnit: 'minutes',
        hourlyRate: nonMemberRate,
        discountType: 'percent',
        discount: 0,
        finalAmount: nonMemberRate,
      };
      newRow.finalAmount = calculatePlayerFinalAmount(newRow);
      return [...prev, newRow];
    });
  }

  function handleRemoveManualPlayerRow(index: number) {
    setManualPlayers((prev) => prev.filter((_, idx) => idx !== index));
  }

  function handleUpdateManualPlayerRow(index: number, patch: Partial<InvoicePlayerEntry>) {
    const { memberRate, nonMemberRate, memberDiscountPct } = getSettingsRates();
    setManualPlayers((prev) => {
      const copy = [...prev];
      const current = { ...copy[index], ...patch };

      if (patch.membershipStatus !== undefined && patch.membershipStatus !== copy[index].membershipStatus) {
        if (patch.membershipStatus === 'member') {
          current.hourlyRate = memberRate;
          current.discountType = 'percent';
          current.discount = memberDiscountPct;
        } else {
          current.customer_id = undefined;
          current.membershipId = '';
          current.membershipLevelName = undefined;
          current.hourlyRate = nonMemberRate;
          current.discountType = 'percent';
          current.discount = 0;
        }
      }

      current.finalAmount = calculatePlayerFinalAmount(current);
      copy[index] = current;
      return copy;
    });
  }

  function handleLinkClubMemberToManualPlayer(index: number, cust: Customer) {
    const { memberRate, memberDiscountPct } = getSettingsRates();
    const tierDisc = cust.membership_level?.discount_percent ?? memberDiscountPct;
    setManualPlayers((prev) => {
      const copy = [...prev];
      const current: InvoicePlayerEntry = {
        ...copy[index],
        customer_id: cust.id,
        name: cust.name || copy[index].name,
        phone: cust.phone || '',
        membershipStatus: 'member',
        membershipId: cust.phone || cust.name,
        membershipLevelName: cust.membership_level?.persian_name || 'عضو باشگاه',
        hourlyRate: copy[index].hourlyRate || memberRate,
        discountType: 'percent',
        discount: Number(tierDisc || 0),
        finalAmount: 0,
      };
      current.finalAmount = calculatePlayerFinalAmount(current);
      copy[index] = current;
      return copy;
    });
    if (!manualCustomerId) {
      setManualCustomerId(cust.id);
    }
    setManualClubSearchRow(null);
    setManualClubQuery('');
  }

  function handleAddManualCafeItem() {
    const prod = manualNewCafeProdId ? productsList.find((p) => p.id === Number(manualNewCafeProdId)) : undefined;
    const title = (manualNewCafeTitle || '').trim() || (prod ? (prod.persian_name || prod.name) : '');
    if (!title) {
      showToast('لطفاً یک آیتم از منوی کافه انتخاب کنید یا نام آیتم را وارد نمایید', 'error');
      return;
    }
    const qty = Math.max(1, Number(manualNewCafeQty || 1));
    const unitP = manualNewCafePrice !== '' ? Math.max(0, Number(manualNewCafePrice)) : Number(prod?.price || 0);
    setManualCafeItems((prev) => [
      ...prev,
      {
        product_id: prod?.id,
        title,
        quantity: qty,
        unit_price: unitP,
        total_price: Math.round(qty * unitP),
      },
    ]);
    setManualNewCafeProdId('');
    setManualNewCafeTitle('');
    setManualNewCafePrice('');
    setManualNewCafeQty(1);
  }

  function handleUpdateManualCafeItem(index: number, patch: Partial<{ title: string; quantity: number; unit_price: number }>) {
    setManualCafeItems((prev) => {
      const copy = [...prev];
      const item = { ...copy[index], ...patch };
      item.quantity = Math.max(1, Number(item.quantity || 1));
      item.unit_price = Math.max(0, Number(item.unit_price || 0));
      item.total_price = Math.round(item.quantity * item.unit_price);
      copy[index] = item;
      return copy;
    });
  }

  function handleRemoveManualCafeItem(index: number) {
    setManualCafeItems((prev) => prev.filter((_, idx) => idx !== index));
  }

  function handleAddManualGameService() {
    const gsObj = manualNewServiceId ? gameServicesList.find((g) => g.id === Number(manualNewServiceId)) : undefined;
    const title = (manualNewServiceTitle || '').trim() || (gsObj ? gsObj.name : '');
    if (!title) {
      showToast('لطفاً خدمت بردگیم را انتخاب کنید یا عنوان خدمت (مثلاً اجاره بازی / حق سرویس) را بنویسید', 'error');
      return;
    }
    const qty = Math.max(1, Number(manualNewServiceQty || 1));
    const unitP = manualNewServicePrice !== '' ? Math.max(0, Number(manualNewServicePrice)) : Number(gsObj?.price || 0);
    setManualGameServices((prev) => [
      ...prev,
      {
        game_service_id: gsObj?.id,
        title,
        quantity: qty,
        unit_price: unitP,
        total_price: Math.round(qty * unitP),
      },
    ]);
    setManualNewServiceId('');
    setManualNewServiceTitle('');
    setManualNewServicePrice('');
    setManualNewServiceQty(1);
  }

  function handleUpdateManualGameService(index: number, patch: Partial<{ title: string; quantity: number; unit_price: number }>) {
    setManualGameServices((prev) => {
      const copy = [...prev];
      const item = { ...copy[index], ...patch };
      item.quantity = Math.max(1, Number(item.quantity || 1));
      item.unit_price = Math.max(0, Number(item.unit_price || 0));
      item.total_price = Math.round(item.quantity * item.unit_price);
      copy[index] = item;
      return copy;
    });
  }

  function handleRemoveManualGameService(index: number) {
    setManualGameServices((prev) => prev.filter((_, idx) => idx !== index));
  }

  async function handleCreateManualInvoice(e: React.FormEvent) {
    e.preventDefault();
    if (!manualIsNonBoardgame && manualPlayers.length === 0 && manualGameServices.length === 0 && manualCafeItems.length === 0) {
      showToast('لطفاً حداقل یک بازیکن، یک سفارش کافه یا یک خدمت بردگیم وارد نمایید', 'error');
      return;
    }
    for (let i = 0; i < manualPlayers.length; i++) {
      const p = manualPlayers[i];
      const rNum = toPersianDigits(i + 1);
      if (!p.duration || Number(p.duration) <= 0) {
        showToast(`مدت زمان بازی برای بازیکن ردیف ${rNum} باید بزرگتر از صفر باشد`, 'error');
        return;
      }
      if (p.hourlyRate === '' || p.hourlyRate === undefined || Number(p.hourlyRate) < 0) {
        showToast(`نرخ ساعتی برای بازیکن ردیف ${rNum} نمی‌تواند خالی یا منفی باشد`, 'error');
        return;
      }
    }

    setSavingManual(true);
    try {
      const created = await api.invoices.createManual({
        created_at: manualCreatedAt ? safeIsoString(manualCreatedAt) : undefined,
        checkout_time: manualCheckoutTime ? safeIsoString(manualCheckoutTime) : (manualCreatedAt ? safeIsoString(manualCreatedAt) : undefined),
        table_id: manualTableId !== '' ? Number(manualTableId) : undefined,
        boardgame_id: !manualIsNonBoardgame && manualBoardgameId !== '' ? Number(manualBoardgameId) : undefined,
        customer_id: manualCustomerId !== '' ? Number(manualCustomerId) : undefined,
        is_non_boardgame: manualIsNonBoardgame,
        is_manual: true,
        is_historical: true,
        payment_method: manualPaymentMethod,
        payment_status: 'paid',
        status: 'PAID',
        players: manualIsNonBoardgame
          ? []
          : manualPlayers.map((p, idx) => ({
              name: (p.name || '').trim() || `بازیکن ${idx + 1}`,
              customer_id: p.customer_id,
              phone: p.phone || p.membershipId || '',
              membershipStatus: p.membershipStatus,
              membershipId: (p.membershipId || '').trim(),
              membershipLevelName: p.membershipLevelName,
              duration: Number(p.duration),
              durationUnit: p.durationUnit,
              hourlyRate: Number(p.hourlyRate),
              price_at_time_of_invoice: Number(p.hourlyRate),
              discountType: p.discountType,
              discount: Number(p.discount || 0),
              finalAmount: calculatePlayerFinalAmount(p),
            })),
        game_service_items: manualGameServices.map((gs) => ({
          item_type: 'game_service',
          game_service_id: gs.game_service_id,
          title: gs.title,
          quantity: Number(gs.quantity),
          unit_price: Number(gs.unit_price),
          price_at_time_of_invoice: Number(gs.unit_price),
          total_price: Math.round(Number(gs.quantity) * Number(gs.unit_price)),
        })),
        cafe_items: manualCafeItems.map((ci) => ({
          item_type: 'product',
          product_id: ci.product_id,
          title: ci.title,
          quantity: Number(ci.quantity),
          unit_price: Number(ci.unit_price),
          price_at_time_of_invoice: Number(ci.unit_price),
          total_price: Math.round(Number(ci.quantity) * Number(ci.unit_price)),
        })),
        discount_amount: Math.max(0, Number(manualDiscount || 0)),
        tax_enabled: manualTaxEnabled,
        tax_mode: manualTaxMode,
        tax_rate: manualTaxMode === 'percent' ? Math.max(0, Number(manualTaxRate || 0)) : 0,
        tax_amount: manualTaxMode === 'fixed' ? Math.max(0, Number(manualTaxAmount || 0)) : 0,
        deduct_inventory: manualDeductInventory,
        notes: manualNotes.trim() || 'فاکتور دستی / قدیمی',
      });

      showToast(`فاکتور دستی ${created.invoice_number} با موفقیت در تاریخ انتخابی ثبت شد`, 'success');
      setShowManualModal(false);
      await loadInvoices(viewMode);
    } catch (err: any) {
      showToast(err.message || 'خطا در ثبت فاکتور دستی', 'error');
    } finally {
      setSavingManual(false);
    }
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

  function computeInvoiceKitchenDiffs(invoice: Invoice, currentCafeItems: any[]) {
    let lastDispatched: Record<string, number> = {};
    if ((invoice as any).last_dispatched_kitchen_items) {
      try {
        lastDispatched = JSON.parse((invoice as any).last_dispatched_kitchen_items);
      } catch {
        lastDispatched = {};
      }
    } else {
      const origProds = (invoice.items || []).filter((it: any) => it.item_type === 'product');
      for (const it of origProds) {
        const t = it.title || 'کالای کافه';
        lastDispatched[t] = (lastDispatched[t] || 0) + Number(it.quantity || 1);
      }
    }

    const currentDict: Record<string, number> = {};
    for (const it of currentCafeItems) {
      const t = it.title || 'کالای کافه';
      currentDict[t] = (currentDict[t] || 0) + Number(it.quantity || 1);
    }

    const allKeys = Array.from(new Set([...Object.keys(lastDispatched), ...Object.keys(currentDict)]));
    const diffs: any[] = [];
    for (const k of allKeys) {
      const oldQ = Number(lastDispatched[k] || 0);
      const newQ = Number(currentDict[k] || 0);
      const delta = Math.round((newQ - oldQ) * 100) / 100;
      if (delta !== 0) {
        let cType = 'added';
        if (oldQ === 0 && newQ > 0) cType = 'added';
        else if (oldQ > 0 && newQ > oldQ) cType = 'increased';
        else if (newQ === 0 && oldQ > 0) cType = 'cancelled';
        else cType = 'decreased';

        diffs.push({
          title: k,
          old_quantity: oldQ,
          new_quantity: newQ,
          delta,
          change_type: cType,
        });
      }
    }
    return diffs;
  }

  function getSettingsRates() {
    const baseRate =
      settings?.game_service_hourly_price_per_person ??
      settings?.hourly_rate_per_person ??
      80000;
    const memberRate = settings?.member_hourly_rate ?? baseRate;
    const nonMemberRate = settings?.non_member_hourly_rate ?? baseRate;
    const memberDiscountPct = settings?.membership_discount_percent ?? 0;
    return { memberRate, nonMemberRate, memberDiscountPct };
  }

  function handleAddPlayerRow() {
    const { nonMemberRate } = getSettingsRates();
    setEditPlayers((prev) => {
      const nextIdx = prev.length + 1;
      const newRow: InvoicePlayerEntry = {
        name: `بازیکن ${toPersianDigits(nextIdx)}`,
        membershipStatus: 'non_member',
        membershipId: '',
        duration: 60,
        durationUnit: 'minutes',
        hourlyRate: nonMemberRate,
        discountType: 'percent',
        discount: 0,
        finalAmount: nonMemberRate,
      };
      newRow.finalAmount = calculatePlayerFinalAmount(newRow);
      return [...prev, newRow];
    });
  }

  function handleRemovePlayerRow(index: number) {
    setEditPlayers((prev) => prev.filter((_, idx) => idx !== index));
  }

  function handleUpdatePlayerRow(index: number, patch: Partial<InvoicePlayerEntry>) {
    const { memberRate, nonMemberRate, memberDiscountPct } = getSettingsRates();
    setEditPlayers((prev) => {
      const copy = [...prev];
      const current = { ...copy[index], ...patch };

      // Automatically update hourlyRate and membership discount when membershipStatus changes
      if (patch.membershipStatus !== undefined && patch.membershipStatus !== copy[index].membershipStatus) {
        if (patch.membershipStatus === 'member') {
          current.hourlyRate = memberRate;
          current.discountType = 'percent';
          current.discount = memberDiscountPct;
        } else {
          current.hourlyRate = nonMemberRate;
          current.discountType = 'percent';
          current.discount = 0;
        }
      }

      current.finalAmount = calculatePlayerFinalAmount(current);
      copy[index] = current;
      return copy;
    });
  }

  function validateEditPlayers(): boolean {
    if (!editInvoice) return false;
    if (!editInvoice.is_non_boardgame && editPlayers.length === 0) {
      showToast('حداقل یک بازیکن باید برای محاسبه ورودی بردگیم تعریف شده باشد', 'error');
      return false;
    }
    for (let i = 0; i < editPlayers.length; i++) {
      const p = editPlayers[i];
      const rowNum = toPersianDigits(i + 1);
      if (p.duration === undefined || p.duration === null || Number(p.duration) <= 0) {
        showToast(`مدت بازی برای بازیکن ردیف ${rowNum} باید بزرگتر از صفر باشد`, 'error');
        return false;
      }
      if (p.hourlyRate === '' || p.hourlyRate === undefined || p.hourlyRate === null || isNaN(Number(p.hourlyRate)) || Number(p.hourlyRate) < 0) {
        showToast(`نرخ ساعتی برای بازیکن ردیف ${rowNum} نمی‌تواند خالی باشد`, 'error');
        return false;
      }
    }
    return true;
  }

  async function handleSaveEdit(e: React.FormEvent) {
    e.preventDefault();
    if (!editInvoice) return;

    if (!validateEditPlayers()) return;

    const diffs = computeInvoiceKitchenDiffs(editInvoice, editCafeItems);
    if (diffs.length > 0) {
      setKitchenConfirmModal({
        isOpen: true,
        diffs,
        dispatching: false,
      });
      return;
    }

    await executeSaveInvoiceEdit(false);
  }

  async function executeSaveInvoiceEdit(dispatchToKitchen: boolean) {
    if (!editInvoice) return;
    if (!validateEditPlayers()) return;

    setSavingEdit(true);
    setKitchenConfirmModal((prev) => ({ ...prev, dispatching: true }));
    try {
      await api.invoices.update(editInvoice.id, {
        discount_amount: Number(editDiscount),
        notes: editNotes.trim() || undefined,
        payment_method: editPaymentMethod,
        created_at: editCreatedAt ? safeIsoString(editCreatedAt) : undefined,
        tax_enabled: editTaxEnabled,
        tax_mode: editTaxMode,
        tax_rate: editTaxMode === 'percent' ? Number(editTaxRate || 0) : undefined,
        tax_amount: editTaxMode === 'fixed' ? Number(editTaxAmount || 0) : undefined,
        cafe_items: editCafeItems.map((it) => ({
          product_id: it.product_id,
          title: it.title,
          quantity: Number(it.quantity),
          unit_price: Number(it.unit_price),
          price_at_time_of_invoice: Number(it.unit_price),
          total_price: Math.round(Number(it.quantity) * Number(it.unit_price)),
        })),
        extra_game_services: editGameServices.map((gs) => ({
          item_type: 'game_service',
          game_service_id: gs.game_service_id,
          title: gs.title,
          quantity: Number(gs.quantity),
          unit_price: Number(gs.unit_price),
          price_at_time_of_invoice: Number(gs.unit_price),
          total_price: Math.round(Number(gs.quantity) * Number(gs.unit_price)),
        })),
        players: editPlayers.map((p, idx) => ({
          name: (p.name || '').trim() || `بازیکن ${idx + 1}`,
          customer_id: p.customer_id,
          phone: p.phone || p.membershipId || '',
          membershipStatus: p.membershipStatus,
          membershipId: (p.membershipId || '').trim(),
          membershipLevelName: p.membershipLevelName,
          duration: Number(p.duration),
          durationUnit: p.durationUnit,
          hourlyRate: Number(p.hourlyRate),
          price_at_time_of_invoice: Number(p.hourlyRate),
          discountType: p.discountType,
          discount: Number(p.discount || 0),
          finalAmount: calculatePlayerFinalAmount(p),
        })),
      });

      if (dispatchToKitchen) {
        try {
          const res = await api.kitchenTickets.dispatch({
            invoice_id: editInvoice.id,
            current_items: editCafeItems.map((it) => ({
              title: it.title,
              quantity: Number(it.quantity),
              product_id: it.product_id,
            })),
          });
          showToast(`فاکتور ذخیره شد و فیش تغییرات به آشپزخانه ارسال گردید: ${res.message}`, 'success');
        } catch (dispatchErr: any) {
          showToast(`فاکتور ذخیره شد اما در ارسال به چاپگر آشپزخانه خطایی رخ داد: ${dispatchErr.message}`, 'error');
        }
      } else {
        showToast('فاکتور با موفقیت ویرایش شد (تغییرات بدون ارسال به آشپزخانه ذخیره گردید)', 'success');
      }

      setKitchenConfirmModal({ isOpen: false, diffs: [], dispatching: false });
      setEditInvoice(null);
      await loadInvoices();
    } catch (err: any) {
      showToast(err.message || 'خطا در ویرایش فاکتور', 'error');
    } finally {
      setSavingEdit(false);
      setKitchenConfirmModal((prev) => ({ ...prev, dispatching: false }));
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
          {/* Add Manual / Historical Invoice Button */}
          <button
            type="button"
            onClick={openManualInvoiceModal}
            className="py-2.5 px-4 bg-indigo-700 hover:bg-indigo-800 text-white text-xs font-black rounded-xl flex items-center gap-1.5 shadow-sm transition-all"
            title={normalCafeMode ? "ثبت فاکتور دستی یا قدیمی با تاریخ، سفارشات و قیمت‌های دلخواه" : "ثبت فاکتور دستی یا قدیمی با تاریخ، بازیکنان، سفارشات و قیمت‌های دلخواه"}
          >
            <span>➕</span> افزودن فاکتور دستی / قدیمی
          </button>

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
            onClick={() => loadInvoices(viewMode)}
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
              <span>{normalCafeMode ? 'فیلتر پیشرفته (میز و کافه)' : 'فیلتر پیشرفته (میز، بردگیم و کافه)'}</span>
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
                {paymentMethodsList.map((pm) => (
                  <option key={pm.id} value={pm.code}>
                    {pm.name}
                  </option>
                ))}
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
                    ? getTableDisplayName(tablesList.find((t) => t.id === filterTableId))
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
            {!normalCafeMode && (
              <>
                <span className="text-slate-600">فروش بردگیم: <strong>{formatPrice(totalFilteredGameFees)}</strong></span>
                <span className="text-slate-400">•</span>
              </>
            )}
            <span className="text-slate-600">فروش کافه: <strong>{formatPrice(totalFilteredOrdersFees)}</strong></span>
            {!normalCafeMode && (
              <>
                <span className="text-slate-400">•</span>
                <span className="bg-amber-100/95 text-amber-950 font-extrabold px-3 py-1 rounded-lg border border-amber-300 shadow-2xs">
                  سهم تیم بردگیم ({toPersianDigits(Math.round(gameShareRate * 100))}٪ بازی + {toPersianDigits(Math.round(cafeShareRate * 100))}٪ کافه): {formatPrice(boardgameTeamShare)}
                </span>
              </>
            )}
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
                  {!normalCafeMode && <th className="p-3.5">هزینه بازی</th>}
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
                        <div className="flex items-center gap-1.5 flex-wrap">
                          <span className={isVoid ? 'line-through text-slate-400' : ''}>{inv.invoice_number}</span>
                          {(inv.is_manual || inv.is_historical || inv.invoice_number?.startsWith('INV-MAN-')) && (
                            <span className="px-1.5 py-0.5 rounded bg-indigo-50 text-indigo-800 border border-indigo-200 text-[9px] font-sans font-extrabold">
                              دستی / قدیمی
                            </span>
                          )}
                        </div>
                      </td>
                      <td className="p-3.5 font-bold text-slate-700">
                        {getTableDisplayName(inv.table)}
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
                      {!normalCafeMode && <td className="p-3.5 font-mono">{formatPrice(inv.game_service_fee || 0)}</td>}
                      <td className="p-3.5 font-mono">{formatPrice(inv.orders_fee || 0)}</td>
                      <td className="p-3.5 font-mono font-black text-slate-900 text-sm">
                        <span className={isVoid ? 'line-through text-slate-400' : ''}>
                          {formatPrice(inv.final_amount)}
                        </span>
                      </td>
                      <td className="p-3.5">
                        <span className="px-2 py-0.5 rounded-md text-[10px] font-bold bg-slate-100 text-slate-700">
                          {renderPaymentMethodBadge(inv.payment_method)}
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
        <div className="print-modal-root fixed inset-0 z-50 flex items-center justify-center p-2 sm:p-4 bg-slate-950/80 backdrop-blur-xs overflow-y-auto print:p-0 print:bg-transparent print:static">
          <style media="print">{`@page { size: A4 landscape; margin: 6mm 7mm; }`}</style>
          <div className="printable-modal-box bg-white rounded-3xl shadow-2xl max-w-5xl w-full p-6 sm:p-8 border border-slate-200 my-4 max-h-[92vh] overflow-y-auto print:max-w-none print:w-full print:p-0 print:border-none print:shadow-none print:m-0 print:overflow-visible">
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
                  <h1 className="text-xl font-black text-slate-950">{normalCafeMode ? '☕' : '🎲'} {settings?.cafe_name || (normalCafeMode ? "کافه" : "کافه بردگیم")}</h1>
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
                {!normalCafeMode && (
                  <div>
                    <span className="text-slate-500 block text-[11px]">مجموع خدمات بردگیم:</span>
                    <strong className="text-sm font-mono text-slate-900">{formatPrice(totalFilteredGameFees)}</strong>
                  </div>
                )}
                <div>
                  <span className="text-slate-500 block text-[11px]">مجموع سفارشات کافه:</span>
                  <strong className="text-sm font-mono text-slate-900">{formatPrice(totalFilteredOrdersFees)}</strong>
                  {!normalCafeMode && totalFilteredNonBoardgameCafeFees > 0 && (
                    <span className="text-[10px] text-purple-700 block font-medium">({formatPrice(totalFilteredNonBoardgameCafeFees)} غیر بردگیم)</span>
                  )}
                </div>
                {!normalCafeMode && (
                  <div>
                    <span className="text-amber-900 block text-[11px] font-bold">سهم بردگیم ({toPersianDigits(Math.round(gameShareRate * 100))}٪ بازی + {toPersianDigits(Math.round(cafeShareRate * 100))}٪ کافه):</span>
                    <strong className="text-sm font-mono text-amber-950 font-black">{formatPrice(boardgameTeamShare)}</strong>
                  </div>
                )}
                <div>
                  <span className="text-slate-500 block text-[11px]">مجموع درآمد خالص:</span>
                  <strong className="text-base font-black font-mono text-emerald-800">{formatPrice(totalFilteredNetRevenue)}</strong>
                </div>
              </div>

              {/* Main Invoices Table (Guaranteed 100% Page Fit with Fixed Column Proportions) */}
              <div className="table-report-print-wrapper border border-slate-300 rounded-xl overflow-x-auto print:overflow-visible print:border-black print:rounded-none">
                <table className="invoices-report-table w-full text-right text-[11px] print:text-[7.5pt] border-collapse" style={{ tableLayout: 'fixed', width: '100%' }}>
                  <colgroup>
                    <col style={{ width: '3%' }} />
                    <col style={{ width: '14.5%' }} />
                    <col style={{ width: '10.5%' }} />
                    <col style={{ width: '7.5%' }} />
                    <col style={{ width: '11.5%' }} />
                    <col style={{ width: '10%' }} />
                    <col style={{ width: '10%' }} />
                    <col style={{ width: '8%' }} />
                    <col style={{ width: '11%' }} />
                    <col style={{ width: '8%' }} />
                    <col style={{ width: '6%' }} />
                  </colgroup>
                  <thead className="bg-slate-100 border-b-2 border-slate-400 print:border-black text-slate-800 print:text-black font-extrabold text-[11px] print:text-[7.5pt]">
                    <tr>
                      <th className="p-1.5 print:p-1 text-center font-extrabold border-l border-slate-200 print:border-black">#</th>
                      <th className="p-1.5 print:p-1 text-center font-extrabold border-l border-slate-200 print:border-black">شماره فاکتور</th>
                      <th className="p-1.5 print:p-1 text-center font-extrabold border-l border-slate-200 print:border-black">تاریخ و ساعت</th>
                      <th className="p-1.5 print:p-1 text-center font-extrabold border-l border-slate-200 print:border-black">میز</th>
                      <th className="p-1.5 print:p-1 text-right font-extrabold border-l border-slate-200 print:border-black">طرف حساب / مشتری</th>
                      {!normalCafeMode && <th className="p-1.5 print:p-1 text-left font-extrabold border-l border-slate-200 print:border-black">هزینه بازی ({currencyLabel()})</th>}
                      <th className="p-1.5 print:p-1 text-left font-extrabold border-l border-slate-200 print:border-black">سفارشات ({currencyLabel()})</th>
                      <th className="p-1.5 print:p-1 text-left font-extrabold border-l border-slate-200 print:border-black">تخفیف ({currencyLabel()})</th>
                      <th className="p-1.5 print:p-1 text-left font-extrabold border-l border-slate-200 print:border-black">مبلغ نهایی ({currencyLabel()})</th>
                      <th className="p-1.5 print:p-1 text-center font-extrabold border-l border-slate-200 print:border-black">پرداخت</th>
                      <th className="p-1.5 print:p-1 text-center font-extrabold">وضعیت</th>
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
                          <td className="p-1.5 print:p-1 text-center font-mono text-[10px] print:text-[7.5pt] border-l border-slate-200 print:border-black">{toPersianDigits(idx + 1)}</td>
                          <td className="print-wrap p-1.5 print:p-1 text-center font-mono font-bold text-slate-900 print:text-black border-l border-slate-200 print:border-black break-all">
                            <span className={isVoid ? 'line-through text-slate-400 print:text-black' : ''}>{inv.invoice_number}</span>
                          </td>
                          <td className="print-wrap p-1.5 print:p-1 text-center font-mono text-[10px] print:text-[6.8pt] border-l border-slate-200 print:border-black">{formatDateTime(inv.created_at)}</td>
                          <td className="p-1.5 print:p-1 text-center font-bold border-l border-slate-200 print:border-black">
                            {getTableDisplayName(inv.table)}
                            {inv.is_non_boardgame && !normalCafeMode && (
                              <span className="mr-1 text-[9px] print:text-[6.5pt] px-1 py-0.5 rounded bg-purple-100 text-purple-800 font-bold print:border print:border-black print:bg-transparent print:text-black inline-block">
                                غیر بردگیم
                              </span>
                            )}
                          </td>
                          <td className="p-1.5 print:p-1 text-right font-medium border-l border-slate-200 print:border-black">{inv.customer ? inv.customer.name : 'مشتری مهمان'}</td>
                          {!normalCafeMode && <td className="print-num p-1.5 print:p-1 font-mono text-left border-l border-slate-200 print:border-black">{formatNumber(inv.game_service_fee || 0)}</td>}
                          <td className="print-num p-1.5 print:p-1 font-mono text-left border-l border-slate-200 print:border-black">{formatNumber(inv.orders_fee || 0)}</td>
                          <td className="print-num p-1.5 print:p-1 font-mono text-left text-emerald-800 print:text-black border-l border-slate-200 print:border-black">
                            {inv.discount_amount > 0 ? `-${formatNumber(inv.discount_amount)}` : '۰'}
                          </td>
                          <td className="print-num p-1.5 print:p-1 font-mono font-black text-slate-950 print:text-black border-l border-slate-200 print:border-black">
                            <span className={isVoid ? 'line-through text-slate-400 print:text-black' : ''}>{formatNumber(inv.final_amount || 0)}</span>
                          </td>
                          <td className="p-1.5 print:p-1 text-center font-medium border-l border-slate-200 print:border-black">
                            {getPaymentMethodDisplayName(inv.payment_method)}
                          </td>
                          <td className="p-1.5 print:p-1 text-center">
                            {isVoid ? (
                              <span className="px-1 py-0.5 rounded text-[10px] print:text-[7pt] font-bold bg-rose-100 text-rose-800 print:border print:border-black print:bg-transparent print:text-black">باطل</span>
                            ) : inv.status === 'PAID' || inv.payment_status === 'paid' ? (
                              <span className="px-1 py-0.5 rounded text-[10px] print:text-[7pt] font-bold bg-emerald-100 text-emerald-800 print:border print:border-black print:bg-transparent print:text-black">تسویه</span>
                            ) : (
                              <span className="px-1 py-0.5 rounded text-[10px] print:text-[7pt] font-bold bg-amber-100 text-amber-800 print:border print:border-black print:bg-transparent print:text-black">{inv.status}</span>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                  {/* Totals Summary Footer */}
                  <tfoot
                    className="bg-slate-100 border-t-2 border-slate-400 print:border-black font-extrabold text-slate-900 print:text-black text-[11px] print:text-[7.5pt]"
                    style={{ pageBreakInside: 'avoid', breakInside: 'avoid' }}
                  >
                    <tr>
                      <td colSpan={5} className="p-2 print:p-1 text-right font-black border-l border-slate-300 print:border-black">
                        جمع کل فاکتورهای معتبر ({toPersianDigits(validInvoices.length)} فاکتور):
                      </td>
                      <td className="print-num p-2 print:p-1 font-mono text-left border-l border-slate-300 print:border-black">{formatNumber(totalFilteredGameFees || 0)}</td>
                      <td className="print-num p-2 print:p-1 font-mono text-left border-l border-slate-300 print:border-black">{formatNumber(totalFilteredOrdersFees || 0)}</td>
                      <td className="print-num p-2 print:p-1 font-mono text-left text-emerald-800 print:text-black border-l border-slate-300 print:border-black">-{formatNumber(totalFilteredDiscounts || 0)}</td>
                      <td className="print-num p-2 print:p-1 font-mono font-black text-xs print:text-[7.2pt] text-emerald-950 print:text-black text-left border-l border-slate-300 print:border-black">
                        {formatNumber(totalFilteredNetRevenue || 0)}
                      </td>
                      <td colSpan={2} className="p-2 print:p-1 text-center text-slate-500 print:text-black font-medium">
                        {currencyLabel()}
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
      {/* 2. RECEIPT SLIPS PRINT PREVIEW MODAL (Standard 80mm / 58mm POS Paper)     */}
      {/* ========================================================================= */}
      {showReceiptPrintModal && (
        <div className="print-modal-root fixed inset-0 z-50 flex items-center justify-center p-3 sm:p-4 bg-slate-900/60 backdrop-blur-xs animate-fadeIn print:p-0 print:bg-transparent print:static">
          <style media="print">{`
            @page {
              size: 80mm auto;
              margin: 1.5mm 2mm;
            }
            html, body {
              width: 80mm !important;
              max-width: 100% !important;
              margin: 0 auto !important;
              padding: 0 !important;
            }
          `}</style>
          <div className="printable-modal-box bg-white rounded-2xl shadow-2xl max-w-xl sm:max-w-2xl w-full max-h-[90vh] flex flex-col border border-slate-200 overflow-hidden print:max-w-none print:w-full print:border-none print:shadow-none print:m-0 print:overflow-visible">
            
            {/* Sticky Header: ALWAYS visible regardless of scroll */}
            <div className="p-3.5 sm:p-4 border-b border-slate-200 bg-white z-20 flex items-center justify-between shrink-0 print:hidden shadow-2xs">
              <div className="flex items-center gap-2">
                <span className="text-xl">🖨️</span>
                <div>
                  <h2 className="font-extrabold text-sm sm:text-base text-slate-900 flex items-center gap-2">
                    <span>پیش‌نمایش چاپ فیش حرارتی (POS)</span>
                    <span className="text-[11px] font-bold px-2 py-0.5 rounded-full bg-amber-100 text-amber-900 border border-amber-200">
                      {toPersianDigits(selectedInvoicesList.length)} فیش آماده چاپ
                    </span>
                  </h2>
                  <p className="text-[11px] text-slate-500 mt-0.5 hidden sm:block">
                    قالب استاندارد کاغذ رول حرارتی (۸۰ میلی‌متری / ۵۸ میلی‌متری) ویژه چاپگرهای فیش‌زن و POS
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
                  <span>چاپ در فیش‌پرینتر (POS)</span>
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

            {/* Scrollable Receipts Container (Standard 80mm POS Slip Preview & Print) */}
            <div id="receipts-print-container" className="flex-1 overflow-y-auto p-3 sm:p-5 space-y-4 bg-slate-100/70 print:bg-white print:p-0 print:space-y-0 print:overflow-visible" dir="rtl">
              {selectedInvoicesList.map((inv, idx) => {
                const isVoidSlip = inv.is_voided || inv.status === 'VOID' || inv.status === 'CANCELLED';
                return (
                <div
                  key={inv.id}
                  className={`print-receipt-item max-w-[310px] mx-auto p-3.5 bg-white border border-slate-300 rounded-xl shadow-xs text-[11px] font-vazir relative print:shadow-none print:border-black print:rounded-none ${
                    idx < selectedInvoicesList.length - 1 ? 'break-after-page print:break-after-page mb-4 print:mb-0' : ''
                  }`}
                  style={{
                    pageBreakAfter: idx < selectedInvoicesList.length - 1 ? 'always' : 'auto',
                    breakAfter: idx < selectedInvoicesList.length - 1 ? 'page' : 'auto',
                    pageBreakInside: 'avoid',
                    breakInside: 'avoid'
                  }}
                >
                  {/* POS Slip Header */}
                  <div className="text-center border-b-2 border-slate-900 print:border-black pb-2 mb-2">
                    {selectedInvoicesList.length > 1 && (
                      <div className="text-[9px] font-mono font-bold text-slate-500 print:text-black mb-0.5">
                        فیش {toPersianDigits(idx + 1)} از {toPersianDigits(selectedInvoicesList.length)}
                      </div>
                    )}
                    <h3 className="text-sm sm:text-base font-black text-slate-900 print:text-black">{settings?.cafe_name || (normalCafeMode ? 'کافه' : 'کافه بردگیم')}</h3>
                    <p className="text-[10px] font-bold text-slate-600 print:text-black">فیش تسویه حساب مشتری</p>
                    <div className="mt-1.5 pt-1.5 border-t border-dashed border-slate-400 print:border-black text-[10px] text-slate-800 print:text-black space-y-0.5 text-right">
                      <div className="flex justify-between items-center">
                        <span>فاکتور: <strong className="font-mono">{inv.invoice_number}</strong></span>
                        <span>میز: <strong>{getTableDisplayName(inv.table)}</strong></span>
                      </div>
                      <div className="flex justify-between items-center">
                        <span>تاریخ: <strong className="font-mono">{toJalaliDisplay(inv.created_at, true)}</strong></span>
                        <span>پرداخت: <strong>{getPaymentMethodDisplayName(inv.payment_method)}</strong></span>
                      </div>
                      <div className="flex justify-between items-center">
                        <span>مشتری: <strong>{inv.customer ? inv.customer.name : 'مهمان'}</strong></span>
                        {inv.customer?.phone && (
                          <span className="font-mono">{toPersianDigits(inv.customer.phone)}</span>
                        )}
                      </div>
                    </div>
                  </div>

                  {/* Voided Status Banner if Voided */}
                  {isVoidSlip && (
                    <div className="mb-2 p-1.5 rounded border-2 border-rose-700 print:border-black bg-rose-50 print:bg-transparent text-rose-900 print:text-black text-[10px] font-bold text-center">
                      <div>🚫 فاکتور باطل شده (فاقد اعتبار)</div>
                      {inv.void_reason && <div className="font-normal mt-0.5">علت: {inv.void_reason}</div>}
                    </div>
                  )}

                  {/* Compact 4-Column POS Items Table (Fits 80mm / 58mm Roll) */}
                  <table className="pos-receipt-table w-full text-right text-[10px] mb-2 border-collapse border border-slate-400 print:border-black" style={{ tableLayout: 'fixed', width: '100%' }}>
                    <colgroup>
                      <col style={{ width: '36%' }} />
                      <col style={{ width: '14%' }} />
                      <col style={{ width: '24%' }} />
                      <col style={{ width: '26%' }} />
                    </colgroup>
                    <thead>
                      <tr className="bg-slate-100 border-b border-slate-400 print:border-black text-slate-900 print:text-black font-extrabold">
                        <th className="p-1 border-l border-slate-300 print:border-black">شرح کالا/خدمات</th>
                        <th className="p-1 border-l border-slate-300 print:border-black text-center">تعداد</th>
                        <th className="p-1 border-l border-slate-300 print:border-black text-left">فی</th>
                        <th className="p-1 text-left">جمع ({currencyLabel()})</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-200 print:divide-black">
                      {inv.items && inv.items.length > 0 ? (() => {
                        const gsItems = inv.items.filter((it) => it.item_type === 'game_service');
                        const prodItems = groupDisplayInvoiceItems(inv.items.filter((it) => it.item_type !== 'game_service'));
                        const invPlayers = extractPlayersFromInvoice(inv, settings?.non_member_hourly_rate || 80000);
                        const totalGsFee = gsItems.reduce((acc, it) => acc + Number(it.total_price || 0), 0);
                        const playerCount = invPlayers.length > 0 ? invPlayers.length : gsItems.length;
                        const avgGsUnit = playerCount > 0 ? Math.round(totalGsFee / playerCount) : totalGsFee;

                        return (
                          <>
                            {gsItems.length > 0 && (
                              <>
                                <tr>
                                  <td className="p-1 border-l border-slate-300 print:border-black break-words">
                                    <div className="font-extrabold">ورودی بردگیم</div>
                                  </td>
                                  <td className="p-1 border-l border-slate-300 print:border-black text-center font-mono">
                                    {toPersianDigits(playerCount)} نفر
                                  </td>
                                  <td className="print-num p-1 border-l border-slate-300 print:border-black text-left font-mono">
                                    {formatNumber(avgGsUnit || 0)}
                                  </td>
                                  <td className="print-num p-1 text-left font-mono font-bold">
                                    {formatNumber(totalGsFee || 0)}
                                  </td>
                                </tr>
                                {invPlayers.length >= 1 && invPlayers.length <= 5 && (
                                  <tr className="players-subrow bg-slate-50/70 print:bg-transparent">
                                    <td colSpan={4} className="p-1 border-t border-dashed border-slate-300 print:border-black">
                                      <table className="w-full text-[8.5px] print:text-[6.8pt]" style={{ tableLayout: 'fixed', width: '100%' }}>
                                        <colgroup>
                                          <col style={{ width: '48%' }} />
                                          <col style={{ width: '22%' }} />
                                          <col style={{ width: '30%' }} />
                                        </colgroup>
                                        <thead>
                                          <tr className="text-slate-600 print:text-black border-b border-slate-200 print:border-black/40">
                                            <th className="py-0.5 text-right font-bold border-0">بازیکن</th>
                                            <th className="py-0.5 text-center font-bold border-0">مدت</th>
                                            <th className="py-0.5 text-left font-bold border-0">مبلغ ({currencyLabel()})</th>
                                          </tr>
                                        </thead>
                                        <tbody>
                                          {invPlayers.map((pl, pIdx) => (
                                            <tr key={pIdx} className="border-t border-slate-100 print:border-black/20">
                                              <td className="py-0.5 border-0 break-words">
                                                {pl.name || `بازیکن ${toPersianDigits(pIdx + 1)}`}{' '}
                                                <span className="text-[7.5px]">({pl.membershipStatus === 'member' ? 'عضو' : 'غیرعضو'})</span>
                                              </td>
                                              <td className="py-0.5 text-center font-mono border-0">
                                                {toPersianDigits(pl.duration)} {pl.durationUnit === 'hours' ? 'س' : 'د'}
                                              </td>
                                              <td className="print-num py-0.5 text-left font-mono font-bold border-0">
                                                {formatNumber(pl.finalAmount || 0)}
                                              </td>
                                            </tr>
                                          ))}
                                        </tbody>
                                      </table>
                                    </td>
                                  </tr>
                                )}
                              </>
                            )}
                            {prodItems.map((it, itemIdx) => {
                              const unitP = it.unit_price || (it.quantity ? Math.round((it.total_price || 0) / it.quantity) : it.total_price);
                              return (
                                <tr key={it.key || it.id || `prod-${itemIdx}`}>
                                  <td className="p-1 border-l border-slate-300 print:border-black break-words">
                                    <div>{it.title}</div>
                                    {it.notes && (
                                      <div className="text-[8.5px] text-slate-500 print:text-black">{it.notes}</div>
                                    )}
                                  </td>
                                  <td className="p-1 border-l border-slate-300 print:border-black text-center font-mono whitespace-nowrap">
                                    {toPersianDigits(it.quantity)} عدد
                                  </td>
                                  <td className="p-1 border-l border-slate-300 print:border-black text-left font-mono whitespace-nowrap">
                                    {formatNumber(unitP || 0)}
                                  </td>
                                  <td className="p-1 text-left font-mono font-bold whitespace-nowrap">
                                    {formatNumber(it.total_price || 0)}
                                  </td>
                                </tr>
                              );
                            })}
                          </>
                        );
                      })() : (
                        <tr>
                          <td className="p-1 border-l border-slate-300 print:border-black">خدمات بازی بردگیم</td>
                          <td className="p-1 border-l border-slate-300 print:border-black text-center font-mono">۱</td>
                          <td className="p-1 border-l border-slate-300 print:border-black text-left font-mono">{formatNumber(inv.game_service_fee || 0)}</td>
                          <td className="p-1 text-left font-mono font-bold">{formatNumber(inv.game_service_fee || 0)}</td>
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
                    {inv.tax_enabled && inv.tax_amount > 0 ? (
                      <div className="flex justify-between text-amber-800 print:text-black font-medium">
                        <span>{inv.tax_label || "مالیات ارزش افزوده"} ({toPersianDigits(inv.tax_rate)}٪):</span>
                        <span className="font-mono">+{formatPrice(inv.tax_amount)}</span>
                      </div>
                    ) : (
                      <div className="flex justify-between text-slate-400 print:text-black text-[10px]">
                        <span>وضعیت مالیات:</span>
                        <span>بدون مالیات</span>
                      </div>
                    )}
                    <div className="flex justify-between items-center text-xs sm:text-sm font-black text-slate-900 print:text-black pt-1 border-t border-slate-200 print:border-black">
                      <span>مبلغ قابل پرداخت نهایی:</span>
                      <span className="font-mono text-sm sm:text-base font-black">{formatPrice(inv.final_amount)}</span>
                    </div>
                    {(inv.points_earned || 0) > 0 && (
                      <div className="flex justify-between items-center text-[10px] text-amber-800 print:text-black font-bold pt-0.5">
                        <span>امتیاز وفاداری کسب‌شده:</span>
                        <span className="font-mono">⭐ {toPersianDigits(inv.points_earned)} امتیاز</span>
                      </div>
                    )}
                  </div>


                  <div className="text-center text-[10px] text-slate-400 print:text-black mt-3 border-t border-dashed border-slate-200 print:border-black pt-1.5">
                    از همراهی و انتخاب شما سپاسگزاریم • {settings?.cafe_name || (normalCafeMode ? 'کافه' : 'کافه بردگیم')}
                  </div>
                </div>
                );
              })}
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
        <div className="print-modal-root fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-fadeIn print:p-0 print:bg-transparent print:static">
          <style media="print">{`@page { size: 80mm auto; margin: 1.5mm 2mm; } html, body { width: 80mm !important; max-width: 100% !important; margin: 0 auto !important; padding: 0 !important; }`}</style>
          <div className="printable-modal-box printable-receipt-card bg-white rounded-2xl shadow-2xl max-w-lg w-full p-6 border border-slate-100 max-h-[90vh] overflow-y-auto text-xs space-y-4 print:max-w-none print:w-full print:border-black print:shadow-none">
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
              <div className="flex justify-between text-slate-700 font-bold pt-1 border-t border-slate-200">
                <span>جمع جزء (مبنای مشمول مالیات):</span>
                <span className="font-mono">{formatPrice(viewInvoice.taxable_base || Math.max(0, (viewInvoice.subtotal || 0) - (viewInvoice.discount_amount || 0)))}</span>
              </div>
              {viewInvoice.tax_enabled && viewInvoice.tax_amount > 0 ? (
                <div className="flex justify-between text-amber-800 font-bold">
                  <span>{viewInvoice.tax_label || "مالیات ارزش افزوده"} ({toPersianDigits(viewInvoice.tax_rate)}٪):</span>
                  <span className="font-mono">+{formatPrice(viewInvoice.tax_amount)}</span>
                </div>
              ) : (
                <div className="flex justify-between text-slate-400 text-[10px]">
                  <span>وضعیت مالیات:</span>
                  <span>بدون مالیات (غیرفعال)</span>
                </div>
              )}
              <div className="flex justify-between text-slate-900 font-black text-sm pt-2 border-t border-slate-200">
                <span>مبلغ نهایی پرداختی:</span>
                <span className="font-mono text-rose-700">{formatPrice(viewInvoice.final_amount)}</span>
              </div>
            </div>

            {viewInvoice.notes && (
              <div className="p-2.5 bg-slate-50 rounded-xl text-slate-600 text-[11px] print:hidden">
                <strong>یادداشت:</strong> {viewInvoice.notes}
              </div>
            )}

            <div className="pt-2 flex justify-between items-center border-t border-slate-100 print:hidden">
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

      {/* ========================================================================= */}
      {/* MANUAL / HISTORICAL INVOICE CREATION MODAL (ثبت فاکتور دستی / قدیمی)      */}
      {/* ========================================================================= */}
      {showManualModal && (() => {
        const manualPlayersGross = manualIsNonBoardgame
          ? 0
          : manualPlayers.reduce((sum, p) => {
              const dur = Math.max(0, Number(p.duration || 0));
              const hrs = p.durationUnit === 'hours' ? dur : dur / 60;
              const rate = Math.max(0, Number(p.hourlyRate === '' ? 0 : p.hourlyRate));
              return sum + Math.round(hrs * rate);
            }, 0);
        const manualPlayersNet = manualIsNonBoardgame
          ? 0
          : manualPlayers.reduce((sum, p) => sum + calculatePlayerFinalAmount(p), 0);
        const manualPlayersDiscountTotal = Math.max(0, manualPlayersGross - manualPlayersNet);
        const manualExtraServicesTotal = manualGameServices.reduce(
          (sum, gs) => sum + Math.round(Number(gs.quantity || 1) * Number(gs.unit_price || 0)),
          0
        );
        const manualTotalGameFee = manualPlayersNet + manualExtraServicesTotal;
        const manualTotalCafeFee = manualCafeItems.reduce(
          (sum, ci) => sum + Math.round(Number(ci.quantity || 1) * Number(ci.unit_price || 0)),
          0
        );
        const manualSubtotal = manualTotalGameFee + manualTotalCafeFee;
        const manualOverallDiscount = Math.max(0, Number(manualDiscount || 0));
        const manualTaxableBase = Math.max(0, manualSubtotal - manualOverallDiscount);
        const manualComputedTax = manualTaxEnabled
          ? manualTaxMode === 'fixed'
            ? Math.max(0, Math.round(Number(manualTaxAmount || 0)))
            : Math.round(manualTaxableBase * (Math.max(0, Number(manualTaxRate || 0)) / 100))
          : 0;
        const manualFinalPayable = Math.max(0, manualTaxableBase + manualComputedTax);

        return (
          <div className="fixed inset-0 z-50 flex items-center justify-center p-2 sm:p-4 bg-slate-900/70 backdrop-blur-xs animate-fadeIn">
            <form
              onSubmit={handleCreateManualInvoice}
              noValidate
              className="bg-white rounded-2xl shadow-2xl max-w-5xl w-full p-5 sm:p-6 border border-slate-200 text-xs space-y-5 max-h-[94vh] overflow-y-auto"
              dir="rtl"
            >
              {/* Modal Header */}
              <div className="flex items-center justify-between pb-3 border-b border-slate-200">
                <div className="flex items-center gap-2.5">
                  <span className="text-2xl">📝</span>
                  <div>
                    <h2 className="font-black text-base text-slate-900 flex items-center gap-2">
                      <span>ثبت فاکتور دستی / قدیمی (Historical Invoice)</span>
                      <span className="px-2 py-0.5 rounded-full bg-indigo-100 text-indigo-900 text-[10px] font-extrabold border border-indigo-200">
                        Snapshot قیمت در لحظه صدور
                      </span>
                    </h2>
                    <p className="text-[11px] text-slate-500 mt-0.5">
                      ثبت کامل فاکتورهای کاغذی و گذشته با تاریخ دلخواه، نرخ ساعتی و قیمت‌های دستی، اتصال به باشگاه مشتریان و محاسبه آنی
                    </p>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => setShowManualModal(false)}
                  className="p-1.5 text-slate-400 hover:text-slate-700 rounded-lg hover:bg-slate-100 text-base font-bold"
                >
                  ✕
                </button>
              </div>

              {/* SECTION 1: Date & Time + Table / Game / Payment Method */}
              <div className="bg-slate-50 p-4 rounded-xl border border-slate-200 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="font-extrabold text-slate-900 flex items-center gap-1.5">
                    <span>📅 ۱. تعیین زمان دقیق فاکتور (در گذشته) و مشخصات پایه</span>
                  </div>
                  <label className="inline-flex items-center gap-2 cursor-pointer bg-white px-3 py-1 rounded-lg border border-slate-200 text-[11px] font-bold text-slate-700">
                    <input
                      type="checkbox"
                      checked={manualIsNonBoardgame}
                      onChange={(e) => setManualIsNonBoardgame(e.target.checked)}
                      className="rounded text-indigo-700 w-3.5 h-3.5"
                    />
                    <span>فاکتور صرفاً کافه (غیر بردگیم / بدون ورودی بازیکن)</span>
                  </label>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <ShamsiDateTimePicker
                      label="تاریخ و ساعت صدور / شروع فاکتور (مبنای گزارش‌گیری مالی):"
                      value={manualCreatedAt}
                      onChange={(iso) => {
                        setManualCreatedAt(iso);
                        if (!manualCheckoutTime || manualCheckoutTime < iso) {
                          setManualCheckoutTime(iso);
                        }
                      }}
                    />
                  </div>
                  <div>
                    <ShamsiDateTimePicker
                      label="تاریخ و ساعت تسویه فاکتور (Checkout Time):"
                      value={manualCheckoutTime}
                      onChange={(iso) => setManualCheckoutTime(iso)}
                    />
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-4 gap-3 pt-1">
                  <div>
                    <label className="block text-[11px] font-bold text-slate-700 mb-1">میز (اختیاری):</label>
                    <select
                      value={manualTableId}
                      onChange={(e) => setManualTableId(e.target.value ? Number(e.target.value) : '')}
                      className="w-full px-2.5 py-1.5 bg-white border border-slate-200 rounded-lg font-medium"
                    >
                      <option value="">بدون میز مشخص</option>
                      {tablesList.map((t) => (
                        <option key={t.id} value={t.id}>
                          میز {toPersianDigits(t.table_number)} {t.name ? `(${t.name})` : ''}
                        </option>
                      ))}
                    </select>
                  </div>

                  {!manualIsNonBoardgame && (
                    <div>
                      <label className="block text-[11px] font-bold text-slate-700 mb-1">بردگیم اصلی میز:</label>
                      <select
                        value={manualBoardgameId}
                        onChange={(e) => setManualBoardgameId(e.target.value ? Number(e.target.value) : '')}
                        className="w-full px-2.5 py-1.5 bg-white border border-slate-200 rounded-lg font-medium"
                      >
                        <option value="">انتخاب بردگیم...</option>
                        {boardgamesList.map((bg) => (
                          <option key={bg.id} value={bg.id}>
                            {bg.persian_name || bg.name}
                          </option>
                        ))}
                      </select>
                    </div>
                  )}

                  <div>
                    <label className="block text-[11px] font-bold text-slate-700 mb-1">روش پرداخت:</label>
                    <select
                      value={manualPaymentMethod}
                      onChange={(e) => setManualPaymentMethod(e.target.value)}
                      className="w-full px-2.5 py-1.5 bg-white border border-slate-200 rounded-lg font-medium"
                    >
                      {paymentMethodsList.length === 0 ? (
                        <>
                          <option value="card">کارت‌خوان (POS)</option>
                          <option value="cash">وجه نقد</option>
                          <option value="points">امتیاز باشگاه</option>
                        </>
                      ) : (
                        paymentMethodsList.map((pm) => (
                          <option key={pm.id} value={pm.code}>
                            {pm.name}
                          </option>
                        ))
                      )}
                    </select>
                  </div>

                  <div>
                    <label className="block text-[11px] font-bold text-slate-700 mb-1">مشتری اصلی فاکتور (اختیاری):</label>
                    <select
                      value={manualCustomerId}
                      onChange={(e) => setManualCustomerId(e.target.value ? Number(e.target.value) : '')}
                      className="w-full px-2.5 py-1.5 bg-white border border-slate-200 rounded-lg font-medium"
                    >
                      <option value="">مهمان عادی (یا انتخاب از بازیکنان)</option>
                      {customersList.map((c) => (
                        <option key={c.id} value={c.id}>
                          {c.name} {c.phone ? `(${toPersianDigits(c.phone)})` : ''}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>
              </div>

              {/* SECTION 2: Per-Player Management & Customer Club Linkage */}
              {!manualIsNonBoardgame && (
                <div className="bg-amber-50/60 p-4 rounded-xl border border-amber-200/80 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <div className="font-extrabold text-amber-950 text-xs flex items-center gap-1.5">
                        <span>👥 ۲. مدیریت بازیکنان به صورت جداگانه و اتصال به باشگاه مشتریان</span>
                        <span className="px-2 py-0.5 rounded-full bg-amber-100 text-amber-900 text-[10px] font-bold">
                          {toPersianDigits(manualPlayers.length)} بازیکن
                        </span>
                      </div>
                      <p className="text-[10px] text-amber-800 mt-0.5">
                        نرخ ساعتی هر بازیکن به صورت دستی قابل ویرایش است (Snapshot). با جستجوی موبایل یا نام عضو باشگاه، تخفیف سطح عضویت خودکار اعمال می‌شود.
                      </p>
                    </div>
                    <div className="flex items-center gap-2">
                      <span className="text-xs text-amber-950 font-mono font-extrabold bg-white px-2.5 py-1 rounded-lg border border-amber-200">
                        جمع ورودی بازیکنان: {formatPrice(manualPlayersNet)}
                      </span>
                      <button
                        type="button"
                        onClick={handleAddManualPlayerRow}
                        className="py-1.5 px-3 bg-amber-800 hover:bg-amber-900 text-white rounded-lg font-bold text-[11px] flex items-center gap-1 shadow-2xs transition-all"
                      >
                        <span>➕</span> افزودن بازیکن
                      </button>
                    </div>
                  </div>

                  {manualPlayers.length === 0 ? (
                    <div className="py-4 text-center text-slate-500 bg-white rounded-xl border border-dashed border-amber-300 text-[11px] space-y-2">
                      <div>هیچ بازیکنی در لیست تعریف نشده است.</div>
                      <button
                        type="button"
                        onClick={handleAddManualPlayerRow}
                        className="py-1.5 px-4 bg-amber-100 hover:bg-amber-200 text-amber-900 rounded-lg font-bold text-[11px]"
                      >
                        + افزودن اولین بازیکن
                      </button>
                    </div>
                  ) : (
                    <div className="overflow-x-auto bg-white rounded-xl border border-amber-200 shadow-2xs">
                      <table className="w-full text-right text-[11px]">
                        <thead className="bg-amber-100/70 text-amber-950 font-extrabold border-b border-amber-200">
                          <tr>
                            <th className="py-2 px-2 text-center w-8">#</th>
                            <th className="py-2 px-2 min-w-32">نام بازیکن (اختیاری)</th>
                            <th className="py-2 px-2 min-w-52">باشگاه مشتریان (جستجوی موبایل / نام)</th>
                            <th className="py-2 px-2 min-w-32">مدت زمان بازی</th>
                            <th className="py-2 px-2 min-w-32">نرخ ساعتی دستی ({currencyLabel()})</th>
                            <th className="py-2 px-2 min-w-32">تخفیف عضویت / بازیکن</th>
                            <th className="py-2 px-2 min-w-28 text-left">مبلغ نهایی بازیکن</th>
                            <th className="py-2 px-2 text-center w-10">حذف</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100">
                          {manualPlayers.map((player, idx) => {
                            const rowFinal = calculatePlayerFinalAmount(player);
                            const matchingMembers =
                              manualClubSearchRow === idx && manualClubQuery.trim().length > 0
                                ? customersList
                                    .filter(
                                      (c) =>
                                        (c.name || '').toLowerCase().includes(manualClubQuery.toLowerCase()) ||
                                        (c.phone || '').includes(manualClubQuery.trim())
                                    )
                                    .slice(0, 6)
                                : [];

                            return (
                              <tr key={idx} className="hover:bg-amber-50/30 transition-colors align-top">
                                <td className="py-2.5 px-2 text-center font-mono font-bold text-slate-500">
                                  {toPersianDigits(idx + 1)}
                                </td>
                                <td className="py-2 px-2">
                                  <input
                                    type="text"
                                    value={player.name || ''}
                                    onChange={(e) => handleUpdateManualPlayerRow(idx, { name: e.target.value })}
                                    placeholder={`بازیکن ${toPersianDigits(idx + 1)}`}
                                    className="w-full px-2 py-1.5 bg-slate-50 border border-slate-200 rounded-lg text-[11px] font-medium"
                                  />
                                </td>
                                <td className="py-2 px-2 relative">
                                  <div className="space-y-1">
                                    <div className="flex items-center gap-1">
                                      <select
                                        value={player.membershipStatus}
                                        onChange={(e) =>
                                          handleUpdateManualPlayerRow(idx, {
                                            membershipStatus: e.target.value as 'member' | 'non_member',
                                          })
                                        }
                                        className={`px-2 py-1.5 border rounded-lg font-bold text-[10px] ${
                                          player.membershipStatus === 'member'
                                            ? 'bg-emerald-50 border-emerald-300 text-emerald-900'
                                            : 'bg-slate-50 border-slate-200 text-slate-700'
                                        }`}
                                      >
                                        <option value="non_member">غیرعضو</option>
                                        <option value="member">⭐ عضو باشگاه</option>
                                      </select>

                                      <input
                                        type="text"
                                        value={
                                          manualClubSearchRow === idx
                                            ? manualClubQuery
                                            : player.membershipId || ''
                                        }
                                        onFocus={() => {
                                          setManualClubSearchRow(idx);
                                          setManualClubQuery(player.membershipId || '');
                                        }}
                                        onChange={(e) => {
                                          setManualClubSearchRow(idx);
                                          setManualClubQuery(e.target.value);
                                          handleUpdateManualPlayerRow(idx, {
                                            membershipId: e.target.value,
                                            phone: e.target.value,
                                          });
                                        }}
                                        placeholder="🔍 موبایل یا نام عضو..."
                                        className="flex-1 px-2 py-1.5 bg-white border border-slate-200 rounded-lg text-[10px] font-mono"
                                      />
                                    </div>

                                    {player.customer_id && (
                                      <div className="flex items-center justify-between bg-emerald-50 border border-emerald-200 text-emerald-900 px-2 py-0.5 rounded text-[10px] font-bold">
                                        <span>
                                          ✓ متصل به باشگاه {player.membershipLevelName ? `(${player.membershipLevelName})` : ''}
                                        </span>
                                        <button
                                          type="button"
                                          onClick={() =>
                                            handleUpdateManualPlayerRow(idx, {
                                              customer_id: undefined,
                                              membershipStatus: 'non_member',
                                              membershipId: '',
                                              membershipLevelName: undefined,
                                              discount: 0,
                                            })
                                          }
                                          className="text-rose-600 hover:text-rose-800 mr-1"
                                          title="قطع اتصال از عضو باشگاه"
                                        >
                                          ✕
                                        </button>
                                      </div>
                                    )}

                                    {matchingMembers.length > 0 && (
                                      <div className="z-30 mt-1 bg-white border border-emerald-300 rounded-lg shadow-lg max-h-36 overflow-y-auto divide-y divide-slate-100">
                                        {matchingMembers.map((cust) => (
                                          <button
                                            key={cust.id}
                                            type="button"
                                            onClick={() => handleLinkClubMemberToManualPlayer(idx, cust)}
                                            className="w-full text-right px-2.5 py-1.5 hover:bg-emerald-50 flex items-center justify-between text-[10px]"
                                          >
                                            <div>
                                              <span className="font-bold text-slate-900">{cust.name}</span>
                                              {cust.phone && (
                                                <span className="text-slate-500 font-mono mr-1.5">
                                                  ({toPersianDigits(cust.phone)})
                                                </span>
                                              )}
                                            </div>
                                            <span className="px-1.5 py-0.5 rounded bg-emerald-100 text-emerald-900 font-bold">
                                              {cust.membership_level?.persian_name || 'عضو'} (
                                              {toPersianDigits(cust.membership_level?.discount_percent ?? 0)}٪ تخفیف)
                                            </span>
                                          </button>
                                        ))}
                                      </div>
                                    )}
                                  </div>
                                </td>
                                <td className="py-2 px-2">
                                  <div className="flex items-center gap-1">
                                    <input
                                      type="number"
                                      min="1"
                                      step="any"
                                      required
                                      value={player.duration}
                                      onChange={(e) =>
                                        handleUpdateManualPlayerRow(idx, {
                                          duration: Number(e.target.value),
                                        })
                                      }
                                      className="w-16 px-2 py-1.5 bg-slate-50 border border-slate-200 rounded-lg text-left font-mono font-bold"
                                    />
                                    <select
                                      value={player.durationUnit}
                                      onChange={(e) => {
                                        const newUnit = e.target.value as 'minutes' | 'hours';
                                        let newDur = player.duration;
                                        if (player.durationUnit === 'minutes' && newUnit === 'hours') {
                                          newDur = Math.round((player.duration / 60) * 100) / 100;
                                        } else if (player.durationUnit === 'hours' && newUnit === 'minutes') {
                                          newDur = Math.round(player.duration * 60);
                                        }
                                        handleUpdateManualPlayerRow(idx, { durationUnit: newUnit, duration: newDur });
                                      }}
                                      className="px-1.5 py-1.5 bg-slate-100 border border-slate-200 rounded-lg text-[10px] font-bold"
                                    >
                                      <option value="minutes">دقیقه</option>
                                      <option value="hours">ساعت</option>
                                    </select>
                                  </div>
                                </td>
                                <td className="py-2 px-2">
                                  <input
                                    type="number"
                                    min="0"
                                    step="any"
                                    required
                                    value={player.hourlyRate === '' ? '' : toDisplay(player.hourlyRate)}
                                    onChange={(e) =>
                                      handleUpdateManualPlayerRow(idx, {
                                        hourlyRate: e.target.value === '' ? '' : toBase(Number(e.target.value)),
                                      })
                                    }
                                    className="w-28 px-2 py-1.5 bg-white border border-amber-300 rounded-lg text-left font-mono font-bold text-slate-900"
                                    title="نرخ ساعتی قدیمی یا توافقی این بازیکن (Snapshot)"
                                  />
                                </td>
                                <td className="py-2 px-2">
                                  <div className="flex items-center gap-1">
                                    <input
                                      type="number"
                                      min="0"
                                      step="any"
                                      value={player.discountType === 'fixed' ? toDisplay(player.discount) : player.discount}
                                      onChange={(e) =>
                                        handleUpdateManualPlayerRow(idx, {
                                          discount: player.discountType === 'fixed' ? toBase(Math.max(0, Number(e.target.value))) : Math.max(0, Number(e.target.value)),
                                        })
                                      }
                                      className="w-16 px-2 py-1.5 bg-slate-50 border border-slate-200 rounded-lg text-left font-mono"
                                    />
                                    <select
                                      value={player.discountType}
                                      onChange={(e) =>
                                        handleUpdateManualPlayerRow(idx, {
                                          discountType: e.target.value as 'percent' | 'fixed',
                                        })
                                      }
                                      className="px-1.5 py-1.5 bg-slate-100 border border-slate-200 rounded-lg text-[10px] font-bold"
                                    >
                                      <option value="percent">٪ درصد</option>
                                      <option value="fixed">{currencyLabel()}</option>
                                    </select>
                                  </div>
                                </td>
                                <td className="py-2.5 px-2 text-left font-mono font-extrabold text-amber-950">
                                  {formatPrice(rowFinal)}
                                </td>
                                <td className="py-2 px-2 text-center">
                                  <button
                                    type="button"
                                    onClick={() => handleRemoveManualPlayerRow(idx)}
                                    className="p-1 text-rose-500 hover:text-rose-700 hover:bg-rose-50 rounded-lg font-bold"
                                    title="حذف ردیف بازیکن"
                                  >
                                    🗑️
                                  </button>
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>
              )}

              {/* SECTION 3: Boardgame Services (اجاره بازی، حق سرویس، ایونت/مافیا با قیمت قابل ویرایش دستی) */}
              <div className="bg-indigo-50/50 p-4 rounded-xl border border-indigo-200/80 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="font-extrabold text-indigo-950 text-xs flex items-center gap-1.5">
                      <span>🎯 ۳. خدمات بردگیم و سرویس میز (اجاره بازی، حق سرویس، مافیا/ایونت)</span>
                    </div>
                    <p className="text-[10px] text-indigo-800/80 mt-0.5">
                      می‌توانید از لیست خدمات انتخاب کنید یا عنوان دلخواه بنویسید؛ قیمت واحد هر خدمت به صورت دستی قابل ویرایش است.
                    </p>
                  </div>
                  <span className="text-xs text-indigo-950 font-mono font-extrabold bg-white px-2.5 py-1 rounded-lg border border-indigo-200">
                    جمع خدمات بردگیم: {formatPrice(manualExtraServicesTotal)}
                  </span>
                </div>

                {manualGameServices.length > 0 && (
                  <div className="space-y-1.5">
                    {manualGameServices.map((gs, idx) => (
                      <div
                        key={idx}
                        className="bg-white p-2.5 rounded-lg border border-indigo-200 flex flex-wrap sm:flex-nowrap items-center justify-between gap-2 text-[11px]"
                      >
                        <input
                          type="text"
                          value={gs.title}
                          onChange={(e) => handleUpdateManualGameService(idx, { title: e.target.value })}
                          className="font-bold text-slate-900 flex-1 min-w-36 px-2 py-1 bg-slate-50 border border-slate-200 rounded"
                          placeholder="عنوان خدمت..."
                        />
                        <div className="flex items-center gap-1 shrink-0">
                          <span className="text-slate-500 text-[10px]">قیمت واحد ({currencyLabel()}):</span>
                          <input
                            type="number"
                            min="0"
                            step="any"
                            value={toDisplay(gs.unit_price)}
                            onChange={(e) => handleUpdateManualGameService(idx, { unit_price: toBase(Number(e.target.value)) })}
                            className="w-28 px-2 py-1 bg-indigo-50/50 border border-indigo-300 rounded text-left font-mono font-bold"
                          />
                        </div>
                        <div className="flex items-center gap-1 shrink-0">
                          <span className="text-slate-500 text-[10px]">تعداد:</span>
                          <input
                            type="number"
                            min="1"
                            value={gs.quantity}
                            onChange={(e) => handleUpdateManualGameService(idx, { quantity: Number(e.target.value) })}
                            className="w-16 px-2 py-1 bg-slate-50 border border-slate-200 rounded text-center font-mono font-bold"
                          />
                        </div>
                        <div className="font-mono font-extrabold text-indigo-950 min-w-24 text-left">
                          {formatPrice(gs.total_price)}
                        </div>
                        <button
                          type="button"
                          onClick={() => handleRemoveManualGameService(idx)}
                          className="text-rose-500 hover:text-rose-700 p-1 font-bold"
                          title="حذف خدمت"
                        >
                          🗑️
                        </button>
                      </div>
                    ))}
                  </div>
                )}

                <div className="grid grid-cols-1 sm:grid-cols-12 gap-2 items-end pt-1">
                  <div className="sm:col-span-3">
                    <label className="block text-[10px] font-bold text-slate-700 mb-0.5">انتخاب از خدمات تعریف‌شده:</label>
                    <select
                      value={manualNewServiceId}
                      onChange={(e) => {
                        const val = e.target.value ? Number(e.target.value) : '';
                        setManualNewServiceId(val);
                        if (val !== '') {
                          const found = gameServicesList.find((g) => g.id === val);
                          if (found) {
                            setManualNewServiceTitle(found.name);
                            setManualNewServicePrice(toDisplay(found.price));
                          }
                        }
                      }}
                      className="w-full px-2 py-1.5 bg-white border border-slate-200 rounded-lg text-xs"
                    >
                      <option value="">انتخاب یا تایپ دستی...</option>
                      {gameServicesList.map((gs) => (
                        <option key={gs.id} value={gs.id}>
                          {gs.name} — {formatPrice(gs.price)}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="sm:col-span-3">
                    <label className="block text-[10px] font-bold text-slate-700 mb-0.5">عنوان خدمت (مثلاً اجاره بازی / حق سرویس):</label>
                    <input
                      type="text"
                      value={manualNewServiceTitle}
                      onChange={(e) => setManualNewServiceTitle(e.target.value)}
                      placeholder="مثلاً اجاره بردگیم / حق سرویس..."
                      className="w-full px-2.5 py-1.5 bg-white border border-slate-200 rounded-lg text-xs"
                    />
                  </div>
                  <div className="sm:col-span-2">
                    <label className="block text-[10px] font-bold text-slate-700 mb-0.5">قیمت واحد دستی ({currencyLabel()}):</label>
                    <input
                      type="number"
                      min="0"
                      step="any"
                      value={manualNewServicePrice === '' ? '' : toDisplay(manualNewServicePrice)}
                      onChange={(e) => setManualNewServicePrice(e.target.value === '' ? '' : toBase(Number(e.target.value)))}
                      placeholder="قیمت در آن تاریخ"
                      className="w-full px-2 py-1.5 bg-white border border-indigo-300 rounded-lg text-left font-mono font-bold"
                    />
                  </div>
                  <div className="sm:col-span-2">
                    <label className="block text-[10px] font-bold text-slate-700 mb-0.5">تعداد:</label>
                    <input
                      type="number"
                      min="1"
                      value={manualNewServiceQty}
                      onChange={(e) => setManualNewServiceQty(Math.max(1, Number(e.target.value)))}
                      className="w-full px-2 py-1.5 bg-white border border-slate-200 rounded-lg text-center font-mono"
                    />
                  </div>
                  <div className="sm:col-span-2">
                    <button
                      type="button"
                      onClick={handleAddManualGameService}
                      className="w-full py-1.5 px-3 bg-indigo-700 hover:bg-indigo-800 text-white rounded-lg font-bold text-xs shadow-2xs transition-all"
                    >
                      + افزودن خدمت
                    </button>
                  </div>
                </div>
              </div>

              {/* SECTION 4: Cafe Orders (غذا و نوشیدنی با قیمت واحد کاملاً قابل ویرایش دستی) */}
              <div className="bg-emerald-50/50 p-4 rounded-xl border border-emerald-200/80 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="font-extrabold text-emerald-950 text-xs flex items-center gap-1.5">
                      <span>☕ ۴. سفارشات کافه (غذا و نوشیدنی با قابلیت ویرایش دستی قیمت قدیمی)</span>
                    </div>
                    <p className="text-[10px] text-emerald-800/80 mt-0.5">
                      با انتخاب آیتم از منو، قیمت فعلی به عنوان پیشنهاد اولیه درج می‌شود اما می‌توانید قیمت زمان صدور فاکتور را دستی وارد یا ویرایش کنید.
                    </p>
                  </div>
                  <span className="text-xs text-emerald-950 font-mono font-extrabold bg-white px-2.5 py-1 rounded-lg border border-emerald-200">
                    جمع کل سفارشات کافه: {formatPrice(manualTotalCafeFee)}
                  </span>
                </div>

                {manualCafeItems.length > 0 && (
                  <div className="space-y-1.5">
                    {manualCafeItems.map((ci, idx) => (
                      <div
                        key={idx}
                        className="bg-white p-2.5 rounded-lg border border-emerald-200 flex flex-wrap sm:flex-nowrap items-center justify-between gap-2 text-[11px]"
                      >
                        <input
                          type="text"
                          value={ci.title}
                          onChange={(e) => handleUpdateManualCafeItem(idx, { title: e.target.value })}
                          className="font-bold text-slate-900 flex-1 min-w-36 px-2 py-1 bg-slate-50 border border-slate-200 rounded"
                        />
                        <div className="flex items-center gap-1 shrink-0">
                          <span className="text-slate-500 text-[10px]">قیمت واحد دستی ({currencyLabel()}):</span>
                          <input
                            type="number"
                            min="0"
                            step="any"
                            value={toDisplay(ci.unit_price)}
                            onChange={(e) => handleUpdateManualCafeItem(idx, { unit_price: toBase(Number(e.target.value)) })}
                            className="w-28 px-2 py-1 bg-emerald-50/50 border border-emerald-300 rounded text-left font-mono font-bold"
                            title="قیمت واحد در زمان صدور فاکتور (Snapshot)"
                          />
                        </div>
                        <div className="flex items-center gap-1 shrink-0">
                          <span className="text-slate-500 text-[10px]">تعداد:</span>
                          <input
                            type="number"
                            min="1"
                            value={ci.quantity}
                            onChange={(e) => handleUpdateManualCafeItem(idx, { quantity: Number(e.target.value) })}
                            className="w-16 px-2 py-1 bg-slate-50 border border-slate-200 rounded text-center font-mono font-bold"
                          />
                        </div>
                        <div className="font-mono font-extrabold text-emerald-950 min-w-24 text-left">
                          {formatPrice(ci.total_price)}
                        </div>
                        <button
                          type="button"
                          onClick={() => handleRemoveManualCafeItem(idx)}
                          className="text-rose-500 hover:text-rose-700 p-1 font-bold"
                          title="حذف سفارش"
                        >
                          🗑️
                        </button>
                      </div>
                    ))}
                  </div>
                )}

                <div className="grid grid-cols-1 sm:grid-cols-12 gap-2 items-end pt-1">
                  <div className="sm:col-span-3">
                    <label className="block text-[10px] font-bold text-slate-700 mb-0.5">انتخاب از منوی کافه:</label>
                    <select
                      value={manualNewCafeProdId}
                      onChange={(e) => {
                        const val = e.target.value ? Number(e.target.value) : '';
                        setManualNewCafeProdId(val);
                        if (val !== '') {
                          const found = productsList.find((p) => p.id === val);
                          if (found) {
                            setManualNewCafeTitle(found.persian_name || found.name);
                            setManualNewCafePrice(toDisplay(found.price));
                          }
                        }
                      }}
                      className="w-full px-2 py-1.5 bg-white border border-slate-200 rounded-lg text-xs"
                    >
                      <option value="">انتخاب از منو یا تایپ دستی...</option>
                      {productsList.map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.persian_name || p.name} — {formatPrice(p.price)}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="sm:col-span-3">
                    <label className="block text-[10px] font-bold text-slate-700 mb-0.5">نام سفارش (قابل ویرایش):</label>
                    <input
                      type="text"
                      value={manualNewCafeTitle}
                      onChange={(e) => setManualNewCafeTitle(e.target.value)}
                      placeholder="نام غذا یا نوشیدنی..."
                      className="w-full px-2.5 py-1.5 bg-white border border-slate-200 rounded-lg text-xs"
                    />
                  </div>
                  <div className="sm:col-span-2">
                    <label className="block text-[10px] font-bold text-slate-700 mb-0.5">قیمت واحد دستی ({currencyLabel()}):</label>
                    <input
                      type="number"
                      min="0"
                      step="any"
                      value={manualNewCafePrice === '' ? '' : toDisplay(manualNewCafePrice)}
                      onChange={(e) => setManualNewCafePrice(e.target.value === '' ? '' : toBase(Number(e.target.value)))}
                      placeholder="قیمت قدیمی/دستی"
                      className="w-full px-2 py-1.5 bg-white border border-emerald-300 rounded-lg text-left font-mono font-bold"
                    />
                  </div>
                  <div className="sm:col-span-2">
                    <label className="block text-[10px] font-bold text-slate-700 mb-0.5">تعداد:</label>
                    <input
                      type="number"
                      min="1"
                      value={manualNewCafeQty}
                      onChange={(e) => setManualNewCafeQty(Math.max(1, Number(e.target.value)))}
                      className="w-full px-2 py-1.5 bg-white border border-slate-200 rounded-lg text-center font-mono"
                    />
                  </div>
                  <div className="sm:col-span-2">
                    <button
                      type="button"
                      onClick={handleAddManualCafeItem}
                      className="w-full py-1.5 px-3 bg-emerald-700 hover:bg-emerald-800 text-white rounded-lg font-bold text-xs shadow-2xs transition-all"
                    >
                      + افزودن سفارش
                    </button>
                  </div>
                </div>
              </div>

              {/* SECTION 5: Tax (مالیات دستی - درصدی یا مبلغ ثابت) & Overall Discount & Notes */}
              <div className="bg-slate-50 p-4 rounded-xl border border-slate-200 grid grid-cols-1 sm:grid-cols-3 gap-4">
                <div className="space-y-2">
                  <label className="block text-[11px] font-extrabold text-slate-800">
                    ۴. تنظیمات مالیات (Tax) برای این فاکتور:
                  </label>
                  <label className="inline-flex items-center gap-2 cursor-pointer text-xs font-bold text-slate-700">
                    <input
                      type="checkbox"
                      checked={manualTaxEnabled}
                      onChange={(e) => setManualTaxEnabled(e.target.checked)}
                      className="rounded text-amber-800 w-4 h-4"
                    />
                    <span>اعمال مالیات روی این فاکتور</span>
                  </label>
                  {manualTaxEnabled && (
                    <div className="flex items-center gap-1.5 pt-1">
                      <select
                        value={manualTaxMode}
                        onChange={(e) => setManualTaxMode(e.target.value as 'percent' | 'fixed')}
                        className="px-2 py-1.5 bg-white border border-slate-200 rounded-lg text-[11px] font-bold"
                      >
                        <option value="percent">درصد مالیات (٪)</option>
                        <option value="fixed">مبلغ ثابت مالیات ({currencyLabel()})</option>
                      </select>
                      {manualTaxMode === 'percent' ? (
                        <input
                          type="number"
                          min="0"
                          max="100"
                          step="any"
                          value={manualTaxRate}
                          onChange={(e) => setManualTaxRate(Math.max(0, Number(e.target.value)))}
                          className="w-24 px-2 py-1.5 bg-white border border-amber-300 rounded-lg text-left font-mono font-bold"
                        />
                      ) : (
                        <input
                          type="number"
                          min="0"
                          step="any"
                          value={toDisplay(manualTaxAmount)}
                          onChange={(e) => setManualTaxAmount(toBase(Math.max(0, Number(e.target.value))))}
                          className="w-28 px-2 py-1.5 bg-white border border-amber-300 rounded-lg text-left font-mono font-bold"
                        />
                      )}
                    </div>
                  )}
                </div>

                <div className="space-y-2">
                  <label className="block text-[11px] font-extrabold text-slate-800">
                    تخفیف کلی فاکتور (علاوه بر تخفیف بازیکنان - {currencyLabel()}):
                  </label>
                  <input
                    type="number"
                    min="0"
                    step="any"
                    value={toDisplay(manualDiscount)}
                    onChange={(e) => setManualDiscount(toBase(Math.max(0, Number(e.target.value))))}
                    className="w-full px-2.5 py-1.5 bg-white border border-slate-200 rounded-lg text-left font-mono font-bold"
                  />
                  <label className="inline-flex items-center gap-2 cursor-pointer text-[11px] font-medium text-slate-600 pt-1">
                    <input
                      type="checkbox"
                      checked={manualDeductInventory}
                      onChange={(e) => setManualDeductInventory(e.target.checked)}
                      className="rounded text-emerald-700 w-3.5 h-3.5"
                    />
                    <span>کسر مواد اولیه سفارشات کافه از موجودی انبار فعلی</span>
                  </label>
                </div>

                <div className="space-y-2">
                  <label className="block text-[11px] font-extrabold text-slate-800">توضیحات / شماره رسید کاغذی:</label>
                  <textarea
                    rows={2}
                    value={manualNotes}
                    onChange={(e) => setManualNotes(e.target.value)}
                    placeholder="مثلاً: ثبت از روی فیش کاغذی شماره ۱۲۴..."
                    className="w-full px-2.5 py-1.5 bg-white border border-slate-200 rounded-lg text-xs"
                  />
                </div>
              </div>

              {/* SECTION 6: Real-time Live Calculation Summary Footer */}
              <div className="bg-slate-900 text-white p-4 rounded-2xl border border-slate-800 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-2">
                  <span className="font-extrabold text-amber-400 text-xs flex items-center gap-1.5">
                    <span>🧮 ۵. نمایش زنده (Real-time) محاسبات فاکتور دستی</span>
                  </span>
                  <span className="text-[10px] text-slate-400 font-mono">
                    مبلغ نهایی = (جمع بردگیم + جمع سفارشات + مالیات) - تخفیف کل
                  </span>
                </div>

                <div className="grid grid-cols-2 sm:grid-cols-6 gap-3 text-[11px]">
                  <div className="bg-slate-800/80 p-2.5 rounded-xl">
                    <span className="text-slate-400 block text-[10px]">ورودی بازیکنان (خالص):</span>
                    <span className="font-mono font-bold text-amber-200">{formatPrice(manualPlayersNet)}</span>
                    {manualPlayersDiscountTotal > 0 && (
                      <span className="block text-[9px] text-emerald-400 font-mono">
                        (کسر تخفیف اعضا: {formatPrice(manualPlayersDiscountTotal)})
                      </span>
                    )}
                  </div>
                  <div className="bg-slate-800/80 p-2.5 rounded-xl">
                    <span className="text-slate-400 block text-[10px]">خدمات بردگیم میز:</span>
                    <span className="font-mono font-bold text-indigo-200">{formatPrice(manualExtraServicesTotal)}</span>
                  </div>
                  <div className="bg-slate-800/80 p-2.5 rounded-xl">
                    <span className="text-slate-400 block text-[10px]">جمع کل سفارشات کافه:</span>
                    <span className="font-mono font-bold text-emerald-200">{formatPrice(manualTotalCafeFee)}</span>
                  </div>
                  <div className="bg-slate-800/80 p-2.5 rounded-xl">
                    <span className="text-slate-400 block text-[10px]">تخفیف کل فاکتور:</span>
                    <span className="font-mono font-bold text-rose-300">-{formatPrice(manualOverallDiscount)}</span>
                  </div>
                  <div className="bg-slate-800/80 p-2.5 rounded-xl">
                    <span className="text-slate-400 block text-[10px]">مالیات (Tax):</span>
                    <span className="font-mono font-bold text-amber-300">+{formatPrice(manualComputedTax)}</span>
                  </div>
                  <div className="bg-amber-950/90 border border-amber-500/50 p-2.5 rounded-xl">
                    <span className="text-amber-300 block text-[10px] font-bold">مبلغ نهایی قابل پرداخت:</span>
                    <span className="font-mono font-black text-amber-400 text-sm">{formatPrice(manualFinalPayable)}</span>
                  </div>
                </div>
              </div>

              {/* Submit / Cancel Buttons */}
              <div className="flex items-center gap-3 pt-2 border-t border-slate-100">
                <button
                  type="button"
                  onClick={() => setShowManualModal(false)}
                  className="py-2.5 px-5 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-xl font-bold text-xs"
                >
                  انصراف
                </button>
                <button
                  type="submit"
                  disabled={savingManual}
                  className="flex-1 py-2.5 px-6 bg-indigo-700 hover:bg-indigo-800 text-white rounded-xl font-black text-xs shadow-md disabled:opacity-50 transition-all"
                >
                  {savingManual ? 'در حال ثبت فاکتور دستی و محاسبه امتیازات...' : '✅ ثبت نهایی فاکتور دستی / قدیمی در سیستم'}
                </button>
              </div>
            </form>
          </div>
        );
      })()}

      {/* Edit Modal */}
      {editInvoice && (() => {
        const calcPlayersFee = (editPlayers || []).reduce(
          (acc, p) => acc + calculatePlayerFinalAmount(p),
          0
        );
        const calcExtraServicesFee = (editGameServices || []).reduce(
          (acc, gs) => acc + (gs.total_price || ((gs.quantity || 1) * (gs.unit_price || 0)) || 0),
          0
        );
        const calcGameServiceFee = calcPlayersFee + calcExtraServicesFee;
        const calcOrdersFee = (editCafeItems || []).reduce((acc, it) => acc + (it.total_price || ((it.quantity || 1) * (it.unit_price || 0)) || 0), 0);
        const calcSubtotal = calcGameServiceFee + calcOrdersFee;
        const calcTaxableBase = Math.max(0, calcSubtotal - (editDiscount || 0));
        const calcTaxRate = editTaxEnabled ? Number(editTaxRate || 0) : 0;
        const calcTaxAmount = editTaxEnabled
          ? (editTaxMode === 'fixed' ? Math.max(0, Math.round(Number(editTaxAmount || 0))) : Math.round(calcTaxableBase * (calcTaxRate / 100)))
          : 0;
        const calcFinalAmount = calcTaxableBase + calcTaxAmount;

        return (
          <div className="fixed inset-0 z-50 flex items-center justify-center p-3 sm:p-4 bg-slate-900/60 backdrop-blur-xs animate-fadeIn">
            <form onSubmit={handleSaveEdit} noValidate className="bg-white rounded-2xl shadow-2xl max-w-4xl w-full p-5 sm:p-6 border border-slate-100 text-xs space-y-4 max-h-[92vh] overflow-y-auto">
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
                      {paymentMethodsList.length === 0 ? (
                        <option value={editInvoice.payment_method || 'card'}>
                          {editInvoice.payment_method || 'کارت‌خوان (پیش‌فرض)'}
                        </option>
                      ) : (
                        <>
                          {editInvoice.payment_method &&
                            !paymentMethodsList.some(
                              (pm) => pm.code.toLowerCase() === (editInvoice.payment_method || '').toLowerCase()
                            ) && (
                              <option value={editInvoice.payment_method}>
                                {editInvoice.payment_method} (ثبت‌شده در فاکتور)
                              </option>
                            )}
                          {paymentMethodsList.map((pm) => (
                            <option key={pm.id} value={pm.code}>
                              {pm.name}
                            </option>
                          ))}
                        </>
                      )}
                    </select>
                  </div>
                  <div>
                    <label className="block text-[11px] font-bold text-slate-700 mb-1">مبلغ تخفیف ({currencyLabel()}):</label>
                    <input
                      type="number"
                      min="0"
                      step="any"
                      value={toDisplay(editDiscount)}
                      onChange={(e) => setEditDiscount(toBase(Number(e.target.value)))}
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

              {/* 2. Per-Player Boardgame Entry Calculation (محاسبه ورودی بردگیم به تفکیک هر بازیکن) */}
              <div className="bg-amber-50/50 p-3.5 rounded-xl border border-amber-200/70 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="font-extrabold text-amber-950 text-xs flex items-center gap-1.5">
                      <span>🎲 محاسبه ورودی بردگیم (به تفکیک هر بازیکن)</span>
                      <span className="px-2 py-0.5 rounded-full bg-amber-100 text-amber-900 text-[10px] font-bold">
                        {toPersianDigits(editPlayers.length)} بازیکن
                      </span>
                    </div>
                    <p className="text-[10px] text-amber-800/80 mt-0.5">
                      نرخ ساعتی و تخفیف عضویت بر اساس وضعیت باشگاه از تنظیمات خوانده می‌شود و به صورت دستی نیز قابل تغییر است.
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="text-xs text-amber-950 font-mono font-extrabold bg-white px-2.5 py-1 rounded-lg border border-amber-200">
                      جمع کل ورودی بردگیم: {formatPrice(calcGameServiceFee)}
                    </span>
                    <button
                      type="button"
                      onClick={handleAddPlayerRow}
                      className="py-1.5 px-3 bg-amber-800 hover:bg-amber-900 text-white rounded-lg font-bold text-[11px] flex items-center gap-1 shadow-2xs transition-all"
                    >
                      <span>➕</span> افزودن بازیکن
                    </button>
                  </div>
                </div>

                {editPlayers.length === 0 ? (
                  <div className="py-4 text-center text-slate-500 bg-white rounded-xl border border-dashed border-amber-300 text-[11px] space-y-2">
                    <div>هیچ بازیکنی برای ورودی بردگیم تعریف نشده است.</div>
                    <button
                      type="button"
                      onClick={handleAddPlayerRow}
                      className="py-1.5 px-4 bg-amber-100 hover:bg-amber-200 text-amber-900 rounded-lg font-bold text-[11px]"
                    >
                      + افزودن اولین بازیکن
                    </button>
                  </div>
                ) : (
                  <div className="overflow-x-auto bg-white rounded-xl border border-amber-200/80 shadow-2xs">
                    <table className="w-full text-right text-[11px]">
                      <thead className="bg-amber-100/60 text-amber-950 font-extrabold border-b border-amber-200/80">
                        <tr>
                          <th className="py-2 px-2 text-center w-8">#</th>
                          <th className="py-2 px-2 min-w-28">نام بازیکن (اختیاری)</th>
                          <th className="py-2 px-2 min-w-40">وضعیت عضویت / شماره عضویت</th>
                          <th className="py-2 px-2 min-w-32">مدت بازی</th>
                          <th className="py-2 px-2 min-w-28">نرخ ساعتی ({currencyLabel()})</th>
                          <th className="py-2 px-2 min-w-32">تخفیف عضویت</th>
                          <th className="py-2 px-2 min-w-28 text-left">مبلغ نهایی بازیکن</th>
                          <th className="py-2 px-2 text-center w-12">حذف</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {editPlayers.map((player, idx) => {
                          const rowFinal = calculatePlayerFinalAmount(player);
                          return (
                            <tr key={idx} className="hover:bg-amber-50/30 transition-colors align-middle">
                              <td className="py-2 px-2 text-center font-mono font-bold text-slate-500">
                                {toPersianDigits(idx + 1)}
                              </td>
                              <td className="py-2 px-2">
                                <input
                                  type="text"
                                  value={player.name || ''}
                                  onChange={(e) => handleUpdatePlayerRow(idx, { name: e.target.value })}
                                  placeholder={`بازیکن ${toPersianDigits(idx + 1)}`}
                                  className="w-full px-2 py-1 bg-slate-50 border border-slate-200 rounded-lg text-[11px]"
                                />
                              </td>
                              <td className="py-2 px-2">
                                <div className="flex flex-col gap-1">
                                  <select
                                    value={player.membershipStatus}
                                    onChange={(e) =>
                                      handleUpdatePlayerRow(idx, {
                                        membershipStatus: e.target.value as 'member' | 'non_member',
                                      })
                                    }
                                    className={`w-full px-2 py-1 border rounded-lg font-bold text-[11px] ${
                                      player.membershipStatus === 'member'
                                        ? 'bg-emerald-50 border-emerald-300 text-emerald-900'
                                        : 'bg-slate-50 border-slate-200 text-slate-700'
                                    }`}
                                  >
                                    <option value="non_member">غیرعضو (عادی)</option>
                                    <option value="member">⭐ عضو باشگاه</option>
                                  </select>
                                  {player.membershipStatus === 'member' && (
                                    <input
                                      type="text"
                                      value={player.membershipId || ''}
                                      onChange={(e) => handleUpdatePlayerRow(idx, { membershipId: e.target.value })}
                                      placeholder="شماره عضویت / موبایل..."
                                      className="w-full px-2 py-1 bg-white border border-emerald-200 rounded-lg text-[10px] font-mono text-left"
                                    />
                                  )}
                                </div>
                              </td>
                              <td className="py-2 px-2">
                                <div className="flex items-center gap-1">
                                  <input
                                    type="number"
                                    min="0"
                                    step="any"
                                    required
                                    value={player.duration}
                                    onChange={(e) =>
                                      handleUpdatePlayerRow(idx, {
                                        duration: Number(e.target.value),
                                      })
                                    }
                                    className="w-16 px-2 py-1 bg-slate-50 border border-slate-200 rounded-lg text-left font-mono font-bold"
                                  />
                                  <select
                                    value={player.durationUnit}
                                    onChange={(e) => {
                                      const newUnit = e.target.value as 'minutes' | 'hours';
                                      let newDur = player.duration;
                                      if (player.durationUnit === 'minutes' && newUnit === 'hours') {
                                        newDur = Math.round((player.duration / 60) * 100) / 100;
                                      } else if (player.durationUnit === 'hours' && newUnit === 'minutes') {
                                        newDur = Math.round(player.duration * 60);
                                      }
                                      handleUpdatePlayerRow(idx, { durationUnit: newUnit, duration: newDur });
                                    }}
                                    className="px-1.5 py-1 bg-slate-100 border border-slate-200 rounded-lg text-[10px] font-bold"
                                  >
                                    <option value="minutes">دقیقه</option>
                                    <option value="hours">ساعت</option>
                                  </select>
                                </div>
                              </td>
                              <td className="py-2 px-2">
                                <input
                                  type="number"
                                  min="0"
                                  step="any"
                                  required
                                  value={player.hourlyRate === '' ? '' : toDisplay(player.hourlyRate)}
                                  onChange={(e) =>
                                    handleUpdatePlayerRow(idx, {
                                      hourlyRate: e.target.value === '' ? '' : toBase(Number(e.target.value)),
                                    })
                                  }
                                  className="w-24 px-2 py-1 bg-slate-50 border border-slate-200 rounded-lg text-left font-mono font-bold"
                                />
                              </td>
                              <td className="py-2 px-2">
                                <div className="flex items-center gap-1">
                                  <input
                                    type="number"
                                    min="0"
                                    step="any"
                                    value={player.discountType === 'fixed' ? toDisplay(player.discount) : player.discount}
                                    onChange={(e) =>
                                      handleUpdatePlayerRow(idx, {
                                        discount: player.discountType === 'fixed' ? toBase(Math.max(0, Number(e.target.value))) : Math.max(0, Number(e.target.value)),
                                      })
                                    }
                                    className="w-16 px-2 py-1 bg-slate-50 border border-slate-200 rounded-lg text-left font-mono"
                                  />
                                  <select
                                    value={player.discountType}
                                    onChange={(e) =>
                                      handleUpdatePlayerRow(idx, {
                                        discountType: e.target.value as 'percent' | 'fixed',
                                      })
                                    }
                                    className="px-1.5 py-1 bg-slate-100 border border-slate-200 rounded-lg text-[10px] font-bold"
                                  >
                                    <option value="percent">٪ درصد</option>
                                    <option value="fixed">{currencyLabel()}</option>
                                  </select>
                                </div>
                              </td>
                              <td className="py-2 px-2 text-left font-mono font-extrabold text-amber-950">
                                {formatPrice(rowFinal)}
                              </td>
                              <td className="py-2 px-2 text-center">
                                <button
                                  type="button"
                                  onClick={() => handleRemovePlayerRow(idx)}
                                  className="p-1 text-rose-500 hover:text-rose-700 hover:bg-rose-50 rounded-lg font-bold transition-colors"
                                  title="حذف بازیکن"
                                >
                                  🗑️
                                </button>
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                )}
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
                        <div className="flex items-center gap-1 shrink-0">
                          <span className="text-slate-500 text-[10px]">فی:</span>
                          <input
                            type="number"
                            min="0"
                            step="any"
                            value={toDisplay(item.unit_price)}
                            onChange={(e) => handleUpdateCafeItemPrice(idx, toBase(Number(e.target.value)))}
                            className="w-24 px-2 py-0.5 bg-slate-50 border border-slate-200 rounded text-left font-mono font-bold text-[11px]"
                            title="ویرایش دستی قیمت واحد این آیتم برای این فاکتور"
                          />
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
                  {editInvoice.tax_enabled && calcTaxAmount > 0 && (
                    <div>
                      <span className="text-slate-400 block text-[10px]">مالیات ({toPersianDigits(calcTaxRate)}٪):</span>
                      <span className="font-mono font-bold text-amber-300">+{formatPrice(calcTaxAmount)}</span>
                    </div>
                  )}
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

      {/* Kitchen Order Confirmation Modal (Option 1 vs Option 2) */}
      {kitchenConfirmModal.isOpen && editInvoice && (
        <div className="fixed inset-0 z-60 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-fadeIn">
          <div className="bg-white rounded-2xl shadow-2xl max-w-md w-full p-5 border border-slate-100 text-xs space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-slate-100">
              <h3 className="font-extrabold text-sm text-slate-900 flex items-center gap-2">
                <span>🍳</span>
                <span>ارسال تغییرات اقلام کافه به آشپزخانه</span>
              </h3>
              <button
                type="button"
                onClick={() => setKitchenConfirmModal({ isOpen: false, diffs: [], dispatching: false })}
                className="p-1 text-slate-400 hover:text-slate-700"
              >
                ✕
              </button>
            </div>

            <p className="text-slate-600 leading-relaxed text-[11px]">
              تغییراتی در اقلام منوی کافه برای <strong>{getTableDisplayName(editInvoice.table)}</strong> ایجاد شده است. لطفاً تعیین فرمایید آیا این تغییرات فوراً برای آماده‌سازی به آشپزخانه ارسال شوند یا خیر:
            </p>

            {/* Diff list breakdown */}
            <div className="bg-slate-50 p-3 rounded-xl border border-slate-200/90 space-y-2 max-h-52 overflow-y-auto">
              <div className="text-[10px] font-extrabold text-slate-500">خلاصه تغییرات نسبت به آخرین ارسال:</div>
              <div className="space-y-1.5">
                {kitchenConfirmModal.diffs.map((d, idx) => (
                  <div key={idx} className="flex items-center justify-between bg-white p-2 rounded-lg border border-slate-100 font-medium">
                    <span className="font-bold text-slate-900">{d.title}</span>
                    <span className={`text-[11px] font-black px-2 py-0.5 rounded font-mono ${
                      d.change_type === 'added'
                        ? 'bg-emerald-100 text-emerald-900'
                        : d.change_type === 'increased'
                        ? 'bg-emerald-50 text-emerald-800'
                        : d.change_type === 'cancelled'
                        ? 'bg-rose-100 text-rose-900'
                        : 'bg-amber-50 text-amber-900'
                    }`}>
                      {d.change_type === 'added' && `+${toPersianDigits(d.delta)} (جدید)`}
                      {d.change_type === 'increased' && `+${toPersianDigits(d.delta)} (افزایش از ${toPersianDigits(d.old_quantity)} به ${toPersianDigits(d.new_quantity)})`}
                      {d.change_type === 'cancelled' && `لغو کامل (${toPersianDigits(d.old_quantity)} عدد)`}
                      {d.change_type === 'decreased' && `${toPersianDigits(d.delta)} (کاهش از ${toPersianDigits(d.old_quantity)} به ${toPersianDigits(d.new_quantity)})`}
                    </span>
                  </div>
                ))}
              </div>
            </div>

            {/* Explicit Two Options */}
            <div className="space-y-2 pt-2 border-t border-slate-100">
              <button
                type="button"
                disabled={kitchenConfirmModal.dispatching}
                onClick={() => executeSaveInvoiceEdit(true)}
                className="w-full py-2.5 px-4 bg-emerald-700 hover:bg-emerald-800 text-white rounded-xl font-bold flex items-center justify-center gap-2 shadow-xs transition-all disabled:opacity-50 text-xs"
              >
                <span>🖨️</span>
                <span>ارسال به آشپزخانه (چاپ فیش تغییرات و ذخیره)</span>
              </button>

              <button
                type="button"
                disabled={kitchenConfirmModal.dispatching}
                onClick={() => executeSaveInvoiceEdit(false)}
                className="w-full py-2.5 px-4 bg-slate-100 hover:bg-slate-200 text-slate-800 rounded-xl font-bold flex items-center justify-center gap-2 transition-all disabled:opacity-50 text-xs border border-slate-200"
              >
                <span>💾</span>
                <span>ویرایش بدون ارسال به آشپزخانه (فقط ذخیره تغییرات)</span>
              </button>

              <button
                type="button"
                onClick={() => setKitchenConfirmModal({ isOpen: false, diffs: [], dispatching: false })}
                className="w-full py-1.5 text-center text-slate-400 hover:text-slate-600 text-[11px] font-medium"
              >
                بازگشت به ویرایش
              </button>
            </div>
          </div>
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
