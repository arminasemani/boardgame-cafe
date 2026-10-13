'use client';

import { useState, useEffect } from 'react';
import Link from 'next/link';
import { api } from '@/lib/api';
import { MembershipLevel } from '@/types';
import { toPersianDigits, formatPrice } from '@/lib/utils';
import { showToast } from '@/components/Toast';
import { canAccessManagement, getStoredUser } from '@/lib/auth';

export default function SettingsPage() {
  const [levels, setLevels] = useState<MembershipLevel[]>([]);
  const [loading, setLoading] = useState(true);
  const [savingId, setSavingId] = useState<number | null>(null);

  // Global Cafe Hourly Rate and Rounding Settings
  const [hourlyRate, setHourlyRate] = useState<number>(80000);
  const [roundingMinutes, setRoundingMinutes] = useState<number>(30);
  const [maxBillableHours, setMaxBillableHours] = useState<number | "">("");
  const [savingSettings, setSavingSettings] = useState(false);
  const [cafeName, setCafeName] = useState<string>('کافه بردگیم');
  const [savingCafeName, setSavingCafeName] = useState(false);

  // Boardgame Team Share Rates
  const [cafeShareRate, setCafeShareRate] = useState<number>(0.15);
  const [gameShareRate, setGameShareRate] = useState<number>(0.80);

  const currentUser = getStoredUser();
  const isMgmt = canAccessManagement(currentUser?.role);

  useEffect(() => {
    loadData();
  }, []);

  async function loadData() {
    setLoading(true);
    try {
      const [lvlsData, settingsData] = await Promise.all([
        api.customers.getMembershipLevels(),
        api.settings.get(),
      ]);
      setLevels(lvlsData);
      if (settingsData) {
        if (settingsData.cafe_name) {
          setCafeName(settingsData.cafe_name);
          try {
            localStorage.setItem('cafe_name', settingsData.cafe_name);
          } catch (_) {}
        }
        setHourlyRate(settingsData.game_service_hourly_price_per_person || settingsData.hourly_rate_per_person || 80000);
        setRoundingMinutes(settingsData.billing_interval_minutes || settingsData.rounding_minutes || 30);
        if (settingsData.max_billable_hours_per_person) {
          setMaxBillableHours(settingsData.max_billable_hours_per_person);
        } else if (settingsData.max_game_service_hours) {
          setMaxBillableHours(settingsData.max_game_service_hours);
        } else {
          setMaxBillableHours("");
        }
        if (settingsData.boardgame_team_cafe_share_rate !== undefined) {
          setCafeShareRate(settingsData.boardgame_team_cafe_share_rate);
        }
        if (settingsData.boardgame_team_game_share_rate !== undefined) {
          setGameShareRate(settingsData.boardgame_team_game_share_rate);
        }
      }
    } catch {
      // Ignored
    } finally {
      setLoading(false);
    }
  }

  async function handleSaveCafeName(e: React.FormEvent) {
    e.preventDefault();
    if (!cafeName.trim()) {
      showToast('لطفاً نام کافه را وارد کنید', 'error');
      return;
    }
    setSavingCafeName(true);
    try {
      await api.settings.update({
        cafe_name: cafeName.trim(),
      });
      try {
        localStorage.setItem('cafe_name', cafeName.trim());
        window.dispatchEvent(new Event('cafe_name_updated'));
      } catch (_) {}
      showToast('نام تجاری کافه با موفقیت ذخیره و در فاکتورها، هدر و تب مرورگر اعمال شد', 'success');
    } catch (err: any) {
      showToast(err.message || 'خطا در ذخیره نام کافه', 'error');
    } finally {
      setSavingCafeName(false);
    }
  }

  async function handleSaveCafeSettings(e: React.FormEvent) {
    e.preventDefault();
    setSavingSettings(true);
    try {
      await api.settings.update({
        game_service_hourly_price_per_person: Number(hourlyRate),
        billing_interval_minutes: Number(roundingMinutes),
        hourly_rate_per_person: Number(hourlyRate),
        rounding_minutes: Number(roundingMinutes),
        boardgame_team_cafe_share_rate: Number(cafeShareRate),
        boardgame_team_game_share_rate: Number(gameShareRate),
        cafe_name: cafeName.trim() || 'کافه بردگیم',
        max_billable_hours_per_person: maxBillableHours !== "" && Number(maxBillableHours) > 0 ? Number(maxBillableHours) : 0,
      });
      showToast('تنظیمات مالی و ضرایب سهم تیم بردگیم با موفقیت ذخیره شد', 'success');
    } catch (err: any) {
      showToast(err.message || 'خطا در ذخیره تنظیمات مالی', 'error');
    } finally {
      setSavingSettings(false);
    }
  }

  function handleFieldChange(id: number, field: keyof MembershipLevel, value: any) {
    setLevels((prev) =>
      prev.map((lvl) => (lvl.id === id ? { ...lvl, [field]: value } : lvl))
    );
  }

  async function handleSaveLevel(level: MembershipLevel) {
    setSavingId(level.id);
    try {
      await api.customers.updateMembershipLevel(level.id, {
        persian_name: level.persian_name,
        min_points: Number(level.min_points),
        discount_percent: Number(level.discount_percent),
        perk_description: level.perk_description || undefined,
      });
      showToast(`تنظیمات سطح ${level.persian_name} با موفقیت ذخیره شد`, 'success');
      loadData();
    } catch (err: any) {
      showToast(err.message || 'خطا در ذخیره تنظیمات سطح عضویت', 'error');
    } finally {
      setSavingId(null);
    }
  }

  if (!isMgmt) {
    return (
      <div className="py-20 text-center bg-white rounded-2xl border border-slate-200">
        <h3 className="font-extrabold text-base text-rose-700">عدم دسترسی</h3>
        <p className="text-xs text-slate-500 mt-1">تنها مدیران کافه به صفحه تنظیمات دسترسی دارند.</p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
        <div>
          <h2 className="text-xl font-extrabold text-slate-800">تنظیمات مالی و سطوح باشگاه مشتریان</h2>
          <p className="text-xs text-slate-500 mt-1">
            تعیین هزینه ساعتی بازی، نحوه رند کردن زمان به نیم‌ساعت به سمت بالا، درصد تخفیف و آستانه امتیازات باشگاه
          </p>
        </div>
        <Link
          href="/backup"
          className="py-2.5 px-4 bg-amber-50 hover:bg-amber-100 text-amber-900 border border-amber-200 rounded-xl text-xs font-bold transition-all flex items-center gap-1.5 shrink-0"
        >
          <span>💾</span>
          <span>پشتیبان‌گیری و بازیابی داده‌ها</span>
        </Link>
      </div>

      {/* Cafe Branding & Name Card */}
      <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs space-y-4">
        <div className="flex items-center justify-between border-b border-slate-100 pb-3">
          <div className="flex items-center gap-2">
            <span className="w-9 h-9 rounded-xl bg-amber-500/10 text-amber-900 font-black text-lg flex items-center justify-center">
              🏢
            </span>
            <div>
              <h3 className="font-extrabold text-base text-slate-900">نام کافه و هویت تجاری (برندینگ)</h3>
              <p className="text-xs text-slate-400">این نام در بالای فاکتورهای چاپی مشتریان، هدر سامانه، تایتل تب مرورگر و صفحه اصلی درج می‌شود</p>
            </div>
          </div>
          <span className="text-xs font-bold px-3 py-1 rounded-full bg-amber-50 text-amber-900 border border-amber-200">
            نام فعلی: {cafeName}
          </span>
        </div>

        <form onSubmit={handleSaveCafeName} className="flex flex-col sm:flex-row gap-3 items-end text-xs">
          <div className="flex-1 w-full">
            <label className="block font-bold text-slate-700 mb-1">نام کافه بردگیم / مجموعه بازی:</label>
            <input
              type="text"
              required
              value={cafeName}
              onChange={(e) => setCafeName(e.target.value)}
              placeholder="مثلاً: کافه بردگیم شش‌ضلعی"
              className="w-full px-3.5 py-2.5 bg-slate-50 border border-slate-200 rounded-xl font-bold text-sm text-slate-900 focus:bg-white"
            />
          </div>
          <button
            type="submit"
            disabled={savingCafeName}
            className="py-2.5 px-5 bg-amber-800 hover:bg-amber-900 text-white rounded-xl font-bold shadow-xs transition-all disabled:opacity-50 shrink-0 flex items-center justify-center gap-1.5"
          >
            <span>💾</span>
            <span>{savingCafeName ? 'در حال ذخیره‌سازی...' : 'ذخیره نام کافه'}</span>
          </button>
        </form>
      </div>

      {/* Hourly Rate & Rounding Policy Card */}
      <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs space-y-4">
        <div className="flex items-center justify-between border-b border-slate-100 pb-3">
          <div className="flex items-center gap-2">
            <span className="w-9 h-9 rounded-xl bg-amber-500/10 text-amber-900 font-black text-lg flex items-center justify-center">
              ⏱️
            </span>
            <div>
              <h3 className="font-extrabold text-base text-slate-900">هزینه ساعتی بازی و سیاست محاسبه زمان</h3>
              <p className="text-xs text-slate-400">تنظیم نرخ بازی هر نفر در ساعت و رند شدن به نیم ساعت به سمت بالا</p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            {maxBillableHours !== "" && Number(maxBillableHours) > 0 && (
              <span className="text-xs font-bold px-2.5 py-1 rounded-full bg-blue-50 text-blue-800 border border-blue-200">
                سقف: {toPersianDigits(maxBillableHours)} ساعت
              </span>
            )}
            <span className="text-xs font-bold px-3 py-1 rounded-full bg-emerald-50 text-emerald-800 border border-emerald-200">
              نرخ فعلی: {formatPrice(hourlyRate)} / ساعت برای هر نفر
            </span>
          </div>
        </div>

        <form onSubmit={handleSaveCafeSettings} className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 items-end text-xs">
          <div>
            <label className="block font-bold text-slate-700 mb-1">هزینه هر ساعت بازی (تومان به ازای هر نفر):</label>
            <input
              type="number"
              step="1000"
              min="1000"
              required
              value={hourlyRate}
              onChange={(e) => setHourlyRate(Number(e.target.value))}
              className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl font-mono text-sm font-bold text-slate-900 text-left"
            />
          </div>

          <div>
            <label className="block font-bold text-slate-700 mb-1">بازه رند شدن زمان (دقیقه به سمت بالا):</label>
            <select
              value={roundingMinutes}
              onChange={(e) => setRoundingMinutes(Number(e.target.value))}
              className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl font-bold"
            >
              <option value={30}>۳۰ دقیقه (نیم‌ساعت به نیم‌ساعت به سمت بالا)</option>
              <option value={15}>۱۵ دقیقه (یک ربع به سمت بالا)</option>
              <option value={60}>۶۰ دقیقه (ساعت کامل به سمت بالا)</option>
            </select>
          </div>

          <div>
            <label className="block font-bold text-slate-700 mb-1">سقف ساعت بازی هر نفر (ساعت):</label>
            <div className="flex items-center gap-1.5">
              <input
                type="number"
                step="0.5"
                min="0"
                placeholder="مثلاً ۳ (خالی = بدون سقف)"
                value={maxBillableHours}
                onChange={(e) => setMaxBillableHours(e.target.value === "" ? "" : Number(e.target.value))}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl font-mono text-sm font-bold text-slate-900 text-left"
              />
              <span className="text-xs text-slate-500 font-bold shrink-0">ساعت</span>
            </div>
          </div>

          <div>
            <button
              type="submit"
              disabled={savingSettings}
              className="w-full py-2.5 px-4 bg-amber-800 hover:bg-amber-900 text-white rounded-xl font-bold shadow-xs transition-all disabled:opacity-50"
            >
              {savingSettings ? 'در حال ذخیره...' : 'ذخیره تنظیمات نرخ و سقف'}
            </button>
          </div>
        </form>

        <div className="p-3.5 bg-amber-50/60 rounded-xl border border-amber-100 text-[11px] text-amber-950 leading-relaxed space-y-1.5">
          <div>
            <strong>نحوه محاسبه زمان در فاکتور:</strong> برای مثال، اگر مدت زمان بازی ۳۵ دقیقه باشد، سیستم زمان را به سمت بالا به ۶۰ دقیقه (۱ ساعت) رند می‌کند. چنانچه زمان بازی ۱۵ دقیقه باشد، به نیم‌ساعت (۳۰ دقیقه) رند می‌شود.
          </div>
          <div>
            <strong>سقف هزینه خدمات ساعتی بردگیم:</strong> {maxBillableHours !== "" && Number(maxBillableHours) > 0 ? (
              <span className="font-bold text-emerald-800">
                سقف فعال است: حداکثر {toPersianDigits(maxBillableHours)} ساعت محاسبه می‌شود (در صورت حضور بیش از {toPersianDigits(maxBillableHours)} ساعت، هزینه اضافه نمی‌شود).
              </span>
            ) : (
              <span className="text-slate-500 font-medium">
                بدون سقف زمانی (هزینه به نسبت کل ساعات حضور محاسبه می‌شود). برای فعال‌سازی سقف، عدد دلخواه (مثلاً ۳ ساعت) را در کادر بالا وارد کنید.
              </span>
            )}
          </div>
        </div>
      </div>

      {/* Boardgame Team Share Rates Card */}
      <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs space-y-4">
        <div className="flex items-center justify-between border-b border-slate-100 pb-3">
          <div className="flex items-center gap-2">
            <span className="w-9 h-9 rounded-xl bg-amber-500/10 text-amber-900 font-black text-lg flex items-center justify-center">
              🎯
            </span>
            <div>
              <h3 className="font-extrabold text-base text-slate-900">ضرایب سهم و دریافتی تیم بردگیم</h3>
              <p className="text-xs text-slate-400">
                تعیین درصد سهم تیم بردگیم از فروش سفارشات کافه و هزینه بازی جهت محاسبه خودکار در داشبورد
              </p>
            </div>
          </div>
          <span className="text-xs font-bold px-3 py-1 rounded-full bg-amber-50 text-amber-900 border border-amber-200">
            فرمول: فروش کافه × {toPersianDigits(cafeShareRate)} + بازی × {toPersianDigits(gameShareRate)}
          </span>
        </div>

        <form onSubmit={handleSaveCafeSettings} className="space-y-4 text-xs">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block font-bold text-slate-700 mb-1">
                ضریب سهم تیم بردگیم از فروش کافه (سفارشات):
              </label>
              <div className="flex items-center gap-2">
                <input
                  type="number"
                  step="0.01"
                  min="0"
                  max="1"
                  required
                  value={cafeShareRate}
                  onChange={(e) => setCafeShareRate(Number(e.target.value))}
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl font-mono text-sm font-bold text-slate-900 text-left"
                />
                <span className="text-xs text-slate-500 font-bold shrink-0">
                  ({toPersianDigits(Math.round(cafeShareRate * 100))}٪)
                </span>
              </div>
              <span className="text-[11px] text-slate-400 mt-1 block">
                مقدار پیش‌فرض: <code className="text-amber-800 font-bold">0.15</code> (معادل ۱۵ درصد از کل سفارشات خوراکی کافه)
              </span>
            </div>

            <div>
              <label className="block font-bold text-slate-700 mb-1">
                ضریب سهم تیم بردگیم از فروش خدمات بازی (ورودی و ساعت بازی):
              </label>
              <div className="flex items-center gap-2">
                <input
                  type="number"
                  step="0.01"
                  min="0"
                  max="1"
                  required
                  value={gameShareRate}
                  onChange={(e) => setGameShareRate(Number(e.target.value))}
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl font-mono text-sm font-bold text-slate-900 text-left"
                />
                <span className="text-xs text-slate-500 font-bold shrink-0">
                  ({toPersianDigits(Math.round(gameShareRate * 100))}٪)
                </span>
              </div>
              <span className="text-[11px] text-slate-400 mt-1 block">
                مقدار پیش‌فرض: <code className="text-amber-800 font-bold">0.80</code> (معادل ۸۰ درصد از هزینه ورودی و حضور بردگیم)
              </span>
            </div>
          </div>

          <div className="p-3.5 bg-gradient-to-l from-amber-50 to-orange-50/60 rounded-xl border border-amber-200 text-[11px] text-amber-950 space-y-1.5">
            <div className="font-extrabold flex items-center gap-1.5 text-xs text-amber-900">
              <span>💡</span> نحوه محاسبه زنده دریافتی در داشبورد اصلی:
            </div>
            <div>
              دریافتی تیم بردگیم = (مجموع فروش کافه × <strong>{toPersianDigits(cafeShareRate)}</strong>) + (مجموع فروش خدمات بازی × <strong>{toPersianDigits(gameShareRate)}</strong>)
            </div>
            <div className="text-slate-600 font-medium">
              مثال: اگر در طول روز ۱,۰۰۰,۰۰۰ تومان سفارش کافه و ۵۰۰,۰۰۰ تومان خدمات بازی ثبت شود، دریافتی تیم برابر است با:
              {' '}
              <span className="font-bold text-amber-900">
                (۱,۰۰۰,۰۰۰ × {toPersianDigits(cafeShareRate)}) + (۵۰۰,۰۰۰ × {toPersianDigits(gameShareRate)}) = {formatPrice(1000000 * cafeShareRate + 500000 * gameShareRate)}
              </span>
            </div>
          </div>

          <div>
            <button
              type="submit"
              disabled={savingSettings}
              className="py-2.5 px-5 bg-amber-800 hover:bg-amber-900 text-white rounded-xl font-bold shadow-xs transition-all disabled:opacity-50 flex items-center gap-2"
            >
              <span>💾</span>
              {savingSettings ? 'در حال ذخیره‌سازی...' : 'ذخیره ضرایب تیم بردگیم'}
            </button>
          </div>
        </form>
      </div>

      {/* Membership Levels Grid */}
      <div>
        <h3 className="font-extrabold text-base text-slate-800 mb-3 flex items-center gap-1.5">
          <span>⭐</span> سطوح عضویت و تخفیف‌های باشگاه مشتریان
        </h3>
        {loading ? (
          <div className="py-20 text-center text-slate-400 text-sm">در حال بارگذاری سطوح عضویت...</div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
            {levels.map((lvl) => (
              <div
                key={lvl.id}
                className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs space-y-4 hover:border-amber-300 transition-all"
              >
                <div className="flex items-center justify-between border-b border-slate-100 pb-3">
                  <div className="flex items-center gap-2">
                    <span className="w-8 h-8 rounded-xl bg-amber-100 text-amber-900 font-black text-sm flex items-center justify-center">
                      ⭐
                    </span>
                    <div>
                      <h3 className="font-extrabold text-base text-slate-900">سطح {lvl.persian_name}</h3>
                      <span className="text-[10px] text-slate-400 font-mono">شناسه سیستمی: {lvl.name}</span>
                    </div>
                  </div>
{(() => {
                    const isSub = (lvl.name || '').toLowerCase() === 'gold' || (lvl.name || '').toLowerCase() === 'platinum' || lvl.persian_name === 'طلایی' || lvl.persian_name === 'پلاتینیومی';
                    return (
                      <span className={`text-xs font-bold px-2.5 py-0.5 rounded-full ${
                        isSub ? 'bg-amber-100 text-amber-950 border border-amber-300' : 'bg-slate-100 text-slate-600'
                      }`}>
                        {isSub ? '👑 اشتراک خریدنی' : `${toPersianDigits(lvl.min_points)}+ امتیاز`}
                      </span>
                    );
                  })()}
                </div>

                <div className="space-y-3 text-xs">
                  <div>
                    <label className="block font-bold text-slate-700 mb-1">عنوان نمایشی فارسی:</label>
                    <input
                      type="text"
                      value={lvl.persian_name}
                      onChange={(e) => handleFieldChange(lvl.id, 'persian_name', e.target.value)}
                      className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
                    />
                  </div>

                  <div className="grid grid-cols-2 gap-3">
                    <div>
                      {(() => {
                        const isSub = (lvl.name || '').toLowerCase() === 'gold' || (lvl.name || '').toLowerCase() === 'platinum' || lvl.persian_name === 'طلایی' || lvl.persian_name === 'پلاتینیومی';
                        return (
                          <>
                            <label className="block font-bold text-slate-700 mb-1">
                              {isSub ? 'نوع سطح:' : 'حداقل امتیاز ارتقا به این سطح:'}
                            </label>
                            {isSub ? (
                              <div className="py-2 px-3 bg-amber-50 border border-amber-200 text-amber-900 rounded-xl font-bold text-[11px]">
                                اشتراک خریدنی (بدون نیاز به امتیاز)
                              </div>
                            ) : (
                              <input
                                type="number"
                                min="0"
                                value={lvl.min_points}
                                onChange={(e) => handleFieldChange(lvl.id, 'min_points', Number(e.target.value))}
                                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
                              />
                            )}
                          </>
                        );
                      })()}
                    </div>
                    <div>
                      <label className="block font-bold text-slate-700 mb-1">درصد تخفیف خودکار روی فاکتور:</label>
                      <div className="flex items-center gap-1.5">
                        <input
                          type="number"
                          min="0"
                          max="100"
                          step="0.5"
                          value={lvl.discount_percent}
                          onChange={(e) => handleFieldChange(lvl.id, 'discount_percent', Number(e.target.value))}
                          className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl text-left"
                        />
                        <span className="text-slate-400 font-bold">٪</span>
                      </div>
                    </div>
                  </div>

                  <div>
                    <label className="block font-bold text-slate-700 mb-1">مزایا و توضیحات تشویقی:</label>
                    <input
                      type="text"
                      value={lvl.perk_description || ''}
                      onChange={(e) => handleFieldChange(lvl.id, 'perk_description', e.target.value)}
                      placeholder="مثلاً: ۱۰٪ تخفیف و اولویت در رزرو روزهای تعطیل"
                      className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
                    />
                  </div>
                </div>

                <button
                  onClick={() => handleSaveLevel(lvl)}
                  disabled={savingId === lvl.id}
                  className="w-full py-2.5 px-4 bg-amber-800 hover:bg-amber-900 text-white rounded-xl text-xs font-bold shadow-xs transition-all disabled:opacity-50"
                >
                  {savingId === lvl.id ? 'در حال ذخیره‌سازی...' : `ذخیره تغییرات سطح ${lvl.persian_name}`}
                </button>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
