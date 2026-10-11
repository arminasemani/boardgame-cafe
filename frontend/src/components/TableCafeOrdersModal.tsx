'use client';

import { useState, useEffect } from 'react';
import { api } from '@/lib/api';
import { TableVisual, Order, Product, ProductCategory } from '@/types';
import { showToast } from '@/components/Toast';
import { toPersianDigits, formatPrice } from '@/lib/utils';

interface TableCafeOrdersModalProps {
  table: TableVisual;
  isOpen: boolean;
  onClose: () => void;
  onSuccess: () => void;
}

export default function TableCafeOrdersModal({
  table,
  isOpen,
  onClose,
  onSuccess,
}: TableCafeOrdersModalProps) {
  const [orders, setOrders] = useState<Order[]>([]);
  const [products, setProducts] = useState<Product[]>([]);
  const [loading, setLoading] = useState(true);

  // New item form state
  const [selectedCategory, setSelectedCategory] = useState<string>('ALL');
  const [selectedProductId, setSelectedProductId] = useState<number | ''>('');
  const [quantity, setQuantity] = useState<number>(1);
  const [selectedParticipantId, setSelectedParticipantId] = useState<number | ''>('');
  const [addingItem, setAddingItem] = useState(false);

  useEffect(() => {
    if (isOpen) {
      loadData();
    }
  }, [isOpen, table.id, table.current_session_id]);

  async function loadData() {
    setLoading(true);
    try {
      const queryParams: any = { table_id: table.id };
      if (table.current_session_id && table.current_session_id > 0) {
        queryParams.session_id = table.current_session_id;
      }
      const [ords, prods] = await Promise.all([
        api.orders.list(queryParams),
        api.products.list(),
      ]);
      setOrders(ords);
      setProducts(prods);
      // Default item is "No item" (''), requiring explicit admin selection
    } catch (err: any) {
      showToast(err.message || 'خطا در بارگذاری سفارشات کافه', 'error');
    } finally {
      setLoading(false);
    }
  }

  // Active participants on this table (strictly exclude settled players - Requirement 2-2)
  const participants = (table.participants || []).filter(
    (p) => !p.is_settled && p.status === 'active'
  );

  // Existing unpaid orders (strictly for current session and non-cancelled)
  const unpaidOrders = orders.filter(
    (o) => o.payment_status !== 'paid' && o.status !== 'cancelled' && (o.session_id === table.current_session_id || !o.session_id)
  );
  const primaryUnpaidOrder = unpaidOrders.length > 0 ? unpaidOrders[0] : null;

  // Categories
  const categories = Array.from(new Set(products.map((p) => p.category))).filter(Boolean);
  const filteredProducts = selectedCategory === 'ALL'
    ? products.filter((p) => p.is_available)
    : products.filter((p) => p.is_available && p.category === selectedCategory);

  async function handleAddItem(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedProductId) {
      showToast('لطفاً یک محصول از منو انتخاب کنید', 'error');
      return;
    }
    if (quantity <= 0) {
      showToast('تعداد باید حداقل ۱ باشد', 'error');
      return;
    }

    setAddingItem(true);
    try {
      const partId = selectedParticipantId ? Number(selectedParticipantId) : undefined;
      const isShared = !partId;

      if (primaryUnpaidOrder) {
        // Add item to existing unpaid order
        await api.orders.addItem(primaryUnpaidOrder.id, {
          product_id: Number(selectedProductId),
          quantity: Number(quantity),
          participant_id: partId,
          is_shared: isShared,
        });
      } else {
        // Create new unpaid order for this table/session
        await api.orders.create({
          table_id: table.id,
          session_id: table.current_session_id || null,
          items: [
            {
              product_id: Number(selectedProductId),
              quantity: Number(quantity),
              participant_id: partId,
              is_shared: isShared,
            },
          ],
        });
      }

      showToast('قلم کالا با موفقیت به سفارش میز افزوده شد', 'success');
      setQuantity(1);
      setSelectedProductId('');
      await loadData();
      onSuccess();
    } catch (err: any) {
      showToast(err.message || 'خطا در افزودن آیتم به سفارش', 'error');
    } finally {
      setAddingItem(false);
    }
  }

  async function handleUpdateQty(orderId: number, itemId: number, currentQty: number, delta: number) {
    const newQty = currentQty + delta;
    try {
      if (newQty <= 0) {
        if (!confirm('آیا از حذف این قلم سفارش اطمینان دارید؟')) return;
        await api.orders.deleteItem(orderId, itemId);
        showToast('آیتم از سفارش حذف شد', 'success');
      } else {
        await api.orders.updateItem(orderId, itemId, { quantity: newQty });
        showToast('تعداد سفارش بروزرسانی شد', 'success');
      }
      await loadData();
      onSuccess();
    } catch (err: any) {
      showToast(err.message || 'خطا در تغییر تعداد سفارش', 'error');
    }
  }

  async function handleDeleteItem(orderId: number, itemId: number) {
    if (!confirm('آیا از حذف این قلم سفارش اطمینان دارید؟')) return;
    try {
      await api.orders.deleteItem(orderId, itemId);
      showToast('آیتم با موفقیت حذف شد', 'success');
      await loadData();
      onSuccess();
    } catch (err: any) {
      showToast(err.message || 'خطا در حذف آیتم', 'error');
    }
  }

  if (!isOpen) return null;

  // Calculate total unpaid items & amount
  let totalUnpaidAmount = 0;
  let totalUnpaidItemsCount = 0;
  unpaidOrders.forEach((o) => {
    (o.items || []).forEach((it) => {
      totalUnpaidAmount += it.total_price;
      totalUnpaidItemsCount += it.quantity;
    });
  });

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-fadeIn">
      <div className="bg-white rounded-2xl shadow-2xl max-w-2xl w-full p-6 border border-slate-100 max-h-[92vh] overflow-y-auto text-xs space-y-4">
        {/* Header */}
        <div className="flex items-center justify-between pb-3 border-b border-slate-100">
          <div className="flex items-center gap-2.5">
            <span className="text-2xl">☕</span>
            <div>
              <h2 className="font-extrabold text-base text-slate-900">
                مدیریت اقلام سفارش کافه — میز شماره {toPersianDigits(table.table_number)}
              </h2>
              <p className="text-[11px] text-slate-500">
                مشاهده، تغییر تعداد (+ و -)، حذف یا ثبت اقلام جدید بوفه و کافه برای این نشست
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 text-slate-400 hover:text-slate-700 rounded-lg text-sm"
          >
            ✕
          </button>
        </div>

        {/* Total Summary Strip */}
        <div className="bg-amber-50/80 border border-amber-200/90 rounded-xl p-3 flex justify-between items-center text-xs">
          <div>
            <span className="text-amber-900 font-bold">مجموع اقلام سفارشات تسویه‌نشده:</span>
            <span className="font-mono font-extrabold text-amber-950 mr-2 text-sm">
              {toPersianDigits(totalUnpaidItemsCount)} عدد
            </span>
          </div>
          <div>
            <span className="text-slate-600 font-medium">مبلغ کل سفارشات:</span>
            <span className="font-mono font-black text-amber-950 mr-2 text-base">
              {formatPrice(totalUnpaidAmount)}
            </span>
          </div>
        </div>

        {/* Existing Unpaid Order Items List */}
        <div className="space-y-2">
          <h3 className="font-extrabold text-slate-800 text-xs flex items-center gap-1.5">
            <span>📋</span> اقلام جاری سفارش روی این میز:
          </h3>

          {loading ? (
            <div className="py-8 text-center text-slate-400">در حال دریافت لیست سفارشات...</div>
          ) : unpaidOrders.length === 0 || totalUnpaidItemsCount === 0 ? (
            <div className="py-8 text-center text-slate-400 bg-slate-50 border border-dashed border-slate-200 rounded-xl">
              هنوز هیچ سفارشی از بوفه برای این میز ثبت نشده است. از فرم زیر برای افزودن آیتم استفاده کنید.
            </div>
          ) : (
            <div className="space-y-2 max-h-60 overflow-y-auto p-1">
              {unpaidOrders.map((order) =>
                (order.items || []).map((it) => {
                  const part = participants.find((p) => p.id === it.participant_id);
                  return (
                    <div
                      key={it.id}
                      className="bg-white p-3 rounded-xl border border-slate-200 shadow-2xs flex flex-col sm:flex-row sm:items-center justify-between gap-3 hover:border-amber-300 transition-all"
                    >
                      <div className="space-y-0.5">
                        <div className="font-extrabold text-slate-900 text-xs flex items-center gap-2">
                          <span>{it.product?.persian_name || it.title || 'کالای کافه'}</span>
                          {part ? (
                            <span className="px-2 py-0.5 bg-amber-100 text-amber-900 rounded-md font-bold text-[10px]">
                              سهم: {part.name}
                            </span>
                          ) : (
                            <span className="px-2 py-0.5 bg-slate-100 text-slate-600 rounded-md text-[10px]">
                              سفارش مشترک میز
                            </span>
                          )}
                        </div>
                        <div className="text-[11px] text-slate-500 font-mono">
                          فی: {formatPrice(it.unit_price)} × {toPersianDigits(it.quantity)} ={' '}
                          <strong className="text-slate-900 font-bold">{formatPrice(it.total_price)}</strong>
                        </div>
                      </div>

                      {/* Quantity Controls */}
                      <div className="flex items-center gap-2 shrink-0 self-end sm:self-center">
                        <div className="flex items-center border border-slate-200 rounded-lg bg-slate-50 overflow-hidden">
                          <button
                            type="button"
                            onClick={() => handleUpdateQty(order.id, it.id, it.quantity, -1)}
                            className="w-7 h-7 flex items-center justify-center font-bold text-slate-700 hover:bg-slate-200 transition-colors text-sm"
                            title="کاهش تعداد"
                          >
                            -
                          </button>
                          <span className="w-8 text-center font-bold font-mono text-slate-900 text-xs">
                            {toPersianDigits(it.quantity)}
                          </span>
                          <button
                            type="button"
                            onClick={() => handleUpdateQty(order.id, it.id, it.quantity, 1)}
                            className="w-7 h-7 flex items-center justify-center font-bold text-slate-700 hover:bg-slate-200 transition-colors text-sm"
                            title="افزایش تعداد"
                          >
                            +
                          </button>
                        </div>

                        <button
                          type="button"
                          onClick={() => handleDeleteItem(order.id, it.id)}
                          className="p-1.5 text-rose-500 hover:text-rose-700 hover:bg-rose-50 rounded-lg transition-colors text-xs font-bold flex items-center gap-1"
                          title="حذف کامل این آیتم"
                        >
                          <span>🗑️</span>
                        </button>
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          )}
        </div>

        {/* Add New Item to Order Section */}
        <div className="pt-3 border-t border-slate-100 space-y-3 bg-slate-50/70 p-4 rounded-xl border">
          <h3 className="font-extrabold text-slate-800 text-xs flex items-center gap-1.5">
            <span>➕</span> افزودن آیتم جدید به سفارش میز:
          </h3>

          <form onSubmit={handleAddItem} className="space-y-3">
            {/* Category Filter Pills */}
            <div className="flex items-center gap-1.5 overflow-x-auto pb-1 no-scrollbar">
              <button
                type="button"
                onClick={() => setSelectedCategory('ALL')}
                className={`py-1 px-2.5 rounded-lg text-[11px] font-bold shrink-0 transition-all ${
                  selectedCategory === 'ALL'
                    ? 'bg-amber-800 text-white'
                    : 'bg-white border border-slate-200 text-slate-600 hover:bg-slate-100'
                }`}
              >
                همه
              </button>
              {categories.map((cat) => (
                <button
                  key={cat}
                  type="button"
                  onClick={() => setSelectedCategory(cat)}
                  className={`py-1 px-2.5 rounded-lg text-[11px] font-bold shrink-0 transition-all ${
                    selectedCategory === cat
                      ? 'bg-amber-800 text-white'
                      : 'bg-white border border-slate-200 text-slate-600 hover:bg-slate-100'
                  }`}
                >
                  {cat}
                </button>
              ))}
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
              <div className="sm:col-span-2">
                <label className="block text-[11px] font-bold text-slate-700 mb-1">انتخاب کالا از منو:</label>
                <select
                  value={selectedProductId}
                  onChange={(e) => setSelectedProductId(e.target.value ? Number(e.target.value) : '')}
                  className="w-full px-2.5 py-1.5 bg-white border border-slate-200 rounded-lg text-xs font-medium"
                >
                  <option value="">بدون آیتم (انتخاب کنید)</option>
                  {filteredProducts.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.persian_name} — {formatPrice(p.price)}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-[11px] font-bold text-slate-700 mb-1">تعداد:</label>
                <input
                  type="number"
                  min="1"
                  required
                  value={quantity}
                  onChange={(e) => setQuantity(Math.max(1, Number(e.target.value)))}
                  className="w-full px-2.5 py-1.5 bg-white border border-slate-200 rounded-lg font-mono text-left font-bold"
                />
              </div>
            </div>

            {/* Participant Allocation (if table has players) */}
            {participants.length > 0 && (
              <div>
                <label className="block text-[11px] font-bold text-slate-700 mb-1">تخصیص به بازیکن (اختیاری):</label>
                <select
                  value={selectedParticipantId}
                  onChange={(e) => setSelectedParticipantId(e.target.value ? Number(e.target.value) : '')}
                  className="w-full px-2.5 py-1.5 bg-white border border-slate-200 rounded-lg text-xs"
                >
                  <option value="">سفارش مشترک میز (Shared)</option>
                  {participants.map((p) => (
                    <option key={p.id} value={p.id}>
                      سهم اختصاصی: {p.name} {p.customer_id ? '(عضو باشگاه)' : '(مهمان)'}
                    </option>
                  ))}
                </select>
              </div>
            )}

            <div className="flex justify-end pt-1">
              <button
                type="submit"
                disabled={addingItem || !selectedProductId}
                className="py-2 px-5 bg-emerald-600 hover:bg-emerald-700 text-white rounded-xl font-bold shadow-xs transition-all disabled:opacity-50 flex items-center gap-1.5"
              >
                <span>➕</span> {addingItem ? 'در حال ثبت...' : 'افزودن به سفارش میز'}
              </button>
            </div>
          </form>
        </div>

        {/* Footer */}
        <div className="pt-2 border-t border-slate-100 flex justify-end">
          <button
            type="button"
            onClick={onClose}
            className="py-2 px-5 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-xl font-bold text-xs"
          >
            بستن پنجره
          </button>
        </div>
      </div>
    </div>
  );
}
