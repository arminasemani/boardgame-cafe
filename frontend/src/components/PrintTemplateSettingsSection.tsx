'use client';

import { useState, useEffect, useCallback } from 'react';
import { api } from '@/lib/api';
import { showToast } from '@/components/Toast';
import { toPersianDigits } from '@/lib/utils';

interface SupportedFont {
  id: string;
  label_fa: string;
}

const FONT_CSS_MAP: Record<string, string> = {
  Vazirmatn: "'Vazirmatn', 'Vazir', 'Tahoma', sans-serif",
  DejaVuSans: "'DejaVu Sans', 'Vazirmatn', 'Tahoma', sans-serif",
  NotoSansArabic: "'Noto Sans Arabic', 'Vazirmatn', 'Tahoma', sans-serif",
  NotoNaskhArabic: "'Noto Naskh Arabic', 'Vazirmatn', 'Tahoma', serif",
  Tahoma: "'Tahoma', 'Vazirmatn', sans-serif",
};

export default function PrintTemplateSettingsSection({ cafeName = 'کافه بردگیم' }: { cafeName?: string }) {
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [supportedFonts, setSupportedFonts] = useState<SupportedFont[]>([
    { id: 'Vazirmatn', label_fa: 'وزیرمتن (Vazirmatn - پیش‌فرض)' },
    { id: 'DejaVuSans', label_fa: 'دژاوو سنس (DejaVu Sans)' },
    { id: 'NotoSansArabic', label_fa: 'نوتو سنس فارسی (Noto Sans Arabic)' },
    { id: 'NotoNaskhArabic', label_fa: 'نوتو نسخ فارسی (Noto Naskh Arabic)' },
    { id: 'Tahoma', label_fa: 'تاهوما (Tahoma)' },
  ]);

  const [invoiceFontFamily, setInvoiceFontFamily] = useState('Vazirmatn');
  const [invoiceFontSize, setInvoiceFontSize] = useState(10);
  const [receiptFontFamily, setReceiptFontFamily] = useState('Vazirmatn');
  const [receiptFontSize, setReceiptFontSize] = useState(20);

  const loadConfig = useCallback(async () => {
    setLoading(true);
    try {
      const cfg = await api.settings.getPrintTemplates();
      if (cfg?.supported_fonts?.length) setSupportedFonts(cfg.supported_fonts);
      if (cfg?.invoice_font_family) setInvoiceFontFamily(cfg.invoice_font_family);
      if (cfg?.invoice_font_size) setInvoiceFontSize(Number(cfg.invoice_font_size));
      if (cfg?.receipt_font_family) setReceiptFontFamily(cfg.receipt_font_family);
      if (cfg?.receipt_font_size) setReceiptFontSize(Number(cfg.receipt_font_size));
    } catch {
      // Keep safe defaults
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadConfig();
  }, [loadConfig]);

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    if (invoiceFontSize < 8 || invoiceFontSize > 16) {
      showToast('اندازه فونت فاکتور باید بین ۸ تا ۱۶ پوینت باشد', 'error');
      return;
    }
    if (receiptFontSize < 14 || receiptFontSize > 28) {
      showToast('اندازه فونت فیش آشپزخانه/بار باید بین ۱۴ تا ۲۸ پیکسل باشد', 'error');
      return;
    }
    setSaving(true);
    try {
      await api.settings.updatePrintTemplates({
        invoice_font_family: invoiceFontFamily,
        invoice_font_size: invoiceFontSize,
        receipt_font_family: receiptFontFamily,
        receipt_font_size: receiptFontSize,
      });
      showToast('تنظیمات فونت و قالب چاپ فاکتور و فیش با موفقیت ذخیره شد', 'success');
    } catch (err: any) {
      showToast(err?.message || 'خطا در ذخیره تنظیمات قالب چاپ', 'error');
    } finally {
      setSaving(false);
    }
  }

  const invCss = FONT_CSS_MAP[invoiceFontFamily] || FONT_CSS_MAP.Vazirmatn;
  const recCss = FONT_CSS_MAP[receiptFontFamily] || FONT_CSS_MAP.Vazirmatn;
  const recPreviewPt = Math.max(8, Math.min(14.5, Number((receiptFontSize * 0.52).toFixed(1))));

  return (
    <div className="bg-white rounded-2xl border border-slate-200 shadow-xs p-5 space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-slate-100 pb-4">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-amber-50 border border-amber-200 text-amber-700 flex items-center justify-center text-xl">
            🖨️
          </div>
          <div>
            <h3 className="font-extrabold text-base text-slate-900">
              شخصی‌سازی و پیش‌نمایش قالب چاپ (فاکتور و فیش آشپزخانه/بار)
            </h3>
            <p className="text-xs text-slate-500 mt-0.5">
              انتخاب مستقل فونت و اندازه قلم برای چاپ فاکتور مشتری و فیش آشپزخانه/بار با پیش‌نمایش زنده فارسی (RTL)
            </p>
          </div>
        </div>
      </div>

      {loading ? (
        <div className="py-6 text-center text-xs font-bold text-slate-400">
          در حال بارگذاری تنظیمات قالب چاپ...
        </div>
      ) : (
        <form onSubmit={handleSave} className="space-y-5">
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            {/* 1. Customer Invoice Template Controls & Live Preview */}
            <div className="space-y-3 bg-slate-50/70 border border-slate-200 rounded-2xl p-4">
              <div className="font-extrabold text-sm text-slate-900 flex items-center gap-2">
                <span>🧾</span> قالب چاپ فاکتور مشتری
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                <div>
                  <label className="block font-bold text-slate-700 mb-1">فونت فاکتور:</label>
                  <select
                    value={invoiceFontFamily}
                    onChange={(e) => setInvoiceFontFamily(e.target.value)}
                    className="w-full px-3 py-2 bg-white border border-slate-300 rounded-xl font-semibold"
                  >
                    {supportedFonts.map((f) => (
                      <option key={f.id} value={f.id}>
                        {f.label_fa}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block font-bold text-slate-700 mb-1">
                    اندازه فونت فاکتور ({toPersianDigits(invoiceFontSize)} pt):
                  </label>
                  <input
                    type="range"
                    min={8}
                    max={16}
                    step={1}
                    value={invoiceFontSize}
                    onChange={(e) => setInvoiceFontSize(Number(e.target.value))}
                    className="w-full accent-amber-700 mt-2"
                  />
                  <div className="flex justify-between text-[10px] text-slate-400 font-mono">
                    <span>۸pt</span>
                    <span>۱۲pt</span>
                    <span>۱۶pt</span>
                  </div>
                </div>
              </div>

              {/* Realistic RTL Persian Invoice Preview */}
              <div className="bg-white border border-slate-300 rounded-xl p-3.5 shadow-inner overflow-x-auto">
                <div
                  dir="rtl"
                  style={{ fontFamily: invCss, fontSize: `${invoiceFontSize}pt`, lineHeight: 1.5 }}
                  className="max-w-[300px] mx-auto text-slate-900"
                >
                  <div className="text-center border-b-2 border-slate-800 pb-1.5 mb-2">
                    <div className="font-black" style={{ fontSize: '1.2em' }}>{cafeName}</div>
                    <div className="text-slate-500" style={{ fontSize: '0.8em' }}>
                      فاکتور نمونه • میز ۴ • ۱۴۰۵/۰۹/۰۵
                    </div>
                  </div>
                  <table className="w-full border-collapse table-fixed mb-2">
                    <thead>
                      <tr className="bg-slate-100 border-b border-slate-300" style={{ fontSize: '0.85em' }}>
                        <th className="text-right py-1 px-1 w-[46%]">شرح</th>
                        <th className="text-center py-1 px-1 w-[16%]">تعداد</th>
                        <th className="text-left py-1 px-1 w-[38%]">مبلغ (تومان)</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-dashed divide-slate-200">
                      <tr>
                        <td className="py-1 px-1 break-words">ورودی بردگیم (۴ نفر)</td>
                        <td className="py-1 px-1 text-center whitespace-nowrap">۲ ساعت</td>
                        <td className="py-1 px-1 text-left font-bold whitespace-nowrap">۶۴۰,۰۰۰</td>
                      </tr>
                      <tr>
                        <td className="py-1 px-1 break-words">لاته فندقی</td>
                        <td className="py-1 px-1 text-center whitespace-nowrap">۲ عدد</td>
                        <td className="py-1 px-1 text-left font-bold whitespace-nowrap">۲۵۰,۰۰۰</td>
                      </tr>
                      <tr>
                        <td className="py-1 px-1 break-words">سیب‌زمینی ویژه</td>
                        <td className="py-1 px-1 text-center whitespace-nowrap">۱ عدد</td>
                        <td className="py-1 px-1 text-left font-bold whitespace-nowrap">۱,۳۸۵,۵۰۰</td>
                      </tr>
                    </tbody>
                  </table>
                  <div className="flex justify-between text-emerald-700 font-bold" style={{ fontSize: '0.9em' }}>
                    <span>تخفیف ۱۰٪ روی هزینه بردگیم:</span>
                    <span className="whitespace-nowrap">- ۶۴,۰۰۰</span>
                  </div>
                  <div className="flex justify-between font-black border-t-2 border-slate-800 pt-1.5 mt-1.5" style={{ fontSize: '1.05em' }}>
                    <span>قابل پرداخت:</span>
                    <span className="whitespace-nowrap">۲,۲۱۱,۵۰۰ تومان</span>
                  </div>
                </div>
              </div>
            </div>

            {/* 2. Kitchen / Bar Receipt Template Controls & Live Preview */}
            <div className="space-y-3 bg-slate-50/70 border border-slate-200 rounded-2xl p-4">
              <div className="font-extrabold text-sm text-slate-900 flex items-center gap-2">
                <span>☕</span> قالب چاپ فیش آشپزخانه و بار
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                <div>
                  <label className="block font-bold text-slate-700 mb-1">فونت فیش آشپزخانه/بار:</label>
                  <select
                    value={receiptFontFamily}
                    onChange={(e) => setReceiptFontFamily(e.target.value)}
                    className="w-full px-3 py-2 bg-white border border-slate-300 rounded-xl font-semibold"
                  >
                    {supportedFonts.map((f) => (
                      <option key={f.id} value={f.id}>
                        {f.label_fa}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block font-bold text-slate-700 mb-1">
                    اندازه فونت فیش ({toPersianDigits(receiptFontSize)} px):
                  </label>
                  <input
                    type="range"
                    min={14}
                    max={28}
                    step={1}
                    value={receiptFontSize}
                    onChange={(e) => setReceiptFontSize(Number(e.target.value))}
                    className="w-full accent-indigo-700 mt-2"
                  />
                  <div className="flex justify-between text-[10px] text-slate-400 font-mono">
                    <span>۱۴px</span>
                    <span>۲۰px</span>
                    <span>۲۸px</span>
                  </div>
                </div>
              </div>

              {/* Realistic RTL Persian Kitchen/Bar Receipt Preview */}
              <div className="bg-white border border-dashed border-slate-400 rounded-xl p-3.5 shadow-inner overflow-x-auto">
                <div
                  dir="rtl"
                  style={{ fontFamily: recCss, fontSize: `${recPreviewPt}pt`, lineHeight: 1.55 }}
                  className="max-w-[300px] mx-auto text-slate-900"
                >
                  <div className="text-center font-black border-b border-dashed border-slate-500 pb-1.5 mb-2" style={{ fontSize: '1.2em' }}>
                    فیش سفارش بار و آشپزخانه
                  </div>
                  <div className="text-slate-600 border-b border-dashed border-slate-400 pb-1.5 mb-2" style={{ fontSize: '0.85em' }}>
                    <div>میز: میز ۴ (سالن اصلی)</div>
                    <div>شماره فیش: KT-14050905-0012 • ساعت: ۱۹:۳۵</div>
                  </div>
                  <div className="space-y-1.5 font-extrabold">
                    <div className="flex justify-between items-center gap-2">
                      <span>لاته فندقی (گرم)</span>
                      <span className="bg-slate-900 text-white px-2 py-0.5 rounded text-[0.8em] whitespace-nowrap">+ ۲ عدد</span>
                    </div>
                    <div className="flex justify-between items-center gap-2">
                      <span>اسپرسو دبل</span>
                      <span className="bg-slate-900 text-white px-2 py-0.5 rounded text-[0.8em] whitespace-nowrap">+ ۱ عدد</span>
                    </div>
                    <div className="flex justify-between items-center gap-2">
                      <span>سیب‌زمینی ویژه با پنیر</span>
                      <span className="bg-slate-900 text-white px-2 py-0.5 rounded text-[0.8em] whitespace-nowrap">+ ۱ عدد</span>
                    </div>
                  </div>
                  <div className="border-t border-dashed border-slate-400 mt-2.5 pt-1.5 text-center text-slate-500" style={{ fontSize: '0.82em' }}>
                    توضیحات: لاته کم‌شکر آماده شود
                  </div>
                </div>
              </div>
            </div>
          </div>

          <div className="flex justify-end">
            <button
              type="submit"
              disabled={saving}
              className="px-6 py-2.5 rounded-xl bg-amber-800 hover:bg-amber-900 disabled:opacity-60 text-white text-xs font-extrabold shadow-xs transition-all"
            >
              {saving ? 'در حال ذخیره...' : '💾 ذخیره تنظیمات قالب چاپ'}
            </button>
          </div>
        </form>
      )}
    </div>
  );
}
