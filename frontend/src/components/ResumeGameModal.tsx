'use client';

import { useState, useEffect } from 'react';
import dynamic from 'next/dynamic';
import { api } from '@/lib/api';
import { Boardgame, TableVisual } from '@/types';
import { showToast } from '@/components/Toast';
import { toPersianDigits } from '@/lib/utils';
const QrScannerModal = dynamic(() => import('@/components/QrScannerModal'), { ssr: false });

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
  const [resumeMode, setResumeMode] = useState<'current' | 'change'>('current');
  const [selectedGameId, setSelectedGameId] = useState<number | ''>('');
  const [selectedGame, setSelectedGame] = useState<Boardgame | null>(null);
  const [notes, setNotes] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [search, setSearch] = useState('');
  const [qrScannerOpen, setQrScannerOpen] = useState(false);

  const currentGameName =
    table.current_boardgame_name ||
    (table as any)?.boardgame?.persian_name ||
    'بازی قبلی';

  useEffect(() => {
    if (isOpen) {
      loadBoardgames();
      setResumeMode('current');
      setSelectedGameId('');
      setSelectedGame(null);
      setNotes('');
      setSearch('');
      setQrScannerOpen(false);
    }
  }, [isOpen]);

  async function loadBoardgames() {
    setLoadingGames(true);
    try {
      const data = await api.boardgames.list({ limit: 1000 });
      setBoardgames(Array.isArray(data) ? data : []);
    } catch (err: any) {
      showToast(err.message || 'خطا در دریافت لیست بازی‌ها', 'error');
    } finally {
      setLoadingGames(false);
    }
  }

  function handleSelectGame(game: Boardgame) {
    setSelectedGameId(game.id);
    setSelectedGame(game);
  }

  function handleScanSuccess(gameOrCode: Boardgame | string) {
    // QrScannerModal resolves a scanned code to a Boardgame and passes the object;
    // keep accepting a raw string for manual-code callers.
    if (typeof gameOrCode !== 'string') {
      handleSelectGame(gameOrCode);
      setResumeMode('change');
      showToast(`بازی «${gameOrCode.persian_name}» با موفقیت شناسایی و انتخاب شد`, 'success');
      setQrScannerOpen(false);
      return;
    }
    const cleanCode = gameOrCode.trim();
    const found = boardgames.find(
      (bg) =>
        bg.barcode === cleanCode ||
        bg.qr_code === cleanCode ||
        String(bg.id) === cleanCode ||
        normalizeSearch(bg.persian_name) === normalizeSearch(cleanCode) ||
        normalizeSearch(bg.name) === normalizeSearch(cleanCode)
    );

    if (found) {
      handleSelectGame(found);
      setResumeMode('change');
      showToast(`بازی «${found.persian_name}» با موفقیت شناسایی و انتخاب شد`, 'success');
      setQrScannerOpen(false);
    } else {
      showToast(`بردگیمی با بارکد/کد «${cleanCode}» یافت نشد`, 'error');
    }
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();

    if (resumeMode === 'change' && !selectedGameId) {
      showToast('لطفاً بازی جدید مورد نظر را انتخاب نمایید', 'error');
      return;
    }

    setSubmitting(true);
    try {
      const payload: { boardgame_id?: number; notes?: string } = {};
      if (resumeMode === 'change' && selectedGameId) {
        payload.boardgame_id = Number(selectedGameId);
      }
      if (notes.trim()) {
        payload.notes = notes.trim();
      }

      if (table.current_session_id) {
        await api.sessions.resumeGame(table.current_session_id, payload);
      } else {
        await api.tables.resumeGame(table.id, payload);
      }

      const activeGameTitle =
        resumeMode === 'change' && selectedGame
          ? selectedGame.persian_name
          : currentGameName;

      showToast(
        `بازی «${activeGameTitle}» روی میز شماره ${toPersianDigits(table.table_number)} با موفقیت ادامه یافت`,
        'success'
      );
      onSuccess();
      onClose();
    } catch (err: any) {
      showToast(err.message || 'خطا در ادامه بازی', 'error');
    } finally {
      setSubmitting(false);
    }
  }

  if (!isOpen) return null;

  const filteredGames = boardgames.filter((bg) => {
    if (!search.trim()) return true;
    const term = normalizeSearch(search);
    return (
      normalizeSearch(bg.name).includes(term) ||
      normalizeSearch(bg.persian_name).includes(term) ||
      normalizeSearch(bg.barcode).includes(term) ||
      normalizeSearch(bg.category).includes(term)
    );
  });

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-950/70 backdrop-blur-xs animate-in fade-in duration-200"
      dir="rtl"
    >
      <div className="relative w-full max-w-xl max-h-[90vh] flex flex-col bg-white dark:bg-slate-900 rounded-3xl shadow-2xl border border-slate-200 dark:border-slate-800 overflow-hidden">
        {/* Header */}
        <div className="flex items-center justify-between p-5 border-b border-slate-100 dark:border-slate-800 bg-amber-50/60 dark:bg-amber-950/30">
          <div className="flex items-center gap-3">
            <span className="text-2xl">▶️</span>
            <div>
              <h3 className="font-black text-lg text-slate-900 dark:text-slate-100">
                ادامه بازی روی میز شماره {toPersianDigits(table.table_number)}
              </h3>
              <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                تایمر بازی برای بازیکنان مجدداً فعال خواهد شد.
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-2 text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 rounded-xl hover:bg-slate-100 dark:hover:bg-slate-800 transition-all"
          >
            ✕
          </button>
        </div>

        {/* Form Body */}
        <form onSubmit={handleSubmit} className="flex-1 overflow-y-auto p-5 space-y-5">
          {/* Mode Switcher */}
          <div className="space-y-2">
            <label className="block text-xs font-bold text-slate-700 dark:text-slate-300">
              نحوه ادامه بازی:
            </label>
            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                onClick={() => setResumeMode('current')}
                className={`p-3 rounded-2xl border text-right transition-all flex flex-col justify-between ${
                  resumeMode === 'current'
                    ? 'bg-amber-500/10 border-amber-500 ring-2 ring-amber-500/30 text-amber-900 dark:text-amber-200'
                    : 'bg-slate-50 dark:bg-slate-800/60 border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-300 hover:border-slate-300'
                }`}
              >
                <div className="font-bold text-xs">ادامه با همان بازی قبلی</div>
                <div className="text-[11px] text-slate-500 dark:text-slate-400 mt-1 font-medium truncate">
                  «{currentGameName}»
                </div>
              </button>

              <button
                type="button"
                onClick={() => setResumeMode('change')}
                className={`p-3 rounded-2xl border text-right transition-all flex flex-col justify-between ${
                  resumeMode === 'change'
                    ? 'bg-amber-500/10 border-amber-500 ring-2 ring-amber-500/30 text-amber-900 dark:text-amber-200'
                    : 'bg-slate-50 dark:bg-slate-800/60 border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-300 hover:border-slate-300'
                }`}
              >
                <div className="font-bold text-xs">انتخاب بازی جدید برای ادامه</div>
                <div className="text-[11px] text-slate-500 dark:text-slate-400 mt-1 font-medium">
                  تغییر بردگیم از قفسه
                </div>
              </button>
            </div>
          </div>

          {/* New Game Picker if change mode */}
          {resumeMode === 'change' && (
            <div className="space-y-3 bg-slate-50 dark:bg-slate-800/50 p-4 rounded-2xl border border-slate-200/80 dark:border-slate-700">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold text-slate-700 dark:text-slate-300">
                  جستجو یا اسکن بارکد بردگیم:
                </span>
                <button
                  type="button"
                  onClick={() => setQrScannerOpen(true)}
                  className="px-2.5 py-1 bg-amber-500 hover:bg-amber-600 text-white rounded-lg text-xs font-bold transition-all flex items-center gap-1.5 shadow-2xs"
                >
                  <span>📷</span> اسکن QR/بارکد
                </button>
              </div>

              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="نام بردگیم یا دسته‌بندی..."
                className="w-full px-3 py-2 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-xl text-xs text-slate-800 dark:text-slate-100"
              />

              <div className="max-h-48 overflow-y-auto space-y-1.5 pr-0.5">
                {loadingGames ? (
                  <div className="py-6 text-center text-xs text-slate-400">در حال لود بردگیم‌ها...</div>
                ) : filteredGames.length === 0 ? (
                  <div className="py-6 text-center text-xs text-slate-400">بردگیمی یافت نشد.</div>
                ) : (
                  filteredGames.map((bg) => {
                    const isSelected = selectedGameId === bg.id;
                    const isAvailable = bg.status === 'Available';
                    return (
                      <div
                        key={bg.id}
                        onClick={() => handleSelectGame(bg)}
                        className={`p-2.5 rounded-xl border cursor-pointer transition-all flex items-center justify-between text-xs ${
                          isSelected
                            ? 'bg-amber-600 text-white border-amber-600 shadow-2xs'
                            : 'bg-white dark:bg-slate-900 border-slate-200 dark:border-slate-800 hover:bg-slate-50 dark:hover:bg-slate-800/70 text-slate-800 dark:text-slate-200'
                        }`}
                      >
                        <div className="font-bold">{bg.persian_name || bg.name}</div>
                        <div className="flex items-center gap-2 text-[10px]">
                          <span className={isSelected ? 'text-amber-100' : 'text-slate-400'}>
                            {bg.category || 'عمومی'}
                          </span>
                          <span
                            className={`px-1.5 py-0.5 rounded-md font-bold ${
                              isSelected
                                ? 'bg-white/20 text-white'
                                : isAvailable
                                ? 'bg-teal-50 text-emerald-700 dark:bg-teal-950 dark:text-emerald-400'
                                : 'bg-slate-100 text-slate-500 dark:bg-slate-800'
                            }`}
                          >
                            {bg.status || 'موجود'}
                          </span>
                        </div>
                      </div>
                    );
                  })
                )}
              </div>

              {selectedGame && (
                <div className="text-xs text-amber-800 dark:text-amber-300 font-bold bg-amber-50 dark:bg-amber-950/40 p-2.5 rounded-xl border border-amber-200 dark:border-amber-900 flex items-center justify-between">
                  <span>بازی انتخاب‌شده:</span>
                  <span>«{selectedGame.persian_name}»</span>
                </div>
              )}
            </div>
          )}

          {/* Notes field */}
          <div className="space-y-1.5">
            <label className="block text-xs font-bold text-slate-700 dark:text-slate-300">
              یادداشت (اختیاری):
            </label>
            <input
              type="text"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="مثال: از سرگیری بازی پس از تایم استراحت"
              className="w-full px-3 py-2 bg-slate-50 dark:bg-slate-800/70 border border-slate-200 dark:border-slate-700 rounded-xl text-xs text-slate-800 dark:text-slate-100"
            />
          </div>

          {/* Action Buttons */}
          <div className="flex items-center gap-2.5 pt-3 border-t border-slate-100 dark:border-slate-800">
            <button
              type="button"
              onClick={onClose}
              className="flex-1 py-2.5 px-4 bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 rounded-xl text-xs font-bold transition-all"
            >
              انصراف
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="flex-1 py-2.5 px-4 bg-amber-600 hover:bg-amber-700 text-white rounded-xl text-xs font-bold transition-all flex items-center justify-center gap-1.5 shadow-md disabled:opacity-50"
            >
              <span>▶️</span>
              <span>{submitting ? 'در حال ثبت...' : 'ادامه بازی و فعال‌سازی تایمر'}</span>
            </button>
          </div>
        </form>
      </div>

      {/* QR Scanner Modal */}
      {qrScannerOpen && (
        <QrScannerModal
          isOpen={qrScannerOpen}
          onClose={() => setQrScannerOpen(false)}
          onScanSuccess={handleScanSuccess}
        />
      )}
    </div>
  );
}
