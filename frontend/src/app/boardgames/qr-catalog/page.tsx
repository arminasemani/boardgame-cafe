'use client';

import { useState, useEffect } from 'react';
import Link from 'next/link';
import { api } from '@/lib/api';
import { Boardgame } from '@/types';
import { toPersianDigits } from '@/lib/utils';

export default function QrCatalogPage() {
  const [games, setGames] = useState<Boardgame[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function load() {
      try {
        const data = await api.boardgames.list();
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

  return (
    <div className="space-y-6">
      {/* Non-print action header */}
      <div className="print:hidden flex items-center justify-between bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
        <div>
          <h2 className="text-xl font-extrabold text-slate-800">کاتالوگ برچسب‌های QR بردگیم‌ها</h2>
          <p className="text-xs text-slate-500 mt-1">
            این برگه به گونه‌ای طراحی شده که می‌توانید مستقیماً آن را پرینت گرفته و برچسب‌های QR را روی جعبه بازی‌ها بچسبانید.
          </p>
        </div>
        <div className="flex gap-2">
          <Link
            href="/boardgames"
            className="py-2.5 px-4 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-xl text-xs font-bold transition-all"
          >
            بازگشت به بازی‌ها
          </Link>
          <button
            onClick={() => window.print()}
            className="py-2.5 px-5 bg-amber-800 hover:bg-amber-900 text-white rounded-xl text-xs font-bold shadow-md transition-all flex items-center gap-2"
          >
            <span>🖨️</span> چاپ برچسب‌ها
          </button>
        </div>
      </div>

      {loading ? (
        <div className="py-20 text-center text-slate-400 text-sm">در حال آماده‌سازی کاتالوگ و تولید کدهای QR...</div>
      ) : (
        <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-4 print:grid-cols-3 print:gap-3">
          {games.map((g) => (
            <div
              key={g.id}
              className="bg-white border-2 border-dashed border-slate-300 rounded-2xl p-4 flex flex-col items-center justify-between text-center relative break-inside-avoid print:border-black"
            >
              <div className="w-full">
                <div className="text-[10px] font-mono text-slate-400 font-bold uppercase tracking-wider mb-1">
                  کافه بردگیم • Boardgame Cafe
                </div>
                <h3 className="font-black text-sm text-slate-900">{g.persian_name}</h3>
                <div className="text-[10px] font-mono text-slate-500">{g.english_name || g.name}</div>
              </div>

              {/* QR Image */}
              <div className="my-3 p-2 bg-white border border-slate-200 rounded-xl inline-block shadow-2xs">
                {g.qr_svg ? (
                  <img src={g.qr_svg} alt={g.qr_code_identifier} className="w-32 h-32 mx-auto" />
                ) : (
                  <div className="w-32 h-32 bg-slate-100 flex items-center justify-center text-xs font-mono">
                    {g.qr_code_identifier}
                  </div>
                )}
                <div className="text-[10px] font-mono font-bold text-slate-800 mt-1">
                  کد: {g.qr_code_identifier}
                </div>
              </div>

              {/* Info footer */}
              <div className="w-full text-[10px] space-y-0.5 border-t border-slate-100 pt-2 text-slate-600">
                <div>👥 {toPersianDigits(g.min_players)} تا {toPersianDigits(g.max_players)} نفره • ⏱️ {toPersianDigits(g.estimated_play_time)} دقیقه</div>
                <div className="font-bold text-amber-900 truncate">
                  📍 {g.shelf_position?.label || 'قفسه عمومی'}
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
