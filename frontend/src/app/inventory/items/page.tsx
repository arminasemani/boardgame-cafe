'use client';

import { confirmAction } from '@/components/ui/ConfirmDialog';

import { useState, useEffect } from 'react';
import Link from 'next/link';
import { api } from '@/lib/api';
import { toPersianDigits, useCurrencyMode, currencyLabel, formatNumber, toBase } from '@/lib/utils';
import { showToast } from '@/components/Toast';

export default function InventoryItemsPage() {
  useCurrencyMode();
  const [items, setItems] = useState<any[]>([]);
  const [categories, setCategories] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);

  // Filters
  const [search, setSearch] = useState('');
  const [selectedCategory, setSelectedCategory] = useState('');
  const [selectedStatus, setSelectedStatus] = useState('');
  const [showInactive, setShowInactive] = useState(false);

  // Create Modal
  const [isCreateOpen, setIsCreateOpen] = useState(false);
  const [createForm, setCreateForm] = useState({
    name: '',
    sku: '',
    description: '',
    category: 'مواد اولیه قهوه',
    unit: 'g',
    measurement_type: 'weight',
    critical_threshold: '100',
    target_stock: '1000',
    initial_quantity: '0',
    initial_unit_cost: '0',
  });
  const [savingCreate, setSavingCreate] = useState(false);

  // Edit Modal
  const [editingItem, setEditingItem] = useState<any | null>(null);
  const [editForm, setEditForm] = useState({
    name: '',
    sku: '',
    description: '',
    category: '',
    unit: '',
    measurement_type: 'weight',
    critical_threshold: '',
    target_stock: '',
    is_active: true,
  });
  const [savingEdit, setSavingEdit] = useState(false);

  useEffect(() => {
    loadCategories();
    loadItems();
  }, [selectedCategory, selectedStatus, showInactive]);

  async function loadCategories() {
    try {
      const cats = await api.inventory.getCategories();
      setCategories(cats);
    } catch {}
  }

  async function loadItems() {
    setLoading(true);
    try {
      const data = await api.inventory.getItems({
        search: search || undefined,
        category: selectedCategory || undefined,
        stock_status: selectedStatus || undefined,
        is_active: showInactive ? undefined : true,
      });
      setItems(data);
    } catch (err: any) {
      showToast(err.message || 'خطا در بارگذاری اقلام انبار', 'error');
    } finally {
      setLoading(false);
    }
  }

  function handleSearchSubmit(e: React.FormEvent) {
    e.preventDefault();
    loadItems();
  }

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    if (!createForm.name.trim()) {
      showToast('نام کالا الزامی است', 'error');
      return;
    }
    setSavingCreate(true);
    try {
      await api.inventory.createItem({
        name: createForm.name.trim(),
        sku: createForm.sku.trim() || undefined,
        description: createForm.description.trim() || undefined,
        category: createForm.category.trim() || 'عمومی',
        unit: createForm.unit.trim() || 'g',
        measurement_type: createForm.measurement_type as any,
        critical_threshold: parseFloat(createForm.critical_threshold) || 0,
        target_stock: createForm.target_stock ? parseFloat(createForm.target_stock) : undefined,
        initial_quantity: parseFloat(createForm.initial_quantity) || 0,
        initial_unit_cost: toBase(parseFloat(createForm.initial_unit_cost) || 0),
      });
      showToast('کالای جدید با موفقیت در انبار ثبت شد', 'success');
      setIsCreateOpen(false);
      setCreateForm({
        name: '',
        sku: '',
        description: '',
        category: 'مواد اولیه قهوه',
        unit: 'g',
        measurement_type: 'weight',
        critical_threshold: '100',
        target_stock: '1000',
        initial_quantity: '0',
        initial_unit_cost: '0',
      });
      loadCategories();
      loadItems();
    } catch (err: any) {
      showToast(err.message || 'خطا در ثبت کالا', 'error');
    } finally {
      setSavingCreate(false);
    }
  }

  function openEditModal(item: any) {
    setEditingItem(item);
    setEditForm({
      name: item.name,
      sku: item.sku || '',
      description: item.description || '',
      category: item.category,
      unit: item.unit,
      measurement_type: item.measurement_type,
      critical_threshold: String(item.critical_threshold ?? ''),
      target_stock: item.target_stock !== null ? String(item.target_stock) : '',
      is_active: item.is_active,
    });
  }

  async function handleEdit(e: React.FormEvent) {
    e.preventDefault();
    if (!editingItem) return;
    setSavingEdit(true);
    try {
      await api.inventory.updateItem(editingItem.id, {
        name: editForm.name.trim(),
        sku: editForm.sku.trim() || undefined,
        description: editForm.description.trim() || undefined,
        category: editForm.category.trim(),
        unit: editForm.unit.trim(),
        measurement_type: editForm.measurement_type as any,
        critical_threshold: parseFloat(editForm.critical_threshold) || 0,
        target_stock: editForm.target_stock ? parseFloat(editForm.target_stock) : null,
        is_active: editForm.is_active,
      });
      showToast('مشخصات کالا با موفقیت ویرایش شد', 'success');
      setEditingItem(null);
      loadCategories();
      loadItems();
    } catch (err: any) {
      showToast(err.message || 'خطا در ویرایش کالا', 'error');
    } finally {
      setSavingEdit(false);
    }
  }

  async function handleDeactivate(item: any) {
    if (!await confirmAction(`آیا از غیرفعال‌سازی کالای "${item.name}" اطمینان دارید؟ تمام سوابق مالی و تراکنش‌های آن حفظ خواهد شد.`)) {
      return;
    }
    try {
      await api.inventory.deactivateItem(item.id);
      showToast(`کالای "${item.name}" غیرفعال شد`, 'info');
      loadItems();
    } catch (err: any) {
      showToast(err.message || 'خطا در غیرفعال‌سازی', 'error');
    }
  }

  async function handlePermanentDelete(item: any) {
    if (!await confirmAction({
      title: 'حذف دائمی کالا',
      description: `کالای «${item.name}» از تمامی رسپی‌ها، رسیدها و لیست خرید حذف می‌شود و این عملیات قابل بازگشت نیست.`,
      confirmLabel: 'حذف دائمی',
      tone: 'danger',
      requireText: item.name,
    })) {
      return;
    }
    try {
      await api.inventory.permanentDeleteItem(item.id);
      showToast(`کالای "${item.name}" برای همیشه از انبار حذف شد`, 'success');
      loadItems();
    } catch (err: any) {
      showToast(err.message || 'خطا در حذف دائمی کالا', 'error');
    }
  }

  function formatPrice(val: any) {
    return formatNumber(val);
  }

  function formatQty(qty: any, unit: string) {
    const num = parseFloat(String(qty)) || 0;
    let unitLabel = unit;
    if (unit === 'g') unitLabel = 'گرم';
    else if (unit === 'kg') unitLabel = 'کیلوگرم';
    else if (unit === 'ml') unitLabel = 'میلی‌لیتر';
    else if (unit === 'l') unitLabel = 'لیتر';
    else if (unit === 'item') unitLabel = 'عدد';
    else if (unit === 'bottle') unitLabel = 'بطری';
    else if (unit === 'can') unitLabel = 'قوطی';
    else if (unit === 'package') unitLabel = 'بسته';

    return `${toPersianDigits(String(num))} ${unitLabel}`;
  }

  return (
    <div className="space-y-6">
      {/* Header & Controls */}
      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-5 shadow-xs space-y-4 transition-colors">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <h2 className="text-lg font-black text-slate-800 dark:text-slate-100">
              مدیریت و فهرست اقلام انبار
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
              مشاهده موجودی لحظه‌ای، بهای تمام‌شده، حد بحرانی و کاردکس گردش هر قلم کالا
            </p>
          </div>
          <button
            onClick={() => setIsCreateOpen(true)}
            className="py-2.5 px-4 bg-amber-600 hover:bg-amber-700 text-white rounded-xl text-xs font-bold transition-all shadow-xs flex items-center justify-center gap-2"
          >
            <span>➕</span>
            <span>تعریف کالای جدید</span>
          </button>
        </div>

        {/* Filter bar */}
        <div className="pt-2 border-t border-slate-100 dark:border-slate-800 flex flex-wrap items-center gap-3">
          <form onSubmit={handleSearchSubmit} className="flex-1 min-w-[200px] flex items-center gap-2">
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="جستجو بر اساس نام کالا، کد SKU یا توضیحات..."
              className="w-full text-xs p-2.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none focus:border-amber-500"
            />
            <button
              type="submit"
              className="px-4 py-2.5 bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 text-slate-700 dark:text-slate-300 rounded-xl text-xs font-bold whitespace-nowrap transition-all"
            >
              جستجو
            </button>
          </form>

          {/* Category Filter */}
          <select
            value={selectedCategory}
            onChange={(e) => setSelectedCategory(e.target.value)}
            className="text-xs p-2.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none"
          >
            <option value="">همه دسته‌بندی‌ها</option>
            {categories.map((c) => (
              <option key={c} value={c}>{c}</option>
            ))}
          </select>

          {/* Status Filter */}
          <select
            value={selectedStatus}
            onChange={(e) => setSelectedStatus(e.target.value)}
            className="text-xs p-2.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none"
          >
            <option value="">همه وضعیت‌های موجودی</option>
            <option value="NORMAL">عادی (کافی)</option>
            <option value="LOW_STOCK">زیر حد بحرانی (کمبود)</option>
            <option value="OUT_OF_STOCK">ناموجود (صفر)</option>
          </select>

          {/* Show Inactive toggle */}
          <label className="flex items-center gap-2 text-xs font-bold text-slate-600 dark:text-slate-400 cursor-pointer select-none">
            <input
              type="checkbox"
              checked={showInactive}
              onChange={(e) => setShowInactive(e.target.checked)}
              className="rounded text-amber-600 focus:ring-amber-500 w-4 h-4"
            />
            <span>نمایش غیرفعال‌ها</span>
          </label>
        </div>
      </div>

      {/* Items Table */}
      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl shadow-xs overflow-hidden transition-colors">
        {loading ? (
          <div className="flex items-center justify-center p-12">
            <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-amber-600"></div>
          </div>
        ) : items.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full text-right text-xs">
              <thead className="bg-slate-50 dark:bg-slate-800/80 border-b border-slate-200 dark:border-slate-800 text-slate-500 dark:text-slate-400 font-bold">
                <tr>
                  <th className="py-3 px-4">کد / SKU</th>
                  <th className="py-3 px-4">نام قلم کالا</th>
                  <th className="py-3 px-4">دسته‌بندی</th>
                  <th className="py-3 px-4">موجودی فعلی</th>
                  <th className="py-3 px-4">بهای میانگین (WAC)</th>
                  <th className="py-3 px-4">ارزش کل موجودی</th>
                  <th className="py-3 px-4">حد بحرانی</th>
                  <th className="py-3 px-4 text-center">وضعیت</th>
                  <th className="py-3 px-4 text-center">عملیات</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60 font-medium">
                {items.map((item) => {
                  return (
                    <tr
                      key={item.id}
                      className={`hover:bg-slate-50/70 dark:hover:bg-slate-800/40 transition-colors ${
                        !item.is_active ? 'opacity-60 bg-slate-50/30' : ''
                      }`}
                    >
                      <td className="py-3.5 px-4 font-mono text-slate-500 dark:text-slate-400">
                        {item.sku || `ITEM-${item.id}`}
                      </td>
                      <td className="py-3.5 px-4 font-bold text-slate-800 dark:text-slate-100">
                        <Link
                          href={`/inventory/items/${item.id}`}
                          className="hover:text-amber-600 dark:hover:text-amber-400 hover:underline"
                        >
                          {item.name}
                        </Link>
                        {item.description && (
                          <div className="text-[11px] text-slate-400 font-normal truncate max-w-xs">
                            {item.description}
                          </div>
                        )}
                      </td>
                      <td className="py-3.5 px-4">
                        <span className="bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 px-2 py-0.5 rounded-md text-[11px]">
                          {item.category}
                        </span>
                      </td>
                      <td className="py-3.5 px-4 font-black text-slate-900 dark:text-slate-100">
                        {formatQty(item.current_quantity, item.unit)}
                      </td>
                      <td className="py-3.5 px-4 font-bold text-slate-700 dark:text-slate-300">
                        {formatPrice(item.average_unit_cost)}{' '}
                        <span className="text-[10px] text-slate-400 font-normal">{currencyLabel()}/{item.unit}</span>
                      </td>
                      <td className="py-3.5 px-4 font-bold text-emerald-700 dark:text-emerald-400">
                        {formatPrice(item.total_inventory_value)} {currencyLabel()}
                      </td>
                      <td className="py-3.5 px-4 text-slate-500">
                        {formatQty(item.critical_threshold, item.unit)}
                      </td>
                      <td className="py-3.5 px-4 text-center">
                        {item.stock_status === 'OUT_OF_STOCK' ? (
                          <span className="bg-rose-100 dark:bg-rose-950/60 text-rose-800 dark:text-rose-300 border border-rose-200 dark:border-rose-900 px-2 py-0.5 rounded-full text-[10px] font-bold">
                            ناموجود
                          </span>
                        ) : item.stock_status === 'LOW_STOCK' ? (
                          <span className="bg-amber-100 dark:bg-amber-950/60 text-amber-800 dark:text-amber-300 border border-amber-200 dark:border-amber-900 px-2 py-0.5 rounded-full text-[10px] font-bold">
                            کمبود
                          </span>
                        ) : (
                          <span className="bg-teal-100 dark:bg-teal-950/60 text-emerald-800 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-900 px-2 py-0.5 rounded-full text-[10px] font-bold">
                            عادی
                          </span>
                        )}
                      </td>
                      <td className="py-3.5 px-4 text-center">
                        <div className="flex items-center justify-center gap-1.5">
                          <Link
                            href={`/inventory/items/${item.id}`}
                            className="p-1.5 text-blue-600 dark:text-blue-400 hover:bg-blue-50 dark:hover:bg-blue-950/50 rounded-lg text-xs font-bold"
                            title="مشاهده کاردکس و گردش کالا"
                          >
                            📊 کاردکس
                          </Link>
                          <button
                            onClick={() => openEditModal(item)}
                            className="p-1.5 text-amber-700 dark:text-amber-400 hover:bg-amber-50 dark:hover:bg-amber-950/50 rounded-lg text-xs font-bold"
                            title="ویرایش مشخصات"
                          >
                            ✏️
                          </button>
                          {item.is_active && (
                            <button
                              onClick={() => handleDeactivate(item)}
                              className="p-1.5 text-amber-600 dark:text-amber-400 hover:bg-amber-50 dark:hover:bg-amber-950/50 rounded-lg text-xs font-bold"
                              title="غیرفعال‌سازی کالا"
                            >
                              ⏸️
                            </button>
                          )}
                          <button
                            onClick={() => handlePermanentDelete(item)}
                            className="p-1.5 text-rose-600 dark:text-rose-400 hover:bg-rose-50 dark:hover:bg-rose-950/50 rounded-lg text-xs font-bold"
                            title="حذف دائمی از دیتابیس و تمام رسپی‌ها"
                          >
                            🗑️
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="text-center py-16 text-slate-400 dark:text-slate-500 space-y-3">
            <span className="text-4xl block">📦</span>
            <p className="text-sm font-bold">هیچ قلم کالایی یافت نشد</p>
            <p className="text-xs">جهت شروع می‌توانید اولین کالای انبار خود را ثبت فرمایید.</p>
          </div>
        )}
      </div>

      {/* Modal: Create Item */}
      {isCreateOpen && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-3xl max-w-xl w-full p-6 shadow-2xl space-y-4 max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between border-b border-slate-100 dark:border-slate-800 pb-3">
              <h3 className="font-extrabold text-base text-slate-800 dark:text-slate-100">
                تعریف قلم جدید در انبار
              </h3>
              <button
                onClick={() => setIsCreateOpen(false)}
                className="text-slate-400 hover:text-slate-600 text-lg font-bold"
              >
                ✕
              </button>
            </div>

            <form onSubmit={handleCreate} className="space-y-4 text-xs">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block font-bold text-slate-700 dark:text-slate-300 mb-1">
                    نام کالا *
                  </label>
                  <input
                    type="text"
                    required
                    value={createForm.name}
                    onChange={(e) => setCreateForm({ ...createForm, name: e.target.value })}
                    placeholder="مثال: دانه قهوه عربیکا، شیر پرچرب"
                    className="w-full p-2.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none focus:border-amber-500"
                  />
                </div>

                <div>
                  <label className="block font-bold text-slate-700 dark:text-slate-300 mb-1">
                    کد انبار / SKU (اختیاری)
                  </label>
                  <input
                    type="text"
                    value={createForm.sku}
                    onChange={(e) => setCreateForm({ ...createForm, sku: e.target.value })}
                    placeholder="مثال: COF-ARABICA-01"
                    className="w-full p-2.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none focus:border-amber-500 font-mono"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div>
                  <label className="block font-bold text-slate-700 dark:text-slate-300 mb-1">
                    دسته‌بندی
                  </label>
                  <input
                    type="text"
                    value={createForm.category}
                    onChange={(e) => setCreateForm({ ...createForm, category: e.target.value })}
                    placeholder="قهوه، لبنیات، نوشیدنی"
                    className="w-full p-2.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none focus:border-amber-500"
                  />
                </div>

                <div>
                  <label className="block font-bold text-slate-700 dark:text-slate-300 mb-1">
                    نوع اندازه‌گیری
                  </label>
                  <select
                    value={createForm.measurement_type}
                    onChange={(e) => {
                      const mType = e.target.value;
                      let defaultUnit = 'g';
                      if (mType === 'volume') defaultUnit = 'ml';
                      if (mType === 'count') defaultUnit = 'item';
                      setCreateForm({ ...createForm, measurement_type: mType, unit: defaultUnit });
                    }}
                    className="w-full p-2.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none"
                  >
                    <option value="weight">وزنی (Weight)</option>
                    <option value="volume">حجمی (Volume)</option>
                    <option value="count">تعدادی (Countable)</option>
                  </select>
                </div>

                <div>
                  <label className="block font-bold text-slate-700 dark:text-slate-300 mb-1">
                    واحد پایه انبار
                  </label>
                  <select
                    value={createForm.unit}
                    onChange={(e) => setCreateForm({ ...createForm, unit: e.target.value })}
                    className="w-full p-2.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none"
                  >
                    {createForm.measurement_type === 'weight' && (
                      <>
                        <option value="g">گرم (g) - استاندارد</option>
                        <option value="kg">کیلوگرم (kg)</option>
                      </>
                    )}
                    {createForm.measurement_type === 'volume' && (
                      <>
                        <option value="ml">میلی‌لیتر (ml) - استاندارد</option>
                        <option value="l">لیتر (l)</option>
                      </>
                    )}
                    {createForm.measurement_type === 'count' && (
                      <>
                        <option value="item">عدد (item)</option>
                        <option value="bottle">بطری</option>
                        <option value="can">قوطی</option>
                        <option value="package">بسته / جعبه</option>
                      </>
                    )}
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block font-bold text-slate-700 dark:text-slate-300 mb-1">
                    آستانه موجودی بحرانی (حداقل)
                  </label>
                  <input
                    type="number"
                    step="any"
                    value={createForm.critical_threshold}
                    onChange={(e) => setCreateForm({ ...createForm, critical_threshold: e.target.value })}
                    className="w-full p-2.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none"
                  />
                  <span className="text-[10px] text-slate-400">با رسیدن موجودی به این مقدار، به لیست خرید اضافه می‌شود.</span>
                </div>

                <div>
                  <label className="block font-bold text-slate-700 dark:text-slate-300 mb-1">
                    موجودی هدف انبار (اختیاری)
                  </label>
                  <input
                    type="number"
                    step="any"
                    value={createForm.target_stock}
                    onChange={(e) => setCreateForm({ ...createForm, target_stock: e.target.value })}
                    className="w-full p-2.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none"
                  />
                  <span className="text-[10px] text-slate-400">مقدار ایده‌آل موجودی برای محاسبه مقدار خرید پیشنهادی.</span>
                </div>
              </div>

              <div className="p-3 bg-amber-50/60 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-900/40 rounded-xl space-y-2">
                <div className="font-bold text-amber-900 dark:text-amber-300">
                  موجودی و قیمت اولیه (اختیاری - در صورت وجود موجودی در انبار)
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <label className="block text-slate-600 dark:text-slate-400 mb-1">
                      موجودی اولیه ({createForm.unit})
                    </label>
                    <input
                      type="number"
                      step="any"
                      value={createForm.initial_quantity}
                      onChange={(e) => setCreateForm({ ...createForm, initial_quantity: e.target.value })}
                      className="w-full p-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
                    />
                  </div>
                  <div>
                    <label className="block text-slate-600 dark:text-slate-400 mb-1">
                      بهای واحد اولیه ({currencyLabel()} به ازای هر {createForm.unit})
                    </label>
                    <input
                      type="number"
                      step="any"
                      value={createForm.initial_unit_cost}
                      onChange={(e) => setCreateForm({ ...createForm, initial_unit_cost: e.target.value })}
                      className="w-full p-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
                    />
                  </div>
                </div>
              </div>

              <div>
                <label className="block font-bold text-slate-700 dark:text-slate-300 mb-1">
                  توضیحات و مشخصات تکمیلی
                </label>
                <textarea
                  rows={2}
                  value={createForm.description}
                  onChange={(e) => setCreateForm({ ...createForm, description: e.target.value })}
                  placeholder="مشخصات فیزیکی، محل نگهداری، برند و..."
                  className="w-full p-2.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none"
                />
              </div>

              <div className="flex items-center justify-end gap-2 pt-2 border-t border-slate-100 dark:border-slate-800">
                <button
                  type="button"
                  onClick={() => setIsCreateOpen(false)}
                  className="px-4 py-2 bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 text-slate-600 dark:text-slate-300 rounded-xl font-bold"
                >
                  انصراف
                </button>
                <button
                  type="submit"
                  disabled={savingCreate}
                  className="px-5 py-2 bg-amber-600 hover:bg-amber-700 text-white rounded-xl font-bold shadow-xs flex items-center gap-1.5"
                >
                  {savingCreate ? 'در حال ثبت...' : 'ثبت قطعی کالا'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Modal: Edit Item */}
      {editingItem && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-3xl max-w-xl w-full p-6 shadow-2xl space-y-4 max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between border-b border-slate-100 dark:border-slate-800 pb-3">
              <h3 className="font-extrabold text-base text-slate-800 dark:text-slate-100">
                ویرایش مشخصات کالای «{editingItem.name}»
              </h3>
              <button
                onClick={() => setEditingItem(null)}
                className="text-slate-400 hover:text-slate-600 text-lg font-bold"
              >
                ✕
              </button>
            </div>

            <form onSubmit={handleEdit} className="space-y-4 text-xs">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block font-bold text-slate-700 dark:text-slate-300 mb-1">
                    نام کالا *
                  </label>
                  <input
                    type="text"
                    required
                    value={editForm.name}
                    onChange={(e) => setEditForm({ ...editForm, name: e.target.value })}
                    className="w-full p-2.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none"
                  />
                </div>
                <div>
                  <label className="block font-bold text-slate-700 dark:text-slate-300 mb-1">
                    کد انبار / SKU
                  </label>
                  <input
                    type="text"
                    value={editForm.sku}
                    onChange={(e) => setEditForm({ ...editForm, sku: e.target.value })}
                    className="w-full p-2.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none font-mono"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block font-bold text-slate-700 dark:text-slate-300 mb-1">
                    دسته‌بندی
                  </label>
                  <input
                    type="text"
                    value={editForm.category}
                    onChange={(e) => setEditForm({ ...editForm, category: e.target.value })}
                    className="w-full p-2.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none"
                  />
                </div>
                <div>
                  <label className="block font-bold text-slate-700 dark:text-slate-300 mb-1">
                    وضعیت فعال‌بودن کالا
                  </label>
                  <select
                    value={editForm.is_active ? 'true' : 'false'}
                    onChange={(e) => setEditForm({ ...editForm, is_active: e.target.value === 'true' })}
                    className="w-full p-2.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none"
                  >
                    <option value="true">فعال (در گردش)</option>
                    <option value="false">غیرفعال (آرشیو شده)</option>
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block font-bold text-slate-700 dark:text-slate-300 mb-1">
                    آستانه موجودی بحرانی
                  </label>
                  <input
                    type="number"
                    step="any"
                    value={editForm.critical_threshold}
                    onChange={(e) => setEditForm({ ...editForm, critical_threshold: e.target.value })}
                    className="w-full p-2.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none"
                  />
                </div>
                <div>
                  <label className="block font-bold text-slate-700 dark:text-slate-300 mb-1">
                    موجودی هدف
                  </label>
                  <input
                    type="number"
                    step="any"
                    value={editForm.target_stock}
                    onChange={(e) => setEditForm({ ...editForm, target_stock: e.target.value })}
                    className="w-full p-2.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none"
                  />
                </div>
              </div>

              <div>
                <label className="block font-bold text-slate-700 dark:text-slate-300 mb-1">
                  توضیحات
                </label>
                <textarea
                  rows={2}
                  value={editForm.description}
                  onChange={(e) => setEditForm({ ...editForm, description: e.target.value })}
                  className="w-full p-2.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none"
                />
              </div>

              <div className="flex items-center justify-end gap-2 pt-2 border-t border-slate-100 dark:border-slate-800">
                <button
                  type="button"
                  onClick={() => setEditingItem(null)}
                  className="px-4 py-2 bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 text-slate-600 dark:text-slate-300 rounded-xl font-bold"
                >
                  انصراف
                </button>
                <button
                  type="submit"
                  disabled={savingEdit}
                  className="px-5 py-2 bg-amber-600 hover:bg-amber-700 text-white rounded-xl font-bold shadow-xs flex items-center gap-1.5"
                >
                  {savingEdit ? 'در حال ذخیره...' : 'ذخیره تغییرات'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
