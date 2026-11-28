'use client';

import { useState } from 'react';
import { api } from '@/lib/api';
import { setStoredNormalCafeMode } from '@/lib/cafeMode';
import { showToast } from '@/components/Toast';
import { toPersianDigits } from '@/lib/utils';

interface NormalCafeModeSettingsSectionProps {
  normalCafeMode: boolean;
  onModeChanged: (newMode: boolean) => void;
}

export default function NormalCafeModeSettingsSection({
  normalCafeMode,
  onModeChanged,
}: NormalCafeModeSettingsSectionProps) {
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [checking, setChecking] = useState(false);
  const [saving, setSaving] = useState(false);
  const [blockers, setBlockers] = useState<Array<{ session_id: number; table_id: number; table_label: string }>>([]);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const targetMode = !normalCafeMode;

  async function handleRequestToggle() {
    setErrorMsg(null);
    setBlockers([]);
    if (targetMode) {
      // Enabling Normal Cafe Mode: check active board-game sessions first
      setChecking(true);
      try {
        const res = await api.settings.checkNormalCafeMode();
        setBlockers(res?.active_boardgame_sessions || []);
      } catch {
        // Backend PUT will still enforce the check
      } finally {
        setChecking(false);
      }
    }
    setConfirmOpen(true);
  }

  async function handleConfirmToggle() {
    setSaving(true);
    setErrorMsg(null);
    try {
      const updated = await api.settings.update({ normal_cafe_mode: targetMode });
      const finalFlag = Boolean(updated?.normal_cafe_mode);
      setStoredNormalCafeMode(finalFlag);
      onModeChanged(finalFlag);
      setConfirmOpen(false);
      showToast(
        finalFlag
          ? 'حالت کافه نرمال فعال شد (تمامی داده‌های بردگیم بدون حذف محفوظ ماندند)'
          : 'حالت کافه نرمال غیرفعال شد و تمامی بخش‌های بردگیم مجدداً فعال شدند',
        'success'
      );
    } catch (err: any) {
      const msg = err?.message || 'خطا در تغییر حالت کافه نرمال';
      setErrorMsg(msg);
      showToast(msg, 'error');
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="bg-white rounded-2xl border border-slate-200 shadow-xs p-5 space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="flex items-start gap-3">
          <div
            className={`w-11 h-11 rounded-xl flex items-center justify-center text-2xl shrink-0 border ${
              normalCafeMode
                ? 'bg-emerald-50 border-emerald-200 text-emerald-700'
                : 'bg-amber-50 border-amber-200 text-amber-700'
            }`}
          >
            ☕
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h3 className="font-extrabold text-base text-slate-900">
                حالت کافه نرمال (Normal Cafe Mode)
              </h3>
              <span
                className={`px-2.5 py-0.5 rounded-full text-[11px] font-extrabold border ${
                  normalCafeMode
                    ? 'bg-emerald-100 text-emerald-800 border-emerald-300'
                    : 'bg-slate-100 text-slate-600 border-slate-200'
                }`}
              >
                {normalCafeMode ? 'فعال (کافه بدون بردگیم)' : 'غیرفعال (کافه بردگیم کامل)'}
              </span>
            </div>
            <p className="text-xs text-slate-500 mt-1 leading-relaxed">
              با فعال‌سازی این حالت، نرم‌افزار به‌صورت کامل به حالت <strong>کافه نرمال</strong> تغییر می‌کند و تمام منوها، گزارش‌ها، تنظیمات، فاکتورها و اصطلاحات مرتبط با بردگیم مخفی و مسدود می‌شوند. هیچ داده یا سابقه تاریخی حذف نمی‌شود و با غیرفعال‌سازی، همه چیز بدون تغییر بازمی‌گردد.
            </p>
          </div>
        </div>

        <button
          type="button"
          onClick={handleRequestToggle}
          disabled={checking}
          className={`px-5 py-2.5 rounded-xl text-xs font-extrabold transition-all shadow-xs shrink-0 disabled:opacity-50 ${
            normalCafeMode
              ? 'bg-amber-700 hover:bg-amber-800 text-white'
              : 'bg-emerald-700 hover:bg-emerald-800 text-white'
          }`}
        >
          {checking
            ? 'در حال بررسی...'
            : normalCafeMode
            ? 'غیرفعال‌سازی حالت کافه نرمال'
            : 'فعال‌سازی حالت کافه نرمال'}
        </button>
      </div>

      {/* Confirmation Modal */}
      {confirmOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs">
          <div className="bg-white rounded-2xl shadow-2xl max-w-md w-full p-6 border border-slate-100 space-y-4 text-xs">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <h4 className="font-extrabold text-sm text-slate-900">
                {targetMode ? 'تأیید فعال‌سازی حالت کافه نرمال' : 'تأیید غیرفعال‌سازی حالت کافه نرمال'}
              </h4>
              <button
                type="button"
                onClick={() => setConfirmOpen(false)}
                className="text-slate-400 hover:text-slate-700 font-bold"
              >
                ✕
              </button>
            </div>

            {targetMode ? (
              <div className="space-y-3 leading-relaxed text-slate-600">
                <p>
                  با فعال‌سازی <strong>حالت کافه نرمال</strong>:
                </p>
                <ul className="list-disc pr-5 space-y-1">
                  <li>صفحات و منوهای بردگیم، خدمات بازی، قفسه‌ها و گزارش‌های بردگیم مخفی و مسدود می‌شوند.</li>
                  <li>داشبورد، میزها، تسویه فاکتور و منوی خروجی HTML تنها به‌صورت کافه ساده نمایش داده می‌شوند.</li>
                  <li>
                    <strong className="text-emerald-800">هیچ داده، فاکتور یا تنظیم قبلی حذف نمی‌شود</strong> و با غیرفعال کردن این گزینه همه چیز دقیقاً به حالت قبل برمی‌گردد.
                  </li>
                </ul>

                {blockers.length > 0 && (
                  <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 font-bold space-y-1">
                    <div>
                      ⚠️ هم‌اکنون {toPersianDigits(blockers.length)} نشست فعال بردگیم روی میزهای زیر باز است:
                    </div>
                    <div className="text-[11px]">
                      {blockers.map((b) => b.table_label).join('، ')}
                    </div>
                    <div className="text-[11px] font-normal">
                      برای جلوگیری از اختلال در محاسبات، ابتدا این میزها را تسویه یا ببندید و سپس دوباره تلاش کنید.
                    </div>
                  </div>
                )}
              </div>
            ) : (
              <p className="leading-relaxed text-slate-600">
                با غیرفعال‌سازی <strong>حالت کافه نرمال</strong>، تمامی صفحات، گزارش‌ها، تنظیمات نرخ ساعتی، قفسه‌ها و سوابق بردگیم مجدداً بدون هیچ تغییری در دسترس قرار می‌گیرند.
              </p>
            )}

            {errorMsg && (
              <div className="p-2.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 font-bold">
                {errorMsg}
              </div>
            )}

            <div className="flex gap-2 pt-2">
              <button
                type="button"
                onClick={() => setConfirmOpen(false)}
                className="flex-1 py-2.5 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 font-bold"
              >
                انصراف
              </button>
              <button
                type="button"
                onClick={handleConfirmToggle}
                disabled={saving || (targetMode && blockers.length > 0)}
                className="flex-1 py-2.5 rounded-xl bg-emerald-700 hover:bg-emerald-800 disabled:opacity-50 text-white font-extrabold"
              >
                {saving ? 'در حال اعمال...' : 'تأیید و اعمال فوری'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
