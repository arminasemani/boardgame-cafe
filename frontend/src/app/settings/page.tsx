'use client';

import { useState, useEffect } from 'react';
import Link from 'next/link';
import { api } from '@/lib/api';
import { MembershipLevel, PaymentMethod, KitchenPrinter } from '@/types';
import {
  toPersianDigits,
  formatPrice,
  useCurrencyMode,
  setCurrencyMode as setGlobalCurrencyMode,
  currencyLabel,
  toDisplay,
  toBase,
} from '@/lib/utils';
import { showToast } from '@/components/Toast';
import LicenseSettingsSection from '@/components/LicenseSettingsSection';
import PrintTemplateSettingsSection from '@/components/PrintTemplateSettingsSection';
import NormalCafeModeSettingsSection from '@/components/NormalCafeModeSettingsSection';
import { setStoredNormalCafeMode } from '@/lib/cafeMode';
import { useSettingsContext } from '@/lib/settingsContext';
import { isSuperAdmin, getStoredUser } from '@/lib/auth';

export default function SettingsPage() {
  const settingsContext = useSettingsContext();
  const [levels, setLevels] = useState<MembershipLevel[]>([]);
  const [paymentMethods, setPaymentMethods] = useState<PaymentMethod[]>([]);
  const [printers, setPrinters] = useState<KitchenPrinter[]>([]);
  const [defaultInvoicePrinterId, setDefaultInvoicePrinterId] = useState<string>('');
  const [savingDefaultInvoicePrinter, setSavingDefaultInvoicePrinter] = useState(false);
  const [loading, setLoading] = useState(true);

  // Global Cafe Settings
  const [hourlyRate, setHourlyRate] = useState<number>(80000);
  const [memberHourlyRate, setMemberHourlyRate] = useState<number>(80000);
  const [nonMemberHourlyRate, setNonMemberHourlyRate] = useState<number>(80000);
  const [membershipDiscountPercent, setMembershipDiscountPercent] = useState<number>(0);
  const [roundingMinutes, setRoundingMinutes] = useState<number>(30);
  const [gracePeriodMinutes, setGracePeriodMinutes] = useState<number>(0);
  const [taxEnabled, setTaxEnabled] = useState<boolean>(false);
  const [taxPercent, setTaxPercent] = useState<number>(10.0);
  const [taxLabel, setTaxLabel] = useState<string>("مالیات ارزش افزوده");
  const [savingTax, setSavingTax] = useState(false);
  const [maxBillableHours, setMaxBillableHours] = useState<number | ''>('');
  const [savingSettings, setSavingSettings] = useState(false);
  const [cafeName, setCafeName] = useState<string>('کافه بردگیم');
  const [normalCafeMode, setNormalCafeMode] = useState<boolean>(false);
  const [savingCafeName, setSavingCafeName] = useState(false);
  const [cafeShareRate, setCafeShareRate] = useState<number>(0.15);
  const [gameShareRate, setGameShareRate] = useState<number>(0.80);

  // Currency display unit (واحد پول نمایشی)
  const activeCurrencyMode = useCurrencyMode();
  const [savingCurrency, setSavingCurrency] = useState(false);

  // Tier Modal State
  const [tierModalOpen, setTierModalOpen] = useState(false);
  const [editingTier, setEditingTier] = useState<MembershipLevel | null>(null);
  const [tierForm, setTierForm] = useState({
    name: '',
    persian_name: '',
    tier_type: 'points' as 'points' | 'attendance' | 'purchase',
    min_visits: 1,
    visit_period: 'month' as 'week' | 'month',
    min_points: 0,
    min_spend: 0,
    discount_percent: 0,
    description: '',
    benefits: '',
    display_order: 0,
    is_active: true,
  });
  const [savingTier, setSavingTier] = useState(false);

  // Payment Method Modal State
  const [methodModalOpen, setMethodModalOpen] = useState(false);
  const [editingMethod, setEditingMethod] = useState<PaymentMethod | null>(null);
  const [methodForm, setMethodForm] = useState({
    name: '',
    code: '',
    description: '',
    pos_port: '',
    display_order: 0,
    is_active: true,
  });
  const [savingMethod, setSavingMethod] = useState(false);

  // Kitchen / Invoice Printer Modal State
  const [printerModalOpen, setPrinterModalOpen] = useState(false);
  const [editingPrinter, setEditingPrinter] = useState<KitchenPrinter | null>(null);
  const [printerForm, setPrinterForm] = useState({
    name: '',
    ip_address: '',
    port: 9100,
    connection_type: 'network' as 'network' | 'usb' | 'os' | 'browser',
    os_printer_name: '',
    usb_device_path: '',
    usb_vendor_id: '',
    usb_product_id: '',
    usb_interface: 0,
    paper_width: '80mm',
    is_active: true,
    is_kitchen_selected: true,
    is_invoice_selected: false,
    notes: '',
  });
  const [usbDevices, setUsbDevices] = useState<any[]>([]);
  const [discoveringUsb, setDiscoveringUsb] = useState(false);
  const [osPrinters, setOsPrinters] = useState<any[]>([]);
  const [discoveringOs, setDiscoveringOs] = useState(false);
  const [osPrinterError, setOsPrinterError] = useState<string | null>(null);

  async function handleDiscoverOsPrinters() {
    setDiscoveringOs(true);
    setOsPrinterError(null);
    try {
      const res = await api.printers.discoverOs();
      setOsPrinters(res?.printers || []);
      if (res?.error) setOsPrinterError(res.error);
      showToast(res?.message || 'لیست چاپگرهای سیستم‌عامل دریافت شد', (res?.printers?.length || 0) > 0 ? 'success' : 'info');
    } catch (err: any) {
      const msg = err?.message || 'خطا در دریافت لیست چاپگرهای سیستم‌عامل';
      setOsPrinterError(msg);
      showToast(msg, 'error');
    } finally {
      setDiscoveringOs(false);
    }
  }

  async function handleDiscoverUsbPrinters() {
    setDiscoveringUsb(true);
    try {
      const res = await api.printers.discoverUsb();
      setUsbDevices(res?.devices || []);
      showToast(res?.message || 'جستجوی چاپگرهای USB انجام شد', (res?.devices?.length || 0) > 0 ? 'success' : 'info');
    } catch (err: any) {
      showToast(err?.message || 'خطا در جستجوی چاپگرهای USB', 'error');
    } finally {
      setDiscoveringUsb(false);
    }
  }
  const [savingPrinter, setSavingPrinter] = useState(false);
  const [testingPrinterId, setTestingPrinterId] = useState<number | null>(null);

  const currentUser = getStoredUser();
  const isMgmt = isSuperAdmin(currentUser?.role);

  useEffect(() => {
    loadData();
  }, []);

  async function loadData() {
    setLoading(true);
    try {
      const [lvlsData, settingsData, pmsData, printersData] = await Promise.all([
        api.customers.getMembershipLevels().catch(() => []),
        (settingsContext?.getSettings(true) ?? Promise.resolve(null)).catch(() => null),
        api.paymentMethods.list().catch(() => []),
        api.printers.list().catch(() => []),
      ]);
      setLevels(lvlsData || []);
      setPaymentMethods(pmsData || []);
      setPrinters(printersData || []);

      if (settingsData) {
        if (settingsData.cafe_name) {
          setCafeName(settingsData.cafe_name);
          try {
            localStorage.setItem('cafe_name', settingsData.cafe_name);
          } catch (_) {}
        }
        const baseRate = settingsData.game_service_hourly_price_per_person || settingsData.hourly_rate_per_person || 80000;
        setHourlyRate(baseRate);
        setMemberHourlyRate(settingsData.member_hourly_rate ?? baseRate);
        setNonMemberHourlyRate(settingsData.non_member_hourly_rate ?? baseRate);
        setMembershipDiscountPercent(settingsData.membership_discount_percent ?? 0);
        setDefaultInvoicePrinterId(settingsData.default_invoice_printer_id ? String(settingsData.default_invoice_printer_id) : '');
        setRoundingMinutes(settingsData.billing_interval_minutes || settingsData.rounding_minutes || 30);
        setGracePeriodMinutes(settingsData.billing_grace_period_minutes ?? settingsData.grace_period_minutes ?? 0);
        setTaxEnabled(Boolean(settingsData.tax_enabled));
        setTaxPercent(settingsData.tax_percent ?? settingsData.tax_rate ?? 10.0);
        setTaxLabel(settingsData.tax_label || "مالیات ارزش افزوده");
        const ncm = Boolean(settingsData.normal_cafe_mode);
        setNormalCafeMode(ncm);
        setStoredNormalCafeMode(ncm);
        setMaxBillableHours(
          settingsData.max_billable_hours_per_person !== undefined && settingsData.max_billable_hours_per_person !== null && settingsData.max_billable_hours_per_person > 0
            ? settingsData.max_billable_hours_per_person
            : ''
        );
        if (settingsData.boardgame_team_cafe_share_rate !== undefined) {
          setCafeShareRate(settingsData.boardgame_team_cafe_share_rate);
        }
        if (settingsData.boardgame_team_game_share_rate !== undefined) {
          setGameShareRate(settingsData.boardgame_team_game_share_rate);
        }
      }
    } catch (err: any) {
      showToast(err.message || 'خطا در بارگذاری اطلاعات تنظیمات', 'error');
    } finally {
      setLoading(false);
    }
  }

  // --- Cafe Name & Rates Handlers ---
  async function handleSaveCafeName(e: React.FormEvent) {
    e.preventDefault();
    if (!cafeName.trim()) {
      showToast('لطفاً نام کافه را وارد کنید', 'error');
      return;
    }
    setSavingCafeName(true);
    try {
      const updated = await api.settings.update({ cafe_name: cafeName.trim() });
      settingsContext?.refresh();
      setCafeName(updated.cafe_name || cafeName);
      try {
        localStorage.setItem('cafe_name', updated.cafe_name || cafeName);
        document.title = `${updated.cafe_name || cafeName} | مدیریت`;
      } catch (_) {}
      showToast('نام کافه با موفقیت ذخیره شد', 'success');
    } catch (err: any) {
      showToast(err.message || 'خطا در ذخیره نام کافه', 'error');
    } finally {
      setSavingCafeName(false);
    }
  }

  async function handleSaveRates(e: React.FormEvent) {
    e.preventDefault();
    setSavingSettings(true);
    try {
      const payload: any = {
        hourly_rate_per_person: Number(nonMemberHourlyRate || hourlyRate),
        game_service_hourly_price_per_person: Number(nonMemberHourlyRate || hourlyRate),
        member_hourly_rate: Number(memberHourlyRate),
        non_member_hourly_rate: Number(nonMemberHourlyRate),
        membership_discount_percent: Number(membershipDiscountPercent),
        rounding_minutes: Number(roundingMinutes),
        billing_interval_minutes: Number(roundingMinutes),
        billing_grace_period_minutes: Number(gracePeriodMinutes),
        grace_period_minutes: Number(gracePeriodMinutes),
        max_billable_hours_per_person: maxBillableHours !== '' && Number(maxBillableHours) > 0 ? Number(maxBillableHours) : null,
        max_game_service_hours: maxBillableHours !== '' && Number(maxBillableHours) > 0 ? Number(maxBillableHours) : null,
      };
      await api.settings.update(payload);
      settingsContext?.refresh();
      showToast('تنظیمات نرخ ساعتی و سقف زمان با موفقیت ذخیره شد', 'success');
    } catch (err: any) {
      showToast(err.message || 'خطا در ذخیره تنظیمات', 'error');
    } finally {
      setSavingSettings(false);
    }
  }

  async function handleSaveTaxSettings(e: React.FormEvent) {
    e.preventDefault();
    setSavingTax(true);
    try {
      await api.settings.update({
        tax_enabled: Boolean(taxEnabled),
        tax_percent: Number(taxPercent),
        tax_rate: Number(taxPercent),
        tax_label: taxLabel.trim() || "مالیات ارزش افزوده",
      });
      settingsContext?.refresh();
      showToast("تنظیمات مالیات با موفقیت ذخیره شد", "success");
    } catch (err: any) {
      showToast(err.message || "خطا در ذخیره تنظیمات مالیات", "error");
    } finally {
      setSavingTax(false);
    }
  }

    async function handleSaveShares(e: React.FormEvent) {
    e.preventDefault();
    setSavingSettings(true);
    try {
      await api.settings.update({
        boardgame_team_cafe_share_rate: Number(cafeShareRate),
        boardgame_team_game_share_rate: Number(gameShareRate),
      });
      settingsContext?.refresh();
      showToast('ضرایب سهم تیم بردگیم با موفقیت ذخیره شد', 'success');
    } catch (err: any) {
      showToast(err.message || 'خطا در ذخیره ضرایب', 'error');
    } finally {
      setSavingSettings(false);
    }
  }

  // --- Membership Tier Handlers ---
  async function handleSaveCurrency(mode: 'toman' | 'rial') {
    if (savingCurrency || mode === activeCurrencyMode) return;
    setSavingCurrency(true);
    const previous = activeCurrencyMode;
    // Apply instantly for snappy UX, then persist to the backend.
    setGlobalCurrencyMode(mode);
    try {
      await api.settings.update({ currency_mode: mode });
      settingsContext?.refresh();
      showToast(
        mode === 'rial' ? 'واحد پول نمایش مبالغ به ریال تغییر یافت' : 'واحد پول نمایش مبالغ به تومان تغییر یافت',
        'success'
      );
    } catch (err: any) {
      setGlobalCurrencyMode(previous);
      showToast(err.message || 'خطا در ذخیره واحد پول', 'error');
    } finally {
      setSavingCurrency(false);
    }
  }

  function openCreateTier() {
    setEditingTier(null);
    setTierForm({
      name: '',
      persian_name: '',
      tier_type: 'points',
      min_visits: 3,
      visit_period: 'month',
      min_points: 0,
      min_spend: 0,
      discount_percent: 0,
      description: '',
      benefits: '',
      display_order: levels.length + 1,
      is_active: true,
    });
    setTierModalOpen(true);
  }

  function openEditTier(lvl: MembershipLevel) {
    setEditingTier(lvl);
    setTierForm({
      name: lvl.name || '',
      persian_name: lvl.persian_name || '',
      tier_type: (lvl.tier_type as any) || 'points',
      min_visits: Number(lvl.min_visits ?? 3),
      visit_period: ((lvl.visit_period as any) || 'month'),
      min_points: lvl.min_points || 0,
      min_spend: lvl.min_spend || 0,
      discount_percent: lvl.discount_percent || 0,
      description: lvl.description || '',
      benefits: lvl.benefits || lvl.perk_description || '',
      display_order: lvl.display_order || 0,
      is_active: lvl.is_active,
    });
    setTierModalOpen(true);
  }

  async function handleSaveTier(e: React.FormEvent) {
    e.preventDefault();
    if (!tierForm.persian_name.trim()) {
      showToast('نام فارسی سطح عضویت الزامی است', 'error');
      return;
    }
    const cleanName = tierForm.name.trim() || tierForm.persian_name.trim();

    setSavingTier(true);
    try {
      const payload = {
        name: cleanName,
        persian_name: tierForm.persian_name.trim(),
        tier_type: tierForm.tier_type,
        min_points: tierForm.tier_type === 'points' ? Number(tierForm.min_points) : 0,
        min_visits: tierForm.tier_type === 'attendance' ? Number(tierForm.min_visits) : 0,
        visit_period: tierForm.tier_type === 'attendance' ? tierForm.visit_period : 'month',
        min_spend: tierForm.tier_type === 'purchase' ? Number(tierForm.min_spend) : 0,
        discount_percent: Number(tierForm.discount_percent),
        description: tierForm.description.trim() || undefined,
        benefits: tierForm.benefits.trim() || undefined,
        perk_description: tierForm.benefits.trim() || tierForm.description.trim() || undefined,
        display_order: Number(tierForm.display_order),
        is_active: tierForm.is_active,
      };

      if (editingTier) {
        await api.customers.updateMembershipLevel(editingTier.id, payload);
        showToast(`سطح عضویت «${payload.persian_name}» با موفقیت ویرایش شد`, 'success');
      } else {
        await api.customers.createMembershipLevel(payload);
        showToast(`سطح عضویت «${payload.persian_name}» با موفقیت تعریف شد`, 'success');
      }
      setTierModalOpen(false);
      const lvls = await api.customers.getMembershipLevels();
      setLevels(lvls || []);
    } catch (err: any) {
      showToast(err.message || 'خطا در ثبت سطح عضویت', 'error');
    } finally {
      setSavingTier(false);
    }
  }

  async function handleToggleTierActive(lvl: MembershipLevel) {
    try {
      await api.customers.updateMembershipLevel(lvl.id, { is_active: !lvl.is_active });
      showToast(`وضعیت سطح «${lvl.persian_name}» به ${!lvl.is_active ? 'فعال' : 'غیرفعال'} تغییر یافت`, 'info');
      const lvls = await api.customers.getMembershipLevels();
      setLevels(lvls || []);
    } catch (err: any) {
      showToast(err.message || 'خطا در تغییر وضعیت سطح', 'error');
    }
  }

  async function handleDeleteTier(lvl: MembershipLevel) {
    if (!confirm(`آیا از حذف سطح عضویت «${lvl.persian_name}» اطمینان دارید؟`)) return;
    try {
      await api.customers.deleteMembershipLevel(lvl.id);
      showToast(`سطح عضویت «${lvl.persian_name}» با موفقیت حذف شد`, 'success');
      const lvls = await api.customers.getMembershipLevels();
      setLevels(lvls || []);
    } catch (err: any) {
      showToast(err.message || 'خطا در حذف سطح عضویت', 'error');
    }
  }

  // --- Payment Methods Handlers ---
  function openCreateMethod() {
    setEditingMethod(null);
    setMethodForm({
      name: '',
      code: '',
      description: '',
      pos_port: '',
      display_order: paymentMethods.length + 1,
      is_active: true,
    });
    setMethodModalOpen(true);
  }

  function openEditMethod(pm: PaymentMethod) {
    setEditingMethod(pm);
    setMethodForm({
      name: pm.name,
      code: pm.code,
      description: pm.description || '',
      pos_port: pm.pos_port || '',
      display_order: pm.display_order,
      is_active: pm.is_active,
    });
    setMethodModalOpen(true);
  }

  async function handleSaveMethod(e: React.FormEvent) {
    e.preventDefault();
    if (!methodForm.name.trim() || !methodForm.code.trim()) {
      showToast('نام و شناسه انگلیسی روش پرداخت الزامی است', 'error');
      return;
    }
    setSavingMethod(true);
    try {
      const payload = {
        name: methodForm.name.trim(),
        code: methodForm.code.trim().toLowerCase(),
        description: methodForm.description.trim() || undefined,
        pos_port: methodForm.pos_port.trim() || null,
        display_order: Number(methodForm.display_order),
        is_active: methodForm.is_active,
      };

      if (editingMethod) {
        await api.paymentMethods.update(editingMethod.id, payload);
        showToast(`روش پرداخت «${payload.name}» ویرایش شد`, 'success');
      } else {
        await api.paymentMethods.create(payload);
        showToast(`روش پرداخت «${payload.name}» با موفقیت اضافه شد`, 'success');
      }
      setMethodModalOpen(false);
      const pms = await api.paymentMethods.list();
      setPaymentMethods(pms || []);
    } catch (err: any) {
      showToast(err.message || 'خطا در ذخیره روش پرداخت', 'error');
    } finally {
      setSavingMethod(false);
    }
  }

  async function handleToggleMethodActive(pm: PaymentMethod) {
    try {
      await api.paymentMethods.update(pm.id, { is_active: !pm.is_active });
      showToast(`روش پرداخت «${pm.name}» ${!pm.is_active ? 'فعال' : 'غیرفعال'} شد`, 'info');
      const pms = await api.paymentMethods.list();
      setPaymentMethods(pms || []);
    } catch (err: any) {
      showToast(err.message || 'خطا در تغییر وضعیت روش پرداخت', 'error');
    }
  }

  async function handleDeleteMethod(pm: PaymentMethod) {
    if (!confirm(`آیا از حذف یا غیرفعال‌سازی روش پرداخت «${pm.name}» اطمینان دارید؟`)) return;
    try {
      const res = await api.paymentMethods.delete(pm.id);
      showToast(res.message || 'عملیات با موفقیت انجام شد', 'info');
      const pms = await api.paymentMethods.list();
      setPaymentMethods(pms || []);
    } catch (err: any) {
      showToast(err.message || 'خطا در حذف روش پرداخت', 'error');
    }
  }

  async function handleMoveMethod(index: number, direction: 'up' | 'down') {
    const targetIdx = direction === 'up' ? index - 1 : index + 1;
    if (targetIdx < 0 || targetIdx >= paymentMethods.length) return;
    const items = [...paymentMethods];
    const temp = items[index];
    items[index] = items[targetIdx];
    items[targetIdx] = temp;

    const reorderPayload = items.map((it, idx) => ({ id: it.id, display_order: idx + 1 }));
    try {
      const updated = await api.paymentMethods.reorder(reorderPayload);
      setPaymentMethods(updated);
      showToast('ترتیب روش‌های پرداخت بروزرسانی شد', 'success');
    } catch (err: any) {
      showToast(err.message || 'خطا در تغییر ترتیب', 'error');
    }
  }

  // --- Kitchen & Invoice Printers Handlers ---
  function openCreatePrinter(forInvoice: boolean = false) {
    setEditingPrinter(null);
    setPrinterForm({
      name: '',
      ip_address: '',
      port: 9100,
      connection_type: 'network',
      paper_width: '80mm',
      is_active: true,
      is_kitchen_selected: !forInvoice,
      is_invoice_selected: forInvoice,
      notes: '',
    });
    setPrinterModalOpen(true);
  }

  function openEditPrinter(pr: KitchenPrinter) {
    setEditingPrinter(pr);
    setPrinterForm({
      name: pr.name,
      ip_address: pr.ip_address || '',
      port: pr.port || 9100,
      connection_type: pr.connection_type || 'network',
      paper_width: pr.paper_width || '80mm',
      is_active: pr.is_active,
      is_kitchen_selected: pr.is_kitchen_selected,
      is_invoice_selected: Boolean(pr.is_invoice_selected),
      notes: pr.notes || '',
    });
    setPrinterModalOpen(true);
  }

  async function handleSavePrinter(e: React.FormEvent) {
    e.preventDefault();
    if (!printerForm.name.trim()) {
      showToast('نام چاپگر الزامی است', 'error');
      return;
    }
    if (printerForm.connection_type === 'network' && !printerForm.ip_address.trim()) {
      showToast('آدرس IP برای چاپگر شبکه الزامی است', 'error');
      return;
    }

    setSavingPrinter(true);
    try {
      const payload = {
        name: printerForm.name.trim(),
        ip_address: printerForm.connection_type === 'network' ? printerForm.ip_address.trim() : null,
        port: Number(printerForm.port),
        connection_type: printerForm.connection_type,
      os_printer_name: printerForm.connection_type === 'os' ? (printerForm.os_printer_name.trim() || null) : null,
      usb_device_path: printerForm.connection_type === 'usb' ? (printerForm.usb_device_path.trim() || null) : null,
      usb_vendor_id: printerForm.connection_type === 'usb' ? (printerForm.usb_vendor_id.trim() || null) : null,
      usb_product_id: printerForm.connection_type === 'usb' ? (printerForm.usb_product_id.trim() || null) : null,
      usb_interface: printerForm.connection_type === 'usb' ? Number(printerForm.usb_interface || 0) : 0,
        paper_width: printerForm.paper_width,
        is_active: printerForm.is_active,
        is_kitchen_selected: printerForm.is_kitchen_selected,
        is_invoice_selected: printerForm.is_invoice_selected,
        notes: printerForm.notes.trim() || undefined,
      };

      if (editingPrinter) {
        await api.printers.update(editingPrinter.id, payload);
        showToast(`تنظیمات چاپگر «${payload.name}» ویرایش شد`, 'success');
      } else {
        await api.printers.create(payload);
        showToast(`چاپگر «${payload.name}» با موفقیت افزوده شد`, 'success');
      }
      setPrinterModalOpen(false);
      const prs = await api.printers.list();
      setPrinters(prs || []);
    } catch (err: any) {
      showToast(err.message || 'خطا در ذخیره چاپگر', 'error');
    } finally {
      setSavingPrinter(false);
    }
  }

  async function handleTogglePrinterSelected(pr: KitchenPrinter) {
    try {
      await api.printers.update(pr.id, { is_kitchen_selected: !pr.is_kitchen_selected });
      showToast(`دریافت سفارشات آشپزخانه برای چاپگر «${pr.name}» ${!pr.is_kitchen_selected ? 'فعال' : 'غیرفعال'} شد`, 'info');
      const prs = await api.printers.list();
      setPrinters(prs || []);
    } catch (err: any) {
      showToast(err.message || 'خطا در تغییر وضعیت چاپگر', 'error');
    }
  }

  async function handleToggleInvoicePrinterSelected(pr: KitchenPrinter) {
    try {
      await api.printers.update(pr.id, { is_invoice_selected: !pr.is_invoice_selected });
      showToast(`چاپ حرارتی فاکتور برای چاپگر «${pr.name}» ${!pr.is_invoice_selected ? 'فعال' : 'غیرفعال'} شد`, 'info');
      const prs = await api.printers.list();
      setPrinters(prs || []);
    } catch (err: any) {
      showToast(err.message || 'خطا در تغییر وضعیت چاپگر فاکتور', 'error');
    }
  }

  async function handleTogglePrinterActive(pr: KitchenPrinter) {
    try {
      await api.printers.update(pr.id, { is_active: !pr.is_active });
      showToast(`چاپگر «${pr.name}» ${!pr.is_active ? 'فعال' : 'غیرفعال'} شد`, 'info');
      const prs = await api.printers.list();
      setPrinters(prs || []);
    } catch (err: any) {
      showToast(err.message || 'خطا در تغییر وضعیت چاپگر', 'error');
    }
  }

  async function handleDeletePrinter(pr: KitchenPrinter) {
    if (!confirm(`آیا از حذف یا غیرفعال‌سازی چاپگر «${pr.name}» اطمینان دارید؟`)) return;
    try {
      const res = await api.printers.delete(pr.id);
      showToast(res.message || 'چاپگر حذف شد', 'info');
      const prs = await api.printers.list();
      setPrinters(prs || []);
    } catch (err: any) {
      showToast(err.message || 'خطا در حذف چاپگر', 'error');
    }
  }

  async function handleTestPrinter(pr: KitchenPrinter) {
    setTestingPrinterId(pr.id);
    try {
      const res = await api.printers.test(pr.id);
      if (res.success) {
        showToast(`تست اتصال به «${pr.name}» موفقیت‌آمیز بود: ${res.message}`, 'success');
      } else {
        showToast(`خطا در تست اتصال «${pr.name}»: ${res.message}`, 'error');
      }
    } catch (err: any) {
      showToast(err.message || 'خطا در برقراری ارتباط با پرینتر', 'error');
    } finally {
      setTestingPrinterId(null);
    }
  }

  async function handleSaveDefaultInvoicePrinter() {
    setSavingDefaultInvoicePrinter(true);
    try {
      const targetId = defaultInvoicePrinterId ? Number(defaultInvoicePrinterId) : null;
      await api.settings.update({ default_invoice_printer_id: targetId });
      settingsContext?.refresh();
      const prs = await api.printers.list().catch(() => printers);
      setPrinters(prs || []);
      showToast(
        targetId
          ? 'چاپگر پیش‌فرض فاکتور با موفقیت ذخیره شد'
          : 'چاپ فاکتور روی حالت پیش‌فرض مرورگر تنظیم شد',
        'success'
      );
    } catch (err: any) {
      showToast(err.message || 'خطا در ذخیره چاپگر پیش‌فرض فاکتور', 'error');
    } finally {
      setSavingDefaultInvoicePrinter(false);
    }
  }

  return (
    <div className="space-y-8 max-w-5xl mx-auto pb-16">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 bg-white p-6 rounded-2xl border border-slate-200 shadow-xs">
        <div className="flex items-center gap-3">
          <span className="text-3xl">⚙️</span>
          <div>
            <h1 className="text-xl font-extrabold text-slate-900">تنظیمات کلی سیستم</h1>
            <p className="text-xs text-slate-500">
              {normalCafeMode ? 'مدیریت نام کافه، چاپگرهای آشپزخانه، روش‌های پرداخت و سطوح باشگاه مشتریان' : 'مدیریت نام کافه، نرخ‌های ساعتی بازی، چاپگرهای آشپزخانه، روش‌های پرداخت و سطوح باشگاه مشتریان'}
            </p>
          </div>
        </div>

        {isMgmt && (
          <div className="flex items-center gap-2 flex-wrap">
            {!normalCafeMode && (
              <Link
                href="/shelves"
                className="py-2 px-3.5 bg-amber-50 hover:bg-amber-100 text-amber-900 text-xs font-bold rounded-xl border border-amber-200 shadow-2xs flex items-center gap-1.5 transition-all"
              >
                <span>📦</span> مدیریت قفسه‌ها
              </Link>
            )}
            <Link
              href="/tables"
              className="py-2 px-3.5 bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-bold rounded-xl shadow-2xs flex items-center gap-1.5 transition-all"
            >
              <span>🪑</span> مدیریت میزها و تب‌ها
            </Link>
          </div>
        )}
      </div>

      {/* 1. Cafe Name Card */}
      <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs space-y-4">
        <div className="flex items-center justify-between border-b border-slate-100 pb-3">
          <div className="flex items-center gap-2">
            <span className="w-9 h-9 rounded-xl bg-amber-500/10 text-amber-900 font-black text-lg flex items-center justify-center">
              ☕
            </span>
            <div>
              <h3 className="font-extrabold text-base text-slate-900">نام کافه و هویت برند</h3>
              <p className="text-xs text-slate-400">
                این نام در تایتل مرورگر، صفحه اصلی، کارت‌ها و سربرگ فاکتورهای چاپی درج می‌شود.
              </p>
            </div>
          </div>
          <span className="text-xs font-bold px-3 py-1 rounded-full bg-amber-50 text-amber-900 border border-amber-200">
            {cafeName}
          </span>
        </div>

        <form onSubmit={handleSaveCafeName} className="space-y-4 text-xs">
          <div>
            <label className="block font-bold text-slate-700 mb-1">{normalCafeMode ? 'نام رسمی کافه:' : 'نام رسمی کافه بردگیم:'}</label>
            <div className="flex flex-col sm:flex-row items-center gap-2">
              <input
                type="text"
                required
                value={cafeName}
                onChange={(e) => setCafeName(e.target.value)}
                placeholder={normalCafeMode ? "مثلاً: کافه دورهمی" : "مثلاً: کافه بردگیم دورهمی"}
                className="w-full sm:flex-1 px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl font-bold text-slate-900 text-sm focus:bg-white"
              />
              <button
                type="submit"
                disabled={savingCafeName}
                className="w-full sm:w-auto py-2.5 px-6 bg-amber-800 hover:bg-amber-900 text-white rounded-xl font-bold shadow-xs transition-all disabled:opacity-50"
              >
                {savingCafeName ? 'در حال ذخیره...' : 'ذخیره نام کافه'}
              </button>
            </div>
          </div>
        </form>
      </div>

      {/* 2. Global Hourly Rate & Rounding Card */}
      {!normalCafeMode && (
      <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs space-y-4">
        <div className="flex items-center justify-between border-b border-slate-100 pb-3">
          <div className="flex items-center gap-2">
            <span className="w-9 h-9 rounded-xl bg-amber-500/10 text-amber-900 font-black text-lg flex items-center justify-center">
              ⏱️
            </span>
            <div>
              <h3 className="font-extrabold text-base text-slate-900">تنظیمات نرخ ساعتی و بازه رند زمانی بازی</h3>
              <p className="text-xs text-slate-400">
                محاسبه هزینه خدمات بازی بر اساس بازه انتخابی و سقف ساعت حضور
              </p>
            </div>
          </div>
        </div>

        <form onSubmit={handleSaveRates} className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4 text-xs items-end">
          <div>
            <label className="block font-bold text-slate-700 mb-1">نرخ ساعتی غیرعضو / عادی ({currencyLabel()}):</label>
            <input
              type="number"
              step="any"
              min="0"
              required
              value={toDisplay(nonMemberHourlyRate)}
              onChange={(e) => {
                const v = toBase(Number(e.target.value));
                setNonMemberHourlyRate(v);
                setHourlyRate(v);
              }}
              className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl font-mono text-sm font-bold text-slate-900 text-left"
            />
          </div>

          <div>
            <label className="block font-bold text-emerald-800 mb-1">نرخ ساعتی عضو باشگاه ({currencyLabel()}):</label>
            <input
              type="number"
              step="any"
              min="0"
              required
              value={toDisplay(memberHourlyRate)}
              onChange={(e) => setMemberHourlyRate(toBase(Number(e.target.value)))}
              className="w-full px-3 py-2 bg-emerald-50/50 border border-emerald-200 rounded-xl font-mono text-sm font-bold text-emerald-950 text-left"
            />
          </div>

          <div>
            <label className="block font-bold text-amber-900 mb-1">درصد تخفیف عضویت باشگاه (٪):</label>
            <input
              type="number"
              step="1"
              min="0"
              max="100"
              required
              value={membershipDiscountPercent}
              onChange={(e) => setMembershipDiscountPercent(Math.max(0, Math.min(100, Number(e.target.value))))}
              className="w-full px-3 py-2 bg-amber-50/50 border border-amber-200 rounded-xl font-mono text-sm font-bold text-amber-950 text-left"
            />
          </div>

          <div>
            <label className="block font-bold text-slate-700 mb-1">بازه رند زمانی بازی:</label>
            <select
              value={roundingMinutes}
              onChange={(e) => setRoundingMinutes(Number(e.target.value))}
              className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl font-bold"
            >
              <option value={30}>۳۰ دقیقه (نیم‌ساعت به سمت بالا)</option>
              <option value={15}>۱۵ دقیقه (یک ربع به سمت بالا)</option>
              <option value={60}>۶۰ دقیقه (ساعت کامل به سمت بالا)</option>
            </select>
          </div>

          <div>
            <label className="block font-bold text-slate-700 mb-1">زمان بخشش (دقیقه):</label>
            <input
              type="number"
              min="0"
              step="1"
              value={gracePeriodMinutes}
              onChange={(e) => setGracePeriodMinutes(Math.max(0, Number(e.target.value)))}
              placeholder="مثلاً: ۶ دقیقه"
              className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl font-mono text-sm font-bold text-slate-900 text-left"
            />
            <span className="text-[10px] text-slate-400 mt-1 block">
              بخشش اضافه زمان در پایان هر بازه (هیچ‌گاه کل زمان را صفر نمی‌کند)
            </span>
          </div>

          <div>
            <label className="block font-bold text-slate-700 mb-1">سقف ساعت بازی هر نفر (ساعت):</label>
            <input
              type="number"
              step="any"
              min="0"
              placeholder="خالی = بدون سقف"
              value={maxBillableHours}
              onChange={(e) => setMaxBillableHours(e.target.value === '' ? '' : Number(e.target.value))}
              className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl font-mono text-sm font-bold text-slate-900 text-left"
            />
          </div>

          <div className="sm:col-span-2 lg:col-span-4">
            <button
              type="submit"
              disabled={savingSettings}
              className="py-2.5 px-6 bg-amber-800 hover:bg-amber-900 text-white rounded-xl font-bold shadow-xs transition-all disabled:opacity-50"
            >
              {savingSettings ? 'در حال ذخیره...' : 'ذخیره تنظیمات نرخ و سقف'}
            </button>
          </div>
        </form>
      </div>
      )}

      <NormalCafeModeSettingsSection normalCafeMode={normalCafeMode} onModeChanged={(m) => { setNormalCafeMode(m); loadData(); }} />

      {/* Currency Display Unit - واحد پول نمایشی */}
      <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs space-y-4">
        <div className="flex items-center justify-between border-b border-slate-100 pb-3">
          <div className="flex items-center gap-2">
            <span className="w-9 h-9 rounded-xl bg-amber-500/10 text-amber-900 font-black text-lg flex items-center justify-center">
              💱
            </span>
            <div>
              <h3 className="font-extrabold text-base text-slate-900">واحد پول نمایش مبالغ</h3>
              <p className="text-xs text-slate-400">
                نمایش و ورود تمام مبالغ سامانه به تومان یا ریال (هر ۱ تومان = ۱۰ ریال). داده‌ها همواره به تومان ذخیره می‌شوند.
              </p>
            </div>
          </div>
        </div>

        <div className="flex flex-col sm:flex-row sm:items-center gap-4">
          <div className="inline-flex items-center gap-2 bg-slate-50 border border-slate-200 rounded-xl p-1.5 w-fit">
            <button
              type="button"
              onClick={() => handleSaveCurrency('toman')}
              disabled={savingCurrency}
              className={`py-2 px-6 rounded-lg font-bold text-sm transition-all disabled:opacity-60 ${
                activeCurrencyMode === 'toman' ? 'bg-amber-800 text-white shadow-xs' : 'text-slate-600 hover:bg-white'
              }`}
            >
              تومان
            </button>
            <button
              type="button"
              onClick={() => handleSaveCurrency('rial')}
              disabled={savingCurrency}
              className={`py-2 px-6 rounded-lg font-bold text-sm transition-all disabled:opacity-60 ${
                activeCurrencyMode === 'rial' ? 'bg-amber-800 text-white shadow-xs' : 'text-slate-600 hover:bg-white'
              }`}
            >
              ریال
            </button>
          </div>
          <div className="text-xs text-slate-500 leading-6">
            نمونه: <span className="font-bold text-slate-700">{formatPrice(80000)}</span>{' '}
            {activeCurrencyMode === 'rial' ? '(معادل ۸۰,۰۰۰ تومان)' : '(معادل ۸۰۰,۰۰۰ ریال)'}
          </div>
        </div>
      </div>

      <LicenseSettingsSection />

      <PrintTemplateSettingsSection cafeName={cafeName} />

      {/* Tax Settings Card - تنظیمات مالیات */}
      <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs space-y-4">
        <div className="flex items-center justify-between border-b border-slate-100 pb-3">
          <div className="flex items-center gap-2">
            <span className="w-9 h-9 rounded-xl bg-amber-500/10 text-amber-900 font-black text-lg flex items-center justify-center">
              🧾
            </span>
            <div>
              <h3 className="font-extrabold text-base text-slate-900">تنظیمات مالیات ارزش افزوده</h3>
              <p className="text-xs text-slate-400">
                پیکربندی درصد مالیات و فعال‌سازی سراسری برای تسویه حساب فاکتورها (به عنوان درآمد عملیاتی شمرده نمی‌شود)
              </p>
            </div>
          </div>
          <span className={`text-xs font-bold px-3 py-1 rounded-full ${taxEnabled ? "bg-emerald-50 text-emerald-800 border border-emerald-200" : "bg-slate-100 text-slate-500"}`}>
            {taxEnabled ? `فعال (${toPersianDigits(taxPercent)}٪)` : "غیرفعال"}
          </span>
        </div>

        <form onSubmit={handleSaveTaxSettings} className="grid grid-cols-1 sm:grid-cols-3 gap-4 text-xs items-end">
          <div className="sm:col-span-3 flex items-center gap-3 p-3 bg-slate-50 rounded-xl border border-slate-200">
            <input
              type="checkbox"
              id="taxEnabledCheck"
              checked={taxEnabled}
              onChange={(e) => setTaxEnabled(e.target.checked)}
              className="w-4 h-4 text-amber-800 rounded-sm focus:ring-amber-500 cursor-pointer"
            />
            <label htmlFor="taxEnabledCheck" className="font-bold text-slate-800 cursor-pointer">
              فعال‌سازی سراسری امکان اعمال مالیات در هنگام تسویه فاکتور میزها
            </label>
          </div>

          <div>
            <label className="block font-bold text-slate-700 mb-1">درصد مالیات (درصد):</label>
            <input
              type="number"
              step="any"
              min="0"
              max="100"
              required
              value={taxPercent}
              onChange={(e) => setTaxPercent(Math.max(0, Math.min(100, Number(e.target.value))))}
              className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl font-mono text-sm font-bold text-slate-900 text-left"
            />
          </div>

          <div>
            <label className="block font-bold text-slate-700 mb-1">عنوان نمایشی مالیات:</label>
            <input
              type="text"
              required
              value={taxLabel}
              onChange={(e) => setTaxLabel(e.target.value)}
              placeholder="مالیات ارزش افزوده"
              className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl font-bold text-slate-900 text-sm"
            />
          </div>

          <div>
            <button
              type="submit"
              disabled={savingTax}
              className="w-full py-2.5 px-6 bg-amber-800 hover:bg-amber-900 text-white rounded-xl font-bold shadow-xs transition-all disabled:opacity-50"
            >
              {savingTax ? "در حال ذخیره..." : "ذخیره تنظیمات مالیات"}
            </button>
          </div>
        </form>
      </div>

      {/* 3. Boardgame Team Share Rates Card */}
      {!normalCafeMode && (
      <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs space-y-4">
        <div className="flex items-center justify-between border-b border-slate-100 pb-3">
          <div className="flex items-center gap-2">
            <span className="w-9 h-9 rounded-xl bg-amber-500/10 text-amber-900 font-black text-lg flex items-center justify-center">
              🎯
            </span>
            <div>
              <h3 className="font-extrabold text-base text-slate-900">ضرایب سهم تیم بردگیم</h3>
              <p className="text-xs text-slate-400">
                درصد سهم تیم بردگیم از فروش کافه ({toPersianDigits(Math.round(cafeShareRate * 100))}٪) و بازی ({toPersianDigits(Math.round(gameShareRate * 100))}٪)
              </p>
            </div>
          </div>
        </div>

        <form onSubmit={handleSaveShares} className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
          <div>
            <label className="block font-bold text-slate-700 mb-1">ضریب سهم از فروش سفارشات کافه:</label>
            <input
              type="number"
              step="any"
              min="0"
              max="1"
              required
              value={cafeShareRate}
              onChange={(e) => setCafeShareRate(Number(e.target.value))}
              className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl font-mono text-sm font-bold text-slate-900 text-left"
            />
          </div>
          <div>
            <label className="block font-bold text-slate-700 mb-1">ضریب سهم از خدمات بازی بردگیم:</label>
            <input
              type="number"
              step="any"
              min="0"
              max="1"
              required
              value={gameShareRate}
              onChange={(e) => setGameShareRate(Number(e.target.value))}
              className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl font-mono text-sm font-bold text-slate-900 text-left"
            />
          </div>
          <div className="sm:col-span-2">
            <button
              type="submit"
              disabled={savingSettings}
              className="py-2.5 px-6 bg-amber-800 hover:bg-amber-900 text-white rounded-xl font-bold shadow-xs transition-all disabled:opacity-50"
            >
              {savingSettings ? 'در حال ذخیره...' : 'ذخیره ضرایب تیم بردگیم'}
            </button>
          </div>
        </form>
      </div>

            )}

      {/* 4. Kitchen Printers Configuration Section */}
      <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-slate-100 pb-3">
          <div className="flex items-center gap-2">
            <span className="w-9 h-9 rounded-xl bg-amber-500/10 text-amber-900 font-black text-lg flex items-center justify-center">
              🖨️
            </span>
            <div>
              <h3 className="font-extrabold text-base text-slate-900">چاپگرهای آشپزخانه و بار (Kitchen Printers)</h3>
              <p className="text-xs text-slate-400">
                پیکربندی یک یا چند چاپگر جهت ارسال فیش تغییرات و سفارشات کافه به آشپزخانه
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 self-start sm:self-auto">
            <button
              type="button"
              onClick={() => openCreatePrinter(false)}
              className="py-2 px-4 bg-amber-800 hover:bg-amber-900 text-white rounded-xl text-xs font-bold flex items-center gap-1.5 shadow-xs transition-all"
            >
              <span>➕</span> افزودن چاپگر آشپزخانه
            </button>
            <button
              type="button"
              onClick={() => openCreatePrinter(true)}
              className="py-2 px-4 bg-emerald-700 hover:bg-emerald-800 text-white rounded-xl text-xs font-bold flex items-center gap-1.5 shadow-xs transition-all"
            >
              <span>🧾</span> افزودن چاپگر حرارتی فاکتور
            </button>
          </div>
        </div>

        {/* Default Invoice Printer Selector */}
        <div className="mb-4 p-4 rounded-2xl bg-emerald-50/70 border border-emerald-200 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <div className="text-xs font-extrabold text-emerald-950 flex items-center gap-1.5">
              <span>🧾</span> چاپگر پیش‌فرض فاکتور (ارسال مستقیم هنگام تسویه)
            </div>
            <p className="text-[11px] text-emerald-800/80 mt-0.5">
              هنگام تسویه حساب، فاکتور مستقیماً به این چاپگر ارسال می‌شود. در صورت خاموش یا تنظیم‌نشدن چاپگر، خطای مناسب نمایش داده شده و چاپ مرورگر فعال می‌گردد.
            </p>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <select
              value={defaultInvoicePrinterId}
              onChange={(e) => setDefaultInvoicePrinterId(e.target.value)}
              className="px-3 py-2 bg-white border border-emerald-300 rounded-xl text-xs font-bold text-slate-800 min-w-[210px]"
            >
              <option value="">چاپ از طریق مرورگر (بدون چاپگر پیش‌فرض)</option>
              {printers.filter((pr) => pr.is_active).map((pr) => (
                <option key={pr.id} value={String(pr.id)}>
                  {pr.name} ({pr.connection_type === 'network' ? `${pr.ip_address || 'شبکه'}:${pr.port}` : 'مرورگر'})
                </option>
              ))}
            </select>
            <button
              type="button"
              onClick={handleSaveDefaultInvoicePrinter}
              disabled={savingDefaultInvoicePrinter}
              className="py-2 px-4 bg-emerald-700 hover:bg-emerald-800 text-white rounded-xl text-xs font-bold shadow-xs disabled:opacity-50"
            >
              {savingDefaultInvoicePrinter ? 'در حال ذخیره...' : 'ذخیره چاپگر فاکتور'}
            </button>
          </div>
        </div>

        {printers.length === 0 ? (
          <div className="p-6 bg-slate-50 border border-dashed border-slate-200 rounded-2xl text-center space-y-2">
            <div className="text-2xl">🖨️</div>
            <div className="text-xs font-bold text-slate-700">هیچ چاپگری برای آشپزخانه ثبت نشده است</div>
            <p className="text-[11px] text-slate-400 max-w-md mx-auto">
              در صورت عدم پیکربندی چاپگر سخت‌افزاری شبکه، فیش‌های ارسالی به آشپزخانه از طریق دیالوگ چاپ استاندارد مرورگر (Web Print) صادر می‌شوند.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-right text-xs">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 font-extrabold">
                <tr>
                  <th className="py-2.5 px-3">نام چاپگر</th>
                  <th className="py-2.5 px-3">نوع اتصال</th>
                  <th className="py-2.5 px-3">آدرس / پورت</th>
                  <th className="py-2.5 px-3">عرض کاغذ</th>
                  <th className="py-2.5 px-3 text-center">ارسال آشپزخانه</th>
                  <th className="py-2.5 px-3 text-center">چاپگر فاکتور</th>
                  <th className="py-2.5 px-3 text-center">وضعیت</th>
                  <th className="py-2.5 px-3 text-center">عملیات</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {printers.map((pr) => (
                  <tr key={pr.id} className="hover:bg-slate-50/70 transition-colors">
                    <td className="py-2.5 px-3 font-bold text-slate-900">
                      <div>{pr.name}</div>
                      {pr.notes && <div className="text-[10px] text-slate-400 font-normal">{pr.notes}</div>}
                    </td>
                    <td className="py-2.5 px-3 font-medium">
                      {pr.connection_type === 'network' ? (
                        <span className="inline-flex items-center gap-1 text-emerald-800 bg-emerald-50 px-2 py-0.5 rounded font-bold">
                          <span>🌐</span> شبکه (TCP)
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 text-sky-800 bg-sky-50 px-2 py-0.5 rounded font-bold">
                          <span>💻</span> چاپگر مرورگر
                        </span>
                      )}
                    </td>
                    <td className="py-2.5 px-3 font-mono text-[11px] text-slate-600">
                      {pr.connection_type === 'network' ? `${pr.ip_address || '—'}:${toPersianDigits(pr.port)}` : 'دیالوگ وب'}
                    </td>
                    <td className="py-2.5 px-3 font-mono text-[11px] text-slate-600">
                      {pr.paper_width}
                    </td>
                    <td className="py-2.5 px-3 text-center">
                      <button
                        type="button"
                        onClick={() => handleTogglePrinterSelected(pr)}
                        className={`px-2.5 py-1 rounded-lg text-[11px] font-bold transition-all border ${
                          pr.is_kitchen_selected
                            ? 'bg-amber-100 text-amber-950 border-amber-300'
                            : 'bg-slate-100 text-slate-500 border-slate-200'
                        }`}
                        title="کلیک برای فعال یا غیرفعال کردن دریافت فیش‌های آشپزخانه"
                      >
                        {pr.is_kitchen_selected ? '✓ انتخاب‌شده' : '✗ غیرفعال'}
                      </button>
                    </td>
                    <td className="py-2.5 px-3 text-center">
                      <button
                        type="button"
                        onClick={() => handleToggleInvoicePrinterSelected(pr)}
                        className={`px-2.5 py-1 rounded-lg text-[11px] font-bold transition-all border ${
                          pr.is_invoice_selected
                            ? 'bg-emerald-100 text-emerald-950 border-emerald-300'
                            : 'bg-slate-100 text-slate-500 border-slate-200'
                        }`}
                        title="کلیک برای تنظیم به عنوان چاپگر حرارتی پیش‌فرض فاکتور"
                      >
                        {pr.is_invoice_selected ? '✓ پیش‌فرض فاکتور' : '✗ غیرفعال'}
                      </button>
                    </td>
                    <td className="py-2.5 px-3 text-center">
                      <button
                        type="button"
                        onClick={() => handleTogglePrinterActive(pr)}
                        className={`text-[10px] font-bold px-2 py-0.5 rounded-full ${
                          pr.is_active ? 'bg-emerald-50 text-emerald-700' : 'bg-rose-50 text-rose-700'
                        }`}
                      >
                        {pr.is_active ? 'فعال' : 'غیرفعال'}
                      </button>
                    </td>
                    <td className="py-2.5 px-3 text-center">
                      <div className="flex items-center justify-center gap-1.5">
                        <button
                          type="button"
                          disabled={testingPrinterId === pr.id}
                          onClick={() => handleTestPrinter(pr)}
                          className="py-1 px-2 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-lg text-[11px] font-bold disabled:opacity-50"
                          title="تست ارتباط با پرینتر"
                        >
                          {testingPrinterId === pr.id ? 'در حال تست...' : 'تست اتصال'}
                        </button>
                        <button
                          type="button"
                          onClick={() => openEditPrinter(pr)}
                          className="py-1 px-2 bg-amber-50 hover:bg-amber-100 text-amber-900 rounded-lg text-[11px] font-bold"
                        >
                          ویرایش
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDeletePrinter(pr)}
                          className="py-1 px-2 bg-rose-50 hover:bg-rose-100 text-rose-700 rounded-lg text-[11px] font-bold"
                        >
                          حذف
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* 5. Payment Methods Configuration Section */}
      <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-slate-100 pb-3">
          <div className="flex items-center gap-2">
            <span className="w-9 h-9 rounded-xl bg-amber-500/10 text-amber-900 font-black text-lg flex items-center justify-center">
              💳
            </span>
            <div>
              <h3 className="font-extrabold text-base text-slate-900">مدیریت روش‌های پرداخت (Payment Methods)</h3>
              <p className="text-xs text-slate-400">
                تعریف و پیکربندی پویای روش‌های تسویه حساب (کارت‌خوان، نقدی، کارت به کارت و...) بدون مقادیر هاردکد
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={openCreateMethod}
            className="py-2 px-4 bg-amber-800 hover:bg-amber-900 text-white rounded-xl text-xs font-bold flex items-center gap-1.5 self-start sm:self-auto shadow-xs transition-all"
          >
            <span>➕</span> افزودن روش پرداخت جدید
          </button>
        </div>

        {paymentMethods.length === 0 ? (
          <div className="p-6 bg-rose-50 border border-rose-200 rounded-2xl text-center space-y-2">
            <div className="text-2xl">⚠️</div>
            <div className="text-xs font-extrabold text-rose-900">هیچ روش پرداختی در سامانه تعریف نشده است!</div>
            <p className="text-[11px] text-rose-700 max-w-md mx-auto">
              جهت امکان تسویه حساب در داشبورد و میزها، حداقل یک روش پرداخت فعال (مانند کارت‌خوان یا نقدی) تعریف فرمایید.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-right text-xs">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 font-extrabold">
                <tr>
                  <th className="py-2.5 px-3">ترتیب</th>
                  <th className="py-2.5 px-3">نام روش پرداخت</th>
                  <th className="py-2.5 px-3">شناسه انگلیسی (Code)</th>
                  <th className="py-2.5 px-3">پورت POS شبکه</th>
                  <th className="py-2.5 px-3">توضیحات</th>
                  <th className="py-2.5 px-3 text-center">وضعیت</th>
                  <th className="py-2.5 px-3 text-center">جابجایی</th>
                  <th className="py-2.5 px-3 text-center">عملیات</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {paymentMethods.map((pm, idx) => (
                  <tr key={pm.id} className="hover:bg-slate-50/70 transition-colors">
                    <td className="py-2.5 px-3 font-mono font-bold text-slate-500">
                      {toPersianDigits(idx + 1)}
                    </td>
                    <td className="py-2.5 px-3 font-black text-slate-900">
                      {pm.name}
                    </td>
                    <td className="py-2.5 px-3 font-mono text-[11px] text-slate-600">
                      {pm.code}
                    </td>
                    <td className="py-2.5 px-3 font-mono text-[11px] text-emerald-800" dir="ltr">
                      {pm.pos_port || '—'}
                    </td>
                    <td className="py-2.5 px-3 text-slate-500 max-w-xs truncate">
                      {pm.description || '—'}
                    </td>
                    <td className="py-2.5 px-3 text-center">
                      <button
                        type="button"
                        onClick={() => handleToggleMethodActive(pm)}
                        className={`text-[10px] font-bold px-2 py-0.5 rounded-full ${
                          pm.is_active ? 'bg-emerald-50 text-emerald-700' : 'bg-rose-50 text-rose-700'
                        }`}
                      >
                        {pm.is_active ? 'فعال' : 'غیرفعال'}
                      </button>
                    </td>
                    <td className="py-2.5 px-3 text-center">
                      <div className="flex items-center justify-center gap-1">
                        <button
                          type="button"
                          disabled={idx === 0}
                          onClick={() => handleMoveMethod(idx, 'up')}
                          className="p-1 text-slate-500 hover:text-slate-900 disabled:opacity-30"
                          title="انتقال به بالا"
                        >
                          ▲
                        </button>
                        <button
                          type="button"
                          disabled={idx === paymentMethods.length - 1}
                          onClick={() => handleMoveMethod(idx, 'down')}
                          className="p-1 text-slate-500 hover:text-slate-900 disabled:opacity-30"
                          title="انتقال به پایین"
                        >
                          ▼
                        </button>
                      </div>
                    </td>
                    <td className="py-2.5 px-3 text-center">
                      <div className="flex items-center justify-center gap-1.5">
                        <button
                          type="button"
                          onClick={() => openEditMethod(pm)}
                          className="py-1 px-2.5 bg-amber-50 hover:bg-amber-100 text-amber-900 rounded-lg text-[11px] font-bold"
                        >
                          ویرایش
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDeleteMethod(pm)}
                          className="py-1 px-2.5 bg-rose-50 hover:bg-rose-100 text-rose-700 rounded-lg text-[11px] font-bold"
                        >
                          حذف / غیرفعال
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* 6. Membership Levels & Tiers Section */}
      <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-slate-100 pb-3">
          <div className="flex items-center gap-2">
            <span className="w-9 h-9 rounded-xl bg-amber-500/10 text-amber-900 font-black text-lg flex items-center justify-center">
              ⭐
            </span>
            <div>
              <h3 className="font-extrabold text-base text-slate-900">سطوح باشگاه مشتریان (Membership Tiers)</h3>
              <p className="text-xs text-slate-400">
                پیکربندی کامل سطوح امتیاز محور (Points-based) و اشتراک خریدنی (Purchase-based) بدون سطوح هاردکد پیش‌فرض
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={openCreateTier}
            className="py-2 px-4 bg-amber-800 hover:bg-amber-900 text-white rounded-xl text-xs font-bold flex items-center gap-1.5 self-start sm:self-auto shadow-xs transition-all"
          >
            <span>➕</span> افزودن سطح عضویت جدید
          </button>
        </div>

        {levels.length === 0 ? (
          <div className="p-8 bg-slate-50 border border-dashed border-slate-200 rounded-2xl text-center space-y-2">
            <div className="text-3xl">⭐</div>
            <div className="text-xs font-bold text-slate-700">هیچ سطح عضویتی تعریف نشده است</div>
            <p className="text-[11px] text-slate-400 max-w-md mx-auto">
              شما می‌توانید سطوح امتیاز محور (بر اساس امتیازات کسب‌شده مشتری) یا سطوح خریدنی (اشتراک ماهانه، VIP و...) را به تعداد دلخواه ایجاد نمایید.
            </p>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {levels.map((lvl) => {
              const isAttendance = lvl.tier_type === 'attendance';
              const isPurchase = !isAttendance && ((lvl.tier_type === 'purchase') || (lvl.tier_type !== 'points' && (lvl.name.toLowerCase() in { gold: 1, platinum: 1 })));
              return (
                <div
                  key={lvl.id}
                  className={`p-4 rounded-2xl border transition-all space-y-3 ${
                    lvl.is_active
                      ? 'bg-white border-slate-200 shadow-xs hover:border-amber-300'
                      : 'bg-slate-50 border-slate-200/60 opacity-60'
                  }`}
                >
                  <div className="flex items-center justify-between border-b border-slate-100 pb-2.5">
                    <div className="flex items-center gap-2">
                      <span className="text-xl">{isPurchase ? '👑' : isAttendance ? '🗓️' : '⭐'}</span>
                      <div>
                        <h4 className="font-black text-sm text-slate-900">{lvl.persian_name}</h4>
                        <span className="text-[10px] text-slate-400 font-mono">{lvl.name}</span>
                      </div>
                    </div>

                    <div className="flex items-center gap-1.5">
                      <span
                        className={`text-[10px] font-bold px-2 py-0.5 rounded-full ${
                          isPurchase
                            ? 'bg-purple-50 text-purple-800 border border-purple-200'
                            : isAttendance
                            ? 'bg-emerald-50 text-emerald-800 border border-emerald-200'
                            : 'bg-blue-50 text-blue-800 border border-blue-200'
                        }`}
                      >
                        {isPurchase ? 'اشتراک خریدنی' : isAttendance ? 'حضور محور' : 'امتیاز محور'}
                      </span>
                      <button
                        type="button"
                        onClick={() => handleToggleTierActive(lvl)}
                        className={`text-[10px] font-bold px-2 py-0.5 rounded-full ${
                          lvl.is_active ? 'bg-emerald-50 text-emerald-700' : 'bg-rose-50 text-rose-700'
                        }`}
                      >
                        {lvl.is_active ? 'فعال' : 'غیرفعال'}
                      </button>
                    </div>
                  </div>

                  <div className="grid grid-cols-2 gap-2 text-xs bg-slate-50 p-2.5 rounded-xl border border-slate-100">
                    <div>
                      <span className="text-slate-400 block text-[10px]">
                        {isPurchase ? 'هزینه اشتراک / حداقل خرید:' : isAttendance ? 'شرط حضور در بازه:' : 'حداقل امتیاز مورد نیاز:'}
                      </span>
                      <strong className="text-slate-800 font-mono">
                        {isPurchase
                          ? lvl.min_spend && lvl.min_spend > 0
                            ? formatPrice(lvl.min_spend)
                            : 'خرید اشتراک'
                          : isAttendance
                          ? `${toPersianDigits(lvl.min_visits || 0)} حضور در ${lvl.visit_period === 'week' ? 'هفته' : 'ماه'}`
                          : `${toPersianDigits(lvl.min_points)} امتیاز`}
                      </strong>
                    </div>

                    <div>
                      <span className="text-slate-400 block text-[10px]">درصد تخفیف ورودی:</span>
                      <strong className="text-amber-800 font-mono">
                        {toPersianDigits(lvl.discount_percent)}٪ تخفیف
                      </strong>
                    </div>
                  </div>

                  {(lvl.benefits || lvl.description || lvl.perk_description) && (
                    <div className="text-[11px] text-slate-600 bg-amber-50/50 border border-amber-100 p-2.5 rounded-xl leading-relaxed">
                      {lvl.benefits || lvl.description || lvl.perk_description}
                    </div>
                  )}

                  <div className="flex items-center justify-end gap-2 pt-2 border-t border-slate-100">
                    <button
                      type="button"
                      onClick={() => openEditTier(lvl)}
                      className="py-1 px-3 bg-amber-50 hover:bg-amber-100 text-amber-900 rounded-lg text-xs font-bold transition-all"
                    >
                      ویرایش
                    </button>
                    <button
                      type="button"
                      onClick={() => handleDeleteTier(lvl)}
                      className="py-1 px-3 bg-rose-50 hover:bg-rose-100 text-rose-700 rounded-lg text-xs font-bold transition-all"
                    >
                      حذف سطح
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* ========================================================================= */}
      {/* MODAL 1: Add / Edit Kitchen Printer */}
      {/* ========================================================================= */}
      {printerModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-fadeIn">
          <div className="bg-white rounded-2xl shadow-2xl max-w-lg w-full p-6 border border-slate-100 space-y-4 text-xs">
            <div className="flex items-center justify-between pb-3 border-b border-slate-100">
              <h3 className="font-extrabold text-sm text-slate-900 flex items-center gap-2">
                <span>🖨️</span>
                <span>{editingPrinter ? 'ویرایش چاپگر آشپزخانه' : 'افزودن چاپگر جدید برای آشپزخانه'}</span>
              </h3>
              <button
                type="button"
                onClick={() => setPrinterModalOpen(false)}
                className="p-1 text-slate-400 hover:text-slate-700"
              >
                ✕
              </button>
            </div>

            <form onSubmit={handleSavePrinter} className="space-y-3.5">
              <div>
                <label className="block font-bold text-slate-700 mb-1">نام چاپگر (عنوان):</label>
                <input
                  type="text"
                  required
                  placeholder="مثلاً: چاپگر آشپزخانه ۱، پرینتر بار سرد"
                  value={printerForm.name}
                  onChange={(e) => setPrinterForm({ ...printerForm, name: e.target.value })}
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-bold text-slate-700 mb-1">نوع اتصال:</label>
                  <select
                    value={printerForm.connection_type}
                    onChange={(e) => setPrinterForm({ ...printerForm, connection_type: e.target.value as any })}
                    className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
                  >
                    <option value="network">چاپگر شبکه (Network TCP/IP)</option>
                    <option value="usb">چاپگر USB (اتصال مستقیم به سرور)</option>
                    <option value="os">چاپگر سیستم‌عامل (Devices &amp; Printers)</option>
                    <option value="browser">چاپگر مرورگر (Web Print Dialog)</option>
                  </select>
                </div>

                <div>
                  <label className="block font-bold text-slate-700 mb-1">عرض کاغذ حرارتی:</label>
                  <select
                    value={printerForm.paper_width}
                    onChange={(e) => setPrinterForm({ ...printerForm, paper_width: e.target.value })}
                    className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
                  >
                    <option value="80mm">۸۰ میلی‌متر (استاندارد)</option>
                    <option value="58mm">۵۸ میلی‌متر (کوچک)</option>
                  </select>
                </div>
              </div>

              {printerForm.connection_type === 'network' && (
                <div className="grid grid-cols-3 gap-3 p-3 bg-slate-50 border border-slate-200 rounded-xl">
                  <div className="col-span-2">
                    <label className="block font-bold text-slate-700 mb-1">آدرس IP چاپگر:</label>
                    <input
                      type="text"
                      required
                      placeholder="192.168.1.100"
                      value={printerForm.ip_address}
                      onChange={(e) => setPrinterForm({ ...printerForm, ip_address: e.target.value })}
                      className="w-full px-3 py-2 bg-white border border-slate-200 rounded-xl font-mono text-left"
                    />
                  </div>
                  <div>
                    <label className="block font-bold text-slate-700 mb-1">پورت (Port):</label>
                    <input
                      type="number"
                      required
                      value={printerForm.port}
                      onChange={(e) => setPrinterForm({ ...printerForm, port: Number(e.target.value) })}
                      className="w-full px-3 py-2 bg-white border border-slate-200 rounded-xl font-mono text-left"
                    />
                  </div>
                </div>
              )}


              
              {printerForm.connection_type === 'os' && (
                <div className="p-3 bg-emerald-50/70 border border-emerald-200 rounded-xl space-y-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-extrabold text-emerald-950">چاپگرهای متصل سیستم‌عامل (Devices &amp; Printers)</span>
                    <button
                      type="button"
                      onClick={handleDiscoverOsPrinters}
                      disabled={discoveringOs}
                      className="px-2.5 py-1 bg-emerald-700 hover:bg-emerald-800 disabled:opacity-50 text-white rounded-lg text-[11px] font-bold"
                    >
                      {discoveringOs ? 'در حال دریافت...' : '🔄 بروزرسانی لیست چاپگرها'}
                    </button>
                  </div>

                  {osPrinterError && (
                    <div className="p-2 rounded-lg bg-rose-50 border border-rose-200 text-[11px] font-bold text-rose-700">
                      {osPrinterError}
                    </div>
                  )}

                  {osPrinters.length > 0 && (
                    <div>
                      <label className="block font-bold text-slate-700 mb-1">انتخاب چاپگر متصل:</label>
                      <select
                        value={printerForm.os_printer_name}
                        onChange={(e) => {
                          const name = e.target.value;
                          setPrinterForm({
                            ...printerForm,
                            os_printer_name: name,
                            name: printerForm.name || name,
                          });
                        }}
                        className="w-full px-2.5 py-2 bg-white border border-emerald-200 rounded-xl text-xs font-bold"
                      >
                        <option value="">-- یک چاپگر از Devices &amp; Printers انتخاب کنید --</option>
                        {osPrinters.map((op, idx) => (
                          <option key={idx} value={op.name}>
                            {op.name} {op.is_default ? '(پیش‌فرض سیستم)' : ''} — {op.status_fa || op.status}
                          </option>
                        ))}
                      </select>
                    </div>
                  )}

                  <div>
                    <label className="block font-bold text-slate-700 mb-1">نام چاپگر در سیستم‌عامل:</label>
                    <input
                      type="text"
                      required
                      placeholder="مثلاً: POS-80C یا EPSON TM-T88V"
                      value={printerForm.os_printer_name}
                      onChange={(e) => setPrinterForm({ ...printerForm, os_printer_name: e.target.value })}
                      className="w-full px-3 py-2 bg-white border border-slate-200 rounded-xl font-mono text-left"
                    />
                  </div>
                </div>
              )}

              {printerForm.connection_type === 'usb' && (
                <div className="p-3 bg-indigo-50/70 border border-indigo-200 rounded-xl space-y-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-extrabold text-indigo-950">تنظیمات چاپگر USB (سمت سرور)</span>
                    <button
                      type="button"
                      onClick={handleDiscoverUsbPrinters}
                      disabled={discoveringUsb}
                      className="px-2.5 py-1 bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white rounded-lg text-[11px] font-bold"
                    >
                      {discoveringUsb ? 'در حال جستجو...' : '🔍 جستجوی چاپگرهای USB'}
                    </button>
                  </div>

                  {usbDevices.length > 0 && (
                    <div>
                      <label className="block font-bold text-slate-700 mb-1">انتخاب از دستگاه‌های شناسایی‌شده:</label>
                      <select
                        onChange={(e) => {
                          const idx = Number(e.target.value);
                          if (isNaN(idx) || !usbDevices[idx]) return;
                          const d = usbDevices[idx];
                          setPrinterForm({
                            ...printerForm,
                            usb_device_path: d.usb_device_path || '',
                            usb_vendor_id: d.usb_vendor_id || '',
                            usb_product_id: d.usb_product_id || '',
                            usb_interface: Number(d.usb_interface || 0),
                          });
                        }}
                        className="w-full px-2.5 py-1.5 bg-white border border-indigo-200 rounded-lg text-xs"
                        defaultValue=""
                      >
                        <option value="">-- انتخاب چاپگر USB --</option>
                        {usbDevices.map((d, i) => (
                          <option key={i} value={i}>{d.label}</option>
                        ))}
                      </select>
                    </div>
                  )}

                  <div>
                    <label className="block font-bold text-slate-700 mb-1">مسیر دستگاه USB (پیشنهادی در لینوکس/داکر):</label>
                    <input
                      type="text"
                      placeholder="/dev/usb/lp0"
                      value={printerForm.usb_device_path}
                      onChange={(e) => setPrinterForm({ ...printerForm, usb_device_path: e.target.value })}
                      className="w-full px-3 py-2 bg-white border border-slate-200 rounded-xl font-mono text-left"
                    />
                  </div>
                  <div className="grid grid-cols-3 gap-2">
                    <div>
                      <label className="block font-bold text-slate-700 mb-1">Vendor ID:</label>
                      <input
                        type="text"
                        placeholder="0x04b8"
                        value={printerForm.usb_vendor_id}
                        onChange={(e) => setPrinterForm({ ...printerForm, usb_vendor_id: e.target.value })}
                        className="w-full px-2.5 py-1.5 bg-white border border-slate-200 rounded-lg font-mono text-left"
                      />
                    </div>
                    <div>
                      <label className="block font-bold text-slate-700 mb-1">Product ID:</label>
                      <input
                        type="text"
                        placeholder="0x0202"
                        value={printerForm.usb_product_id}
                        onChange={(e) => setPrinterForm({ ...printerForm, usb_product_id: e.target.value })}
                        className="w-full px-2.5 py-1.5 bg-white border border-slate-200 rounded-lg font-mono text-left"
                      />
                    </div>
                    <div>
                      <label className="block font-bold text-slate-700 mb-1">Interface:</label>
                      <input
                        type="number"
                        min={0}
                        value={printerForm.usb_interface}
                        onChange={(e) => setPrinterForm({ ...printerForm, usb_interface: Number(e.target.value) })}
                        className="w-full px-2.5 py-1.5 bg-white border border-slate-200 rounded-lg font-mono text-left"
                      />
                    </div>
                  </div>
                </div>
              )}

              <div>
                <label className="block font-bold text-slate-700 mb-1">یادداشت / مکان فیزیکی:</label>
                <input
                  type="text"
                  placeholder="مثلاً: مستقر در کانتر بوفه"
                  value={printerForm.notes}
                  onChange={(e) => setPrinterForm({ ...printerForm, notes: e.target.value })}
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
                />
              </div>

              <div className="p-3 bg-amber-50/70 border border-amber-200/80 rounded-xl space-y-2">
                <label className="flex items-center gap-2 cursor-pointer font-bold text-amber-950">
                  <input
                    type="checkbox"
                    checked={printerForm.is_kitchen_selected}
                    onChange={(e) => setPrinterForm({ ...printerForm, is_kitchen_selected: e.target.checked })}
                    className="w-4 h-4 rounded text-amber-800"
                  />
                  <span>دریافت و چاپ خودکار فیش‌های تغییرات آشپزخانه</span>
                </label>

                <label className="flex items-center gap-2 cursor-pointer font-bold text-emerald-950">
                  <input
                    type="checkbox"
                    checked={printerForm.is_invoice_selected}
                    onChange={(e) => setPrinterForm({ ...printerForm, is_invoice_selected: e.target.checked })}
                    className="w-4 h-4 rounded text-emerald-800"
                  />
                  <span>استفاده به عنوان چاپگر حرارتی پیش‌فرض فاکتور (و جایگزین خودکار POS)</span>
                </label>

                <label className="flex items-center gap-2 cursor-pointer font-bold text-slate-700">
                  <input
                    type="checkbox"
                    checked={printerForm.is_active}
                    onChange={(e) => setPrinterForm({ ...printerForm, is_active: e.target.checked })}
                    className="w-4 h-4 rounded text-emerald-800"
                  />
                  <span>وضعیت فعال چاپگر در سیستم</span>
                </label>
              </div>

              <div className="flex gap-2 pt-2 border-t border-slate-100">
                <button
                  type="button"
                  onClick={() => setPrinterModalOpen(false)}
                  className="flex-1 py-2 bg-slate-100 hover:bg-slate-200 text-slate-600 rounded-xl font-bold"
                >
                  انصراف
                </button>
                <button
                  type="submit"
                  disabled={savingPrinter}
                  className="flex-1 py-2 bg-amber-800 hover:bg-amber-900 text-white rounded-xl font-bold shadow-xs disabled:opacity-50"
                >
                  {savingPrinter ? 'در حال ثبت...' : 'ذخیره چاپگر'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* ========================================================================= */}
      {/* MODAL 2: Add / Edit Payment Method */}
      {/* ========================================================================= */}
      {methodModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-fadeIn">
          <div className="bg-white rounded-2xl shadow-2xl max-w-md w-full p-6 border border-slate-100 space-y-4 text-xs">
            <div className="flex items-center justify-between pb-3 border-b border-slate-100">
              <h3 className="font-extrabold text-sm text-slate-900 flex items-center gap-2">
                <span>💳</span>
                <span>{editingMethod ? 'ویرایش روش پرداخت' : 'افزودن روش پرداخت جدید'}</span>
              </h3>
              <button
                type="button"
                onClick={() => setMethodModalOpen(false)}
                className="p-1 text-slate-400 hover:text-slate-700"
              >
                ✕
              </button>
            </div>

            <form onSubmit={handleSaveMethod} className="space-y-3.5">
              <div>
                <label className="block font-bold text-slate-700 mb-1">نام نمایشی روش پرداخت (فارسی):</label>
                <input
                  type="text"
                  required
                  placeholder="مثلاً: کارت‌خوان، وجه نقد، انتقال بانکی، اسنپ‌پی"
                  value={methodForm.name}
                  onChange={(e) => setMethodForm({ ...methodForm, name: e.target.value })}
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl font-bold"
                />
              </div>

              <div>
                <label className="block font-bold text-slate-700 mb-1">شناسه یکتا (کد انگلیسی):</label>
                <input
                  type="text"
                  required
                  placeholder="مثلاً: card, cash, bank_transfer, online"
                  value={methodForm.code}
                  onChange={(e) => setMethodForm({ ...methodForm, code: e.target.value })}
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl font-mono text-left"
                />
              </div>

              <div>
                <label className="block font-bold text-slate-700 mb-1">پورت POS (کارتخوان شبکه - اختیاری):</label>
                <input
                  type="text"
                  placeholder="مثلاً: 192.168.1.100:9100"
                  value={methodForm.pos_port}
                  onChange={(e) => setMethodForm({ ...methodForm, pos_port: e.target.value })}
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl font-mono text-left"
                  dir="ltr"
                />
                <span className="text-[10px] text-slate-400 mt-1 block">
                  در صورت خالی بودن، هنگام تسویه با این روش به صورت خودکار از چاپگر حرارتی پیش‌فرض فاکتور استفاده می‌شود.
                </span>
              </div>

              <div>
                <label className="block font-bold text-slate-700 mb-1">توضیحات (اختیاری):</label>
                <input
                  type="text"
                  placeholder="مثلاً: پرداخت از طریق دستگاه پوز بانک سامان"
                  value={methodForm.description}
                  onChange={(e) => setMethodForm({ ...methodForm, description: e.target.value })}
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
                />
              </div>

              <div className="p-3 bg-slate-50 border border-slate-200 rounded-xl">
                <label className="flex items-center gap-2 cursor-pointer font-bold text-slate-800">
                  <input
                    type="checkbox"
                    checked={methodForm.is_active}
                    onChange={(e) => setMethodForm({ ...methodForm, is_active: e.target.checked })}
                    className="w-4 h-4 rounded text-amber-800"
                  />
                  <span>فعال جهت انتخاب در تسویه‌ها و فاکتورها</span>
                </label>
              </div>

              <div className="flex gap-2 pt-2 border-t border-slate-100">
                <button
                  type="button"
                  onClick={() => setMethodModalOpen(false)}
                  className="flex-1 py-2 bg-slate-100 hover:bg-slate-200 text-slate-600 rounded-xl font-bold"
                >
                  انصراف
                </button>
                <button
                  type="submit"
                  disabled={savingMethod}
                  className="flex-1 py-2 bg-amber-800 hover:bg-amber-900 text-white rounded-xl font-bold shadow-xs disabled:opacity-50"
                >
                  {savingMethod ? 'در حال ثبت...' : 'ذخیره روش پرداخت'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* ========================================================================= */}
      {/* MODAL 3: Add / Edit Membership Tier */}
      {/* ========================================================================= */}
      {tierModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-fadeIn">
          <div className="bg-white rounded-2xl shadow-2xl max-w-lg w-full p-6 border border-slate-100 space-y-4 text-xs max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between pb-3 border-b border-slate-100">
              <h3 className="font-extrabold text-sm text-slate-900 flex items-center gap-2">
                <span>⭐</span>
                <span>{editingTier ? 'ویرایش سطح عضویت باشگاه' : 'افزودن سطح عضویت جدید'}</span>
              </h3>
              <button
                type="button"
                onClick={() => setTierModalOpen(false)}
                className="p-1 text-slate-400 hover:text-slate-700"
              >
                ✕
              </button>
            </div>

            <form onSubmit={handleSaveTier} className="space-y-3.5">
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-bold text-slate-700 mb-1">نام سطح (فارسی):</label>
                  <input
                    type="text"
                    required
                    placeholder="مثلاً: برنزی، نقره‌ای، VIP"
                    value={tierForm.persian_name}
                    onChange={(e) => setTierForm({ ...tierForm, persian_name: e.target.value })}
                    className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl font-bold"
                  />
                </div>

                <div>
                  <label className="block font-bold text-slate-700 mb-1">شناسه انگلیسی (Code):</label>
                  <input
                    type="text"
                    placeholder="Bronze, Silver, VIP..."
                    value={tierForm.name}
                    onChange={(e) => setTierForm({ ...tierForm, name: e.target.value })}
                    className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl font-mono text-left"
                  />
                </div>
              </div>

              <div>
                <label className="block font-bold text-slate-700 mb-1">نوع سطح عضویت:</label>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                  <button
                    type="button"
                    onClick={() => setTierForm({ ...tierForm, tier_type: 'purchase' })}
                    className={`p-2.5 rounded-xl border text-right transition-all ${
                      tierForm.tier_type === 'purchase'
                        ? 'bg-purple-50 border-purple-400 text-purple-950 ring-2 ring-purple-400/30 font-bold'
                        : 'bg-slate-50 border-slate-200 text-slate-600'
                    }`}
                  >
                    <div className="font-extrabold">👑 خریدنی / اشتراکی</div>
                    <div className="text-[10px] text-slate-500 mt-0.5">بالاترین اولویت (۱)</div>
                  </button>

                  <button
                    type="button"
                    onClick={() => setTierForm({ ...tierForm, tier_type: 'attendance' })}
                    className={`p-2.5 rounded-xl border text-right transition-all ${
                      tierForm.tier_type === 'attendance'
                        ? 'bg-emerald-50 border-emerald-400 text-emerald-950 ring-2 ring-emerald-400/30 font-bold'
                        : 'bg-slate-50 border-slate-200 text-slate-600'
                    }`}
                  >
                    <div className="font-extrabold">🗓️ حضور محور</div>
                    <div className="text-[10px] text-slate-500 mt-0.5">اولویت دوم (۲) بر اساس تعداد حضور</div>
                  </button>

                  <button
                    type="button"
                    onClick={() => setTierForm({ ...tierForm, tier_type: 'points' })}
                    className={`p-2.5 rounded-xl border text-right transition-all ${
                      tierForm.tier_type === 'points'
                        ? 'bg-blue-50 border-blue-400 text-blue-950 ring-2 ring-blue-400/30 font-bold'
                        : 'bg-slate-50 border-slate-200 text-slate-600'
                    }`}
                  >
                    <div className="font-extrabold">⭐ امتیاز محور</div>
                    <div className="text-[10px] text-slate-500 mt-0.5">اولویت سوم (۳) بر اساس امتیاز</div>
                  </button>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                {tierForm.tier_type === 'points' ? (
                  <div>
                    <label className="block font-bold text-slate-700 mb-1">حداقل امتیاز مورد نیاز:</label>
                    <input
                      type="number"
                      min="0"
                      required
                      value={tierForm.min_points}
                      onChange={(e) => setTierForm({ ...tierForm, min_points: Number(e.target.value) })}
                      className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl font-mono text-left font-bold"
                    />
                  </div>
                ) : tierForm.tier_type === 'attendance' ? (
                  <div className="grid grid-cols-2 gap-2">
                    <div>
                      <label className="block font-bold text-slate-700 mb-1">تعداد حضور لازم:</label>
                      <input
                        type="number"
                        min="1"
                        required
                        value={tierForm.min_visits}
                        onChange={(e) => setTierForm({ ...tierForm, min_visits: Number(e.target.value) })}
                        className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl font-mono text-left font-bold"
                      />
                    </div>
                    <div>
                      <label className="block font-bold text-slate-700 mb-1">بازه زمانی:</label>
                      <select
                        value={tierForm.visit_period}
                        onChange={(e) => setTierForm({ ...tierForm, visit_period: e.target.value as 'week' | 'month' })}
                        className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl font-bold"
                      >
                        <option value="week">هفتگی (۷ روز)</option>
                        <option value="month">ماهانه (۳۰ روز)</option>
                      </select>
                    </div>
                  </div>
                ) : (
                  <div>
                    <label className="block font-bold text-slate-700 mb-1">هزینه اشتراک / حداقل خرید ({currencyLabel()}):</label>
                    <input
                      type="number"
                      min="0"
                      step="any"
                      required
                      value={toDisplay(tierForm.min_spend)}
                      onChange={(e) => setTierForm({ ...tierForm, min_spend: toBase(Number(e.target.value)) })}
                      className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl font-mono text-left font-bold"
                    />
                  </div>
                )}

                <div>
                  <label className="block font-bold text-slate-700 mb-1">{normalCafeMode ? 'درصد تخفیف باشگاه مشتریان (٪):' : 'درصد تخفیف ورودی بردگیم (٪):'}</label>
                  <input
                    type="number"
                    min="0"
                    max="100"
                    required
                    value={tierForm.discount_percent}
                    onChange={(e) => setTierForm({ ...tierForm, discount_percent: Number(e.target.value) })}
                    className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl font-mono text-left font-bold text-amber-900"
                  />
                </div>
              </div>

              <div>
                <label className="block font-bold text-slate-700 mb-1">توضیحات و شرایط ارتقا:</label>
                <textarea
                  rows={2}
                  placeholder="شرایط احراز سطح یا توضیحات کلی برای نمایش به پرسنل و مشتری"
                  value={tierForm.description}
                  onChange={(e) => setTierForm({ ...tierForm, description: e.target.value })}
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl text-xs"
                />
              </div>

              <div>
                <label className="block font-bold text-slate-700 mb-1">مزایا و امکانات سطح (Benefits):</label>
                <textarea
                  rows={2}
                  placeholder="مثلاً: ۱۰٪ تخفیف ورودی، یک نوشیدنی رایگان ماهانه، اولویت رزرو"
                  value={tierForm.benefits}
                  onChange={(e) => setTierForm({ ...tierForm, benefits: e.target.value })}
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl text-xs"
                />
              </div>

              <div className="grid grid-cols-2 gap-3 items-center p-3 bg-slate-50 border border-slate-200 rounded-xl">
                <div>
                  <label className="block font-bold text-slate-700 mb-1">اولویت نمایش (ترتیب):</label>
                  <input
                    type="number"
                    value={tierForm.display_order}
                    onChange={(e) => setTierForm({ ...tierForm, display_order: Number(e.target.value) })}
                    className="w-full px-3 py-1.5 bg-white border border-slate-200 rounded-xl font-mono text-left"
                  />
                </div>

                <div className="pt-4">
                  <label className="flex items-center gap-2 cursor-pointer font-bold text-slate-800">
                    <input
                      type="checkbox"
                      checked={tierForm.is_active}
                      onChange={(e) => setTierForm({ ...tierForm, is_active: e.target.checked })}
                      className="w-4 h-4 rounded text-amber-800"
                    />
                    <span>وضعیت فعال سطح</span>
                  </label>
                </div>
              </div>

              <div className="flex gap-2 pt-2 border-t border-slate-100">
                <button
                  type="button"
                  onClick={() => setTierModalOpen(false)}
                  className="flex-1 py-2 bg-slate-100 hover:bg-slate-200 text-slate-600 rounded-xl font-bold"
                >
                  انصراف
                </button>
                <button
                  type="submit"
                  disabled={savingTier}
                  className="flex-1 py-2 bg-amber-800 hover:bg-amber-900 text-white rounded-xl font-bold shadow-xs disabled:opacity-50"
                >
                  {savingTier ? 'در حال ثبت...' : 'ذخیره سطح عضویت'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
