'use client';

import { useState, useEffect } from 'react';
import { api } from '@/lib/api';
import { CheckoutPreview, Customer, TableVisual } from '@/types';
import { showToast } from '@/components/Toast';
import { getStoredUser, canRemoveTableItems, canAccessManagement } from '@/lib/auth';
import { useNormalCafeMode } from '@/lib/cafeMode';
import { useSettingsContext } from '@/lib/settingsContext';
import { toPersianDigits, formatPrice, formatNumber, formatDateTime, toJalaliDisplay, useCurrencyMode, currencyLabel, toDisplay, toBase } from '@/lib/utils';
import { groupDisplayInvoiceItems, clampSettlementQuantity } from '@/lib/orderGrouping';

interface CheckoutModalProps {
  sessionId?: number;
  tableId?: number;
  table?: TableVisual;
  isOpen: boolean;
  onClose: () => void;
  onSuccess: () => void;
}

export default function CheckoutModal({
  sessionId,
  tableId,
  table,
  isOpen,
  onClose,
  onSuccess,
}: CheckoutModalProps) {
  useCurrencyMode();
  const currentUser = getStoredUser();
  const canRemoveItems = canRemoveTableItems(currentUser?.role);
  const canUseStaffAccount = canAccessManagement(currentUser?.role);
  const normalCafeMode = useNormalCafeMode();
  const settingsContext = useSettingsContext();
  const effectiveSessionId = sessionId && sessionId > 0 ? sessionId : (table?.current_session_id || 0);
  const effectiveTableId = table?.id || tableId || 0;
  const [preview, setPreview] = useState<CheckoutPreview | null>(null);
  const [loadingPreview, setLoadingPreview] = useState(true);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const [paymentMethods, setPaymentMethods] = useState<any[]>([]);
  const [paymentMode, setPaymentMode] = useState<'single' | 'multi' | 'staff_account'>('single');
  const [paymentAllocations, setPaymentAllocations] = useState<Array<{ payment_method: string; amount: string }>>([
    { payment_method: 'card', amount: '' },
    { payment_method: 'cash', amount: '' },
  ]);
  const [staffEmployees, setStaffEmployees] = useState<any[]>([]);
  const [loadingStaff, setLoadingStaff] = useState(false);
  const [staffLoadError, setStaffLoadError] = useState<string | null>(null);
  const [staffEmployeeId, setStaffEmployeeId] = useState<number | ''>('');
  const [paymentMethod, setPaymentMethod] = useState<string>('');
  const [customDiscount, setCustomDiscount] = useState<number>(0);
  const [discountTarget, setDiscountTarget] = useState<'boardgame' | 'cafe' | 'invoice'>('invoice');
  const [discountType, setDiscountType] = useState<'fixed' | 'percent'>('fixed');
  const [taxEnabled, setTaxEnabled] = useState<boolean>(true);
  const [notes, setNotes] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [settledResult, setSettledResult] = useState<any | null>(null);
  const [cafeName, setCafeName] = useState<string>('کافه بردگیم');

  // Load cafe name from localStorage and API
  useEffect(() => {
    try {
      const cached = localStorage.getItem('cafe_name');
      if (cached) setCafeName(cached);
    } catch (_) {}

    api.paymentMethods.list({ active_only: true }).then((list) => {
      const activeList = (list && list.length > 0) ? list : [
        { id: 1, name: 'کارت‌خوان', code: 'card', display_order: 1, is_active: true },
        { id: 2, name: 'وجه نقد', code: 'cash', display_order: 2, is_active: true },
        { id: 3, name: 'امتیاز باشگاه', code: 'points', display_order: 3, is_active: true },
      ];
      setPaymentMethods(activeList);
      if (activeList.length > 0) {
        setPaymentMethod((prev) => prev || activeList[0].code);
        setPaymentAllocations((prev) =>
          prev.map((row, idx) => ({
            ...row,
            payment_method: row.payment_method || activeList[Math.min(idx, activeList.length - 1)].code,
          }))
        );
      }
    }).catch(() => {
      const fallbackList = [
        { id: 1, name: 'کارت‌خوان', code: 'card', display_order: 1, is_active: true },
        { id: 2, name: 'وجه نقد', code: 'cash', display_order: 2, is_active: true },
        { id: 3, name: 'امتیاز باشگاه', code: 'points', display_order: 3, is_active: true },
      ];
      setPaymentMethods(fallbackList);
      setPaymentMethod((prev) => prev || 'card');
    });
  }, [isOpen]);

  useEffect(() => {
    const name = settingsContext?.settings?.cafe_name;
    if (name) setCafeName(name);
  }, [settingsContext?.settings?.cafe_name]);

  // Requirement 1: Auto-trigger window.print() once checkout is complete and receipt is rendered
  useEffect(() => {
    if (settledResult && settledResult.trigger_browser_print !== false) {
      const printTimer = setTimeout(() => {
        try {
          window.print();
        } catch (err) {
          console.error('Error auto-triggering print:', err);
        }
      }, 500);
      return () => clearTimeout(printTimer);
    }
  }, [settledResult]);

  // Counter-based partial settlement state (0..unpaid quantity per grouped item)
  const [selectedParticipantIds, setSelectedParticipantIds] = useState<number[]>([]);
  const [selectedOrderQuantities, setSelectedOrderQuantities] = useState<Record<number, number>>({});
  const [selectedGameServiceIds, setSelectedGameServiceIds] = useState<number[]>([]);

  // New / Additional Customer Club panel
  const [showAddCustomer, setShowAddCustomer] = useState(false);
  const [customerMode, setCustomerMode] = useState<'new' | 'existing'>('new');
  const [newCustName, setNewCustName] = useState('');
  const [newCustPhone, setNewCustPhone] = useState('');
  const [newCustPoints, setNewCustPoints] = useState(0);
  const [newCustNotes, setNewCustNotes] = useState('');
  const [savingCustomer, setSavingCustomer] = useState(false);

  // Register Guest Player to Club State
  const [registeringPlayerId, setRegisteringPlayerId] = useState<number | null>(null);
  const [guestName, setGuestName] = useState('');
  const [guestPhone, setGuestPhone] = useState('');
  const [submittingGuestClub, setSubmittingGuestClub] = useState(false);

  // Per-guest-player customer search state
  const [searchingPlayerId, setSearchingPlayerId] = useState<number | null>(null);
  const [playerCustQuery, setPlayerCustQuery] = useState('');
  const [linkingPlayerId, setLinkingPlayerId] = useState<number | null>(null);

  // Existing customer search
  const [existingCustomers, setExistingCustomers] = useState<Customer[]>([]);
  const [searchCustQuery, setSearchCustQuery] = useState('');
  const [selectedExistingId, setSelectedExistingId] = useState<number | ''>('');

  useEffect(() => {
    if (isOpen && (effectiveSessionId > 0 || effectiveTableId > 0)) {
      loadPreview();
      loadExistingCustomers();
      if (canUseStaffAccount) {
        loadStaffEmployees();
      }
    }
  }, [isOpen, effectiveSessionId, effectiveTableId]);

  async function loadPreview() {
    setLoadingPreview(true);
    setPreviewError(null);
    try {
      let data: any;
      if (effectiveSessionId > 0) {
        data = await api.sessions.getCheckoutPreview(effectiveSessionId);
      } else if (effectiveTableId > 0) {
        data = await api.tables.getCheckoutPreview(effectiveTableId);
      } else {
        throw new Error('اطلاعات میز یا نشست مشخص نیست');
      }
      setPreview(data);
      const activeUnsettledPIds = (data.participants || [])
        .filter((p: any) => !p.is_settled && p.status !== 'completed' && p.status !== 'cancelled')
        .map((p: any) => p.id);
      const initialQtyMap: Record<number, number> = {};
      (data.orders_items || (data as any).orders || [])
        .filter((it: any) => !it.is_paid && Number(it.quantity || 0) > 0)
        .forEach((it: any) => {
          initialQtyMap[it.id] = Number(it.quantity || 1);
        });
      const unpaidServiceIds = (data.game_services_items || [])
        .filter((gs: any) => !gs.is_paid)
        .map((gs: any) => gs.id);
      setSelectedParticipantIds(activeUnsettledPIds);
      setSelectedOrderQuantities(initialQtyMap);
      setSelectedGameServiceIds(unpaidServiceIds);
    } catch (err: any) {
      const msg = err.message || 'خطا در بارگذاری اطلاعات فاکتور';
      setPreviewError(msg);
      showToast(msg, 'error');
    } finally {
      setLoadingPreview(false);
    }
  }

  async function loadStaffEmployees() {
    setLoadingStaff(true);
    setStaffLoadError(null);
    try {
      const emps = await api.employees.list(true);
      setStaffEmployees(emps || []);
    } catch (err: any) {
      try {
        const accs = await api.staffAccounts.list(false);
        setStaffEmployees((accs || []).map((a: any) => ({ ...a, id: a.employee_id })));
      } catch {
        setStaffEmployees([]);
        setStaffLoadError(err?.message || 'خطا در دریافت لیست پرسنل');
      }
    } finally {
      setLoadingStaff(false);
    }
  }

  async function loadExistingCustomers() {
    try {
      const list = await api.customers.list();
      setExistingCustomers(list);
    } catch {
      // Ignored
    }
  }

  function openJoinClubForPlayer(p: any) {
    setRegisteringPlayerId(p.id);
    setGuestName(p.name || p.player_name || '');
    setGuestPhone(p.phone || p.player_phone || '');
    setSearchingPlayerId(null);
    setPlayerCustQuery('');
  }

  function openCustomerSearchForPlayer(p: any) {
    setRegisteringPlayerId(null);
    setPlayerCustQuery('');
    setSearchingPlayerId((prev) => (prev === p.id ? null : p.id));
  }

  function filterCustomers(query: string): Customer[] {
    const q = query.trim().toLowerCase();
    if (!q) return existingCustomers.slice(0, 8);
    const normDigits = (s: string) =>
      (s || '')
        .replace(/[۰-۹]/g, (d) => String('۰۱۲۳۴۵۶۷۸۹'.indexOf(d)))
        .replace(/[٠-٩]/g, (d) => String('٠١٢٣٤٥٦٧٨٩'.indexOf(d)));
    const nq = normDigits(q);
    return existingCustomers
      .filter((c) => {
        const name = (c.name || '').toLowerCase();
        const phone = normDigits(c.phone || '');
        return name.includes(q) || (nq && phone.includes(nq));
      })
      .slice(0, 8);
  }

  async function handleLinkCustomerToPlayer(playerId: number, customer: Customer) {
    if (!customer) return;
    setLinkingPlayerId(playerId);
    try {
      await api.sessions.registerPlayerToClub(effectiveSessionId, playerId, {
        customer_id: customer.id,
        name: customer.name,
        phone: customer.phone,
      });
      showToast(`مشتری «${customer.name}» به اعضای باشگاه این میز اضافه شد`, 'success');
      setSearchingPlayerId(null);
      setPlayerCustQuery('');
      await loadPreview();
      await loadExistingCustomers();
    } catch (err: any) {
      showToast(err.message || 'خطا در افزودن مشتری به میز', 'error');
    } finally {
      setLinkingPlayerId(null);
    }
  }

  async function handleRegisterGuestClub(playerId: number) {
    if (!guestPhone.trim()) {
      showToast('شماره همراه برای عضویت در باشگاه الزامی است', 'error');
      return;
    }
    setSubmittingGuestClub(true);
    try {
      await api.sessions.registerPlayerToClub(sessionId, playerId, {
        name: guestName.trim() || undefined,
        phone: guestPhone.trim(),
      });
      showToast(`بازیکن '${guestName.trim()}' با موفقیت به باشگاه متصل شد`, 'success');
      setRegisteringPlayerId(null);
      setGuestName('');
      setGuestPhone('');
      await loadPreview();
      await loadExistingCustomers();
    } catch (err: any) {
      showToast(err.message || 'خطا در ثبت عضویت باشگاه', 'error');
    } finally {
      setSubmittingGuestClub(false);
    }
  }

  // Selection helpers for early / partial settlement (Requirement 1)
  function toggleParticipant(id: number) {
    setSelectedParticipantIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]
    );
  }

  function setOrderItemQuantity(id: number, maxQty: number, nextQty: number) {
    const clamped = clampSettlementQuantity(nextQty, maxQty);
    setSelectedOrderQuantities((prev) => ({
      ...prev,
      [id]: clamped,
    }));
  }

  function stepOrderItemQuantity(id: number, maxQty: number, delta: number) {
    setSelectedOrderQuantities((prev) => {
      const curr = Number(prev[id] ?? 0);
      return {
        ...prev,
        [id]: clampSettlementQuantity(curr + delta, maxQty),
      };
    });
  }

  function toggleGameService(id: number) {
    setSelectedGameServiceIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]
    );
  }

  function selectAll() {
    if (!preview) return;
    const activeUnsettledPIds = (preview.participants || [])
      .filter((p: any) => !p.is_settled && p.status !== 'completed' && p.status !== 'cancelled')
      .map((p: any) => p.id);
    const fullQtyMap: Record<number, number> = {};
    (preview.orders_items || (preview as any).orders || [])
      .filter((it: any) => !it.is_paid && Number(it.quantity || 0) > 0)
      .forEach((it: any) => {
        fullQtyMap[it.id] = Number(it.quantity || 1);
      });
    const unpaidServiceIds = (preview.game_services_items || [])
      .filter((gs: any) => !gs.is_paid)
      .map((gs: any) => gs.id);
    setSelectedParticipantIds(activeUnsettledPIds);
    setSelectedOrderQuantities(fullQtyMap);
    setSelectedGameServiceIds(unpaidServiceIds);
  }

  function selectNone() {
    setSelectedParticipantIds([]);
    const zeroQtyMap: Record<number, number> = {};
    (preview?.orders_items || (preview as any)?.orders || [])
      .filter((it: any) => !it.is_paid)
      .forEach((it: any) => {
        zeroQtyMap[it.id] = 0;
      });
    setSelectedOrderQuantities(zeroQtyMap);
    setSelectedGameServiceIds([]);
  }

  // Create new customer and link to this table session
  async function handleCreateAndLinkCustomer(e: React.FormEvent) {
    e.preventDefault();
    if (!newCustName.trim() || !newCustPhone.trim()) {
      showToast('نام و شماره همراه مشتری الزامی است', 'error');
      return;
    }
    setSavingCustomer(true);
    try {
      const created = await api.customers.create({
        name: newCustName.trim(),
        phone: newCustPhone.trim(),
        points: Number(newCustPoints) || 0,
        notes: newCustNotes ? `ثبت حین تسویه: ${newCustNotes}` : 'ثبت در هنگام تسویه فاکتور میز',
      });

      // Add as a player to the session to track hours and split points
      await api.sessions.addPlayer(sessionId, {
        customer_id: created.id,
        player_name: created.name,
        player_phone: created.phone,
      });

      showToast(`مشتری '${created.name}' در باشگاه ثبت و به فاکتور متصل شد`, 'success');
      
      setNewCustName('');
      setNewCustPhone('');
      setNewCustPoints(0);
      setNewCustNotes('');
      setShowAddCustomer(false);

      await loadPreview();
      await loadExistingCustomers();
    } catch (err: any) {
      showToast(err.message || 'خطا در ثبت مشتری جدید', 'error');
    } finally {
      setSavingCustomer(false);
    }
  }

  // Link an existing customer to this session
  async function handleLinkExistingCustomer() {
    if (!selectedExistingId) return;
    try {
      const cust = existingCustomers.find((c) => c.id === Number(selectedExistingId));
      await api.sessions.addPlayer(sessionId, {
        customer_id: Number(selectedExistingId),
        player_name: cust?.name || 'مشتری باشگاه',
        player_phone: cust?.phone,
      });
      showToast('مشتری با موفقیت به فاکتور متصل شد', 'success');
      setShowAddCustomer(false);
      setSelectedExistingId('');
      await loadPreview();
    } catch (err: any) {
      showToast(err.message || 'خطا در اتصال مشتری', 'error');
    }
  }

  // Unlink a customer from session
  async function handleUnlinkCustomer(customerId: number) {
    try {
      // Find player with this customerId and remove
      const players = await api.sessions.getPlayers(sessionId);
      const target = players.find((p) => p.customer_id === customerId);
      if (target) {
        await api.sessions.removePlayer(sessionId, target.id);
      }
      showToast('مشتری از فاکتور میز جدا شد', 'info');
      await loadPreview();
    } catch (err: any) {
      showToast(err.message || 'خطا در جداسازی مشتری', 'error');
    }
  }

  async function handleConfirmCheckout(withPrint: boolean = true) {
    const qtyPayload: Record<number, number> = {};
    const versionPayload: Record<number, number> = {};
    let totalSelectedUnits = 0;

    for (const it of allUnpaidOrders) {
      const maxQty = Math.max(0, Number(it.quantity || 0));
      const chosen = Number(selectedOrderQuantities[it.id] ?? 0);
      if (chosen < 0 || chosen > maxQty) {
        showToast(`تعداد انتخابی برای «${it.product_name || it.title}» نامعتبر است`, 'error');
        return;
      }
      if (chosen > 0) {
        qtyPayload[it.id] = chosen;
        totalSelectedUnits += chosen;
        if (it.version !== undefined && it.version !== null) {
          versionPayload[it.id] = Number(it.version);
        }
      }
    }

    if (selectedParticipantIds.length === 0 && totalSelectedUnits === 0 && selectedGameServiceIds.length === 0) {
      showToast(normalCafeMode ? 'لطفاً حداقل تعداد ۱ قلم از سفارش کافه را برای تسویه انتخاب کنید' : 'لطفاً حداقل یک ورودی بازیکن، سفارش کافه یا خدمت بازی را برای تسویه انتخاب کنید', 'error');
      return;
    }

    let checkoutPm = paymentMethod;
    let checkoutAllocations: Array<{ payment_method: string; amount: number }> | undefined = undefined;
    let checkoutStaffId: number | undefined = undefined;

    if (paymentMode === 'staff_account') {
      if (!canUseStaffAccount) {
        showToast('فقط مدیرکل و مدیرکافه مجاز به ثبت تسویه در حساب پرسنلی هستند', 'error');
        return;
      }
      if (!staffEmployeeId) {
        showToast('لطفاً پرسنل مورد نظر را برای ثبت در حساب پرسنلی انتخاب کنید', 'error');
        return;
      }
      checkoutPm = 'staff_account';
      checkoutStaffId = Number(staffEmployeeId);
    } else if (paymentMode === 'multi') {
      if (paymentAllocations.length < 2) {
        showToast('در حالت پرداخت ترکیبی حداقل دو روش پرداخت وارد کنید', 'error');
        return;
      }
      const parsedAllocs: Array<{ payment_method: string; amount: number }> = [];
      let sumAlloc = 0;
      for (let i = 0; i < paymentAllocations.length; i++) {
        const row = paymentAllocations[i];
        const amt = toBase(Number(row.amount));
        if (!Number.isFinite(amt) || amt <= 0 || !Number.isInteger(amt)) {
          showToast(`مبلغ ردیف پرداخت ${toPersianDigits(i + 1)} باید عدد صحیح بزرگتر از صفر باشد`, 'error');
          return;
        }
        parsedAllocs.push({ payment_method: row.payment_method, amount: amt });
        sumAlloc += amt;
      }
      if (Math.abs(sumAlloc - finalPayable) > 0.01) {
        showToast(
          `مجموع مبالغ پرداخت ترکیبی (${formatPrice(sumAlloc)}) باید دقیقاً برابر با مبلغ قابل پرداخت (${formatPrice(finalPayable)}) باشد`,
          'error'
        );
        return;
      }
      checkoutAllocations = parsedAllocs;
      checkoutPm = 'multi';
    }

    setSubmitting(true);
    try {
      const customerIds = preview?.customers?.map((c) => c.id) || [];
      let res: any;
      if (effectiveSessionId > 0) {
        res = await api.sessions.checkout(effectiveSessionId, {
          payment_method: checkoutPm,
          payment_allocations: checkoutAllocations,
          staff_employee_id: checkoutStaffId,
          custom_discount_amount: calculatedCustomDiscount,
          discount_target: effectiveSessionId > 0 ? discountTarget : 'cafe',
          discount_type: discountType,
          discount_value: customDiscount || 0,
          customer_ids: customerIds.length > 0 ? customerIds : undefined,
          notes: notes || undefined,
          selected_participant_ids: selectedParticipantIds,
          selected_order_item_quantities: qtyPayload,
          expected_item_versions: Object.keys(versionPayload).length > 0 ? versionPayload : undefined,
          selected_game_service_ids: selectedGameServiceIds,
          is_early_settlement: !isFullSettlement,
          tax_enabled: preview?.tax_available ? taxEnabled : false,
        });
      } else if (effectiveTableId > 0) {
        res = await api.tables.checkout(effectiveTableId, {
          payment_method: checkoutPm,
          payment_allocations: checkoutAllocations,
          staff_employee_id: checkoutStaffId,
          custom_discount_amount: calculatedCustomDiscount,
          discount_target: effectiveSessionId > 0 ? discountTarget : 'cafe',
          discount_type: discountType,
          discount_value: customDiscount || 0,
          customer_id: customerIds[0] || preview?.customer_id || undefined,
          notes: notes || undefined,
          selected_order_item_quantities: qtyPayload,
          expected_item_versions: Object.keys(versionPayload).length > 0 ? versionPayload : undefined,
          is_early_settlement: !isFullSettlement,
          tax_enabled: preview?.tax_available ? taxEnabled : false,
        });
      } else {
        throw new Error('شناسه میز یا نشست نامعتبر است');
      }

      showToast(
        preview?.is_non_boardgame
          ? (normalCafeMode ? 'تسویه حساب فاکتور کافه با موفقیت انجام شد' : 'تسویه حساب فاکتور کافه میز غیر بردگیم با موفقیت انجام شد')
          : (isFullSettlement
              ? 'تسویه حساب و بستن میز با موفقیت انجام شد'
              : 'تسویه زودهنگام اقلام انتخابی انجام شد و فاکتور تفکیکی صادر گردید'),
        'success'
      );
      onSuccess();

      const selectedPmObj = paymentMethods.find((m) => m.code === paymentMethod);
      const isPosMethod = Boolean(
        selectedPmObj?.pos_port ||
        ['pos', 'card'].includes(paymentMethod.toLowerCase()) ||
        selectedPmObj?.name.includes('کارت') ||
        selectedPmObj?.name.toUpperCase().includes('POS')
      );

      let shouldBrowserPrint = withPrint;
      if (res?.id && (isPosMethod || withPrint)) {
        try {
          const posRes = await api.invoices.dispatchPos(res.id);
          if (posRes?.message) {
            showToast(posRes.message, posRes.success ? 'info' : 'error');
          }
          if (posRes && posRes.browser_print === false && posRes.success) {
            shouldBrowserPrint = false;
          } else if (posRes && posRes.browser_print === true) {
            shouldBrowserPrint = true;
          }
        } catch (printErr: any) {
          showToast(
            printErr?.message || 'خطا در ارتباط با چاپگر پیش‌فرض فاکتور؛ چاپ از طریق مرورگر انجام می‌شود.',
            'error'
          );
          shouldBrowserPrint = true;
        }
      }

      if (withPrint || isPosMethod) {
        setSettledResult({
          ...res,
          preview,
          settled_participants: selectedParticipants,
          settled_orders: selectedOrderItems,
          settled_game_services: selectedGameServices,
          notes: res?.notes || notes || undefined,
          is_early_settlement: !isFullSettlement,
          is_non_boardgame: preview?.is_non_boardgame,
          payment_allocations: checkoutAllocations,
          staff_employee_name: staffEmployees.find((e) => e.id === Number(staffEmployeeId))?.name,
          trigger_browser_print: shouldBrowserPrint,
        });
      } else {
        onClose();
      }
    } catch (err: any) {
      showToast(err.message || 'خطا در ثبت تسویه حساب', 'error');
      // Refresh preview so any concurrent settlement or quantity change is reflected immediately
      await loadPreview();
    } finally {
      setSubmitting(false);
    }
  }

  if (!isOpen) return null;

  if (settledResult) {
    const customerName = preview?.customers?.map((c: any) => c.name).filter(Boolean).join('، ') || (preview as any)?.customer_name || 'مشتری آزاد / حضوری';
    const participantsList = (settledResult.settled_participants && settledResult.settled_participants.length > 0)
      ? settledResult.settled_participants
      : (settledResult.preview?.participants || []);
    const rawOrdersList = (settledResult.settled_orders && settledResult.settled_orders.length > 0)
      ? settledResult.settled_orders
      : (settledResult.preview?.orders || settledResult.preview?.orders_items || []);
    const ordersList = groupDisplayInvoiceItems(rawOrdersList);
    const rawGameFee = settledResult.game_fee || 0;
    const rawOrdersFee = settledResult.orders_fee || 0;
    const rawServicesFee = settledResult.game_services_fee || 0;
    const calcSubtotal = rawGameFee + rawOrdersFee + rawServicesFee;
    const discountAmount = settledResult.discount_amount || 0;
    const settledMethodCode = settledResult?.payment_method || paymentMethod;
    const matchedMethod = paymentMethods.find((m) => m.code === settledMethodCode);
    const paymentMethodLabel =
      settledMethodCode === 'staff_account'
        ? `حساب پرسنلی${settledResult?.staff_employee_name ? ` (${settledResult.staff_employee_name})` : ''}`
        : settledMethodCode === 'multi'
        ? 'پرداخت ترکیبی'
        : matchedMethod
        ? matchedMethod.name
        : settledMethodCode === 'card'
        ? 'کارت‌خوان بانکی'
        : settledMethodCode === 'cash'
        ? 'وجه نقد'
        : settledMethodCode;

    let rowNumber = 1;

    const servicesList = (settledResult.settled_game_services && settledResult.settled_game_services.length > 0)
      ? settledResult.settled_game_services
      : (settledResult.preview?.game_services_items || []).filter((gs: any) => !gs.is_paid);

    return (
      <div className="print-modal-root fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-fadeIn print:p-0 print:bg-transparent print:static">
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
        <div className="printable-modal-box bg-white rounded-2xl shadow-2xl max-w-md w-full p-5 border border-slate-100 max-h-[92vh] overflow-y-auto print:max-w-none print:w-full print:p-0 print:border-none print:shadow-none print:m-0 print:overflow-visible">
          
          {/* Printable POS Receipt (Standard 80mm / 58mm POS Paper Structure) */}
          <div id="printable-receipt" className="printable-receipt-card max-w-[310px] mx-auto p-3.5 border border-slate-300 rounded-xl bg-white text-[11px] space-y-2.5 font-vazir print:border-black print:rounded-none" dir="rtl">
            
            {/* 1. POS Header with Dynamic Cafe Name & Stacked Invoice Meta */}
            <div className="text-center pb-2 border-b-2 border-slate-800 print:border-black">
              <h1 className="text-base sm:text-lg font-black text-slate-900 print:text-black">
                {cafeName}
              </h1>
              <div className="text-[10px] font-bold text-slate-600 print:text-black mt-0.5">
                {settledResult.is_early_settlement ? 'فیش تسویه زودهنگام اقلام انتخابی' : 'فیش تسویه حساب مشتری (POS)'}
              </div>
              <div className="text-[10px] text-slate-800 print:text-black mt-2 pt-1.5 border-t border-dashed border-slate-400 print:border-black text-right space-y-0.5">
                <div className="flex justify-between items-center">
                  <span>فاکتور: <strong className="font-mono font-bold">{settledResult.invoice_number || `INV-${settledResult.id || ''}`}</strong></span>
                  <span>میز: <strong>{table?.name || (preview as any)?.table_name || (preview?.table_number ? `میز ${toPersianDigits(preview.table_number)}` : 'آزاد')}</strong></span>
                </div>
                <div className="flex justify-between items-center">
                  <span>تاریخ: <strong className="font-mono">{toJalaliDisplay(settledResult.created_at || new Date().toISOString(), true)}</strong></span>
                  <span>مشتری: <strong>{customerName}</strong></span>
                </div>
              </div>
            </div>

            {/* 2. Compact 4-Column POS Items Table (Fits 80mm / 58mm Roll) */}
            <div className="my-1.5">
              <table className="pos-receipt-table w-full text-[10px] border-collapse border border-slate-400 print:border-black" style={{ tableLayout: 'fixed', width: '100%' }}>
                <colgroup>
                  <col style={{ width: '38%' }} />
                  <col style={{ width: '14%' }} />
                  <col style={{ width: '22%' }} />
                  <col style={{ width: '26%' }} />
                </colgroup>
                <thead>
                  <tr className="bg-slate-100 print:bg-slate-100 border-b border-slate-400 print:border-black text-right font-black">
                    <th className="p-1 border-l border-slate-300 print:border-black">شرح کالا/خدمات</th>
                    <th className="p-1 border-l border-slate-300 print:border-black text-center">تعداد/مدت</th>
                    <th className="p-1 border-l border-slate-300 print:border-black text-left">فی</th>
                    <th className="p-1 text-left">جمع ({currencyLabel()})</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200 print:divide-black text-slate-800 print:text-black font-medium">
                  
                  {/* Boardgame Participants Services */}
                  {participantsList.map((p: any) => {
                    const rNum = rowNumber++;
                    const durationText = p.billable_minutes ? `${toPersianDigits(p.billable_minutes)}د` : (p.formatted_duration || '۱س');
                    const hourlyRateVal = p.applied_hourly_rate || (p.total_charge && p.billable_minutes ? Math.round(p.total_charge / (p.billable_minutes / 60)) : 80000);
                    const fee = p.total_charge || p.fee || 0;
                    return (
                      <tr key={`p-${p.id || rNum}`}>
                        <td className="p-1 border-l border-slate-300 print:border-black break-words">
                          ورودی بازی ({p.name || 'بازیکن'})
                        </td>
                        <td className="p-1 border-l border-slate-300 print:border-black text-center font-mono">{durationText}</td>
                        <td className="print-num p-1 border-l border-slate-300 print:border-black text-left font-mono overflow-hidden">{formatNumber(hourlyRateVal || 0)}</td>
                        <td className="p-1 text-left font-mono font-bold">{formatNumber(fee || 0)}</td>
                      </tr>
                    );
                  })}

                  {/* Special Game Services (Mafia, Events) */}
                  {servicesList.length > 0 ? (
                    servicesList.map((gs: any) => {
                      const rNum = rowNumber++;
                      const qty = gs.quantity || 1;
                      const unitP = gs.unit_price || Math.round((gs.total_price || 0) / qty);
                      return (
                        <tr key={`gs-${gs.id || rNum}`}>
                          <td className="p-1 border-l border-slate-300 print:border-black break-words">
                            {gs.name || gs.title || 'خدمات ویژه مافیا/رویداد'}
                            {gs.participant_name ? ` (${gs.participant_name})` : ''}
                          </td>
                          <td className="p-1 border-l border-slate-300 print:border-black text-center font-mono">{toPersianDigits(qty)}</td>
                          <td className="print-num p-1 border-l border-slate-300 print:border-black text-left font-mono overflow-hidden">{formatNumber(unitP || 0)}</td>
                          <td className="p-1 text-left font-mono font-bold">{formatNumber(gs.total_price || 0)}</td>
                        </tr>
                      );
                    })
                  ) : rawServicesFee > 0 ? (() => {
                    const rNum = rowNumber++;
                    return (
                      <tr key="special-services">
                        <td className="p-1 border-l border-slate-300 print:border-black">خدمات ویژه مافیا و رویدادها</td>
                        <td className="p-1 border-l border-slate-300 print:border-black text-center font-mono">۱</td>
                        <td className="print-num p-1 border-l border-slate-300 print:border-black text-left font-mono overflow-hidden">{formatNumber(rawServicesFee || 0)}</td>
                        <td className="p-1 text-left font-mono font-bold">{formatNumber(rawServicesFee || 0)}</td>
                      </tr>
                    );
                  })() : null}

                  {/* Cafe Orders (Always Grouped) */}
                  {ordersList.map((o: any) => {
                    const rNum = rowNumber++;
                    const qty = o.quantity || 1;
                    const unitPrice = o.unit_price || (o.total_price / qty);
                    return (
                      <tr key={`o-${o.key || o.id || rNum}`}>
                        <td className="p-1 border-l border-slate-300 print:border-black break-words">
                          <div>{o.title || o.product_name || 'آیتم کافه'}</div>
                          {o.notes && (
                            <div className="text-[8.5px] text-slate-500 print:text-black">{o.notes}</div>
                          )}
                        </td>
                        <td className="p-1 border-l border-slate-300 print:border-black text-center font-mono whitespace-nowrap">{toPersianDigits(qty)} عدد</td>
                        <td className="print-num p-1 border-l border-slate-300 print:border-black text-left font-mono whitespace-nowrap overflow-hidden">{formatNumber(unitPrice || 0)}</td>
                        <td className="p-1 text-left font-mono font-bold whitespace-nowrap">{formatNumber(o.total_price || 0)}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            {/* 3. Summary & Totals Footer (خلاصه صورت‌حساب) */}
            <div className="space-y-1.5 pt-2 border-t-2 border-slate-800 print:border-black text-xs">
              <div className="flex justify-between text-slate-700 print:text-black font-medium">
                <span>جمع کل خدمات و کالاها:</span>
                <span className="font-mono font-bold text-slate-900 print:text-black">{formatPrice(calcSubtotal)}</span>
              </div>
              
              {discountAmount > 0 && (
                <div className="space-y-0.5 text-emerald-800 print:text-black font-bold">
                  {(settledResult.membership_discount_amount || 0) > 0 && (
                    <div className="flex justify-between">
                      <span>تخفیف سطح عضویت باشگاه:</span>
                      <span className="font-mono font-bold">- {formatPrice(settledResult.membership_discount_amount)}</span>
                    </div>
                  )}
                  {(settledResult.custom_discount_amount || 0) > 0 ? (
                    <div className="flex justify-between">
                      <span>{settledResult.discount_summary_fa || customDiscountSummaryFa || 'تخفیف ویژه تسویه'}:</span>
                      <span className="font-mono font-bold">- {formatPrice(settledResult.custom_discount_amount)}</span>
                    </div>
                  ) : (settledResult.membership_discount_amount || 0) === 0 ? (
                    <div className="flex justify-between">
                      <span>تخفیف (باشگاه مشتریان / تخفیف ویژه):</span>
                      <span className="font-mono font-bold">- {formatPrice(discountAmount)}</span>
                    </div>
                  ) : null}
                </div>
              )}

              {settledResult.tax_enabled && settledResult.tax_amount > 0 && (
                <div className="flex justify-between text-amber-800 print:text-black font-medium">
                  <span>{settledResult.tax_label || "مالیات ارزش افزوده"} ({toPersianDigits(settledResult.tax_rate)}٪):</span>
                  <span className="font-mono font-bold">+{formatPrice(settledResult.tax_amount)}</span>
                </div>
              )}

              <div className="flex justify-between items-center text-sm font-black pt-2 border-t border-slate-300 print:border-black text-slate-900 print:text-black">
                <span>مبلغ نهایی پرداخت‌شده:</span>
                <span className="font-mono text-base font-black text-emerald-700 print:text-black">{formatPrice(settledResult.final_amount)}</span>
              </div>

              {settledResult?.payment_allocations && settledResult.payment_allocations.length > 1 && (
                <div className="text-[10px] text-slate-700 print:text-black pt-1 space-y-0.5 border-t border-dashed border-slate-200 print:border-black">
                  <div className="font-bold">تفکیک پرداخت:</div>
                  {settledResult.payment_allocations.map((pa: any, idx: number) => {
                    const mObj = paymentMethods.find((m) => m.code === pa.payment_method);
                    return (
                      <div key={idx} className="flex justify-between">
                        <span>{mObj?.name || pa.payment_method}:</span>
                        <span className="font-mono font-bold">{formatPrice(pa.amount)}</span>
                      </div>
                    );
                  })}
                </div>
              )}
              <div className="flex justify-between items-center text-[11px] text-slate-600 print:text-black pt-1">
                <span>روش پرداخت: <strong>{paymentMethodLabel}</strong></span>
                {settledResult.points_earned > 0 && (
                  <span className="text-amber-800 print:text-black font-bold">
                    ⭐ امتیاز وفاداری افزوده شده: {toPersianDigits(settledResult.points_earned)}
                  </span>
                )}
              </div>

            </div>

            {/* 4. Thank You Footer */}
            <div className="text-center text-[10px] text-slate-500 print:text-black pt-3 border-t border-dashed border-slate-300 print:border-black mt-2 font-medium">
              با تشکر از حضور شما در {cafeName} • به امید دیدار مجدد
            </div>
          </div>

          {/* Action buttons (hidden in print) */}
          <div className="flex gap-2 pt-4 print:hidden">
            <button
              type="button"
              onClick={() => {
                setSettledResult(null);
                onClose();
              }}
              className="flex-1 py-2 px-4 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-xl text-xs font-bold transition-all"
            >
              {settledResult.is_early_settlement ? 'تکمیل و بازگشت به میز' : 'بستن و اتمام میز'}
            </button>
            <button
              type="button"
              onClick={() => window.print()}
              className="flex-1 py-2 px-4 bg-amber-800 hover:bg-amber-900 text-white rounded-xl text-xs font-bold shadow-xs flex items-center justify-center gap-1.5 transition-all"
            >
              <span>🖨️</span> چاپ مجدد فاکتور / ذخیره PDF
            </button>
          </div>
        </div>
      </div>
    );
  }

    const allActivePlayers = (preview?.participants || []).filter((p: any) => !p.is_settled && p.status !== 'completed' && p.status !== 'cancelled');
  const allUnpaidOrders = (preview?.orders_items || (preview as any)?.orders || []).filter((it: any) => !it.is_paid);
  const allUnpaidGameServices = (preview?.game_services_items || []).filter((gs: any) => !gs.is_paid);

  const selectedParticipants = (preview?.participants || []).filter((p: any) => selectedParticipantIds.includes(p.id));
  const selectedOrderItems = allUnpaidOrders
    .map((it: any) => {
      const maxQty = Math.max(0, Number(it.quantity || 0));
      const chosenQty = clampSettlementQuantity(Number(selectedOrderQuantities[it.id] ?? 0), maxQty);
      if (chosenQty <= 0) return null;
      const unitP = Number(it.unit_price || (maxQty > 0 ? Number(it.total_price || 0) / maxQty : 0));
      return {
        ...it,
        quantity: chosenQty,
        unit_price: unitP,
        total_price: Math.round(unitP * chosenQty * 100) / 100,
      };
    })
    .filter(Boolean) as any[];
  const selectedGameServices = (preview?.game_services_items || []).filter((gs: any) => selectedGameServiceIds.includes(gs.id));

  const totalUnpaidOrderUnits = allUnpaidOrders.reduce((sum: number, it: any) => sum + Math.max(0, Number(it.quantity || 0)), 0);
  const totalSelectedOrderUnits = selectedOrderItems.reduce((sum: number, it: any) => sum + Math.max(0, Number(it.quantity || 0)), 0);

  const selectedGameFee = selectedParticipants.reduce((sum: number, p: any) => sum + (p.total_charge || p.fee || 0), 0);
  const selectedOrdersFee = selectedOrderItems.reduce((sum: number, it: any) => sum + (it.total_price || 0), 0);
  const selectedGameServicesFee = selectedGameServices.reduce((sum: number, gs: any) => sum + (gs.total_price || 0), 0);

  // Requirement 2: Membership discount strictly on each club member's OWN game fee
  const selectedMembershipDiscount = selectedParticipants.reduce((sum: number, p: any) => {
    const pFee = p.total_charge || p.fee || 0;
    const pDiscPct = p.discount_percent || p.customer?.membership_level?.discount_percent || 0;
    return sum + Math.round((pFee * pDiscPct) / 100);
  }, 0);

  const selectedSubtotal = selectedGameFee + selectedGameServicesFee + selectedOrdersFee;
  const totalBoardgameCharge = selectedGameFee + selectedGameServicesFee;
  const effectiveDiscountTarget = effectiveSessionId > 0 ? discountTarget : 'cafe';
  const discountTargetBase =
    effectiveDiscountTarget === 'boardgame'
      ? Math.max(0, totalBoardgameCharge - selectedMembershipDiscount)
      : effectiveDiscountTarget === 'cafe'
      ? selectedOrdersFee
      : Math.max(0, selectedSubtotal - selectedMembershipDiscount);
  const rawDiscVal = Math.max(0, Number(customDiscount) || 0);
  const calculatedCustomDiscount =
    rawDiscVal <= 0 || discountTargetBase <= 0
      ? 0
      : discountType === 'percent'
      ? Math.min(discountTargetBase, Math.round((discountTargetBase * Math.min(100, rawDiscVal)) / 100))
      : Math.min(discountTargetBase, rawDiscVal);
  const discountTargetLabels: Record<string, string> = {
    boardgame: 'هزینه بردگیم',
    cafe: 'هزینه کافه',
    invoice: 'کل فاکتور',
  };
  const customDiscountSummaryFa =
    calculatedCustomDiscount > 0
      ? discountType === 'percent'
        ? `تخفیف ${toPersianDigits(Math.min(100, rawDiscVal))}٪ روی ${discountTargetLabels[effectiveDiscountTarget]}`
        : `تخفیف مبلغ ثابت روی ${discountTargetLabels[effectiveDiscountTarget]}`
      : '';
  const totalDiscount = selectedMembershipDiscount + calculatedCustomDiscount;
  const taxableBase = Math.max(0, selectedSubtotal - totalDiscount);
  const taxRate = preview?.tax_available ? (preview?.tax_rate || 0) : 0;
  const taxAmount = taxEnabled && preview?.tax_available ? Math.round(taxableBase * (taxRate / 100)) : 0;
  const finalPayable = taxableBase + taxAmount;

  const isFullSettlement =
    (allActivePlayers.length === 0 || selectedParticipantIds.length === allActivePlayers.length) &&
    (allUnpaidOrders.length === 0 || allUnpaidOrders.every((it: any) => clampSettlementQuantity(Number(selectedOrderQuantities[it.id] ?? 0), Number(it.quantity || 0)) === Number(it.quantity || 0))) &&
    (allUnpaidGameServices.length === 0 || selectedGameServiceIds.length === allUnpaidGameServices.length);

  const filteredExisting = existingCustomers.filter((c) =>
    c.name.toLowerCase().includes(searchCustQuery.toLowerCase()) ||
    c.phone.includes(searchCustQuery)
  );

  const attachedCustomers = preview?.customers || [];

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-fadeIn">
      <div className="bg-white rounded-2xl shadow-2xl max-w-lg w-full p-6 max-h-[95vh] overflow-y-auto border border-slate-100">
        {/* Header */}
        <div className="flex items-center justify-between pb-4 border-b border-slate-100 mb-4">
          <div className="flex items-center gap-2">
            <span className="text-2xl">🧾</span>
            <div>
              <h2 className="font-extrabold text-lg text-slate-900">
                {preview?.is_non_boardgame
                  ? `تسویه فاکتور ${table?.name || (preview as any)?.table_name || `میز ${toPersianDigits(preview?.table_number || '')}`}${normalCafeMode ? '' : ' (غیر بردگیم)'}`
                  : `تسویه حساب ${table?.name || (preview as any)?.table_name || `میز ${toPersianDigits(preview?.table_number || '')}`}`}
              </h2>
              <p className="text-xs text-slate-500">
                {preview?.is_non_boardgame
                  ? 'صدور فاکتور اقلام کافه بدون احتساب سرویس بازی'
                  : (normalCafeMode ? 'محاسبه دقیق سفارشات کافه و تخفیف تسویه' : 'محاسبه دقیق زمان، تخفیف عضویت هر بازیکن و سفارشات باز کافه')}
              </p>
            </div>
          </div>
          <button onClick={onClose} className="p-2 text-slate-400 hover:text-slate-700 rounded-lg">
            ✕
          </button>
        </div>

        {loadingPreview ? (
          <div className="py-12 text-center text-slate-500 text-sm">در حال محاسبه هزینه و زمان بازی...</div>
        ) : previewError ? (
          <div className="py-8 text-center space-y-3">
            <div className="text-3xl text-rose-500">⚠️</div>
            <div className="font-bold text-slate-800 text-sm">خطا در بارگذاری اطلاعات فاکتور تسویه</div>
            <p className="text-xs text-rose-600 font-medium">{previewError}</p>
            <div className="flex gap-2 justify-center pt-3">
              <button
                type="button"
                onClick={loadPreview}
                className="py-2 px-4 bg-amber-800 hover:bg-amber-900 text-white rounded-xl text-xs font-bold shadow-xs"
              >
                تلاش مجدد
              </button>
              <button
                type="button"
                onClick={onClose}
                className="py-2 px-4 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-xl text-xs font-bold"
              >
                بستن
              </button>
            </div>
          </div>
        ) : preview ? (
          <div className="space-y-4">
            {/* Session Summary Card */}
            {preview.is_non_boardgame ? (
              <div className="bg-purple-50/80 rounded-xl p-3.5 border border-purple-200 text-xs space-y-2">
                <div className="flex justify-between items-center">
                  <span className="text-slate-600 font-bold flex items-center gap-1">
                    <span>☕</span> نوع فاکتور:
                  </span>
                  <span className="font-extrabold text-purple-950 text-sm bg-white px-2 py-0.5 rounded-lg border border-purple-200">
                    {normalCafeMode ? 'سفارشات میز' : 'سفارشات کافه (میز غیر بردگیم)'}
                  </span>
                </div>
                <div className="flex justify-between items-center text-slate-600">
                  <span>میز:</span>
                  <span className="font-bold text-slate-800">{table?.name || (preview as any)?.table_name || `میز شماره ${toPersianDigits(preview.table_number || "")}`}</span>
                </div>
                <div className="text-[11px] text-purple-900 bg-purple-100/60 p-2 rounded-lg font-medium">
                  در این حالت فروش سرویس بازی ۰ {currencyLabel()} محاسبه شده و فقط اقلام سفارش کافه تسویه می‌گردند.
                </div>
              </div>
            ) : (
            <div className="bg-slate-50 rounded-xl p-3.5 border border-slate-200 text-xs space-y-2">
              <div className="flex justify-between items-center">
                <span className="text-slate-500">بردگیم:</span>
                <span className="font-extrabold text-slate-800 text-sm">{preview.boardgame_name}</span>
              </div>
              <div className="flex justify-between items-center">
                <span className="text-slate-500">تعداد بازیکنان در حال محاسبه:</span>
                <span className="font-bold text-slate-700">{toPersianDigits(preview.number_of_players)} نفر</span>
              </div>
              <div className="flex justify-between items-center border-t border-slate-200/60 pt-2">
                <span className="text-slate-500">زمان شروع و پایان:</span>
                <span className="font-mono text-slate-700">
                  {formatDateTime(preview.start_time)} تا {formatDateTime(preview.end_time)}
                </span>
              </div>

              {/* Exact and Billed Half-Hour Duration */}
              <div className="bg-amber-100/60 p-2.5 rounded-xl border border-amber-200 text-amber-950 font-bold space-y-1">
                <div className="flex justify-between items-center">
                  <span>مدت زمان دقیق بازی:</span>
                  <span className="font-extrabold text-sm">{preview.formatted_duration}</span>
                </div>
                <div className="text-[11px] text-amber-800 font-medium flex justify-between">
                  <span>نرخ مبنای محاسبه:</span>
                  <span>{formatPrice(preview.game_hourly_rate)} / ساعت برای هر نفر</span>
                </div>
              </div>
            </div>
            )}

              {/* Multi-Customer Club Section */}
              <div className="border-t border-slate-200/60 pt-2 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="font-extrabold text-slate-800 flex items-center gap-1">
                    <span>🌟</span> اعضای باشگاه مشتریان در این میز ({toPersianDigits(attachedCustomers.length)} نفر):
                  </span>
                  <button
                    type="button"
                    onClick={() => setShowAddCustomer(!showAddCustomer)}
                    className="py-1 px-2.5 bg-amber-800 hover:bg-amber-900 text-white rounded-lg text-[11px] font-bold shadow-2xs transition-all flex items-center gap-1"
                  >
                    <span>➕</span> افزودن مشتری
                  </button>
                </div>

                {attachedCustomers.length > 0 ? (
                  <div className="space-y-1.5">
                    {attachedCustomers.map((cust) => (
                      <div
                        key={cust.id}
                        className="flex justify-between items-center bg-white p-2 rounded-xl border border-amber-200/80 text-[11px]"
                      >
                        <div className="flex items-center gap-2">
                          <span>👤</span>
                          <span className="font-bold text-slate-900">{cust.name}</span>
                          <span className="text-slate-400 font-mono text-[10px]">({toPersianDigits(cust.phone)})</span>
                          <span className="px-2 py-0.5 rounded-md text-[10px] bg-amber-100 text-amber-900 font-bold">
                            سطح {cust.level}
                          </span>
                        </div>
                        {canRemoveItems && (
                          <button
                            type="button"
                            onClick={() => handleUnlinkCustomer(cust.id)}
                            className="text-slate-400 hover:text-rose-600 text-xs px-1.5 py-0.5 rounded hover:bg-rose-50"
                            title="حذف از این فاکتور"
                          >
                            ✕
                          </button>
                        )}
                      </div>
                    ))}
                  </div>
                ) : (
                  <div className="p-2.5 bg-white border border-dashed border-slate-300 rounded-xl text-center text-slate-400 text-[11px]">
                    هیچ مشتری برای این میز ثبت نشده است (می‌توانید با دکمه افزودن مشتری، اعضا را اضافه کنید).
                  </div>
                )}
              </div>

              {/* Guest Players Club Registration Section */}
              {(() => {
                const guestParticipants = preview?.participants?.filter((p: any) => !p.customer_id || !p.is_club_member) || [];
                if (guestParticipants.length === 0) return null;
                return (
                  <div className="border-t border-slate-200/60 pt-3 space-y-2">
                    <div className="flex items-center justify-between">
                      <span className="font-extrabold text-slate-800 text-xs flex items-center gap-1">
                        <span>🎁</span> بازیکنان مهمان این میز ({toPersianDigits(guestParticipants.length)} نفر):
                      </span>
                    </div>
                    <p className="text-[11px] text-slate-500">
                      در صورت تمایل مهمانان، می‌توانید با وارد کردن شماره همراه آن‌ها را مستقیماً به باشگاه اضافه کنید تا امتیاز این فاکتور به آن‌ها تعلق گیرد:
                    </p>
                    <div className="space-y-2">
                      {guestParticipants.map((p: any) => (
                        <div key={p.id} className="bg-white p-2.5 rounded-xl border border-slate-200 text-xs space-y-2">
                          <div className="flex justify-between items-center">
                            <div className="flex items-center gap-2">
                              <span className="text-slate-400">👤</span>
                              <span className="font-bold text-slate-900">{p.name || 'مهمان'}</span>
                              <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-100 text-slate-500 font-medium">مهمان آزاد</span>
                              {p.phone && <span className="font-mono text-slate-400 text-[10px]">({toPersianDigits(p.phone)})</span>}
                            </div>
                            <div className="flex items-center gap-1.5">
                              <button
                                type="button"
                                onClick={() => openCustomerSearchForPlayer(p)}
                                className="py-1 px-2.5 bg-slate-800 hover:bg-slate-900 text-white rounded-lg text-[11px] font-bold shadow-2xs transition-all flex items-center gap-1"
                              >
                                <span>🔍</span> جستجوی مشتری
                              </button>
                              <button
                                type="button"
                                onClick={() => openJoinClubForPlayer(p)}
                                className="py-1 px-2.5 bg-emerald-700 hover:bg-emerald-800 text-white rounded-lg text-[11px] font-bold shadow-2xs transition-all flex items-center gap-1"
                              >
                                <span>⭐</span> عضویت در باشگاه
                              </button>
                            </div>
                          </div>

                          {registeringPlayerId === p.id && (
                            <div className="p-3 bg-emerald-50/70 border border-emerald-200 rounded-xl space-y-2.5 mt-2 animate-fadeIn">
                              <div className="text-[11px] font-extrabold text-emerald-950">
                                ثبت «{p.name}» در باشگاه مشتریان و تخصیص امتیازات:
                              </div>
                              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                                <div>
                                  <label className="block text-[10px] font-bold text-slate-700 mb-1">نام و نام خانوادگی:</label>
                                  <input
                                    type="text"
                                    required
                                    value={guestName}
                                    onChange={(e) => setGuestName(e.target.value)}
                                    className="w-full px-2.5 py-1.5 bg-white border border-slate-200 rounded-lg text-xs"
                                  />
                                </div>
                                <div>
                                  <label className="block text-[10px] font-bold text-slate-700 mb-1">شماره تلفن همراه (الزامی):</label>
                                  <input
                                    type="tel"
                                    required
                                    placeholder="09123456789"
                                    value={guestPhone}
                                    onChange={(e) => setGuestPhone(e.target.value)}
                                    className="w-full px-2.5 py-1.5 bg-white border border-slate-200 rounded-lg font-mono text-xs text-left"
                                    dir="ltr"
                                  />
                                </div>
                              </div>
                              <div className="flex justify-end gap-2 pt-1">
                                <button
                                  type="button"
                                  onClick={() => setRegisteringPlayerId(null)}
                                  className="py-1 px-2.5 bg-slate-100 hover:bg-slate-200 text-slate-600 rounded-lg text-[11px] font-bold"
                                >
                                  انصراف
                                </button>
                                <button
                                  type="button"
                                  disabled={submittingGuestClub}
                                  onClick={() => handleRegisterGuestClub(p.id)}
                                  className="py-1 px-3 bg-emerald-800 hover:bg-emerald-900 text-white rounded-lg text-[11px] font-bold shadow-2xs disabled:opacity-50"
                                >
                                  {submittingGuestClub ? 'در حال ثبت...' : 'ثبت عضویت و پیوست به فاکتور'}
                                </button>
                              </div>
                            </div>
                          )}

                          {searchingPlayerId === p.id && (
                            <div className="p-3 bg-slate-50 border border-slate-300 rounded-xl space-y-2.5 mt-2 animate-fadeIn">
                              <div className="text-[11px] font-extrabold text-slate-900">
                                جستجوی مشتری در باشگاه برای «{p.name || 'مهمان'}»:
                              </div>
                              <input
                                type="text"
                                autoFocus
                                placeholder="جستجو با نام یا شماره تلفن..."
                                value={playerCustQuery}
                                onChange={(e) => setPlayerCustQuery(e.target.value)}
                                className="w-full px-2.5 py-1.5 bg-white border border-slate-200 rounded-lg text-xs"
                              />
                              {(() => {
                                const results = filterCustomers(playerCustQuery);
                                if (results.length === 0) {
                                  return (
                                    <div className="p-2.5 bg-white border border-dashed border-slate-300 rounded-lg text-center text-slate-400 text-[11px]">
                                      مشتری‌ای با این نام یا شماره یافت نشد. برای عضویت جدید از دکمه «عضویت در باشگاه» استفاده کنید.
                                    </div>
                                  );
                                }
                                return (
                                  <div className="space-y-1.5 max-h-52 overflow-y-auto">
                                    {results.map((c) => (
                                      <div
                                        key={c.id}
                                        className="flex justify-between items-center bg-white p-2 rounded-lg border border-slate-200 text-[11px]"
                                      >
                                        <div className="flex items-center gap-2 min-w-0">
                                          <span>👤</span>
                                          <span className="font-bold text-slate-900 truncate">{c.name}</span>
                                          {c.phone && <span className="font-mono text-slate-400 text-[10px]">({toPersianDigits(c.phone)})</span>}
                                          {c.membership_level && (
                                            <span className="px-2 py-0.5 rounded-md text-[10px] bg-amber-100 text-amber-900 font-bold shrink-0">
                                              {c.membership_level.persian_name || c.membership_level.name}
                                            </span>
                                          )}
                                          {!c.is_club_member && (
                                            <span className="px-2 py-0.5 rounded-md text-[10px] bg-slate-100 text-slate-500 font-bold shrink-0">
                                              غیرعضو باشگاه
                                            </span>
                                          )}
                                        </div>
                                        <button
                                          type="button"
                                          disabled={linkingPlayerId === p.id}
                                          onClick={() => handleLinkCustomerToPlayer(p.id, c)}
                                          className="py-1 px-2.5 bg-amber-800 hover:bg-amber-900 text-white rounded-lg text-[11px] font-bold shadow-2xs disabled:opacity-50 shrink-0"
                                        >
                                          {linkingPlayerId === p.id ? 'در حال افزودن...' : 'افزودن به باشگاه میز'}
                                        </button>
                                      </div>
                                    ))}
                                  </div>
                                );
                              })()}
                              <div className="flex justify-end pt-0.5">
                                <button
                                  type="button"
                                  onClick={() => { setSearchingPlayerId(null); setPlayerCustQuery(''); }}
                                  className="py-1 px-2.5 bg-slate-100 hover:bg-slate-200 text-slate-600 rounded-lg text-[11px] font-bold"
                                >
                                  بستن
                                </button>
                              </div>
                            </div>
                          )}
                        </div>
                      ))}
                    </div>
                  </div>
                );
              })()}

            {/* Quick Add/Attach Customer Panel */}
            {showAddCustomer && (
              <div className="p-3.5 bg-white rounded-2xl border-2 border-amber-400 shadow-md text-xs space-y-3 animate-fadeIn">
                <div className="flex items-center justify-between pb-2 border-b border-slate-100">
                  <div className="font-extrabold text-slate-900 flex items-center gap-1.5">
                    <span>➕</span> افزودن عضو به باشگاه مشتریان این میز
                  </div>
                  <div className="flex bg-slate-100 p-0.5 rounded-lg gap-1 text-[11px]">
                    <button
                      type="button"
                      onClick={() => setCustomerMode('new')}
                      className={`px-2.5 py-1 rounded-md font-bold transition-all ${
                        customerMode === 'new' ? 'bg-white text-slate-900 shadow-2xs' : 'text-slate-500'
                      }`}
                    >
                      عضو جدید
                    </button>
                    <button
                      type="button"
                      onClick={() => setCustomerMode('existing')}
                      className={`px-2.5 py-1 rounded-md font-bold transition-all ${
                        customerMode === 'existing' ? 'bg-white text-slate-900 shadow-2xs' : 'text-slate-500'
                      }`}
                    >
                      عضو قبلی
                    </button>
                  </div>
                </div>

                {customerMode === 'new' ? (
                  <form onSubmit={handleCreateAndLinkCustomer} className="space-y-2.5">
                    <div className="grid grid-cols-2 gap-2">
                      <div>
                        <label className="block text-[11px] font-bold text-slate-700 mb-1">نام و نام خانوادگی:</label>
                        <input
                          type="text"
                          required
                          placeholder="مثلاً: پوریا حسینی"
                          value={newCustName}
                          onChange={(e) => setNewCustName(e.target.value)}
                          className="w-full px-2.5 py-1.5 text-xs bg-slate-50 border border-slate-200 rounded-lg"
                        />
                      </div>
                      <div>
                        <label className="block text-[11px] font-bold text-slate-700 mb-1">شماره همراه:</label>
                        <input
                          type="text"
                          required
                          placeholder="0912xxxxxxx"
                          value={newCustPhone}
                          onChange={(e) => setNewCustPhone(e.target.value)}
                          className="w-full px-2.5 py-1.5 text-xs bg-slate-50 border border-slate-200 rounded-lg text-left font-mono"
                        />
                      </div>
                    </div>

                    <div className="grid grid-cols-2 gap-2">
                      <div>
                        <label className="block text-[11px] font-bold text-slate-700 mb-1">امتیاز اولیه هدیه (اختیاری):</label>
                        <input
                          type="number"
                          min="0"
                          value={newCustPoints}
                          onChange={(e) => setNewCustPoints(Number(e.target.value))}
                          className="w-full px-2.5 py-1.5 text-xs bg-slate-50 border border-slate-200 rounded-lg"
                        />
                      </div>
                      <div>
                        <label className="block text-[11px] font-bold text-slate-700 mb-1">یادداشت (اختیاری):</label>
                        <input
                          type="text"
                          placeholder="توضیحات..."
                          value={newCustNotes}
                          onChange={(e) => setNewCustNotes(e.target.value)}
                          className="w-full px-2.5 py-1.5 text-xs bg-slate-50 border border-slate-200 rounded-lg"
                        />
                      </div>
                    </div>

                    <div className="flex gap-2 pt-1">
                      <button
                        type="button"
                        onClick={() => setShowAddCustomer(false)}
                        className="py-1.5 px-3 bg-slate-100 hover:bg-slate-200 text-slate-600 rounded-lg font-bold"
                      >
                        بستن
                      </button>
                      <button
                        type="submit"
                        disabled={savingCustomer}
                        className="flex-1 py-1.5 px-3 bg-amber-800 hover:bg-amber-900 text-white rounded-lg font-bold shadow-2xs disabled:opacity-50 flex items-center justify-center gap-1.5"
                      >
                        {savingCustomer ? 'در حال ثبت...' : '✅ ثبت مشتری و افزودن به اعضای میز'}
                      </button>
                    </div>
                  </form>
                ) : (
                  <div className="space-y-2">
                    <div>
                      <input
                        type="text"
                        placeholder="جستجوی نام یا تلفن عضو..."
                        value={searchCustQuery}
                        onChange={(e) => setSearchCustQuery(e.target.value)}
                        className="w-full px-2.5 py-1.5 text-xs bg-slate-50 border border-slate-200 rounded-lg mb-1.5"
                      />
                      <select
                        value={selectedExistingId}
                        onChange={(e) => setSelectedExistingId(e.target.value ? Number(e.target.value) : '')}
                        className="w-full px-2.5 py-1.5 text-xs bg-slate-50 border border-slate-200 rounded-lg max-h-28"
                      >
                        <option value="">انتخاب عضو از لیست ({toPersianDigits(filteredExisting.length)} نفر)...</option>
                        {filteredExisting.map((c) => (
                          <option key={c.id} value={c.id}>
                            {c.name} • {c.phone} ({toPersianDigits(c.points)} امتیاز)
                          </option>
                        ))}
                      </select>
                    </div>
                    <div className="flex gap-2 pt-1">
                      <button
                        type="button"
                        onClick={() => setShowAddCustomer(false)}
                        className="py-1.5 px-3 bg-slate-100 hover:bg-slate-200 text-slate-600 rounded-lg font-bold"
                      >
                        بستن
                      </button>
                      <button
                        type="button"
                        onClick={handleLinkExistingCustomer}
                        disabled={!selectedExistingId}
                        className="flex-1 py-1.5 px-3 bg-slate-900 hover:bg-slate-800 text-white rounded-lg font-bold disabled:opacity-50"
                      >
                        افزودن به اعضای این میز
                      </button>
                    </div>
                  </div>
                )}
              </div>
            )}

            {/* Requirement 1: Mode Banner & Item Selection Controls */}
            <div className="border-t border-slate-200/60 pt-3 space-y-3">
              <div className={`p-3 rounded-2xl border text-xs flex items-center justify-between transition-all ${
                isFullSettlement
                  ? 'bg-emerald-50/80 border-emerald-300 text-emerald-950'
                  : 'bg-amber-50/80 border-amber-300 text-amber-950'
              }`}>
                <div>
                  <div className="font-extrabold flex items-center gap-1.5 text-xs">
                    <span>{isFullSettlement ? 'تسویه کامل میز' : 'تسویه جزئی / زودهنگام'}</span>
                  </div>
                  <p className="text-[11px] text-slate-600 mt-0.5">
                    {isFullSettlement
                      ? 'تمامی ورودی‌ها و سفارشات تسویه شده و میز آزاد می‌گردد.'
                      : 'اقلام و ورودی‌های انتخاب‌شده تسویه شده و از میز حذف می‌شوند (فاکتور مجزا صادر شده و میز باز می‌ماند).'}
                  </p>
                </div>
                <div className="flex gap-1.5">
                  <button
                    type="button"
                    onClick={selectAll}
                    className="py-1 px-2.5 rounded-lg bg-white border border-slate-200 hover:bg-slate-50 text-slate-700 font-bold text-[11px] shadow-2xs"
                  >
                    انتخاب همه
                  </button>
                  <button
                    type="button"
                    onClick={selectNone}
                    className="py-1 px-2.5 rounded-lg bg-white border border-slate-200 hover:bg-slate-50 text-slate-700 font-bold text-[11px] shadow-2xs"
                  >
                    لغو همه
                  </button>
                </div>
              </div>

              {/* Participants Selection List */}
              {preview.participants && preview.participants.length > 0 && (
                <div className="space-y-1.5 text-xs">
                  <div className="font-extrabold text-slate-800 flex items-center justify-between">
                    <span className="flex items-center gap-1">
                      <span>⏱️</span> ورودی بازیکنان قابل تسویه ({toPersianDigits(selectedParticipantIds.length)} از {toPersianDigits(allActivePlayers.length)} نفر انتخاب‌شده):
                    </span>
                  </div>
                  <div className="space-y-1.5 bg-slate-50/70 p-2.5 rounded-2xl border border-slate-200">
                    {preview.participants.map((p: any) => {
                      const isSelected = selectedParticipantIds.includes(p.id);
                      const isSettled = p.is_settled || p.status === 'completed';
                      const pFee = p.total_charge || p.fee || 0;
                      const pDiscPct = p.discount_percent || p.customer?.membership_level?.discount_percent || 0;
                      const pDiscAmt = Math.round((pFee * pDiscPct) / 100);

                      return (
                        <div
                          key={p.id}
                          className={`flex justify-between items-center text-[11px] p-2.5 rounded-xl border transition-all ${
                            isSettled
                              ? 'bg-slate-100/60 border-slate-200 opacity-50'
                              : isSelected
                              ? 'bg-white border-amber-400 shadow-2xs ring-1 ring-amber-300'
                              : 'bg-white/80 border-slate-200 hover:border-slate-300'
                          }`}
                        >
                          <label className="flex items-center gap-2.5 cursor-pointer select-none flex-1">
                            <input
                              type="checkbox"
                              checked={isSelected}
                              disabled={isSettled}
                              onChange={() => toggleParticipant(p.id)}
                              className="w-4 h-4 rounded text-amber-800 focus:ring-amber-500 border-slate-300 disabled:opacity-40"
                            />
                            <div>
                              <div className="flex items-center gap-1.5">
                                <span className={`font-bold ${isSettled ? 'line-through text-slate-500' : 'text-slate-900'}`}>
                                  {p.name || p.player_name}
                                </span>
                                {isSettled ? (
                                  <span className="px-1.5 py-0.5 rounded bg-emerald-100 text-emerald-800 text-[10px] font-bold">
                                    قبلاً تسویه شده
                                  </span>
                                ) : (
                                  p.membership_level_name && (
                                    <span className="px-1.5 py-0.5 rounded bg-amber-100 text-amber-900 text-[10px] font-bold">
                                      سطح {p.membership_level_name} ({toPersianDigits(pDiscPct)}٪ تخفیف ورودی خودش)
                                    </span>
                                  )
                                )}
                              </div>
                              <div className="text-[10px] text-slate-400 mt-0.5">
                                {toPersianDigits(p.actual_minutes || 0)} دقیقه حضور ← {toPersianDigits(p.billable_minutes || 0)} دقیقه محاسبه
                              </div>
                            </div>
                          </label>

                          <div className="text-left font-mono font-bold text-slate-900">
                            <div>{formatPrice(pFee)}</div>
                            {!isSettled && pDiscAmt > 0 && isSelected && (
                              <div className="text-[10px] text-emerald-700 font-bold">
                                - {formatPrice(pDiscAmt)} تخفیف عضویت
                              </div>
                            )}
                          </div>
                        </div>
                      );
                    })}
                    <div className="flex justify-between items-center pt-1 font-extrabold text-xs text-amber-950 px-1">
                      <span>مجموع ورودی بازیکنان انتخاب‌شده:</span>
                      <span className="font-mono">{formatPrice(selectedGameFee)}</span>
                    </div>
                  </div>
                </div>
              )}

              {/* Cafe Orders Counter-Based Partial Settlement List */}
              {(preview.orders_items || (preview as any).orders) && (preview.orders_items || (preview as any).orders).length > 0 && (
                <div className="space-y-1.5 text-xs">
                  <div className="font-extrabold text-slate-800 flex items-center justify-between">
                    <span className="flex items-center gap-1">
                      <span>☕</span> سفارشات کافه قابل تسویه ({toPersianDigits(totalSelectedOrderUnits)} از {toPersianDigits(totalUnpaidOrderUnits)} عدد انتخاب‌شده):
                    </span>
                  </div>
                  <div className="space-y-1.5 bg-slate-50/70 p-2.5 rounded-2xl border border-slate-200">
                    {(preview.orders_items || (preview as any).orders).map((item: any) => {
                      const isPaid = !!item.is_paid;
                      const maxQty = Math.max(0, Number(item.quantity || 0));
                      const chosenQty = isPaid ? 0 : clampSettlementQuantity(Number(selectedOrderQuantities[item.id] ?? 0), maxQty);
                      const isSelected = chosenQty > 0;
                      const remainingQty = Math.max(0, maxQty - chosenQty);
                      const unitP = Number(item.unit_price || (maxQty > 0 ? Number(item.total_price || 0) / maxQty : 0));
                      const linePreviewTotal = Math.round(unitP * chosenQty);

                      return (
                        <div
                          key={item.id}
                          className={`flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-[11px] p-2.5 rounded-xl border transition-all ${
                            isPaid
                              ? 'bg-slate-100/60 border-slate-200 opacity-50'
                              : isSelected
                              ? 'bg-white border-amber-400 shadow-2xs ring-1 ring-amber-300'
                              : 'bg-white/80 border-slate-200 hover:border-slate-300'
                          }`}
                        >
                          <div className="flex-1 min-w-0">
                            <div className="flex items-center gap-1.5 flex-wrap">
                              <span className={`font-bold ${isPaid ? 'line-through text-slate-500' : 'text-slate-900'}`}>
                                {item.product_name || item.title} — {toPersianDigits(maxQty)}
                              </span>
                              <span className="text-slate-500 font-mono text-[10px] whitespace-nowrap">
                                (فی: {formatPrice(unitP)})
                              </span>
                              {isPaid && (
                                <span className="px-1.5 py-0.5 rounded bg-emerald-100 text-emerald-800 text-[10px] font-bold">
                                  پرداخت شده
                                </span>
                              )}
                              {!isPaid && chosenQty > 0 && remainingQty > 0 && (
                                <span className="px-1.5 py-0.5 rounded bg-amber-100 text-amber-900 text-[10px] font-bold">
                                  باقی‌مانده: {toPersianDigits(remainingQty)}
                                </span>
                              )}
                            </div>
                            {item.notes && (
                              <div className="text-[10px] text-amber-800 mt-0.5">📝 {item.notes}</div>
                            )}
                            {item.participant_id && (
                              <div className="text-[10px] text-slate-400 mt-0.5">
                                سفارش بازیکن: {preview.participants?.find((p: any) => p.id === item.participant_id)?.name || 'نامشخص'}
                              </div>
                            )}
                          </div>

                          <div className="flex items-center justify-between sm:justify-end gap-2.5 shrink-0">
                            {!isPaid && (
                              <div className="flex items-center border border-slate-300 rounded-lg bg-slate-50 overflow-hidden" dir="ltr">
                                <button
                                  type="button"
                                  disabled={chosenQty <= 0}
                                  onClick={() => stepOrderItemQuantity(item.id, maxQty, -1)}
                                  className="w-7 h-7 flex items-center justify-center font-bold text-slate-700 hover:bg-slate-200 disabled:opacity-35 transition-colors text-sm"
                                  aria-label={`کاهش تعداد تسویه ${item.product_name || item.title}`}
                                >
                                  −
                                </button>
                                <input
                                  type="number"
                                  min={0}
                                  max={maxQty}
                                  step={1}
                                  value={chosenQty}
                                  onChange={(e) => setOrderItemQuantity(item.id, maxQty, Number(e.target.value))}
                                  className="w-10 h-7 text-center font-mono font-bold text-slate-900 text-xs bg-white border-x border-slate-200 focus:outline-none"
                                  aria-label={`تعداد تسویه ${item.product_name || item.title}`}
                                />
                                <button
                                  type="button"
                                  disabled={chosenQty >= maxQty}
                                  onClick={() => stepOrderItemQuantity(item.id, maxQty, 1)}
                                  className="w-7 h-7 flex items-center justify-center font-bold text-slate-700 hover:bg-slate-200 disabled:opacity-35 transition-colors text-sm"
                                  aria-label={`افزایش تعداد تسویه ${item.product_name || item.title}`}
                                >
                                  +
                                </button>
                              </div>
                            )}
                            <div className="text-left font-mono font-bold text-slate-900 min-w-[78px] whitespace-nowrap">
                              {isPaid ? formatPrice(item.total_price) : formatPrice(linePreviewTotal)}
                            </div>
                          </div>
                        </div>
                      );
                    })}
                    <div className="flex justify-between items-center pt-1 font-extrabold text-xs text-amber-950 px-1">
                      <span>مجموع سفارشات کافه انتخاب‌شده:</span>
                      <span className="font-mono whitespace-nowrap">{formatPrice(selectedOrdersFee)}</span>
                    </div>
                  </div>
                </div>
              )}

              {/* Game Services Selection List */}
              {preview.game_services_items && preview.game_services_items.length > 0 && (
                <div className="space-y-1.5 text-xs">
                  <div className="font-extrabold text-purple-950 flex items-center justify-between">
                    <span className="flex items-center gap-1">
                      <span>🎭</span> خدمات مافیا و رویدادها ({toPersianDigits(selectedGameServiceIds.length)} از {toPersianDigits(allUnpaidGameServices.length)} قلم انتخاب‌شده):
                    </span>
                  </div>
                  <div className="space-y-1.5 bg-purple-50/50 p-2.5 rounded-2xl border border-purple-200">
                    {preview.game_services_items.map((svc: any) => {
                      const isSelected = selectedGameServiceIds.includes(svc.id);
                      const isPaid = !!svc.is_paid;
                      return (
                        <div
                          key={svc.id}
                          className={`flex justify-between items-center text-[11px] p-2.5 rounded-xl border transition-all ${
                            isPaid
                              ? 'bg-slate-100/60 border-slate-200 opacity-50'
                              : isSelected
                              ? 'bg-white border-purple-400 shadow-2xs ring-1 ring-purple-300'
                              : 'bg-white/80 border-slate-200 hover:border-slate-300'
                          }`}
                        >
                          <label className="flex items-center gap-2.5 cursor-pointer select-none flex-1">
                            <input
                              type="checkbox"
                              checked={isSelected}
                              disabled={isPaid}
                              onChange={() => toggleGameService(svc.id)}
                              className="w-4 h-4 rounded text-purple-800 focus:ring-purple-500 border-slate-300 disabled:opacity-40"
                            />
                            <div>
                              <div className="flex items-center gap-1.5">
                                <span className={`font-bold ${isPaid ? 'line-through text-slate-500' : 'text-slate-900'}`}>
                                  {svc.name}
                                </span>
                                <span className="text-purple-700 font-mono text-[10px]">({toPersianDigits(svc.quantity)} عدد)</span>
                                {isPaid && (
                                  <span className="px-1.5 py-0.5 rounded bg-emerald-100 text-emerald-800 text-[10px] font-bold">
                                    پرداخت شده
                                  </span>
                                )}
                              </div>
                              <div className="text-[10px] text-slate-500 mt-0.5 flex items-center gap-2">
                                {svc.participant_name ? (
                                  <span>👤 اختصاصی: {svc.participant_name}</span>
                                ) : (
                                  <span>👥 اشتراکی روی میز</span>
                                )}
                                {svc.notes && <span>• {svc.notes}</span>}
                              </div>
                            </div>
                          </label>

                          <div className="text-left font-mono font-bold text-purple-950">
                            {formatPrice(svc.total_price)}
                          </div>
                        </div>
                      );
                    })}
                    <div className="flex justify-between items-center pt-1 font-extrabold text-xs text-purple-950 px-1">
                      <span>مجموع خدمات بازی انتخاب‌شده:</span>
                      <span className="font-mono">{formatPrice(selectedGameServicesFee)}</span>
                    </div>
                  </div>
                </div>
              )}
            </div>

            {/* Game Segments History (Requirement 30) */}
            {preview.game_segments && preview.game_segments.length > 0 && (
              <div className="space-y-1 text-xs">
                <div className="font-bold text-slate-700 flex items-center gap-1">
                  <span>🎲</span> سگمنت‌های بازی در این نشست:
                </div>
                <div className="space-y-1 bg-slate-50 p-2 rounded-xl border border-slate-200">
                  {preview.game_segments.map((seg: any, idx: number) => (
                    <div key={idx} className="flex justify-between text-[11px] text-slate-600">
                      <span className="font-bold">{seg.boardgame_name}</span>
                      <span>{seg.formatted_duration || `${toPersianDigits(seg.duration_minutes || 0)} دقیقه`}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            <div className="space-y-2 border-t border-b border-slate-100 py-3 text-xs">
              {!normalCafeMode && (
              <div className="flex justify-between items-center">
                <span className="text-slate-600">هزینه ورودی ساعتی بردگیم (بازیکنان انتخابی):</span>
                <span className="font-bold text-slate-800">{formatPrice(selectedGameFee)}</span>
              </div>
              )}

              {(selectedGameServicesFee > 0 || (preview?.game_services_items || []).length > 0) && (
                <div className="flex justify-between items-center text-purple-950 font-medium">
                  <span className="flex items-center gap-1">
                    <span>🎭</span> هزینه خدمات مافیا و رویدادها (اقلام انتخابی):
                  </span>
                  <span className="font-bold font-mono">{formatPrice(selectedGameServicesFee)}</span>
                </div>
              )}

              <div className="flex justify-between items-center">
                <span className="text-slate-600">هزینه سفارشات کافه (اقلام انتخابی):</span>
                <span className="font-bold text-slate-800">{formatPrice(selectedOrdersFee)}</span>
              </div>

              <div className="flex justify-between items-center pt-1 border-t border-slate-100">
                <span className="text-slate-600">جمع جزء قبل از تخفیف:</span>
                <span className="font-bold text-slate-700">{formatPrice(selectedSubtotal)}</span>
              </div>

              {selectedMembershipDiscount > 0 && (
                <div className="flex justify-between items-center text-emerald-700 font-medium">
                  <span>تخفیف سطح عضویت باشگاه (صرفاً روی ورودی اعضا):</span>
                  <span>- {formatPrice(selectedMembershipDiscount)}</span>
                </div>
              )}

              {/* Targeted Settlement Discount (Boardgame / Cafe / Entire Invoice — Fixed or Percent) */}
              <div className="p-3 bg-emerald-50/50 border border-emerald-200/80 rounded-xl space-y-2">
                <div className="font-extrabold text-emerald-950 text-xs flex items-center justify-between">
                  <span>🏷️ تخفیف تسویه (مبلغ ثابت یا درصدی)</span>
                  {calculatedCustomDiscount > 0 && (
                    <span className="font-mono text-emerald-700">- {formatPrice(calculatedCustomDiscount)}</span>
                  )}
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                  <select
                    value={effectiveDiscountTarget}
                    disabled={effectiveSessionId <= 0}
                    onChange={(e) => setDiscountTarget(e.target.value as 'boardgame' | 'cafe' | 'invoice')}
                    className="px-2 py-1.5 text-xs bg-white border border-slate-200 rounded-lg font-bold"
                  >
                    {effectiveSessionId > 0 && !normalCafeMode && <option value="boardgame">هزینه بردگیم</option>}
                    <option value="cafe">هزینه کافه</option>
                    {effectiveSessionId > 0 && <option value="invoice">کل فاکتور</option>}
                  </select>
                  <select
                    value={discountType}
                    onChange={(e) => {
                      setDiscountType(e.target.value as 'fixed' | 'percent');
                      setCustomDiscount(0);
                    }}
                    className="px-2 py-1.5 text-xs bg-white border border-slate-200 rounded-lg font-bold"
                  >
                    <option value="fixed">مبلغ ثابت ({currencyLabel()})</option>
                    <option value="percent">درصدی (٪)</option>
                  </select>
                  <input
                    type="number"
                    min={0}
                    max={discountType === 'percent' ? 100 : undefined}
                    step="any"
                    placeholder={discountType === 'percent' ? 'درصد (۰ تا ۱۰۰)' : `مبلغ (${currencyLabel()})`}
                    value={customDiscount ? (discountType === 'percent' ? customDiscount : toDisplay(customDiscount)) : ''}
                    onChange={(e) => {
                      const v = Math.max(0, Number(e.target.value) || 0);
                      setCustomDiscount(discountType === 'percent' ? Math.min(100, v) : toBase(v));
                    }}
                    className="px-2 py-1.5 text-xs bg-white border border-slate-200 rounded-lg text-left font-mono font-bold"
                  />
                </div>
                {customDiscountSummaryFa && (
                  <div className="flex justify-between text-[11px] font-bold text-emerald-800 pt-0.5">
                    <span>{customDiscountSummaryFa}:</span>
                    <span className="font-mono">- {formatPrice(calculatedCustomDiscount)}</span>
                  </div>
                )}
              </div>

              {/* Tax Toggle (only if globally available) */}
              {preview?.tax_available && (
                <div className="flex justify-between items-center p-2.5 bg-slate-50 border border-slate-200 rounded-xl">
                  <div className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      id="applyTaxToggle"
                      checked={taxEnabled}
                      onChange={(e) => setTaxEnabled(e.target.checked)}
                      className="w-4 h-4 text-amber-800 rounded-sm focus:ring-amber-500 cursor-pointer"
                    />
                    <label htmlFor="applyTaxToggle" className="text-xs font-bold text-slate-800 cursor-pointer">
                      اعمال {preview.tax_label || "مالیات"} ({toPersianDigits(preview.tax_rate)}٪)
                    </label>
                  </div>
                  {taxEnabled && (
                    <span className="text-xs font-mono font-bold text-amber-800">
                      +{formatPrice(taxAmount)}
                    </span>
                  )}
                </div>
              )}

              {/* Final Payable */}
              <div className="flex justify-between items-center pt-2 border-t border-slate-200 text-sm font-extrabold text-slate-900 bg-amber-50/50 p-2 rounded-xl">
                <span>مبلغ قابل پرداخت نهایی:</span>
                <span className="text-base text-rose-700">{formatPrice(finalPayable)}</span>
              </div>

              {/* Points Split & Hours Announcement */}
              {preview.points_to_earn > 0 && (
                <div className="text-[11px] text-emerald-800 bg-emerald-50 p-2.5 rounded-xl border border-emerald-200 space-y-1 text-center">
                  <div className="font-black">
                    🎉 مجموع امتیاز کسب‌شده فاکتور: {toPersianDigits(preview.points_to_earn)} امتیاز
                  </div>
                  {attachedCustomers.length > 1 ? (
                    <div className="text-emerald-700 font-medium">
                      سهم هر یک از {toPersianDigits(attachedCustomers.length)} عضو باشگاه: {toPersianDigits(preview.points_per_customer || 0)} امتیاز
                      {!normalCafeMode && `(ساعت بازی به پرونده تمامی ${toPersianDigits(attachedCustomers.length)} نفر افزوده می‌شود)`}
                    </div>
                  ) : attachedCustomers.length === 1 ? (
                    <div className="text-emerald-700 font-medium">
                      تمام {toPersianDigits(preview.points_to_earn)} امتیاز به حساب {attachedCustomers[0].name} واریز می‌شود.
                    </div>
                  ) : (
                    <div className="text-slate-500 font-medium">
                      (برای دریافت و ذخیره امتیاز، حداقل یک نفر از اعضا را به فاکتور متصل کنید)
                    </div>
                  )}
                </div>
              )}
            </div>

            {/* Payment Method (Single / Multi-Method / Staff Account) */}
            <div className="space-y-2.5">
              <div className="flex items-center justify-between gap-2 flex-wrap">
                <label className="block text-xs font-bold text-slate-700">روش پرداخت:</label>
                <div className="flex bg-slate-100 p-0.5 rounded-xl gap-1 text-[11px]">
                  <button
                    type="button"
                    onClick={() => setPaymentMode('single')}
                    className={`px-2.5 py-1 rounded-lg font-bold transition-all ${
                      paymentMode === 'single' ? 'bg-white text-slate-900 shadow-2xs' : 'text-slate-600'
                    }`}
                  >
                    تک‌روش
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setPaymentMode('multi');
                      if (paymentAllocations.length < 2 && paymentMethods.length > 0) {
                        setPaymentAllocations([
                          { payment_method: paymentMethods[0].code, amount: String(Math.round(toDisplay(finalPayable))) },
                          { payment_method: paymentMethods[Math.min(1, paymentMethods.length - 1)].code, amount: '0' },
                        ]);
                      }
                    }}
                    className={`px-2.5 py-1 rounded-lg font-bold transition-all ${
                      paymentMode === 'multi' ? 'bg-white text-amber-900 shadow-2xs' : 'text-slate-600'
                    }`}
                  >
                    پرداخت ترکیبی
                  </button>
                  {canUseStaffAccount && (
                    <button
                      type="button"
                      onClick={() => setPaymentMode('staff_account')}
                      className={`px-2.5 py-1 rounded-lg font-bold transition-all ${
                        paymentMode === 'staff_account' ? 'bg-slate-900 text-white shadow-2xs' : 'text-slate-600'
                      }`}
                    >
                      افزودن به حساب پرسنلی
                    </button>
                  )}
                </div>
              </div>

              {paymentMode === 'staff_account' && canUseStaffAccount ? (
                <div className="p-3 bg-slate-50 border border-slate-300 rounded-xl space-y-2 text-xs">
                  <div className="font-bold text-slate-800">
                    ثبت کل مبلغ قابل پرداخت ({formatPrice(finalPayable)}) در حساب پرسنلی:
                  </div>
                  {loadingStaff ? (
                    <div className="py-2 text-slate-500">در حال بارگذاری لیست پرسنل...</div>
                  ) : staffLoadError ? (
                    <div className="p-2 bg-rose-50 border border-rose-200 rounded-lg text-rose-700 flex items-center justify-between gap-2">
                      <span>{staffLoadError}</span>
                      <button
                        type="button"
                        onClick={loadStaffEmployees}
                        className="px-2 py-1 bg-white border border-rose-300 rounded font-bold text-[11px]"
                      >
                        تلاش مجدد
                      </button>
                    </div>
                  ) : staffEmployees.length === 0 ? (
                    <div className="p-2 bg-amber-50 border border-amber-200 rounded-lg text-amber-900">
                      هیچ پرسنل فعالی در بخش «پرسنل و شیفت‌ها» تعریف نشده است.
                    </div>
                  ) : (
                    <select
                      value={staffEmployeeId}
                      onChange={(e) => setStaffEmployeeId(e.target.value ? Number(e.target.value) : '')}
                      className="w-full px-3 py-2 bg-white border border-slate-200 rounded-xl text-xs font-bold text-slate-800"
                    >
                      <option value="">انتخاب پرسنل...</option>
                      {staffEmployees.map((emp) => (
                        <option key={emp.id ?? emp.employee_id} value={emp.id ?? emp.employee_id}>
                          {emp.name} (مانده فعلی: {formatPrice(emp.account_balance || 0)})
                        </option>
                      ))}
                    </select>
                  )}
                </div>
              ) : paymentMode === 'multi' ? (
                <div className="p-3 bg-amber-50/50 border border-amber-200 rounded-xl space-y-2 text-xs">
                  {paymentAllocations.map((row, idx) => (
                    <div key={idx} className="flex items-center gap-2">
                      <select
                        value={row.payment_method}
                        onChange={(e) => {
                          const val = e.target.value;
                          setPaymentAllocations((prev) => prev.map((r, i) => (i === idx ? { ...r, payment_method: val } : r)));
                        }}
                        className="flex-1 px-2.5 py-1.5 bg-white border border-slate-200 rounded-lg text-xs font-bold"
                      >
                        {paymentMethods.map((m) => (
                          <option key={m.id} value={m.code}>{m.name}</option>
                        ))}
                      </select>
                      <input
                        type="number"
                        min={1}
                        step={1}
                        placeholder={`مبلغ (${currencyLabel()})`}
                        value={row.amount}
                        onChange={(e) => {
                          const val = e.target.value;
                          setPaymentAllocations((prev) => prev.map((r, i) => (i === idx ? { ...r, amount: val } : r)));
                        }}
                        className="w-36 px-2.5 py-1.5 bg-white border border-slate-200 rounded-lg font-mono text-xs text-left"
                        dir="ltr"
                      />
                      {paymentAllocations.length > 2 && (
                        <button
                          type="button"
                          onClick={() => setPaymentAllocations((prev) => prev.filter((_, i) => i !== idx))}
                          className="p-1.5 text-rose-600 hover:bg-rose-50 rounded-lg"
                          title="حذف ردیف"
                        >
                          ✕
                        </button>
                      )}
                    </div>
                  ))}
                  {(() => {
                    const allocSum = paymentAllocations.reduce((s, r) => s + toBase(Number(r.amount) || 0), 0);
                    const diff = Math.round(finalPayable - allocSum);
                    return (
                      <div className="flex items-center justify-between pt-1.5 border-t border-amber-200/70 text-[11px]">
                        <button
                          type="button"
                          onClick={() =>
                            setPaymentAllocations((prev) => [
                              ...prev,
                              { payment_method: paymentMethods[0]?.code || 'card', amount: diff > 0 ? String(Math.round(toDisplay(diff))) : '' },
                            ])
                          }
                          className="px-2.5 py-1 bg-white border border-amber-300 hover:bg-amber-100 text-amber-900 rounded-lg font-bold"
                        >
                          + افزودن روش پرداخت
                        </button>
                        <div className={`font-bold font-mono ${diff === 0 ? 'text-emerald-700' : 'text-rose-700'}`}>
                          {diff === 0
                            ? '✓ جمع مبالغ با فاکتور برابر است'
                            : diff > 0
                            ? `کسری: ${formatPrice(diff)}`
                            : `مازاد: ${formatPrice(Math.abs(diff))}`}
                        </div>
                      </div>
                    );
                  })()}
                </div>
              ) : paymentMethods.length === 0 ? (
                <div className="p-3 bg-rose-50 border border-rose-200 rounded-xl text-rose-800 text-xs font-bold text-center">
                  ⚠️ هیچ روش پرداختی در سامانه فعال نیست. لطفاً ابتدا در بخش تنظیمات توسط مدیر ارشد حداقل یک روش پرداخت تعریف فرمایید.
                </div>
              ) : (
                <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
                  {paymentMethods.map((m) => (
                    <button
                      key={m.id}
                      type="button"
                      onClick={() => setPaymentMethod(m.code)}
                      className={`py-2 px-3 rounded-xl border text-xs font-bold transition-all ${
                        paymentMethod === m.code
                          ? 'bg-amber-800 text-white border-amber-800 shadow-xs'
                          : 'bg-white border-slate-200 text-slate-700 hover:bg-slate-50'
                      }`}
                    >
                      {m.name}
                    </button>
                  ))}
                </div>
              )}
            </div>

            {/* Action Buttons: Separate Settlement and Settlement with Print */}
            <div className="pt-4 border-t border-slate-200 flex flex-col sm:flex-row gap-2.5 items-stretch sm:items-center">
              <button
                type="button"
                onClick={onClose}
                className="py-2.5 px-4 border border-slate-200 rounded-xl text-xs font-bold text-slate-600 hover:bg-slate-100 transition-all order-3 sm:order-1"
              >
                انصراف
              </button>
              
              <button
                type="button"
                onClick={() => handleConfirmCheckout(false)}
                disabled={submitting || (selectedParticipantIds.length === 0 && totalSelectedOrderUnits === 0 && selectedGameServiceIds.length === 0)}
                className="flex-1 py-2.5 px-4 bg-slate-700 hover:bg-slate-800 text-white rounded-xl text-xs sm:text-sm font-bold shadow-xs transition-all disabled:opacity-50 flex items-center justify-center gap-1.5 order-2"
                title="تسویه حساب بدون چاپ فاکتور و بازگشت به میز"
              >
                <span>✅</span>
                <span>{submitting ? 'در حال ثبت...' : 'تسویه بدون چاپ'}</span>
              </button>

              <button
                type="button"
                onClick={() => handleConfirmCheckout(true)}
                disabled={submitting || (selectedParticipantIds.length === 0 && totalSelectedOrderUnits === 0 && selectedGameServiceIds.length === 0)}
                className="flex-1 py-2.5 px-4 bg-emerald-700 hover:bg-emerald-800 text-white rounded-xl text-xs sm:text-sm font-black shadow-md transition-all disabled:opacity-50 flex items-center justify-center gap-1.5 order-1 sm:order-3"
                title="تسویه حساب و ارسال خودکار برای چاپ فاکتور"
              >
                <span>🖨️</span>
                <span>{submitting ? "در حال ثبت..." : (isFullSettlement ? "تسویه و چاپ فاکتور" : "تسویه زودهنگام و چاپ")}</span>
                <span className="font-mono text-xs opacity-90 mr-1">({formatPrice(finalPayable)})</span>
              </button>
            </div>
          </div>
        ) : null}
      </div>
    </div>
  );
}
