'use client';

import { useState, useEffect, useCallback } from 'react';
import { api } from '@/lib/api';
import { showToast } from '@/components/Toast';
import { toPersianDigits } from '@/lib/utils';

interface SupportedFont {
  id: string;
  label_fa: string;
}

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
  const [paperWidth, setPaperWidth] = useState<'80mm' | '58mm'>('80mm');
  const [receiptPreviewMode, setReceiptPreviewMode] = useState<'kitchen' | 'kitchen_edit'>('kitchen');

  const [invoicePreviewHtml, setInvoicePreviewHtml] = useState<string>('');
  const [receiptPreviewHtml, setReceiptPreviewHtml] = useState<string>('');
  const [loadingPreviews, setLoadingPreviews] = useState(false);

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

  // Fetch exact backend-rendered HTML previews so Settings preview is 100% identical to real printed output
  useEffect(() => {
    let active = true;
    setLoadingPreviews(true);
    Promise.all([
      api.settings
        .getPrintPreviewHtml({
          doc_type: 'invoice',
          font_family: invoiceFontFamily,
          font_size: invoiceFontSize,
          paper_width: paperWidth,
        })
        .catch(() => ''),
      api.settings
        .getPrintPreviewHtml({
          doc_type: receiptPreviewMode,
          font_family: receiptFontFamily,
          font_size: receiptFontSize,
          paper_width: paperWidth,
        })
        .catch(() => ''),
    ])
      .then(([invHtml, recHtml]) => {
        if (!active) return;
        if (invHtml) setInvoicePreviewHtml(invHtml);
        if (recHtml) setReceiptPreviewHtml(recHtml);
      })
      .finally(() => {
        if (active) setLoadingPreviews(false);
      });
    return () => {
      active = false;
    };
  }, [invoiceFontFamily, invoiceFontSize, receiptFontFamily, receiptFontSize, paperWidth, receiptPreviewMode, cafeName]);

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

  return (
    <div className="bg-white rounded-2xl border border-slate-200 shadow-xs p-5 space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-slate-100 pb-4">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-amber-50 border border-amber-200 text-amber-700 flex items-center justify-center text-xl">
            🖨️
          </div>
          <div>
            <h3 className="font-extrabold text-base text-slate-900">
              شخصی‌سازی و پیش‌نمایش دقیق قالب چاپ (فاکتور و فیش آشپزخانه/بار)
            </h3>
            <p className="text-xs text-slate-500 mt-0.5">
              پیش‌نمایش زنده از همان موتور رندر واقعی چاپ (منطبق با خروجی نهایی فاکتور و فیش عادی/اصلاحی آشپزخانه)
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2 text-xs">
          <span className="font-bold text-slate-600">عرض کاغذ پیش‌نمایش:</span>
          <select
            value={paperWidth}
            onChange={(e) => setPaperWidth(e.target.value as '80mm' | '58mm')}
            className="px-2.5 py-1.5 bg-slate-50 border border-slate-300 rounded-xl font-bold"
          >
            <option value="80mm">۸۰ میلی‌متر</option>
            <option value="58mm">۵۸ میلی‌متر</option>
          </select>
        </div>
      </div>

      {loading ? (
        <div className="py-6 text-center text-xs font-bold text-slate-400">
          در حال بارگذاری تنظیمات قالب چاپ...
        </div>
      ) : (
        <form onSubmit={handleSave} className="space-y-5">
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            {/* 1. Customer Invoice Template Controls & Exact Live Preview */}
            <div className="space-y-3 bg-slate-50/70 border border-slate-200 rounded-2xl p-4">
              <div className="font-extrabold text-sm text-slate-900 flex items-center justify-between gap-2">
                <span className="flex items-center gap-2">
                  <span>🧾</span> قالب چاپ فاکتور مشتری (و پیش‌فاکتور)
                </span>
                {loadingPreviews && <span className="text-[11px] text-slate-400">بروزرسانی...</span>}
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

              <div className="bg-white border border-slate-300 rounded-xl overflow-hidden shadow-inner">
                {invoicePreviewHtml ? (
                  <iframe
                    title="پیش‌نمایش واقعی فاکتور مشتری"
                    srcDoc={invoicePreviewHtml}
                    className="w-full h-[430px] border-0 bg-white"
                  />
                ) : (
                  <div className="h-[360px] flex items-center justify-center text-xs text-slate-400">
                    در حال بارگذاری پیش‌نمایش فاکتور...
                  </div>
                )}
              </div>
            </div>

            {/* 2. Kitchen / Bar Receipt Template Controls & Exact Live Preview (Standard & Correction) */}
            <div className="space-y-3 bg-slate-50/70 border border-slate-200 rounded-2xl p-4">
              <div className="font-extrabold text-sm text-slate-900 flex flex-wrap items-center justify-between gap-2">
                <span className="flex items-center gap-2">
                  <span>☕</span> قالب چاپ فیش آشپزخانه و بار
                </span>
                <div className="flex bg-slate-200/80 p-0.5 rounded-lg text-[11px] font-bold">
                  <button
                    type="button"
                    onClick={() => setReceiptPreviewMode('kitchen')}
                    className={`px-2.5 py-1 rounded-md transition-all ${
                      receiptPreviewMode === 'kitchen'
                        ? 'bg-white text-slate-900 shadow-2xs'
                        : 'text-slate-600 hover:text-slate-900'
                    }`}
                  >
                    فیش عادی
                  </button>
                  <button
                    type="button"
                    onClick={() => setReceiptPreviewMode('kitchen_edit')}
                    className={`px-2.5 py-1 rounded-md transition-all ${
                      receiptPreviewMode === 'kitchen_edit'
                        ? 'bg-white text-rose-700 shadow-2xs'
                        : 'text-slate-600 hover:text-slate-900'
                    }`}
                  >
                    فیش اصلاحی
                  </button>
                </div>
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

              <div className="bg-white border border-dashed border-slate-400 rounded-xl overflow-hidden shadow-inner">
                {receiptPreviewHtml ? (
                  <iframe
                    title="پیش‌نمایش واقعی فیش آشپزخانه"
                    srcDoc={receiptPreviewHtml}
                    className="w-full h-[430px] border-0 bg-white"
                  />
                ) : (
                  <div className="h-[360px] flex items-center justify-center text-xs text-slate-400">
                    در حال بارگذاری پیش‌نمایش فیش آشپزخانه...
                  </div>
                )}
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
