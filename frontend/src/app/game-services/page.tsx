'use client';

import { confirmAction } from '@/components/ui/ConfirmDialog';

import { useState, useEffect } from 'react';
import { api } from '@/lib/api';
import { GameServiceItem } from '@/types';
import { showToast } from '@/components/Toast';
import { toPersianDigits, formatPrice, useCurrencyMode, currencyLabel, toDisplay, toBase } from '@/lib/utils';
import { canAccessManagement, getStoredUser } from '@/lib/auth';

export default function GameServicesManagementPage() {
  useCurrencyMode();
  const [items, setItems] = useState<GameServiceItem[]>([]);
  const [loading, setLoading] = useState(true);

  // Form State for Add / Edit
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [editingItem, setEditingItem] = useState<GameServiceItem | null>(null);
  const [name, setName] = useState('');
  const [category, setCategory] = useState('مافیا');
  const [price, setPrice] = useState('');
  const [cafeSharePercent, setCafeSharePercent] = useState('30');
  const [description, setDescription] = useState('');
  const [isActive, setIsActive] = useState(true);
  const [submitting, setSubmitting] = useState(false);

  // Role check
  const currentUser = getStoredUser();
  const isMgmt = canAccessManagement(currentUser?.role);

  useEffect(() => {
    loadServices();
  }, []);

  async function loadServices() {
    setLoading(true);
    try {
      const data = await api.gameServices.list();
      setItems(data);
    } catch (err: any) {
      showToast(err.message || 'خطا در دریافت لیست خدمات بردگیم', 'error');
    } finally {
      setLoading(false);
    }
  }

  function handleOpenCreate() {
    setEditingItem(null);
    setName('');
    setCategory('مافیا');
    setPrice('');
    setCafeSharePercent('30');
    setDescription('');
    setIsActive(true);
    setIsModalOpen(true);
  }

  function handleOpenEdit(item: GameServiceItem) {
    setEditingItem(item);
    setName(item.name);
    setCategory(item.category);
    setPrice(String(toDisplay(item.price)));
    setCafeSharePercent(String(item.cafe_share_percent));
    setDescription(item.description || '');
    setIsActive(item.is_active);
    setIsModalOpen(true);
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!name.trim()) {
      showToast('نام خدمت الزامی است', 'error');
      return;
    }
    const numPrice = parseFloat(price);
    if (isNaN(numPrice) || numPrice < 0) {
      showToast(`لطفاً قیمت معتبر به ${currencyLabel()} وارد کنید`, 'error');
      return;
    }
    const basePrice = toBase(numPrice);
    const numShare = parseFloat(cafeSharePercent);
    if (isNaN(numShare) || numShare < 0 || numShare > 100) {
      showToast('درصد سهم کافه باید عددی بین ۰ تا ۱۰۰ باشد', 'error');
      return;
    }

    setSubmitting(true);
    try {
      if (editingItem) {
        await api.gameServices.update(editingItem.id, {
          name: name.trim(),
          category: category.trim(),
          price: basePrice,
          cafe_share_percent: numShare,
          description: description.trim() || undefined,
          is_active: isActive,
        });
        showToast(`خدمت «${name.trim()}» با موفقیت ویرایش شد`, 'success');
      } else {
        await api.gameServices.create({
          name: name.trim(),
          category: category.trim(),
          price: basePrice,
          cafe_share_percent: numShare,
          description: description.trim() || undefined,
        });
        showToast(`خدمت جدید «${name.trim()}» با موفقیت ایجاد شد`, 'success');
      }
      setIsModalOpen(false);
      await loadServices();
    } catch (err: any) {
      showToast(err.message || 'خطا در ثبت خدمت بازی', 'error');
    } finally {
      setSubmitting(false);
    }
  }

  async function handleToggleActive(item: GameServiceItem) {
    try {
      await api.gameServices.update(item.id, { is_active: !item.is_active });
      showToast(
        item.is_active
          ? `خدمت «${item.name}» غیرفعال شد`
          : `خدمت «${item.name}» فعال شد`,
        'success'
      );
      await loadServices();
    } catch (err: any) {
      showToast(err.message || 'خطا در تغییر وضعیت خدمت', 'error');
    }
  }

  async function handleToggle(item: GameServiceItem) {
    const actionText = item.is_active ? 'غیرفعال‌سازی' : 'فعال‌سازی';
    if (!await confirmAction(`آیا از ${actionText} خدمت «${item.name}» اطمینان دارید؟`)) {
      return;
    }
    try {
      await api.gameServices.update(item.id, { is_active: !item.is_active });
      showToast(
        item.is_active
          ? `خدمت «${item.name}» با موفقیت غیرفعال شد`
          : `خدمت «${item.name}» با موفقیت فعال شد`,
        'success'
      );
      await loadServices();
    } catch (err: any) {
      showToast(err.message || `خطا در ${actionText} خدمت`, 'error');
    }
  }

  async function handlePermanentDelete(item: GameServiceItem) {
    if (!await confirmAction({
      title: 'حذف دائمی خدمت',
      description: `خدمت «${item.name}» برای همیشه حذف می‌شود و این عملیات قابل بازگشت نیست.`,
      confirmLabel: 'حذف دائمی',
      tone: 'danger',
      requireText: item.name,
    })) {
      return;
    }
    try {
      await api.gameServices.permanentDelete(item.id);
      showToast(`خدمت «${item.name}» برای همیشه از سیستم حذف شد`, 'success');
      await loadServices();
    } catch (err: any) {
      showToast(err.message || 'خطا در حذف دائمی خدمت', 'error');
    }
  }

  return (
    <div className="space-y-6 animate-fadeIn">
      {/* Top Header */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 bg-white dark:bg-slate-900 p-6 rounded-2xl border border-slate-200 dark:border-slate-800 shadow-xs">
        <div>
          <h1 className="text-xl font-black text-slate-900 dark:text-slate-100 flex items-center gap-2">
            <span>🎭</span> مدیریت خدمات بردگیم، مافیا و رویدادها
          </h1>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
            تعریف، قیمت‌گذاری و تعیین سهم کافه برای ورودی‌های بازی‌های گروهی، مافیا، ایونت‌ها و آموزش‌ها
          </p>
        </div>

        {isMgmt && (
          <button
            onClick={handleOpenCreate}
            className="py-2.5 px-4 bg-amber-800 hover:bg-amber-900 text-white rounded-xl text-xs font-bold transition-all shadow-xs flex items-center gap-1.5"
          >
            <span>➕</span> تعریف خدمت جدید
          </button>
        )}
      </div>

      {/* Services Table Card */}
      <div className="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 shadow-xs overflow-hidden">
        <div className="p-4 border-b border-slate-100 dark:border-slate-800 flex justify-between items-center">
          <div className="font-extrabold text-sm text-slate-800 dark:text-slate-200">
            فهرست خدمات تعریف‌شده ({toPersianDigits(items.length)} مورد)
          </div>
          <button
            onClick={loadServices}
            className="text-xs text-slate-500 hover:text-slate-800 dark:hover:text-slate-200 flex items-center gap-1"
          >
            <span>🔄</span> بروزرسانی
          </button>
        </div>

        {loading ? (
          <div className="py-20 text-center text-slate-400 text-xs">در حال بارگذاری اطلاعات خدمات...</div>
        ) : items.length === 0 ? (
          <div className="py-16 text-center text-slate-400 text-xs">
            هنوز هیچ خدمت بردگیم یا ایونتی ثبت نشده است. با زدن دکمه «تعریف خدمت جدید» اولین مورد را اضافه کنید.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-right text-xs">
              <thead className="bg-slate-50 dark:bg-slate-800/50 text-slate-500 dark:text-slate-400 font-bold border-b border-slate-200 dark:border-slate-800">
                <tr>
                  <th className="py-3 px-4">عنوان خدمت</th>
                  <th className="py-3 px-4">دسته‌بندی</th>
                  <th className="py-3 px-4">تعرفه / قیمت ورودی</th>
                  <th className="py-3 px-4">سهم کافه (٪)</th>
                  <th className="py-3 px-4">سهم گرداننده/برگزارکننده</th>
                  <th className="py-3 px-4">توضیحات</th>
                  <th className="py-3 px-4">وضعیت</th>
                  <th className="py-3 px-4 text-center">عملیات</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {items.map((item) => {
                  const cafeCut = Math.round((item.price * item.cafe_share_percent) / 100);
                  const organizerCut = Math.round(item.price - cafeCut);

                  return (
                    <tr
                      key={item.id}
                      className={`hover:bg-slate-50/80 dark:hover:bg-slate-800/40 transition-colors ${
                        !item.is_active ? 'opacity-60 bg-slate-50/40' : ''
                      }`}
                    >
                      <td className="py-3.5 px-4 font-black text-slate-900 dark:text-slate-100">
                        {item.name}
                      </td>
                      <td className="py-3.5 px-4">
                        <span className="px-2 py-0.5 rounded-full bg-indigo-100 dark:bg-indigo-950 text-purple-900 dark:text-purple-300 font-bold text-[10px]">
                          {item.category}
                        </span>
                      </td>
                      <td className="py-3.5 px-4 font-mono font-bold text-amber-900 dark:text-amber-400">
                        {formatPrice(item.price)}
                      </td>
                      <td className="py-3.5 px-4">
                        <span className="font-mono font-bold text-emerald-800 dark:text-emerald-400">
                          {toPersianDigits(item.cafe_share_percent)}٪
                        </span>
                        <div className="text-[10px] text-slate-400">({formatPrice(cafeCut)})</div>
                      </td>
                      <td className="py-3.5 px-4">
                        <span className="font-mono font-bold text-blue-800 dark:text-blue-400">
                          {toPersianDigits(100 - item.cafe_share_percent)}٪
                        </span>
                        <div className="text-[10px] text-slate-400">({formatPrice(organizerCut)})</div>
                      </td>
                      <td className="py-3.5 px-4 text-slate-500 max-w-xs truncate">
                        {item.description || '—'}
                      </td>
                      <td className="py-3.5 px-4">
                        <button
                          type="button"
                          onClick={() => handleToggleActive(item)}
                          className={`px-2 py-0.5 rounded-full text-[10px] font-bold border transition-all ${
                            item.is_active
                              ? 'bg-teal-50 text-emerald-800 border-emerald-300 hover:bg-teal-100'
                              : 'bg-slate-100 text-slate-600 border-slate-300 hover:bg-slate-200'
                          }`}
                        >
                          {item.is_active ? 'فعال' : 'غیرفعال'}
                        </button>
                      </td>
                      <td className="py-3.5 px-4 text-center">
                        <div className="flex items-center justify-center gap-1.5">
                          <button
                            type="button"
                            onClick={() => handleOpenEdit(item)}
                            className="p-1.5 text-slate-500 hover:text-slate-800 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 rounded-lg"
                            title="ویرایش خدمت"
                          >
                            ✏️
                          </button>
                          <button
                            type="button"
                            onClick={() => handleToggle(item)}
                            className={`p-1.5 rounded-lg text-xs font-bold transition-all ${
                              item.is_active
                                ? 'text-amber-600 hover:text-amber-800 hover:bg-amber-50 dark:hover:bg-amber-950/40'
                                : 'text-emerald-600 hover:text-emerald-800 hover:bg-teal-50 dark:hover:bg-teal-950/40'
                            }`}
                            title={item.is_active ? 'غیرفعال‌سازی این خدمت' : 'فعال‌سازی مجدد این خدمت'}
                          >
                            {item.is_active ? '⏸️' : '▶️'}
                          </button>
                          <button
                            type="button"
                            onClick={() => handlePermanentDelete(item)}
                            className="p-1.5 text-rose-600 hover:text-rose-800 hover:bg-rose-50 dark:hover:bg-rose-950/40 rounded-lg text-xs font-bold"
                            title="حذف کامل و دائمی از دیتابیس"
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
        )}
      </div>

      {/* Add / Edit Modal */}
      {isModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-fadeIn">
          <div className="bg-white dark:bg-slate-900 rounded-2xl shadow-2xl max-w-md w-full p-6 border border-slate-100 dark:border-slate-800">
            <div className="flex items-center justify-between pb-3 border-b border-slate-100 dark:border-slate-800 mb-4">
              <h2 className="font-extrabold text-base text-slate-900 dark:text-slate-100 flex items-center gap-2">
                <span>{editingItem ? '✏️' : '➕'}</span>
                {editingItem ? `ویرایش خدمت: ${editingItem.name}` : 'تعریف خدمت بردگیم / مافیا / ایونت جدید'}
              </h2>
              <button
                type="button"
                onClick={() => setIsModalOpen(false)}
                className="p-1 text-slate-400 hover:text-slate-700 dark:hover:text-slate-200"
              >
                ✕
              </button>
            </div>

            <form onSubmit={handleSubmit} className="space-y-4 text-xs">
              <div>
                <label className="block font-bold text-slate-700 dark:text-slate-300 mb-1">
                  نام و عنوان خدمت: <span className="text-rose-500">*</span>
                </label>
                <input
                  type="text"
                  required
                  placeholder="مثلاً: ورودی سناریو مافیا پدرخوانده، ورودی تورنمنت کاتان..."
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  className="w-full px-3 py-2 bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-xl"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-bold text-slate-700 dark:text-slate-300 mb-1">
                    دسته‌بندی:
                  </label>
                  <select
                    value={category}
                    onChange={(e) => setCategory(e.target.value)}
                    className="w-full px-3 py-2 bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-xl font-medium"
                  >
                    <option value="مافیا">مافیا</option>
                    <option value="رویداد و ایونت">رویداد و ایونت</option>
                    <option value="تورنمنت">تورنمنت</option>
                    <option value="آموزش">آموزش بردگیم</option>
                    <option value="ویژه">ویژه</option>
                  </select>
                </div>

                <div>
                  <label className="block font-bold text-slate-700 dark:text-slate-300 mb-1">
                    قیمت ورودی ({currencyLabel()}): <span className="text-rose-500">*</span>
                  </label>
                  <input
                    type="number"
                    min="0"
                    step="5000"
                    required
                    placeholder="مثلاً: 85000"
                    value={price}
                    onChange={(e) => setPrice(e.target.value)}
                    className="w-full px-3 py-2 bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-xl font-mono"
                  />
                </div>
              </div>

              <div>
                <label className="block font-bold text-slate-700 dark:text-slate-300 mb-1">
                  درصد سهم کافه از این خدمت (۰ تا ۱۰۰٪):
                </label>
                <div className="flex items-center gap-2">
                  <input
                    type="number"
                    min="0"
                    max="100"
                    step="1"
                    required
                    value={cafeSharePercent}
                    onChange={(e) => setCafeSharePercent(e.target.value)}
                    className="w-full px-3 py-2 bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-xl font-mono text-left"
                  />
                  <span className="font-bold text-slate-500">٪</span>
                </div>
                {price && !isNaN(parseFloat(price)) && !isNaN(parseFloat(cafeSharePercent)) && (
                  <div className="text-[11px] text-slate-500 mt-1 flex justify-between bg-slate-50 dark:bg-slate-800 p-2 rounded-lg">
                    <span>
                      سهم کافه: <strong>{formatPrice(Math.round((toBase(parseFloat(price)) * parseFloat(cafeSharePercent)) / 100))}</strong>
                    </span>
                    <span>
                      سهم برگزارکننده: <strong>{formatPrice(Math.round(toBase(parseFloat(price)) - (toBase(parseFloat(price)) * parseFloat(cafeSharePercent)) / 100))}</strong>
                    </span>
                  </div>
                )}
              </div>

              <div>
                <label className="block font-bold text-slate-700 dark:text-slate-300 mb-1">
                  توضیحات (اختیاری):
                </label>
                <textarea
                  rows={2}
                  placeholder="توضیحات شرایط ورودی، گاد یا گیم مستر..."
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  className="w-full px-3 py-2 bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-xl"
                />
              </div>

              {editingItem && (
                <div className="flex items-center gap-2 pt-1">
                  <label className="flex items-center gap-2 cursor-pointer select-none font-bold text-slate-700 dark:text-slate-300">
                    <input
                      type="checkbox"
                      checked={isActive}
                      onChange={(e) => setIsActive(e.target.checked)}
                      className="w-4 h-4 rounded text-amber-800 focus:ring-amber-500 border-slate-300"
                    />
                    <span>این خدمت فعال و قابل استفاده روی میزها باشد</span>
                  </label>
                </div>
              )}

              <div className="flex gap-2 pt-3 border-t border-slate-100 dark:border-slate-800">
                <button
                  type="button"
                  onClick={() => setIsModalOpen(false)}
                  className="flex-1 py-2 text-slate-600 dark:text-slate-300 bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 rounded-xl font-bold"
                >
                  انصراف
                </button>
                <button
                  type="submit"
                  disabled={submitting}
                  className="flex-1 py-2 text-white bg-amber-800 hover:bg-amber-900 rounded-xl font-bold transition-all shadow-xs disabled:opacity-50"
                >
                  {submitting ? 'در حال ثبت...' : editingItem ? 'ذخیره تغییرات' : 'ایجاد خدمت'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
