'use client';

import { confirmAction } from '@/components/ui/ConfirmDialog';

import { useState, useEffect, useCallback } from 'react';
import { api } from '@/lib/api';
import { showToast } from '@/components/Toast';
import { toPersianDigits } from '@/lib/utils';

interface KitchenReceiptHistoryItem {
  id: number;
  short_receipt_number: string;
  ticket_number: string;
  ticket_type: string;
  is_correction: boolean;
  table_id?: number | null;
  table_name: string;
  recipient_name: string;
  status: string;
  resend_count: number;
  items: any[];
  printer_names: string[];
  dispatches: any[];
  created_at?: string | null;
  created_at_jalali?: string | null;
}

function printHtmlInPlace(htmlText: string) {
  const iframe = document.createElement('iframe');
  iframe.style.position = 'fixed';
  iframe.style.right = '0';
  iframe.style.bottom = '0';
  iframe.style.width = '0';
  iframe.style.height = '0';
  iframe.style.border = '0';
  iframe.style.visibility = 'hidden';
  document.body.appendChild(iframe);
  const doc = iframe.contentWindow?.document;
  if (doc && iframe.contentWindow) {
    doc.open();
    doc.write(htmlText);
    doc.close();
    setTimeout(() => {
      try {
        iframe.contentWindow?.focus();
        iframe.contentWindow?.print();
      } catch {}
      setTimeout(() => {
        try { iframe.remove(); } catch {}
      }, 1500);
    }, 250);
  } else {
    iframe.remove();
  }
}

export default function KitchenReceiptHistorySection() {
  const [receipts, setReceipts] = useState<KitchenReceiptHistoryItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [ticketType, setTicketType] = useState('');
  const [search, setSearch] = useState('');
  const [resendingId, setResendingId] = useState<number | null>(null);
  const [previewHtml, setPreviewHtml] = useState<string | null>(null);
  const [previewTitle, setPreviewTitle] = useState<string>('');

  const loadHistory = useCallback(async () => {
    setLoading(true);
    try {
      const data = await api.kitchenTickets.history({
        date_from: dateFrom.trim() || undefined,
        date_to: dateTo.trim() || undefined,
        ticket_type: ticketType || undefined,
        search: search.trim() || undefined,
        limit: 150,
      });
      setReceipts(Array.isArray(data) ? data : []);
    } catch (err: any) {
      showToast(err?.message || 'خطا در دریافت تاریخچه فیش‌های آشپزخانه', 'error');
    } finally {
      setLoading(false);
    }
  }, [dateFrom, dateTo, ticketType, search]);

  useEffect(() => {
    loadHistory();
  }, [loadHistory]);

  async function handlePreview(item: KitchenReceiptHistoryItem) {
    try {
      const htmlText = await api.kitchenTickets.getSnapshotHtml(item.id);
      setPreviewTitle(`فیش شماره ${toPersianDigits(item.short_receipt_number)} — ${item.table_name}`);
      setPreviewHtml(htmlText);
    } catch (err: any) {
      showToast(err?.message || 'خطا در بارگذاری پیش‌نمایش فیش', 'error');
    }
  }

  async function handleResend(item: KitchenReceiptHistoryItem) {
    if (!await confirmAction(`آیا از ارسال مجدد فیش شماره ${toPersianDigits(item.short_receipt_number)} (بر اساس اسنپ‌شات اصلی) به چاپگر مطمئن هستید؟`)) {
      return;
    }
    setResendingId(item.id);
    try {
      const res = await api.kitchenTickets.resend(item.id);
      if (res?.browser_print_required && res?.browser_ticket_content) {
        printHtmlInPlace(res.browser_ticket_content);
      }
      showToast(res?.message || 'فیش با موفقیت مجدداً ارسال شد', res?.printers_failed > 0 ? 'info' : 'success');
      await loadHistory();
    } catch (err: any) {
      showToast(err?.message || 'خطا در ارسال مجدد فیش آشپزخانه', 'error');
    } finally {
      setResendingId(null);
    }
  }

  const statusBadge = (st: string) => {
    switch (st) {
      case 'printed':
      case 'submitted':
        return 'bg-teal-100 text-emerald-800 border-emerald-200';
      case 'partial_failed':
        return 'bg-amber-100 text-amber-800 border-amber-200';
      case 'failed':
        return 'bg-rose-100 text-rose-800 border-rose-200';
      default:
        return 'bg-slate-100 text-slate-700 border-slate-200';
    }
  };

  const statusLabel = (st: string) => {
    switch (st) {
      case 'printed':
        return 'چاپ‌شده';
      case 'submitted':
        return 'ثبت / ارسال‌شده';
      case 'partial_failed':
        return 'موفقیت نسبی';
      case 'failed':
        return 'خطا در چاپ';
      default:
        return st;
    }
  };

  return (
    <div className="space-y-4">
      {/* Filters */}
      <div className="bg-white p-4 rounded-2xl border border-slate-200 shadow-xs grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 text-xs">
        <input
          type="text"
          placeholder="جستجوی شماره فیش، میز، آیتم یا توضیحات..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          className="px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
        />
        <input
          type="text"
          placeholder="از تاریخ (مثلاً ۱۴۰۵/۰۹/۰۱)"
          value={dateFrom}
          onChange={(e) => setDateFrom(e.target.value)}
          className="px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl font-mono"
        />
        <input
          type="text"
          placeholder="تا تاریخ (مثلاً ۱۴۰۵/۰۹/۳۰)"
          value={dateTo}
          onChange={(e) => setDateTo(e.target.value)}
          className="px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl font-mono"
        />
        <select
          value={ticketType}
          onChange={(e) => setTicketType(e.target.value)}
          className="px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl font-bold"
        >
          <option value="">همه انواع فیش</option>
          <option value="standard">فیش عادی آشپزخانه</option>
          <option value="correction">فیش اصلاحی (**اصلاحی**)</option>
        </select>
        <button
          type="button"
          onClick={loadHistory}
          className="py-2 px-4 bg-slate-900 hover:bg-slate-800 text-white rounded-xl font-bold transition-all"
        >
          🔍 فیلتر و بروزرسانی
        </button>
      </div>

      {/* Table */}
      <div className="bg-white rounded-2xl border border-slate-200 shadow-xs overflow-hidden">
        {loading ? (
          <div className="py-16 text-center text-xs font-bold text-slate-400">
            در حال بارگذاری تاریخچه فیش‌های آشپزخانه...
          </div>
        ) : receipts.length === 0 ? (
          <div className="py-16 text-center text-xs font-bold text-slate-400">
            هیچ فیش آشپزخانه‌ای با این فیلتر یافت نشد.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-right text-xs">
              <thead className="bg-slate-50 text-slate-600 font-bold border-b border-slate-200">
                <tr>
                  <th className="py-3 px-3">شماره فیش</th>
                  <th className="py-3 px-3">نوع</th>
                  <th className="py-3 px-3">میز / گیرنده</th>
                  <th className="py-3 px-3">اقلام و توضیحات (اسنپ‌شات)</th>
                  <th className="py-3 px-3">چاپگر(ها)</th>
                  <th className="py-3 px-3">زمان ارسال</th>
                  <th className="py-3 px-3">وضعیت</th>
                  <th className="py-3 px-3 text-center">عملیات</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {receipts.map((r) => (
                  <tr key={r.id} className="hover:bg-slate-50/70 transition-colors">
                    <td className="py-3 px-3 font-mono font-extrabold text-slate-900 whitespace-nowrap">
                      #{toPersianDigits(r.short_receipt_number)}
                      {r.resend_count > 0 && (
                        <div className="text-[10px] font-sans text-indigo-700 font-bold">
                          ارسال مجدد: {toPersianDigits(r.resend_count)} بار
                        </div>
                      )}
                    </td>
                    <td className="py-3 px-3 whitespace-nowrap">
                      {r.is_correction ? (
                        <span className="px-2 py-0.5 rounded-full bg-rose-100 text-rose-800 border border-rose-200 font-extrabold text-[11px]">
                          اصلاحی
                        </span>
                      ) : (
                        <span className="px-2 py-0.5 rounded-full bg-slate-100 text-slate-700 border border-slate-200 font-bold text-[11px]">
                          عادی
                        </span>
                      )}
                    </td>
                    <td className="py-3 px-3">
                      <div className="font-bold text-slate-900">{r.table_name}</div>
                      <div className="text-[11px] text-slate-500">گیرنده: {r.recipient_name}</div>
                    </td>
                    <td className="py-3 px-3 max-w-xs">
                      <div className="space-y-1">
                        {(r.items || []).map((it: any, idx: number) => (
                          <div key={idx} className="text-[11px]">
                            <span className="font-bold text-slate-800">{it.title}</span>{' '}
                            <span className="font-mono text-slate-600">
                              (×{toPersianDigits(it.quantity ?? it.new_quantity ?? 1)} | {it.status_fa || 'جدید'})
                            </span>
                            {it.notes && (
                              <div className="text-[10px] text-amber-800 pr-2">📝 {it.notes}</div>
                            )}
                          </div>
                        ))}
                      </div>
                    </td>
                    <td className="py-3 px-3 text-[11px] text-slate-600">
                      {(r.printer_names || []).length > 0 ? r.printer_names.join('، ') : 'چاپگر مرورگر'}
                    </td>
                    <td className="py-3 px-3 font-mono text-[11px] text-slate-600 whitespace-nowrap">
                      {r.created_at_jalali ? toPersianDigits(r.created_at_jalali) : '—'}
                    </td>
                    <td className="py-3 px-3 whitespace-nowrap">
                      <span className={`px-2 py-0.5 rounded-full border font-bold text-[11px] ${statusBadge(r.status)}`}>
                        {statusLabel(r.status)}
                      </span>
                    </td>
                    <td className="py-3 px-3 text-center whitespace-nowrap">
                      <div className="flex items-center justify-center gap-1.5">
                        <button
                          type="button"
                          onClick={() => handlePreview(r)}
                          className="px-2.5 py-1.5 bg-slate-100 hover:bg-slate-200 text-slate-800 rounded-lg font-bold text-[11px]"
                        >
                          👁️ مشاهده
                        </button>
                        <button
                          type="button"
                          onClick={() => handleResend(r)}
                          disabled={resendingId === r.id}
                          className="px-2.5 py-1.5 bg-amber-600 hover:bg-amber-700 disabled:opacity-50 text-white rounded-lg font-extrabold text-[11px]"
                        >
                          {resendingId === r.id ? 'در حال ارسال...' : '🔁 ارسال مجدد'}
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

      {/* Snapshot Preview Modal */}
      {previewHtml && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs">
          <div className="bg-white rounded-2xl shadow-2xl max-w-md w-full p-5 space-y-3">
            <div className="flex items-center justify-between border-b border-slate-100 pb-2">
              <h3 className="font-extrabold text-sm text-slate-900">{previewTitle}</h3>
              <button
                type="button"
                onClick={() => setPreviewHtml(null)}
                className="text-slate-400 hover:text-slate-700 font-bold px-2"
              >
                ✕
              </button>
            </div>
            <iframe
              title={previewTitle}
              srcDoc={previewHtml}
              className="w-full h-[460px] border border-slate-200 rounded-xl bg-white"
            />
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => printHtmlInPlace(previewHtml)}
                className="px-4 py-2 rounded-xl bg-amber-800 hover:bg-amber-900 text-white text-xs font-bold"
              >
                🖨️ چاپ مجدد در مرورگر
              </button>
              <button
                type="button"
                onClick={() => setPreviewHtml(null)}
                className="px-4 py-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-bold"
              >
                بستن
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
