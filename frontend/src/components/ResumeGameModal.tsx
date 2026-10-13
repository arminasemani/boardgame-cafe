'use client';

import { useState, useEffect } from 'react';
import { api } from '@/lib/api';
import { Boardgame, TableVisual } from '@/types';
import { showToast } from '@/components/Toast';
import { toPersianDigits } from '@/lib/utils';

interface ResumeGameModalProps {
  table: TableVisual;
  isOpen: boolean;
  onClose: () => void;
  onSuccess: () => void;
}

function normalizeSearch(text: string | null | undefined): string {
  if (!text) return '';
  return String(text)
    .toLowerCase()
    .replace(/[\u200B-\u200D\uFEFF]/g, '')
    .replace(/[ي]/g, 'ی')
    .replace(/[ك]/g, 'ک')
    .replace(/[ة]/g, 'ه')
    .replace(/[۰-۹]/g, (d) => String('۰۱۲۳۴۵۶۷۸۹'.indexOf(d)))
    .replace(/[٠-٩]/g, (d) => String('٠١٢٣٤٥٦٧٨٩'.indexOf(d)))
    .trim();
}

export default function ResumeGameModal({
  table,
  isOpen,
  onClose,
  onSuccess,
}: ResumeGameModalProps) {
  const [boardgames, setBoardgames] = useState<Boardgame[]>([]);
  const [loadingGames, setLoadingGames] = useState(false);
  const [selectedGame, setSelectedGame] = useState<Boardgame | null>(null);
  const [searchGame, setSearchGame] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const prevGameName =
    table.current_boardgame_name ||
    (table as any)?.active_session?.boardgame_name ||
    'بردگیم قبلی';

  useEffect(() => {
    if (isOpen) {
      loadBoardgames();
      setSelectedGame(null);
      setSearchGame('');
    }
  }, [isOpen]);

  async function loadBoardgames() {
    setLoadingGames(true);
    try {
      const data = await api.boardgames.list({ limit: 1000 });
      setBoardgames(Array.isArray(data) ? data : []);
    } catch (err: any) {
      showToast(err.message || 'خطا در دریافت لیست بردگیم‌ها', 'error');
    } finally {
      setLoadingGames(false);
    }
  }

  async function handleResumeSameGame() {
    setSubmitting(true);
    try {
      if (table.current_session_id) {
        await api.sessions.resumeGame(table.current_session_id);
      } else {
        await api.tables.resumeGame(table.id);
      }
      showToast(`بازی میز شماره ${table.table_number} با موفقیت ادامه یافت`, 'success');
      onSuccess();
      onClose();
    } catch (err: any) {
      showToast(err.message || 'خطا در ادامه بازی', 'error');
    } finally {
      setSubmitting(false);
    }
  }

  async function handleResumeWithSelectedGame() {
    if (!selectedGame) {
      showToast('لطفاً یک بردگیم برای ادامه بازی انتخاب کنید', 'error');
      return;
    }
    setSubmitting(true);
    try {
      const payload = { boardgame_id: selectedGame.id };
      if (table.current_session_id) {
        await api.sessions.resumeGame(table.current_session_id, payload);
      } else {
        await api.tables.resumeGame(table.id, payload);
      }
      showToast(`بازی «${selectedGame.persian_name || selectedGame.name}» روی میز شماره ${table.table_number} فعال و ادامه یافت`, 'success');
      onSuccess();
      onClose();
    } catch (err: any) {
      showToast(err.message || 'خطا در ادامه بازی', 'error');
    } finally {
      setSubmitting(false);
    }
  }

  if (!isOpen) return null;

  const normSearch = normalizeSearch(searchGame);
  const filteredGames = boardgames.filter((g) => {
    if (!normSearch) return true;
    const pName = normalizeSearch(g.persian_name);
    const name = normalizeSearch(g.name);
    const engName = normalizeSearch(g.english_name);
    const cat = normalizeSearch(g.category);
    const qr = normalizeSearch(g.qr_code_identifier);
    const shelf = normalizeSearch(g.shelf_position?.label);

    return (
      pName.includes(normSearch) ||
      name.includes(normSearch) ||
      engName.includes(normSearch) ||
      cat.includes(normSearch) ||
      qr.includes(normSearch) ||
      shelf.includes(normSearch)
    );
  });

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-fadeIn">
      <div className="bg-white rounded-2xl shadow-2xl max-w-lg w-full p-6 border border-slate-100 max-h-[92vh] overflow-y-auto">
        {/* Header */}
        <div className="flex items-center justify-between pb-3 border-b border-slate-100 mb-4">
          <div className="flex items-center gap-2">
            <span className="text-2xl">▶️</span>
            <div>
              <h2 className="font-extrabold text-base text-slate-900">
                ادامه بازی روی میز شماره {toPersianDigits(table.table_number)}
              </h2>
              <p className="text-xs text-slate-500">
                لطفاً بردگیمی که برای ادامه بازی در نظر گرفته شده است را مشخص نمایید:
              </p>
            </div>
          </div>
          <button onClick={onClose} className="p-1.5 text-slate-400 hover:text-slate-700 rounded-lg">
            ✕
          </button>
        </div>

        {/* Option 1: Continue with same previous game */}
        <div className="mb-5 p-3.5 bg-emerald-50/80 border border-emerald-200 rounded-xl space-y-2">
          <div className="text-xs font-bold text-emerald-950 flex items-center gap-1.5">
            <span>🎲</span> گزینه ۱: ادامه با همان بازی قبلی
          </div>
          <p className="text-[11px] text-emerald-800 leading-relaxed">
            اگر بازیکنان قصد دارند همان بازی قبل از توقف را ادامه دهند، روی دکمه زیر کلیک کنید:
          </p>
          <button
            type="button"
            disabled={submitting}
            onClick={handleResumeSameGame}
            className="w-full py-2.5 px-4 bg-emerald-700 hover:bg-emerald-800 text-white rounded-xl text-xs font-extrabold shadow-xs transition-all flex items-center justify-center gap-2 disabled:opacity-50"
          >
            <span>▶️</span> ادامه با «{prevGameName}»
          </button>
        </div>

        {/* Option 2: Select another game */}
        <div className="space-y-3">
          <div className="text-xs font-bold text-slate-800 flex items-center gap-1.5">
            <span>🔄</span> گزینه ۲: انتخاب یا تعویض به یک بردگیم دیگر برای ادامه
          </div>

          {/* Selected Game Card */}
          {selectedGame && (
            <div className="p-3 bg-gradient-to-l from-amber-500 to-amber-600 text-white rounded-xl flex items-center justify-between shadow-xs animate-fadeIn">
              <div>
                <div className="font-extrabold text-xs">{selectedGame.persian_name || selectedGame.name}</div>
                <div className="text-[10px] text-white/90 font-mono mt-0.5">
                  {selectedGame.qr_code_identifier} • {selectedGame.category}
                  {selectedGame.english_name && ` • ${selectedGame.english_name}`}
                </div>
              </div>
              <button
                type="button"
                onClick={() => setSelectedGame(null)}
                className="w-5 h-5 rounded-full bg-black/20 hover:bg-black/40 flex items-center justify-center text-white text-[10px]"
                title="حذف انتخاب"
              >
                ✕
              </button>
            </div>
          )}

          <div className="relative">
            <input
              type="text"
              placeholder="جستجوی نام یا کد QR بردگیم جدید..."
              value={searchGame}
              onChange={(e) => setSearchGame(e.target.value)}
              className="w-full px-3 py-2 pl-7 text-xs bg-slate-50 border border-slate-200 rounded-xl focus:bg-white font-medium"
            />
            {searchGame && (
              <button
                type="button"
                onClick={() => setSearchGame('')}
                className="absolute left-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 text-xs"
              >
                ✕
              </button>
            )}
          </div>

          <div className="max-h-48 overflow-y-auto space-y-1 border border-slate-100 rounded-xl p-1.5 bg-slate-50/50">
            {loadingGames ? (
              <div className="text-xs text-slate-400 py-4 text-center flex items-center justify-center gap-2">
                <span className="animate-spin text-base">⏳</span>
                <span>در حال دریافت لیست بازی‌ها...</span>
              </div>
            ) : filteredGames.length === 0 ? (
              <div className="text-xs text-slate-400 py-4 text-center">بازی با این مشخصات یافت نشد</div>
            ) : (
              filteredGames.map((game) => {
                const isSelected = selectedGame?.id === game.id;
                return (
                  <div
                    key={game.id}
                    onClick={() => setSelectedGame(game)}
                    className={`p-2 rounded-lg cursor-pointer text-xs flex items-center justify-between transition-all ${
                      isSelected
                        ? 'bg-amber-600 text-white font-bold'
                        : 'bg-white hover:bg-amber-50 text-slate-800 border border-slate-100'
                    }`}
                  >
                    <div className="flex items-center gap-1.5">
                      <span>🎲</span>
                      <div>
                        <span className="font-bold">{game.persian_name || game.name}</span>
                        {game.english_name && (
                          <span className={`text-[10px] mr-1 ${isSelected ? 'text-white/80' : 'text-slate-400'}`}>
                            ({game.english_name})
                          </span>
                        )}
                        <span className={`text-[10px] font-mono mr-1.5 px-1 py-0.2 rounded ${isSelected ? 'bg-white/20' : 'bg-slate-100 text-slate-500'}`}>
                          {game.qr_code_identifier}
                        </span>
                      </div>
                    </div>
                    {game.shelf_position && (
                      <span className={`text-[10px] px-1.5 py-0.5 rounded ${isSelected ? 'bg-amber-800 text-white' : 'bg-slate-100 text-slate-600'}`}>
                        {game.shelf_position.label}
                      </span>
                    )}
                  </div>
                );
              })
            )}
          </div>

          <div className="pt-3 border-t border-slate-100 flex gap-2">
            <button
              type="button"
              onClick={onClose}
              className="flex-1 py-2.5 px-3 bg-slate-100 hover:bg-slate-200 text-slate-600 rounded-xl text-xs font-bold"
            >
              انصراف
            </button>
            <button
              type="button"
              disabled={submitting || !selectedGame}
              onClick={handleResumeWithSelectedGame}
              className="flex-1 py-2.5 px-3 bg-amber-800 hover:bg-amber-900 text-white rounded-xl text-xs font-bold shadow-xs disabled:opacity-50 flex items-center justify-center gap-1.5"
            >
              {submitting ? 'در حال ثبت...' : 'تایید و ادامه بازی با بردگیم انتخابی'}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
