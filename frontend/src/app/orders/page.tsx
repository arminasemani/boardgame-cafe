'use client';

import { confirmAction } from '@/components/ui/ConfirmDialog';

import { useState, useEffect, useMemo } from 'react';
import { api } from '@/lib/api';
import { Product, Order, TableVisual, ProductCategory, SessionParticipant, KitchenPrinter } from '@/types';
import { toPersianDigits, formatPrice, formatDateTime, useCurrencyMode, currencyLabel, toDisplay, toBase } from '@/lib/utils';
import { showToast } from '@/components/Toast';
import { useNormalCafeMode } from '@/lib/cafeMode';
import { canAccessManagement, getStoredUser } from '@/lib/auth';

export default function OrdersPage() {
  useCurrencyMode();
  const normalCafeMode = useNormalCafeMode();
  const [products, setProducts] = useState<Product[]>([]);
  const [printers, setPrinters] = useState<KitchenPrinter[]>([]);
  const [tables, setTables] = useState<TableVisual[]>([]);
  const [orders, setOrders] = useState<Order[]>([]);
  const [loading, setLoading] = useState(true);
  const [user, setUser] = useState<any>(null);

  // Tab mode
  const [activeTab, setActiveTab] = useState<'NEW_ORDER' | 'ACTIVE_ORDERS' | 'MANAGE_PRODUCTS'>('NEW_ORDER');

  // New Order State
  const [activeCategory, setActiveCategory] = useState<ProductCategory | 'ALL'>('ALL');
  const [productSearch, setProductSearch] = useState('');
  const [selectedTableId, setSelectedTableId] = useState<number | ''>('');
  const [selectedParticipantId, setSelectedParticipantId] = useState<number | ''>('');
  const [cart, setCart] = useState<Array<{ product: Product; quantity: number; participant_id?: number; is_shared: boolean }>>([]);
  const [submitting, setSubmitting] = useState(false);

  // Manage Products State (Section 8)
  const [editingProduct, setEditingProduct] = useState<Product | null>(null);
  const [editProdName, setEditProdName] = useState('');
  const [editProdPrice, setEditProdPrice] = useState<number>(0);
  const [editProdCategory, setEditProdCategory] = useState('Drinks');
  const [editProdAvailable, setEditProdAvailable] = useState(true);
  const [savingProduct, setSavingProduct] = useState(false);
  const [editProdPrinterIds, setEditProdPrinterIds] = useState<number[]>([]);
  const [newProdPrinterIds, setNewProdPrinterIds] = useState<number[]>([]);
  const [editIsNewCategoryMode, setEditIsNewCategoryMode] = useState(false);
  const [editCustomCategory, setEditCustomCategory] = useState('');

  // Add Product State (Requirement 9b)
  const [isAddProductOpen, setIsAddProductOpen] = useState(false);
  const [newProdName, setNewProdName] = useState('');
  const [newProdPrice, setNewProdPrice] = useState<number | ''>('');
  const [newProdCategory, setNewProdCategory] = useState('Drinks');
  const [newCustomCategory, setNewCustomCategory] = useState('');
  const [isNewCategoryMode, setIsNewCategoryMode] = useState(false);
  const [newProdAvailable, setNewProdAvailable] = useState(true);
  const [addingProduct, setAddingProduct] = useState(false);
  const [exportingHtmlMenu, setExportingHtmlMenu] = useState(false);
  const [showHtmlExportMenu, setShowHtmlExportMenu] = useState(false);
  const [selectedExportCategories, setSelectedExportCategories] = useState<string[]>([]);

  const activeCategoryNames = useMemo(() => {
    return Array.from(
      new Set(products.filter((p) => p.is_available !== false).map((p) => p.category).filter(Boolean))
    );
  }, [products]);

  function openHtmlExportMenu() {
    if (!showHtmlExportMenu) {
      setSelectedExportCategories((prev) => {
        const valid = prev.filter((c) => activeCategoryNames.includes(c));
        return valid.length > 0 ? valid : activeCategoryNames;
      });
    }
    setShowHtmlExportMenu((v) => !v);
  }

  function toggleExportCategory(cat: string) {
    setSelectedExportCategories((prev) =>
      prev.includes(cat) ? prev.filter((c) => c !== cat) : [...prev, cat]
    );
  }

  async function handleExportHtmlMenu() {
    if (activeCategoryNames.length > 0 && selectedExportCategories.length === 0) {
      showToast('لطفاً حداقل یک دسته‌بندی برای نمایش در منوی HTML انتخاب کنید', 'error');
      return;
    }
    setExportingHtmlMenu(true);
    try {
      await api.products.exportHtmlMenu(selectedExportCategories);
      showToast('فایل منوی HTML عمومی با موفقیت دانلود شد', 'success');
      setShowHtmlExportMenu(false);
    } catch (err: any) {
      showToast(err?.message || 'خطا در خروجی گرفتن منوی HTML', 'error');
    } finally {
      setExportingHtmlMenu(false);
    }
  }

  // Edit Order Items State (Section 9)
  const [editingOrder, setEditingOrder] = useState<Order | null>(null);

  useEffect(() => {
    setUser(getStoredUser());
    loadData();
  }, []);

  async function loadData() {
    setLoading(true);
    try {
      const [prodsData, printersData, tblsData, ordsData] = await Promise.all([
        api.products.list(),
        api.printers.list().catch(() => []),
        api.tables.getVisual(),
        api.orders.list(),
      ]);
      setProducts(prodsData);
      setPrinters(printersData || []);
      setTables(tblsData);
      setOrders(ordsData);
    } catch {
      // Ignored
    } finally {
      setLoading(false);
    }
  }

  const selectedTable = tables.find((t) => t.id === Number(selectedTableId));
  const activeParticipants = selectedTable?.participants?.filter((p) => p.status === 'active') || [];

  function addToCart(product: Product) {
    setCart((prev) => {
      const existingIdx = prev.findIndex(
        (it) => it.product.id === product.id && it.participant_id === (selectedParticipantId ? Number(selectedParticipantId) : undefined)
      );
      if (existingIdx >= 0) {
        const copy = [...prev];
        copy[existingIdx].quantity += 1;
        return copy;
      }
      return [
        ...prev,
        {
          product,
          quantity: 1,
          participant_id: selectedParticipantId ? Number(selectedParticipantId) : undefined,
          is_shared: !selectedParticipantId,
        },
      ];
    });
  }

  function updateCartQty(index: number, delta: number) {
    setCart((prev) => {
      const copy = [...prev];
      const newQty = copy[index].quantity + delta;
      if (newQty <= 0) {
        copy.splice(index, 1);
      } else {
        copy[index].quantity = newQty;
      }
      return copy;
    });
  }

  function clearCart() {
    setCart([]);
  }

  async function handleCreateOrder() {
    if (cart.length === 0) {
      showToast('سبد سفارش خالی است', 'error');
      return;
    }

    setSubmitting(true);
    try {
      const items = cart.map((it) => ({
        product_id: it.product.id,
        quantity: it.quantity,
        participant_id: it.participant_id,
        is_shared: it.is_shared,
      }));

      if (!selectedTableId) {
        showToast('انتخاب میز جهت ثبت سفارش الزامی است', 'error');
        return;
      }
      await api.orders.create({
        table_id: Number(selectedTableId),
        session_id: selectedTable?.current_session_id || null,
        items,
      });

      showToast('سفارش با موفقیت ثبت شد', 'success');
      clearCart();
      loadData();
    } catch (err: any) {
      showToast(err.message || 'خطا در ثبت سفارش', 'error');
    } finally {
      setSubmitting(false);
    }
  }

  // Section 8: Edit Product Name and Price
  const existingCategories = useMemo(() => {
    const list = Array.from(new Set(products.map((p) => p.category))).filter(Boolean);
    return list.length > 0 ? list : ['Drinks', 'Food', 'Snacks', 'Other'];
  }, [products]);

  function openAddProductModal() {
    setNewProdName('');
    setNewProdPrice('');
    setNewProdCategory(existingCategories[0] || 'Drinks');
    setNewCustomCategory('');
    setIsNewCategoryMode(false);
    setNewProdAvailable(true);
    setNewProdPrinterIds(printers.filter((pr) => pr.is_active && pr.is_kitchen_selected).map((pr) => pr.id));
    setIsAddProductOpen(true);
  }

  async function handleCreateProduct(e: React.FormEvent) {
    e.preventDefault();
    if (!newProdName.trim() || newProdPrice === '' || Number(newProdPrice) < 0) {
      showToast('لطفاً نام و قیمت معتبر وارد نمایید', 'error');
      return;
    }

    const finalCategory = isNewCategoryMode ? newCustomCategory.trim() : newProdCategory.trim();
    if (!finalCategory) {
      showToast('لطفاً گروه یا دسته‌بندی محصول را مشخص نمایید', 'error');
      return;
    }

    setAddingProduct(true);
    try {
      await api.products.create({
        name: newProdName.trim(),
        persian_name: newProdName.trim(),
        category: finalCategory,
        printer_ids: newProdPrinterIds,
        price: Number(newProdPrice),
        is_available: newProdAvailable,
      });
      showToast(`آیتم جدید '${newProdName}' در گروه '${finalCategory}' با موفقیت به منو افزوده شد`, 'success');
      setIsAddProductOpen(false);
      await loadData();
    } catch (err: any) {
      showToast(err.message || 'خطا در ثبت آیتم جدید', 'error');
    } finally {
      setAddingProduct(false);
    }
  }

  function openEditProductModal(p: Product) {
    setEditingProduct(p);
    setEditProdName(p.persian_name);
    setEditProdPrice(p.price);
    setEditProdCategory(p.category);
    setEditProdPrinterIds(p.has_custom_printers ? (p.printer_ids || []) : printers.filter((pr) => pr.is_active && pr.is_kitchen_selected).map((pr) => pr.id));
    setEditCustomCategory('');
    setEditIsNewCategoryMode(false);
    setEditProdAvailable(p.is_available);
  }

  async function handleSaveProduct(e: React.FormEvent) {
    e.preventDefault();
    if (!editingProduct) return;

    setSavingProduct(true);
    try {
      const finalCategory = editIsNewCategoryMode ? editCustomCategory.trim() : editProdCategory.trim();
      await api.products.update(editingProduct.id, {
        persian_name: editProdName.trim(),
        price: Number(editProdPrice),
        category: finalCategory || editProdCategory,
        printer_ids: editProdPrinterIds,
        is_available: editProdAvailable,
      });
      showToast(`کالای '${editProdName}' بروزرسانی شد (سفارش‌های قبلی نرخ تاریخی خود را حفظ می‌کنند)`, 'success');
      setEditingProduct(null);
      loadData();
    } catch (err: any) {
      showToast(err.message || 'خطا در ویرایش کالا', 'error');
    } finally {
      setSavingProduct(false);
    }
  }

  // Section 9: Edit Existing Order Items
  async function handleUpdateOrderItemQty(orderId: number, itemId: number, newQty: number) {
    try {
      await api.orders.updateItem(orderId, itemId, { quantity: newQty });
      showToast('تعداد سفارش بروزرسانی شد', 'success');
      loadData();
      if (editingOrder && editingOrder.id === orderId) {
        const updated = await api.orders.list({ table_id: editingOrder.table_id });
        const refreshed = updated.find((o) => o.id === orderId);
        if (refreshed) setEditingOrder(refreshed);
      }
    } catch (err: any) {
      showToast(err.message || 'خطا در تغییر تعداد', 'error');
    }
  }

  async function handleDeleteOrderItem(orderId: number, itemId: number) {
    if (!await confirmAction('آیا از حذف این قلم سفارش اطمینان دارید؟')) return;
    try {
      await api.orders.deleteItem(orderId, itemId);
      showToast('آیتم از سفارش حذف شد', 'success');
      loadData();
      if (editingOrder && editingOrder.id === orderId) {
        const updated = await api.orders.list({ table_id: editingOrder.table_id });
        const refreshed = updated.find((o) => o.id === orderId);
        if (refreshed) setEditingOrder(refreshed);
      }
    } catch (err: any) {
      showToast(err.message || 'خطا در حذف آیتم', 'error');
    }
  }

  const isMgmt = canAccessManagement(user?.role);

  const activeMenuProducts = products.filter((p) => p.is_available !== false);
  const filteredProducts = activeMenuProducts.filter((p) => {
    const matchesCategory = activeCategory === 'ALL' || p.category === activeCategory;
    const term = productSearch.trim().toLowerCase();
    const matchesSearch =
      !term ||
      (p.persian_name || '').toLowerCase().includes(term) ||
      (p.name || '').toLowerCase().includes(term) ||
      (p.description || '').toLowerCase().includes(term);
    return matchesCategory && matchesSearch;
  });

  const dynamicCategories = useMemo(() => {
    const unique = Array.from(new Set(products.map((p) => p.category))).filter(Boolean);
    return [
      { id: 'ALL', label: 'همه آیتم‌ها', icon: '🍽️' },
      ...unique.map((cat) => ({ id: cat, label: cat, icon: '☕' })),
    ];
  }, [products]);

  const cartTotal = cart.reduce((acc, curr) => acc + curr.product.price * curr.quantity, 0);

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
        <div>
          <h2 className="text-xl font-extrabold text-slate-800">سفارشات کافه و مدیریت منو</h2>
          <p className="text-xs text-slate-500 mt-1">
            {normalCafeMode ? 'ثبت سفارش کافه، اصلاح سفارشات ثبت‌شده و ویرایش قیمت محصولات' : 'ثبت سفارش، تخصیص اقلام به بازیکنان، اصلاح سفارشات ثبت‌شده و ویرایش قیمت محصولات'}
          </p>
        </div>

        {/* Tab Navigation */}
        <div className="flex bg-slate-100 p-1 rounded-xl text-xs font-bold gap-1 self-start sm:self-auto">
          <button
            onClick={() => setActiveTab('NEW_ORDER')}
            className={`py-2 px-3 rounded-lg transition-all ${
              activeTab === 'NEW_ORDER' ? 'bg-white text-slate-900 shadow-2xs' : 'text-slate-600'
            }`}
          >
            🛒 ثبت سفارش
          </button>
          <button
            onClick={() => setActiveTab('ACTIVE_ORDERS')}
            className={`py-2 px-3 rounded-lg transition-all ${
              activeTab === 'ACTIVE_ORDERS' ? 'bg-white text-slate-900 shadow-2xs' : 'text-slate-600'
            }`}
          >
            📋 سفارشات میزها ({toPersianDigits(orders.length)})
          </button>
          {isMgmt && (
            <button
              onClick={() => setActiveTab('MANAGE_PRODUCTS')}
              className={`py-2 px-3 rounded-lg transition-all ${
                activeTab === 'MANAGE_PRODUCTS' ? 'bg-white text-slate-900 shadow-2xs' : 'text-slate-600'
              }`}
            >
              ☕ مدیریت منو و قیمت‌ها
            </button>
          )}
        </div>
      </div>

      {/* Mode 1: New Order */}
      {activeTab === 'NEW_ORDER' && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Menu & Products */}
          <div className="lg:col-span-2 space-y-4">
            <div>
              <input
                type="search"
                value={productSearch}
                onChange={(e) => setProductSearch(e.target.value)}
                placeholder="جستجوی نام محصول..."
                aria-label="جستجوی محصول"
                className="w-full px-4 py-2.5 text-xs bg-white border border-slate-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-amber-500"
              />
            </div>
            <div className="flex items-center gap-2 overflow-x-auto pb-1 no-scrollbar">
              {dynamicCategories.map((c) => (
                <button
                  key={c.id}
                  onClick={() => setActiveCategory(c.id as any)}
                  className={`px-4 py-2 rounded-xl text-xs font-bold shrink-0 transition-all ${
                    activeCategory === c.id
                      ? 'bg-amber-800 text-white shadow-xs'
                      : 'bg-white border border-slate-200 text-slate-600 hover:bg-slate-50'
                  }`}
                >
                  {c.label}
                </button>
              ))}
            </div>

            {filteredProducts.length === 0 ? (
              <div className="py-10 text-center text-xs text-slate-400 bg-white border border-dashed border-slate-200 rounded-2xl">
                محصولی با این مشخصات یافت نشد.
              </div>
            ) : (
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
              {filteredProducts.map((p) => (
                <div
                  key={p.id}
                  className="bg-white rounded-2xl border border-slate-200 p-3.5 shadow-xs flex flex-col justify-between hover:border-amber-300 transition-all"
                >
                  <div>
                    <h4 className="font-extrabold text-sm text-slate-900">{p.persian_name}</h4>
                    <div className="text-[10px] text-slate-400 font-mono">{p.name}</div>
                    {p.description && (
                      <p className="text-[11px] text-slate-500 my-1 line-clamp-1">{p.description}</p>
                    )}
                  </div>
                  <div className="mt-3 pt-2 border-t border-slate-100 flex items-center justify-between">
                    <span className="text-xs font-black text-slate-800">{formatPrice(p.price)}</span>
                    <button
                      onClick={() => addToCart(p)}
                      className="w-11 h-11 rounded-xl bg-amber-100 hover:bg-amber-200 text-amber-900 font-bold flex items-center justify-center transition-colors text-lg"
                      aria-label={`افزودن ${p.persian_name} به سبد`}
                      title="افزودن به سبد"
                    >
                      +
                    </button>
                  </div>
                </div>
              ))}
            </div>
            )}
          </div>

          {/* Cart & Table Selection */}
          <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs h-fit space-y-4 lg:sticky lg:top-4">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <h3 className="font-black text-sm text-slate-900 flex items-center gap-2">
                <span>🛒</span> سبد سفارش جدید
              </h3>
              {cart.length > 0 && (
                <button onClick={clearCart} className="text-[11px] text-rose-600 font-bold hover:underline">
                  خالی کردن
                </button>
              )}
            </div>

            <div>
              <label className="block text-xs font-bold text-slate-700 mb-1">انتخاب میز مقصد:</label>
              <select
                value={selectedTableId}
                onChange={(e) => {
                  setSelectedTableId(e.target.value ? Number(e.target.value) : '');
                  setSelectedParticipantId('');
                }}
                className="w-full px-3 py-2 text-xs bg-slate-50 border border-slate-200 rounded-xl font-medium"
              >
                {tables.length === 0 ? (
                  <option value="">هیچ میزی تعریف نشده است</option>
                ) : (
                  <>
                    <option value="">انتخاب میز کافه...</option>
                    {tables.map((t) => (
                      <option key={t.id} value={t.id}>
                        {t.name ? `${t.name} (میز ${toPersianDigits(t.table_number)})` : `میز ${toPersianDigits(t.table_number)}`} ({t.status === 'Occupied' ? (normalCafeMode ? 'میز فعال' : 'در حال بازی') : t.status === 'Non-boardgame' || t.status === 'غیر بردگیم' ? (normalCafeMode ? 'میز فعال' : 'غیر بردگیم') : 'آماده'})
                      </option>
                    ))}
                  </>
                )}
              </select>
            </div>

            {/* Section 11: Allocate Order to Participant */}
            {!normalCafeMode && activeParticipants.length > 0 && (
              <div className="p-2.5 bg-amber-50/70 border border-amber-200/80 rounded-xl text-xs space-y-1">
                <label className="block font-bold text-amber-950">تخصیص سفارش به بازیکن (تسویه جزئی):</label>
                <select
                  value={selectedParticipantId}
                  onChange={(e) => setSelectedParticipantId(e.target.value ? Number(e.target.value) : '')}
                  className="w-full px-2.5 py-1.5 bg-white border border-amber-300 rounded-lg text-xs font-medium"
                >
                  <option value="">سفارش مشترک میز (Shared)</option>
                  {activeParticipants.map((p) => (
                    <option key={p.id} value={p.id}>
                      برای: {p.name} {p.customer_id ? '(عضو باشگاه)' : '(مهمان)'}
                    </option>
                  ))}
                </select>
              </div>
            )}

            {/* Cart Items */}
            <div className="space-y-2 min-h-[140px] max-h-56 overflow-y-auto border border-slate-100 rounded-xl p-2 bg-slate-50/50 text-xs">
              {cart.length === 0 ? (
                <div className="text-center py-10 text-slate-400">سبد سفارش خالی است</div>
              ) : (
                cart.map((it, idx) => {
                  const part = activeParticipants.find((p) => p.id === it.participant_id);
                  return (
                    <div
                      key={idx}
                      className="bg-white p-2 rounded-lg border border-slate-100 flex items-center justify-between"
                    >
                      <div>
                        <div className="font-bold text-slate-800">{it.product.persian_name}</div>
                        <div className="text-[10px] text-slate-400">
                          {formatPrice(it.product.price * it.quantity)}
                          {part && <span className="text-amber-900 mr-1.5 font-bold">({part.name})</span>}
                          {it.is_shared && <span className="text-slate-500 mr-1.5">(مشترک)</span>}
                        </div>
                      </div>
                      <div className="flex items-center gap-1.5">
                        <button
                          onClick={() => updateCartQty(idx, -1)}
                          className="w-11 h-11 rounded-lg bg-slate-100 font-bold text-slate-700 hover:bg-slate-200"
                          aria-label={`کاهش تعداد ${it.product.persian_name}`}
                        >
                          -
                        </button>
                        <span className="font-bold text-xs w-6 text-center">{toPersianDigits(it.quantity)}</span>
                        <button
                          onClick={() => updateCartQty(idx, 1)}
                          className="w-11 h-11 rounded-lg bg-slate-100 font-bold text-slate-700 hover:bg-slate-200"
                          aria-label={`افزایش تعداد ${it.product.persian_name}`}
                        >
                          +
                        </button>
                      </div>
                    </div>
                  );
                })
              )}
            </div>

            <div className="pt-2 border-t border-slate-100 flex justify-between items-center text-sm font-extrabold text-slate-900">
              <span>مبلغ کل سفارش:</span>
              <span className="text-amber-900 text-base">{formatPrice(cartTotal)}</span>
            </div>

            <button
              onClick={handleCreateOrder}
              disabled={submitting || cart.length === 0 || !selectedTableId}
              className="w-full py-3 bg-amber-800 hover:bg-amber-900 text-white rounded-xl text-xs font-black shadow-md transition-all disabled:opacity-50"
            >
              {submitting ? 'در حال ثبت...' : 'ثبت نهایی سفارش'}
            </button>
          </div>
          {cart.length > 0 && (
            <div className="fixed bottom-[68px] left-4 right-4 z-30 flex items-center justify-between gap-3 rounded-2xl border border-amber-200 bg-white px-4 py-3 shadow-lg lg:hidden">
              <div className="text-xs font-bold text-slate-800">
                <div>{toPersianDigits(cart.reduce((acc, it) => acc + it.quantity, 0))} قلم در سبد</div>
                <div className="text-amber-900">{formatPrice(cartTotal)}</div>
              </div>
              <button
                type="button"
                onClick={handleCreateOrder}
                disabled={submitting || !selectedTableId}
                className="rounded-xl bg-amber-800 px-4 py-2.5 text-xs font-black text-white shadow-md transition-all hover:bg-amber-900 disabled:opacity-50"
              >
                {submitting ? 'در حال ثبت...' : 'ثبت سفارش'}
              </button>
            </div>
          )}
        </div>
      )}

      {/* Mode 2: Orders List & In-Place Editing (Section 9) */}
      {activeTab === 'ACTIVE_ORDERS' && (
        <div className="bg-white rounded-2xl border border-slate-200 shadow-xs overflow-hidden">
          <div className="p-4 border-b border-slate-100 flex justify-between items-center">
            <h3 className="font-black text-sm text-slate-900">سفارشات ثبت‌شده (امکان ویرایش تعداد، حذف و افزودن)</h3>
            <span className="text-xs text-slate-400">{toPersianDigits(orders.length)} سفارش</span>
          </div>
          <div className="divide-y divide-slate-100">
            {orders.map((o) => (
              <div key={o.id} className="p-4 space-y-3 hover:bg-slate-50/50 transition-colors text-xs">
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="font-mono font-bold text-slate-900 bg-slate-100 px-2 py-0.5 rounded">
                      سفارش #{o.id}
                    </span>
                    <strong className="text-slate-800">
                      {o.table_id ? (() => {
                      const tMatch = tables.find((t) => t.id === o.table_id);
                      return tMatch?.name ? `${tMatch.name} (میز ${toPersianDigits(tMatch.table_number)})` : `میز ${toPersianDigits(o.table_id)}`;
                    })() : 'سفارش ثبت‌شده قبلی (بدون میز)'}
                    </strong>
                    <span className="text-[11px] text-slate-400 font-mono">{formatDateTime(o.created_at)}</span>
                    <span
                      className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                        o.payment_status === 'paid' ? 'bg-teal-100 text-emerald-800' : 'bg-rose-100 text-rose-800'
                      }`}
                    >
                      {o.payment_status === 'paid' ? 'تسویه‌شده' : 'تسویه‌نشده'}
                    </span>
                  </div>

                  <div className="font-mono font-black text-sm text-slate-900">
                    مبلغ سفارش: {formatPrice(o.total_price)}
                  </div>
                </div>

                {/* Items in this Order */}
                <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-2 bg-slate-50/80 p-2.5 rounded-xl border border-slate-200/80">
                  {o.items.map((it) => (
                    <div
                      key={it.id}
                      className="bg-white p-2 rounded-lg border border-slate-200 flex items-center justify-between text-xs"
                    >
                      <div>
                        <div className="font-bold text-slate-800">{it.product?.persian_name || 'کالا'}</div>
                        <div className="text-[10px] text-slate-500 font-mono">
                          {formatPrice(it.unit_price)} × {toPersianDigits(it.quantity)} = {formatPrice(it.total_price)}
                        </div>
                      </div>

                      {o.payment_status === 'unpaid' && (
                        <div className="flex items-center gap-1">
                          <button
                            onClick={() => handleUpdateOrderItemQty(o.id, it.id, it.quantity - 1)}
                            className="w-6 h-6 rounded bg-slate-100 hover:bg-slate-200 text-slate-800 font-bold flex items-center justify-center text-xs"
                            title="کاهش تعداد"
                          >
                            -
                          </button>
                          <span className="font-bold w-4 text-center">{toPersianDigits(it.quantity)}</span>
                          <button
                            onClick={() => handleUpdateOrderItemQty(o.id, it.id, it.quantity + 1)}
                            className="w-6 h-6 rounded bg-slate-100 hover:bg-slate-200 text-slate-800 font-bold flex items-center justify-center text-xs"
                            title="افزایش تعداد"
                          >
                            +
                          </button>
                          <button
                            onClick={() => handleDeleteOrderItem(o.id, it.id)}
                            className="w-6 h-6 rounded bg-rose-50 hover:bg-rose-100 text-rose-600 font-bold flex items-center justify-center text-xs mr-1"
                            title="حذف کامل آیتم"
                          >
                            ✕
                          </button>
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Mode 3: Product Management & Price Modification (Section 8) */}
      {activeTab === 'MANAGE_PRODUCTS' && isMgmt && (
        <div className="bg-white rounded-2xl border border-slate-200 shadow-xs p-5 space-y-4">
          <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-3 border-b border-slate-100 pb-3">
            <div>
              <h3 className="font-black text-sm text-slate-900">مدیریت قیمت و مشخصات منوی کافه</h3>
              <p className="text-xs text-slate-500">
                امکان افزودن آیتم جدید در گروه مشخص یا ایجاد گروه جدید، و تغییر قیمت اقلام منو
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2 relative">
              <div className="relative">
                <button
                  type="button"
                  onClick={openHtmlExportMenu}
                  disabled={exportingHtmlMenu}
                  className="py-2.5 px-4 bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white rounded-xl text-xs font-extrabold transition-all shadow-xs flex items-center gap-1.5"
                  title="انتخاب دسته‌بندی‌ها و دانلود فایل HTML مستقل منوی دیجیتال"
                >
                  <span>🌐</span> {exportingHtmlMenu ? 'در حال تولید...' : 'خروجی منوی HTML'} <span>▾</span>
                </button>
                {showHtmlExportMenu && (
                  <div className="absolute left-0 mt-2 w-64 bg-white border border-slate-200 rounded-2xl shadow-xl p-3.5 z-40 space-y-2.5 text-xs">
                    <div className="flex items-center justify-between border-b border-slate-100 pb-2">
                      <span className="font-extrabold text-slate-800">دسته‌بندی‌های منوی دیجیتال</span>
                      <button
                        type="button"
                        onClick={() =>
                          setSelectedExportCategories(
                            selectedExportCategories.length === activeCategoryNames.length ? [] : activeCategoryNames
                          )
                        }
                        className="text-[11px] font-bold text-indigo-600 hover:underline"
                      >
                        {selectedExportCategories.length === activeCategoryNames.length ? 'لغو همه' : 'انتخاب همه'}
                      </button>
                    </div>
                    {activeCategoryNames.length === 0 ? (
                      <div className="text-slate-400 text-center py-2">دسته‌بندی فعالی یافت نشد</div>
                    ) : (
                      <div className="max-h-48 overflow-y-auto space-y-1.5 pr-0.5">
                        {activeCategoryNames.map((cat) => (
                          <label
                            key={cat}
                            className="flex items-center gap-2 cursor-pointer hover:bg-slate-50 p-1 rounded-lg"
                          >
                            <input
                              type="checkbox"
                              checked={selectedExportCategories.includes(cat)}
                              onChange={() => toggleExportCategory(cat)}
                              className="w-3.5 h-3.5 rounded text-indigo-600"
                            />
                            <span className="font-bold text-slate-700">{cat}</span>
                          </label>
                        ))}
                      </div>
                    )}
                    <div className="flex gap-2 pt-2 border-t border-slate-100">
                      <button
                        type="button"
                        onClick={() => setShowHtmlExportMenu(false)}
                        className="px-3 py-1.5 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-600 font-bold"
                      >
                        بستن
                      </button>
                      <button
                        type="button"
                        onClick={handleExportHtmlMenu}
                        disabled={exportingHtmlMenu || selectedExportCategories.length === 0}
                        className="flex-1 py-1.5 px-3 rounded-lg bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white font-extrabold"
                      >
                        {exportingHtmlMenu ? 'در حال دانلود...' : '📥 دانلود HTML'}
                      </button>
                    </div>
                  </div>
                )}
              </div>
              <button
                type="button"
                onClick={openAddProductModal}
                className="py-2.5 px-4 bg-teal-600 hover:bg-teal-700 text-white rounded-xl text-xs font-extrabold transition-all shadow-xs flex items-center gap-1.5"
              >
                <span>➕</span> افزودن آیتم جدید به منو
              </button>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-3">
            {products.map((p) => (
              <div
                key={p.id}
                className="bg-white rounded-xl border border-slate-200 p-3 flex justify-between items-center hover:border-amber-300"
              >
                <div>
                  <div className="font-extrabold text-xs text-slate-900">{p.persian_name}</div>
                  <div className="text-[10px] text-slate-400 font-mono">{p.name} • {p.category}</div>
                  <div className="flex flex-wrap gap-1 mt-1">
                    {p.has_custom_printers ? (
                      (p.printers && p.printers.length > 0) ? (
                        p.printers.map((pr) => (
                          <span key={pr.id} className="text-[9px] px-1.5 py-0.5 rounded bg-amber-50 text-amber-900 border border-amber-200 font-bold">
                            🖨️ {pr.name}
                          </span>
                        ))
                      ) : (
                        <span className="text-[9px] px-1.5 py-0.5 rounded bg-slate-100 text-slate-500">بدون چاپگر</span>
                      )
                    ) : (
                      <span className="text-[9px] px-1.5 py-0.5 rounded bg-blue-50 text-blue-700 border border-blue-100">چاپگر پیش‌فرض آشپزخانه</span>
                    )}
                  </div>
                  <div className="text-xs font-black text-amber-900 mt-1 font-mono">{formatPrice(p.price)}</div>
                </div>
                <button
                  type="button"
                  onClick={() => openEditProductModal(p)}
                  className="py-1.5 px-3 bg-slate-100 hover:bg-amber-100 text-slate-700 hover:text-amber-900 rounded-lg text-xs font-bold"
                >
                  ✏️ ویرایش
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Edit Product Modal (Section 8) */}
      {editingProduct && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs">
          <form onSubmit={handleSaveProduct} className="bg-white rounded-2xl shadow-xl max-w-sm w-full p-5 text-xs space-y-3">
            <h3 className="font-black text-sm text-slate-900 pb-2 border-b border-slate-100">
              ✏️ ویرایش محصول: {editingProduct.persian_name}
            </h3>
            <div>
              <label className="block text-[11px] font-bold text-slate-700 mb-1">نام نمایشی فارسی:</label>
              <input
                type="text"
                required
                value={editProdName}
                onChange={(e) => setEditProdName(e.target.value)}
                className="w-full px-2.5 py-1.5 bg-slate-50 border border-slate-200 rounded-lg"
              />
            </div>
            <div>
              <label className="block text-[11px] font-bold text-slate-700 mb-1">قیمت جدید ({currencyLabel()}):</label>
              <input
                type="number"
                min="0"
                step="any"
                required
                value={toDisplay(editProdPrice)}
                onChange={(e) => setEditProdPrice(toBase(Number(e.target.value)))}
                className="w-full px-2.5 py-1.5 bg-slate-50 border border-slate-200 rounded-lg font-mono text-left font-bold"
              />
            </div>
            <div>
              <label className="block text-[11px] font-bold text-slate-700 mb-1">دسته‌بندی:</label>
              <input
                type="text"
                value={editProdCategory}
                onChange={(e) => setEditProdCategory(e.target.value)}
                className="w-full px-2.5 py-1.5 bg-slate-50 border border-slate-200 rounded-lg"
              />
            </div>
            <div className="flex items-center gap-2 pt-1">
              <input
                type="checkbox"
                id="prodAvail"
                checked={editProdAvailable}
                onChange={(e) => setEditProdAvailable(e.target.checked)}
                className="rounded border-slate-300 text-amber-800"
              />
              <label htmlFor="prodAvail" className="font-bold text-slate-700">موجود و فعال در منو</label>
            </div>

            <div className="pt-1 border-t border-slate-100">
              <label className="block text-[11px] font-bold text-slate-700 mb-1.5">چاپگرهای آشپزخانه / بار (انتخاب صفر، یک یا چند چاپگر):</label>
              {printers.length === 0 ? (
                <div className="text-[10px] text-slate-400">هیچ چاپگری در تنظیمات تعریف نشده است.</div>
              ) : (
                <div className="space-y-1 max-h-32 overflow-y-auto p-1.5 bg-slate-50 rounded-lg border border-slate-200">
                  {printers.map((pr) => {
                    const checked = editProdPrinterIds.includes(pr.id);
                    return (
                      <label key={pr.id} className="flex items-center gap-2 text-[11px] cursor-pointer">
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={(e) => {
                            if (e.target.checked) {
                              setEditProdPrinterIds([...editProdPrinterIds, pr.id]);
                            } else {
                              setEditProdPrinterIds(editProdPrinterIds.filter((id) => id !== pr.id));
                            }
                          }}
                          className="rounded border-slate-300 text-amber-800"
                        />
                        <span className="font-bold text-slate-700">{pr.name}</span>
                        {!pr.is_active && <span className="text-[9px] text-rose-500">(غیرفعال)</span>}
                      </label>
                    );
                  })}
                </div>
              )}
              <div className="text-[10px] text-slate-400 mt-1">
                بدون انتخاب = عدم ارسال فیش؛ انتخاب چند چاپگر = ارسال همزمان به همه (مثلاً آشپزخانه و بار)
              </div>
            </div>

            <div className="flex gap-2 pt-2 border-t border-slate-100">
              <button
                type="button"
                onClick={() => setEditingProduct(null)}
                className="flex-1 py-1.5 px-3 bg-slate-100 hover:bg-slate-200 text-slate-600 rounded-lg font-bold"
              >
                انصراف
              </button>
              <button
                type="submit"
                disabled={savingProduct}
                className="flex-1 py-1.5 px-3 bg-amber-800 hover:bg-amber-900 text-white rounded-lg font-bold disabled:opacity-50"
              >
                {savingProduct ? 'در حال ثبت...' : 'ذخیره قیمت جدید'}
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Add Product Modal (Requirement 9b: Add item in existing or new group) */}
      {isAddProductOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs">
          <form onSubmit={handleCreateProduct} className="bg-white rounded-2xl shadow-xl max-w-sm w-full p-5 text-xs space-y-3">
            <div className="flex justify-between items-center pb-2 border-b border-slate-100">
              <h3 className="font-black text-sm text-slate-900">
                ➕ افزودن آیتم جدید به منوی کافه
              </h3>
              <button
                type="button"
                onClick={() => setIsAddProductOpen(false)}
                className="text-slate-400 hover:text-slate-600 font-bold"
              >
                ✕
              </button>
            </div>

            <div>
              <label className="block text-[11px] font-bold text-slate-700 mb-1">نام محصول (فارسی):</label>
              <input
                type="text"
                required
                placeholder="مثلاً: لاته زعفرانی، چیزکیک شکلاتی..."
                value={newProdName}
                onChange={(e) => setNewProdName(e.target.value)}
                className="w-full px-2.5 py-1.5 bg-slate-50 border border-slate-200 rounded-lg focus:bg-white"
              />
            </div>

            <div>
              <label className="block text-[11px] font-bold text-slate-700 mb-1">قیمت فروش ({currencyLabel()}):</label>
              <input
                type="number"
                min="0"
                step="any"
                required
                placeholder="مثلاً: 85000"
                value={newProdPrice === '' ? '' : toDisplay(newProdPrice)}
                onChange={(e) => setNewProdPrice(e.target.value === '' ? '' : toBase(Number(e.target.value)))}
                className="w-full px-2.5 py-1.5 bg-slate-50 border border-slate-200 rounded-lg font-mono text-left font-bold focus:bg-white"
              />
            </div>

            <div>
              <label className="block text-[11px] font-bold text-slate-700 mb-1">گروه / دسته‌بندی:</label>
              <select
                value={isNewCategoryMode ? '__NEW__' : newProdCategory}
                onChange={(e) => {
                  if (e.target.value === '__NEW__') {
                    setIsNewCategoryMode(true);
                  } else {
                    setIsNewCategoryMode(false);
                    setNewProdCategory(e.target.value);
                  }
                }}
                className="w-full px-2.5 py-1.5 bg-slate-50 border border-slate-200 rounded-lg focus:bg-white mb-2"
              >
                {existingCategories.map((cat) => (
                  <option key={cat} value={cat}>
                    گروه موجود: {cat}
                  </option>
                ))}
                <option value="__NEW__">➕ ایجاد گروه جدید...</option>
              </select>

              {isNewCategoryMode && (
                <div className="mt-1">
                  <input
                    type="text"
                    required
                    placeholder="نام گروه جدید (مثلاً: دمنوش‌ها، پیتزا، کوکتل...)"
                    value={newCustomCategory}
                    onChange={(e) => setNewCustomCategory(e.target.value)}
                    className="w-full px-2.5 py-1.5 bg-amber-50/70 border border-amber-300 rounded-lg text-amber-950 font-bold focus:bg-white"
                  />
                  <span className="text-[10px] text-amber-800 block mt-0.5">
                    این گروه جدید ایجاد شده و در فیلترهای منو قرار خواهد گرفت.
                  </span>
                </div>
              )}
            </div>

            <div className="flex items-center gap-2 pt-1">
              <input
                type="checkbox"
                id="newProdAvail"
                checked={newProdAvailable}
                onChange={(e) => setNewProdAvailable(e.target.checked)}
                className="rounded border-slate-300 text-amber-800"
              />
              <label htmlFor="newProdAvail" className="font-bold text-slate-700 cursor-pointer">
                موجود و قابل سفارش در منو
              </label>
            </div>

            <div className="pt-1 border-t border-slate-100">
              <label className="block text-[11px] font-bold text-slate-700 mb-1.5">چاپگرهای آشپزخانه / بار:</label>
              {printers.length === 0 ? (
                <div className="text-[10px] text-slate-400">هیچ چاپگری در تنظیمات تعریف نشده است.</div>
              ) : (
                <div className="space-y-1 max-h-32 overflow-y-auto p-1.5 bg-slate-50 rounded-lg border border-slate-200">
                  {printers.map((pr) => {
                    const checked = newProdPrinterIds.includes(pr.id);
                    return (
                      <label key={pr.id} className="flex items-center gap-2 text-[11px] cursor-pointer">
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={(e) => {
                            if (e.target.checked) {
                              setNewProdPrinterIds([...newProdPrinterIds, pr.id]);
                            } else {
                              setNewProdPrinterIds(newProdPrinterIds.filter((id) => id !== pr.id));
                            }
                          }}
                          className="rounded border-slate-300 text-amber-800"
                        />
                        <span className="font-bold text-slate-700">{pr.name}</span>
                      </label>
                    );
                  })}
                </div>
              )}
            </div>

            <div className="flex gap-2 pt-2 border-t border-slate-100">
              <button
                type="button"
                onClick={() => setIsAddProductOpen(false)}
                className="flex-1 py-2 px-3 bg-slate-100 hover:bg-slate-200 text-slate-600 rounded-lg font-bold"
              >
                انصراف
              </button>
              <button
                type="submit"
                disabled={addingProduct}
                className="flex-1 py-2 px-3 bg-teal-600 hover:bg-teal-700 text-white rounded-lg font-bold disabled:opacity-50"
              >
                {addingProduct ? 'در حال ثبت...' : 'ثبت آیتم در منو'}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
