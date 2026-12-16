'use client';

import { confirmAction } from '@/components/ui/ConfirmDialog';

import { useState, useEffect } from 'react';
import { api } from '@/lib/api';
import { toPersianDigits, useCurrencyMode, currencyLabel, formatNumber } from '@/lib/utils';
import { showToast } from '@/components/Toast';

export default function RecipesPage() {
  useCurrencyMode();
  const [recipes, setRecipes] = useState<any[]>([]);
  const [products, setProducts] = useState<any[]>([]);
  const [inventoryItems, setInventoryItems] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  // Editor Modal
  const [isEditorOpen, setIsEditorOpen] = useState(false);
  const [selectedProductId, setSelectedProductId] = useState<string>('');
  const [recipeName, setRecipeName] = useState('');
  const [yieldServings, setYieldServings] = useState('1');
  const [prepNotes, setPrepNotes] = useState('');
  const [ingredients, setIngredients] = useState<any[]>([
    { item_id: '', quantity: '', unit: 'g', waste_factor: '0', notes: '' },
  ]);
  const [savingRecipe, setSavingRecipe] = useState(false);

  useEffect(() => {
    loadData();
  }, []);

  async function loadData() {
    setLoading(true);
    try {
      const [recData, prodData, itemData] = await Promise.all([
        api.inventory.getRecipes(true),
        api.products.list(),
        api.inventory.getItems({ is_active: true, limit: 200 }),
      ]);
      setRecipes(recData);
      setProducts(prodData);
      setInventoryItems(itemData);
    } catch (err: any) {
      showToast(err.message || 'خطا در بارگذاری اطلاعات رسپی‌ها', 'error');
    } finally {
      setLoading(false);
    }
  }

  function openCreateForProduct(prod?: any) {
    if (prod) {
      setSelectedProductId(String(prod.id));
      setRecipeName(prod.persian_name || prod.name);
    } else {
      setSelectedProductId('');
      setRecipeName('');
    }
    setYieldServings('1');
    setPrepNotes('');
    setIngredients([{ item_id: '', quantity: '', unit: 'g', waste_factor: '0', notes: '' }]);
    setIsEditorOpen(true);
  }

  function openEditRecipe(recipe: any) {
    setSelectedProductId(String(recipe.product_id));
    setRecipeName(recipe.name || '');
    setYieldServings(String(recipe.yield_servings || 1));
    setPrepNotes(recipe.preparation_notes || '');
    setIngredients(
      recipe.ingredients.map((ing: any) => ({
        item_id: String(ing.item_id),
        quantity: String(ing.quantity),
        unit: ing.unit,
        waste_factor: String(ing.waste_factor || 0),
        notes: ing.notes || '',
      }))
    );
    setIsEditorOpen(true);
  }

  function addIngredientRow() {
    setIngredients([
      ...ingredients,
      { item_id: '', quantity: '', unit: 'g', waste_factor: '0', notes: '' },
    ]);
  }

  function removeIngredientRow(idx: number) {
    if (ingredients.length === 1) return;
    setIngredients(ingredients.filter((_, i) => i !== idx));
  }

  function updateIngredient(idx: number, field: string, val: any) {
    const updated = [...ingredients];
    updated[idx][field] = val;

    if (field === 'item_id') {
      const selectedItem = inventoryItems.find((it) => it.id === Number(val));
      if (selectedItem) {
        updated[idx].unit = selectedItem.unit;
      }
    }

    setIngredients(updated);
  }

  // Live Cost & Margin preview in modal
  const selectedProductObj = products.find((p) => p.id === Number(selectedProductId));
  const sellingPrice = selectedProductObj ? parseFloat(selectedProductObj.price) || 0 : 0;
  const servingsNum = Math.max(1, parseInt(yieldServings) || 1);

  let calculatedRecipeCost = 0;
  let hasMissingCost = false;

  ingredients.forEach((ing) => {
    const item = inventoryItems.find((it) => it.id === Number(ing.item_id));
    const qty = parseFloat(ing.quantity) || 0;
    const waste = parseFloat(ing.waste_factor) || 0;
    const effectiveQty = qty * (1 + waste / 100);

    if (item) {
      const costPerUnit = parseFloat(item.average_unit_cost) || 0;
      if (costPerUnit <= 0) hasMissingCost = true;
      calculatedRecipeCost += effectiveQty * costPerUnit;
    }
  });

  const costPerServing = Math.round(calculatedRecipeCost / servingsNum);
  const estimatedGrossProfit = sellingPrice - costPerServing;
  const estimatedGrossMarginPct =
    sellingPrice > 0 ? ((estimatedGrossProfit / sellingPrice) * 100).toFixed(1) : '0';

  async function handleSaveRecipe(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedProductId) {
      showToast('لطفاً کالای منوی کافه را انتخاب فرمایید', 'error');
      return;
    }

    for (let i = 0; i < ingredients.length; i++) {
      const ing = ingredients[i];
      if (!ing.item_id) {
        showToast(`لطفاً ماده اولیه ردیف ${i + 1} را انتخاب فرمایید`, 'error');
        return;
      }
      if (!ing.quantity || parseFloat(ing.quantity) <= 0) {
        showToast(`مقدار ماده اولیه ردیف ${i + 1} نامعتبر است`, 'error');
        return;
      }
    }

    setSavingRecipe(true);
    try {
      await api.inventory.saveRecipe(Number(selectedProductId), {
        product_id: Number(selectedProductId),
        name: recipeName.trim() || undefined,
        yield_servings: servingsNum,
        preparation_notes: prepNotes.trim() || undefined,
        ingredients: ingredients.map((ing) => ({
          item_id: Number(ing.item_id),
          quantity: parseFloat(ing.quantity),
          unit: ing.unit.trim(),
          waste_factor: parseFloat(ing.waste_factor) || 0,
          notes: ing.notes.trim() || undefined,
        })),
      });

      showToast('رسپی با موفقیت ذخیره شد', 'success');
      setIsEditorOpen(false);
      loadData();
    } catch (err: any) {
      showToast(err.message || 'خطا در ذخیره رسپی', 'error');
    } finally {
      setSavingRecipe(false);
    }
  }

  async function handleDeleteRecipe(recipe: any) {
    if (!await confirmAction(`آیا از غیرفعال‌سازی رسپی کالای "${recipe.product_persian_name || recipe.name}" اطمینان دارید؟`)) {
      return;
    }
    try {
      await api.inventory.deleteRecipe(recipe.product_id);
      showToast('رسپی غیرفعال شد', 'info');
      loadData();
    } catch (err: any) {
      showToast(err.message || 'خطا در غیرفعال‌سازی رسپی', 'error');
    }
  }

  function formatPrice(val: any) {
    return formatNumber(val);
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-5 shadow-xs flex flex-col sm:flex-row sm:items-center justify-between gap-4 transition-colors">
        <div>
          <h2 className="text-lg font-black text-slate-800 dark:text-slate-100">
            فرمولاسیون (رسپی) و آنالیز بهای تمام‌شده منو
          </h2>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
            تعیین مواد اولیه مصرفی هر آیتم کافه، محاسبه خودکار هزینه تمام‌شده مواد و حاشیه سود ناخالص
          </p>
        </div>
        <button
          onClick={() => openCreateForProduct()}
          className="py-2.5 px-4 bg-amber-600 hover:bg-amber-700 text-white rounded-xl text-xs font-bold transition-all shadow-xs flex items-center justify-center gap-2"
        >
          <span>➕</span>
          <span>تعریف / ویرایش رسپی جدید</span>
        </button>
      </div>

      {/* Info notice about overhead costs */}
      <div className="p-4 bg-amber-50/60 dark:bg-amber-950/20 border border-amber-200 dark:border-amber-900/40 rounded-2xl text-xs text-amber-900 dark:text-amber-200 flex items-start gap-2.5">
        <span className="text-base shrink-0">💡</span>
        <div className="space-y-1">
          <span className="font-bold">نکته مهم حسابداری صنعتی:</span>
          <p className="text-amber-800/90 dark:text-amber-300/80 leading-relaxed">
            بهای محاسبه‌شده در این بخش، صرفاً برآورد «هزینه مواد اولیه» (Ingredient Cost) بر اساس میانگین قیمت خرید انبار است و هزینه‌های سربار، اجاره، پرسنل، استهلاک و مالیات در آن لحاظ نشده است. قیمت فروش منو به صورت خودکار تغییر نمی‌یابد تا کنترل نهایی قیمت‌گذاری در اختیار مدیریت باشد.
          </p>
        </div>
      </div>

      {/* Recipes Cards Grid */}
      {loading ? (
        <div className="flex items-center justify-center p-12">
          <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-amber-600"></div>
        </div>
      ) : recipes.length > 0 ? (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
          {recipes.map((r) => {
            const marginPct = parseFloat(r.estimated_gross_margin_percent) || 0;
            const isGoodMargin = marginPct >= 60;

            return (
              <div
                key={r.id}
                className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-3xl p-5 shadow-xs space-y-4 hover:border-amber-400 transition-all flex flex-col justify-between"
              >
                <div className="space-y-3">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <h3 className="font-extrabold text-base text-slate-800 dark:text-slate-100">
                        {r.product_persian_name || r.name}
                      </h3>
                      <div className="text-[11px] text-slate-400 mt-0.5">
                        نسخه رسپی: v{r.version} | بازده: {toPersianDigits(r.yield_servings)} سِرو
                      </div>
                    </div>
                    <div className="text-left">
                      <span className="text-xs font-black text-slate-900 dark:text-slate-100">
                        {formatPrice(r.selling_price)}
                      </span>
                      <span className="text-[10px] text-slate-400 block">قیمت فروش منو</span>
                    </div>
                  </div>

                  {/* Financial Breakdown Badge */}
                  <div className="p-3 bg-slate-50 dark:bg-slate-800/80 rounded-2xl border border-slate-100 dark:border-slate-800 space-y-2">
                    <div className="flex justify-between items-center text-xs">
                      <span className="text-slate-500">هزینه مواد اولیه:</span>
                      <span className="font-bold text-slate-800 dark:text-slate-200">
                        {formatPrice(r.estimated_cost)} {currencyLabel()}
                      </span>
                    </div>
                    <div className="flex justify-between items-center text-xs">
                      <span className="text-slate-500">سود ناخالص برآوردی:</span>
                      <span className="font-bold text-emerald-700 dark:text-emerald-400">
                        {formatPrice(r.estimated_gross_profit)} {currencyLabel()}
                      </span>
                    </div>
                    <div className="flex justify-between items-center text-xs pt-1.5 border-t border-slate-200 dark:border-slate-700">
                      <span className="font-bold text-slate-700 dark:text-slate-300">حاشیه سود ناخالص:</span>
                      <span
                        className={`font-black px-2 py-0.5 rounded-md text-[11px] ${
                          isGoodMargin
                            ? 'bg-teal-100 text-emerald-800 dark:bg-teal-950/60 dark:text-emerald-300'
                            : 'bg-amber-100 text-amber-800 dark:bg-amber-950/60 dark:text-amber-300'
                        }`}
                      >
                        {toPersianDigits(String(r.estimated_gross_margin_percent))}%
                      </span>
                    </div>
                  </div>

                  {/* Incomplete cost warning */}
                  {r.has_incomplete_cost && (
                    <div className="p-2 bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-800 rounded-xl text-[11px] text-amber-800 dark:text-amber-300 font-bold flex items-center gap-1.5">
                      <span>⚠️</span>
                      <span>برخی مواد اولیه فاقد بهای خرید معتبر در انبار هستند.</span>
                    </div>
                  )}

                  {/* Ingredients List */}
                  <div className="space-y-1.5">
                    <div className="text-[11px] font-bold text-slate-400">مواد تشکیل‌دهنده ({r.ingredients.length} قلم):</div>
                    <div className="space-y-1 max-h-36 overflow-y-auto pr-1">
                      {r.ingredients.map((ing: any) => (
                        <div
                          key={ing.id}
                          className="flex items-center justify-between text-xs py-1 px-2 rounded-lg bg-slate-50/50 dark:bg-slate-800/40"
                        >
                          <span className="text-slate-700 dark:text-slate-300">
                            {ing.item_name}
                          </span>
                          <span className="font-mono text-slate-500">
                            {toPersianDigits(String(ing.quantity))} {ing.unit}
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>

                {/* Actions */}
                <div className="pt-3 border-t border-slate-100 dark:border-slate-800 flex items-center justify-between gap-2">
                  <button
                    onClick={() => openEditRecipe(r)}
                    className="flex-1 py-2 bg-amber-50 dark:bg-amber-950/40 hover:bg-amber-100 text-amber-800 dark:text-amber-300 rounded-xl text-xs font-bold transition-all text-center"
                  >
                    ✏️ ویرایش فرمولاسیون
                  </button>
                  <button
                    onClick={() => handleDeleteRecipe(r)}
                    className="p-2 text-rose-600 hover:bg-rose-50 dark:hover:bg-rose-950/40 rounded-xl text-xs font-bold transition-all"
                    title="حذف / غیرفعال‌سازی"
                  >
                    🗑️
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      ) : (
        <div className="text-center py-16 text-slate-400 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl space-y-2">
          <span className="text-4xl block">📖</span>
          <p className="text-sm font-bold">هنوز هیچ رسپی برای اقلام منو تعریف نشده است.</p>
          <p className="text-xs">می‌توانید برای نوشیدنی‌ها و غذاهای منو فرمولاسیون تعریف فرمایید.</p>
        </div>
      )}

      {/* Editor Modal */}
      {isEditorOpen && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-3xl max-w-3xl w-full p-6 shadow-2xl space-y-4 max-h-[92vh] overflow-y-auto">
            <div className="flex items-center justify-between border-b border-slate-100 dark:border-slate-800 pb-3">
              <div>
                <h3 className="font-extrabold text-base text-slate-800 dark:text-slate-100">
                  فرمولاسیون و رسپی کالای کافه
                </h3>
                <p className="text-xs text-slate-400">
                  محاسبه زنده بهای تمام‌شده بر مبنای آخرین میانگین قیمت خرید انبار
                </p>
              </div>
              <button
                onClick={() => setIsEditorOpen(false)}
                className="text-slate-400 hover:text-slate-600 text-lg font-bold"
              >
                ✕
              </button>
            </div>

            <form onSubmit={handleSaveRecipe} className="space-y-4 text-xs">
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 p-4 bg-slate-50 dark:bg-slate-800/60 rounded-2xl border border-slate-200 dark:border-slate-700">
                <div>
                  <label className="block font-bold text-slate-700 dark:text-slate-300 mb-1">
                    کالای منوی کافه *
                  </label>
                  <select
                    required
                    value={selectedProductId}
                    onChange={(e) => {
                      setSelectedProductId(e.target.value);
                      const prod = products.find((p) => p.id === Number(e.target.value));
                      if (prod) setRecipeName(prod.persian_name || prod.name);
                    }}
                    className="w-full p-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 focus:outline-none"
                  >
                    <option value="">-- انتخاب کالای منو --</option>
                    {products.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.persian_name || p.name} ({formatPrice(p.price)} {currencyLabel()})
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="block font-bold text-slate-700 dark:text-slate-300 mb-1">
                    نام عنوان رسپی
                  </label>
                  <input
                    type="text"
                    value={recipeName}
                    onChange={(e) => setRecipeName(e.target.value)}
                    placeholder="مثال: لاته استاندارد، چای دمی"
                    className="w-full p-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
                  />
                </div>

                <div>
                  <label className="block font-bold text-slate-700 dark:text-slate-300 mb-1">
                    تعداد سِرو بازدهی (Servings)
                  </label>
                  <input
                    type="number"
                    min="1"
                    required
                    value={yieldServings}
                    onChange={(e) => setYieldServings(e.target.value)}
                    className="w-full p-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100"
                  />
                  <span className="text-[10px] text-slate-400">برای یک فنجان یا یک سهم، عدد ۱ است.</span>
                </div>
              </div>

              {/* Ingredients Rows */}
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <h4 className="font-extrabold text-sm text-slate-800 dark:text-slate-200">
                    مواد اولیه مصرفی
                  </h4>
                  <button
                    type="button"
                    onClick={addIngredientRow}
                    className="px-3 py-1.5 bg-amber-100 dark:bg-amber-950/60 text-amber-800 dark:text-amber-300 hover:bg-amber-200 rounded-xl font-bold flex items-center gap-1"
                  >
                    <span>➕</span> افزودن ماده اولیه
                  </button>
                </div>

                <div className="space-y-2">
                  {ingredients.map((ing, idx) => {
                    const matchedItem = inventoryItems.find((it) => it.id === Number(ing.item_id));
                    const itemWac = matchedItem ? parseFloat(matchedItem.average_unit_cost) || 0 : 0;
                    const lineQty = parseFloat(ing.quantity) || 0;
                    const lineWaste = parseFloat(ing.waste_factor) || 0;
                    const effectiveQty = lineQty * (1 + lineWaste / 100);
                    const lineTotalCost = Math.round(effectiveQty * itemWac);

                    return (
                      <div
                        key={idx}
                        className="p-3 bg-white dark:bg-slate-800/80 border border-slate-200 dark:border-slate-700 rounded-2xl grid grid-cols-1 sm:grid-cols-12 gap-2 items-center"
                      >
                        <div className="sm:col-span-4">
                          <label className="block text-[10px] text-slate-400 mb-0.5">ماده اولیه *</label>
                          <select
                            required
                            value={ing.item_id}
                            onChange={(e) => updateIngredient(idx, 'item_id', e.target.value)}
                            className="w-full p-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100"
                          >
                            <option value="">-- انتخاب قلم انبار --</option>
                            {inventoryItems.map((it) => (
                              <option key={it.id} value={it.id}>
                                {it.name} ({it.unit}) - {formatPrice(it.average_unit_cost)} {currencyLabel()}/{it.unit}
                              </option>
                            ))}
                          </select>
                        </div>

                        <div className="sm:col-span-2">
                          <label className="block text-[10px] text-slate-400 mb-0.5">مقدار مصرف *</label>
                          <input
                            type="number"
                            step="any"
                            required
                            placeholder="مثال: 18 یا 0.25"
                            value={ing.quantity}
                            onChange={(e) => updateIngredient(idx, 'quantity', e.target.value)}
                            className="w-full p-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100"
                          />
                        </div>

                        <div className="sm:col-span-2">
                          <label className="block text-[10px] text-slate-400 mb-0.5">واحد پایه</label>
                          <input
                            type="text"
                            disabled
                            value={ing.unit}
                            className="w-full p-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-100 dark:bg-slate-800/50 text-slate-500 font-mono text-center"
                          />
                        </div>

                        <div className="sm:col-span-2">
                          <label className="block text-[10px] text-slate-400 mb-0.5">ضریب افت / پرت (%)</label>
                          <input
                            type="number"
                            step="any"
                            value={ing.waste_factor}
                            onChange={(e) => updateIngredient(idx, 'waste_factor', e.target.value)}
                            className="w-full p-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-900 dark:text-slate-100 text-center"
                          />
                        </div>

                        <div className="sm:col-span-2 flex items-center justify-between gap-1 pt-3 sm:pt-0">
                          <div className="text-right">
                            <span className="text-[10px] text-slate-400 block">هزینه:</span>
                            <span className="font-bold text-slate-800 dark:text-slate-200 text-xs">
                              {formatPrice(lineTotalCost)}
                            </span>
                          </div>
                          {ingredients.length > 1 && (
                            <button
                              type="button"
                              onClick={() => removeIngredientRow(idx)}
                              className="text-rose-600 hover:text-rose-800 text-sm font-bold p-1"
                              title="حذف این ردیف"
                            >
                              ✕
                            </button>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>

              {/* Live Cost & Margin Analysis Card */}
              <div className="p-4 bg-slate-50 dark:bg-slate-800/80 border border-slate-200 dark:border-slate-700 rounded-2xl space-y-2">
                <div className="font-extrabold text-xs text-slate-800 dark:text-slate-200 flex items-center justify-between">
                  <span>آنالیز زنده بهای تمام‌شده و سود ناخالص:</span>
                  {hasMissingCost && (
                    <span className="text-amber-600 font-bold text-[11px]">
                      ⚠️ برخی اقلام بدون قیمت انبار هستند
                    </span>
                  )}
                </div>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-1 text-center">
                  <div className="p-2 bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800">
                    <span className="text-[10px] text-slate-400 block">قیمت فروش منو</span>
                    <span className="text-xs font-black text-slate-900 dark:text-slate-100">
                      {formatPrice(sellingPrice)} {currencyLabel()}
                    </span>
                  </div>
                  <div className="p-2 bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800">
                    <span className="text-[10px] text-slate-400 block">هزینه مواد اولیه هر سِرو</span>
                    <span className="text-xs font-black text-amber-700 dark:text-amber-400">
                      {formatPrice(costPerServing)} {currencyLabel()}
                    </span>
                  </div>
                  <div className="p-2 bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800">
                    <span className="text-[10px] text-slate-400 block">سود ناخالص هر سِرو</span>
                    <span className="text-xs font-black text-emerald-700 dark:text-emerald-400">
                      {formatPrice(estimatedGrossProfit)} {currencyLabel()}
                    </span>
                  </div>
                  <div className="p-2 bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800">
                    <span className="text-[10px] text-slate-400 block">درصد حاشیه سود ناخالص</span>
                    <span className="text-xs font-black text-blue-700 dark:text-blue-400">
                      {toPersianDigits(estimatedGrossMarginPct)}%
                    </span>
                  </div>
                </div>
              </div>

              <div className="flex items-center justify-end gap-2 pt-2 border-t border-slate-100 dark:border-slate-800">
                <button
                  type="button"
                  onClick={() => setIsEditorOpen(false)}
                  className="px-4 py-2 bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 text-slate-700 dark:text-slate-300 rounded-xl font-bold"
                >
                  انصراف
                </button>
                <button
                  type="submit"
                  disabled={savingRecipe}
                  className="px-6 py-2.5 bg-amber-600 hover:bg-amber-700 text-white rounded-xl font-bold shadow-xs flex items-center gap-1.5"
                >
                  {savingRecipe ? 'در حال ذخیره...' : '✓ ذخیره قطعی فرمولاسیون'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
