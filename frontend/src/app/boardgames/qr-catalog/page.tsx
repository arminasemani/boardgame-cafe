'use client';

import { useState, useEffect } from 'react';
import Link from 'next/link';
import { api } from '@/lib/api';
import { Boardgame } from '@/types';
import { toPersianDigits } from '@/lib/utils';
import { useSettingsContext } from '@/lib/settingsContext';

export default function QrCatalogPage() {
  const settingsContext = useSettingsContext();
  const [games, setGames] = useState<Boardgame[]>([]);
  const [loading, setLoading] = useState(true);
  const [itemsPerPage, setItemsPerPage] = useState<number>(6); // Default 6 (2x3) fits A4 without splitting
  const [cafeName, setCafeName] = useState<string>('کافه بردگیم');

  useEffect(() => {
    try {
      const cached = localStorage.getItem('cafe_name');
      if (cached) setCafeName(cached);
    } catch (_) {}

  }, []);

  useEffect(() => {
    const name = settingsContext?.settings?.cafe_name;
    if (name) setCafeName(name);
  }, [settingsContext?.settings?.cafe_name]);

  useEffect(() => {
    async function load() {
      try {
        const data = await api.boardgames.list({ limit: 1000 });
        if (data && data.length > 0 && data[0].qr_svg) {
          setGames(data);
        } else {
          // Fallback to fetch details if qr_svg is not populated on list
          const detailedGames = await Promise.all(
            data.map((g) => api.boardgames.get(g.id).catch(() => g))
          );
          setGames(detailedGames);
        }
      } catch {
        // Ignored
      } finally {
        setLoading(false);
      }
    }
    load();
  }, []);

  // Partition games into complete pages (Issue 2 Fix: exactly itemsPerPage per sheet, never cut in half)
  const pages: Boardgame[][] = [];
  for (let i = 0; i < games.length; i += itemsPerPage) {
    pages.push(games.slice(i, i + itemsPerPage));
  }

  return (
    <div className="space-y-6">
      {/* Non-print action header & sticker sheet controls */}
      <div className="print:hidden flex flex-col sm:flex-row sm:items-center justify-between gap-4 bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
        <div>
          <h2 className="text-xl font-extrabold text-slate-800">کاتالوگ برچسب‌های QR بردگیم‌ها</h2>
          <p className="text-xs text-slate-500 mt-1">
            برچسب‌ها به صورت برگه‌بندی استاندارد صفحه‌بندی شده‌اند تا هیچ کد QR در چاپ نصف نشود و روی هر برگه کامل چاپ شود.
          </p>
        </div>

        <div className="flex items-center gap-2 flex-wrap">
          {/* Sticker Density Selector */}
          <div className="flex items-center gap-1 bg-slate-50 p-1 rounded-xl border border-slate-200 text-xs">
            <span className="text-[11px] text-slate-500 px-2 font-bold">تعداد در هر صفحه:</span>
            <button
              type="button"
              onClick={() => setItemsPerPage(6)}
              className={`px-2.5 py-1.5 rounded-lg font-bold transition-all ${
                itemsPerPage === 6
                  ? 'bg-amber-800 text-white shadow-xs'
                  : 'text-slate-600 hover:bg-slate-200'
              }`}
            >
              ۶ تایی (۲×۳ بزرگ)
            </button>
            <button
              type="button"
              onClick={() => setItemsPerPage(8)}
              className={`px-2.5 py-1.5 rounded-lg font-bold transition-all ${
                itemsPerPage === 8
                  ? 'bg-amber-800 text-white shadow-xs'
                  : 'text-slate-600 hover:bg-slate-200'
              }`}
            >
              ۸ تایی (۲×۴ متوسط)
            </button>
            <button
              type="button"
              onClick={() => setItemsPerPage(9)}
              className={`px-2.5 py-1.5 rounded-lg font-bold transition-all ${
                itemsPerPage === 9
                  ? 'bg-amber-800 text-white shadow-xs'
                  : 'text-slate-600 hover:bg-slate-200'
              }`}
            >
              ۹ تایی (۳×۳ فشرده)
            </button>
          </div>

          <Link
            href="/boardgames"
            className="py-2 px-3 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-xl text-xs font-bold transition-all"
          >
            بازگشت به بازی‌ها
          </Link>

          <button
            onClick={() => window.print()}
            className="py-2 px-4 bg-amber-800 hover:bg-amber-900 text-white rounded-xl text-xs font-bold shadow-md transition-all flex items-center gap-1.5"
          >
            <span>🖨️</span> چاپ برچسب‌ها ({toPersianDigits(pages.length)} صفحه)
          </button>
        </div>
      </div>

      {loading ? (
        <div className="py-20 text-center text-slate-400 text-sm">در حال آماده‌سازی کاتالوگ و تولید کدهای QR...</div>
      ) : (
        <div className="space-y-8 print:space-y-0">
          {pages.map((pageGames, pageIdx) => (
            <div
              key={pageIdx}
              className="qr-print-sheet bg-white p-4 sm:p-5 rounded-2xl border border-slate-200 shadow-xs print:p-0 print:border-none print:shadow-none print:m-0"
              style={{
                pageBreakAfter: pageIdx < pages.length - 1 ? 'always' : 'auto',
                breakAfter: pageIdx < pages.length - 1 ? 'page' : 'auto',
                pageBreakInside: 'avoid',
                breakInside: 'avoid',
              }}
            >
              {/* Screen & Print Sheet Header */}
              <div className="text-xs font-bold text-slate-600 print:text-black pb-2 mb-3 border-b border-slate-200 print:border-black flex items-center justify-between">
                <span className="flex items-center gap-1.5">
                  <span className="print:hidden">📄</span>
                  <span>{cafeName} — کاتالوگ برچسب‌های QR بردگیم‌ها</span>
                </span>
                <span className="font-mono text-amber-900 print:text-black bg-amber-50 print:bg-transparent border border-amber-200 print:border-black px-2 py-0.5 rounded-full text-[11px] print:text-[9.5pt]">
                  صفحه {toPersianDigits(pageIdx + 1)} از {toPersianDigits(pages.length)} ({toPersianDigits(pageGames.length)} برچسب)
                </span>
              </div>

              {/* Grid of QR cards for this sheet */}
              <div className={`grid gap-3 sm:gap-4 ${
                itemsPerPage === 6 ? 'grid-cols-2 print:grid-cols-2 print:gap-4' :
                itemsPerPage === 8 ? 'grid-cols-2 sm:grid-cols-4 print:grid-cols-2 print:gap-3' :
                'grid-cols-3 print:grid-cols-3 print:gap-2.5'
              }`}>
                {pageGames.map((g) => (
                  <div
                    key={g.id}
                    className="qr-card-item bg-white border-2 border-dashed border-slate-300 rounded-xl p-3 flex flex-col items-center justify-between text-center relative print:border-black print:rounded-lg print:p-3"
                    style={{ pageBreakInside: 'avoid', breakInside: 'avoid' }}
                  >
                    <div className="w-full">
                      <div className="text-[10px] print:text-[9.5pt] font-mono text-slate-500 font-bold uppercase tracking-wider mb-0.5 print:text-black">
                        {cafeName} • Boardgame Cafe
                      </div>
                      <h3 className="font-black text-xs sm:text-sm print:text-[11.5pt] text-slate-900 print:text-black leading-snug line-clamp-1">{g.persian_name}</h3>
                      <div className="text-[10px] print:text-[9.5pt] font-mono text-slate-600 print:text-black truncate">{g.english_name || g.name}</div>
                    </div>

                    {/* QR Image */}
                    <div className="my-2 p-1.5 bg-white border border-slate-200 rounded-lg inline-block print:border-black shadow-2xs">
                      {g.qr_svg ? (
                        <img src={g.qr_svg} alt={g.qr_code_identifier} className="w-24 h-24 sm:w-28 sm:h-28 print:w-28 print:h-28 mx-auto object-contain" />
                      ) : (
                        <div className="w-24 h-24 sm:w-28 sm:h-28 print:w-28 print:h-28 bg-slate-100 flex items-center justify-center text-xs font-mono">
                          {g.qr_code_identifier}
                        </div>
                      )}
                      <div className="text-[10px] print:text-[10pt] font-mono font-bold text-slate-900 print:text-black mt-1">
                        کد: {g.qr_code_identifier}
                      </div>
                    </div>

                    {/* Info footer */}
                    <div className="w-full text-[10px] print:text-[9.5pt] space-y-0.5 border-t border-slate-200 print:border-black pt-1.5 text-slate-700 print:text-black">
                      <div className="font-medium">👥 {toPersianDigits(g.min_players)} تا {toPersianDigits(g.max_players)} نفره • ⏱️ {toPersianDigits(g.estimated_play_time)} دقیقه</div>
                      <div className="font-bold text-amber-900 print:text-black truncate">
                        📍 موقعیت: {g.shelf_position?.label || 'قفسه عمومی'}
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
