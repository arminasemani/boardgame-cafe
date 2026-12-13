'use client';

import { useState, useEffect } from 'react';
import dynamic from 'next/dynamic';
import { api } from '@/lib/api';
import { Boardgame, GameSessionSegment, TableVisual } from '@/types';
import { showToast } from '@/components/Toast';
import { toPersianDigits } from '@/lib/utils';
const QrScannerModal = dynamic(() => import('@/components/QrScannerModal'), { ssr: false });

interface ChangeGameModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSuccess: () => void;
  sessionId?: number;
  tableNumber?: number | string;
  currentGameName?: string;
  table?: TableVisual | null;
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

export default function ChangeGameModal({
  isOpen,
  onClose,
  onSuccess,
  sessionId,
  tableNumber,
  currentGameName,
  table,
}: ChangeGameModalProps) {
  const [boardgames, setBoardgames] = useState<Boardgame[]>([]);
  const [loading, setLoading] = useState(false);
  const [selectedGameId, setSelectedGameId] = useState<number | ''>('');
  const [selectedGame, setSelectedGame] = useState<Boardgame | null>(null);
  const [gameMode, setGameMode] = useState<'replace' | 'add'>('replace');
  const [notes, setNotes] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [qrScannerOpen, setQrScannerOpen] = useState(false);
  const [search, setSearch] = useState('');
  const [stoppingSegmentId, setStoppingSegmentId] = useState<number | null>(null);

  const effectiveSessionId = sessionId || table?.current_session_id || (table as any)?.active_session?.id;
  const effectiveTableNumber = tableNumber || table?.table_number || '';
  const effectiveCurrentGameName = currentGameName || table?.current_boardgame_name || (table as any)?.active_session?.boardgame_name || 'در حال بازی';

  const activeSegments: GameSessionSegment[] = (table?.game_segments || []).filter((s) => s.is_active);

  useEffect(() => {
    if (isOpen) {
      loadBoardgames();
      setSelectedGameId('');
      setSelectedGame(null);
      setGameMode(activeSegments.length > 0 ? 'add' : 'replace');
      setNotes('');
      setSearch('');
      setQrScannerOpen(false);
    }
  }, [isOpen]);

  async function loadBoardgames() {
    setLoading(true);
    try {
      const data = await api.boardgames.list({ limit: 1000 });
      setBoardgames(Array.isArray(data) ? data : []);
    } catch (err: any) {
      showToast(err.message || 'خطا در بارگذاری لیست بازی‌ها', 'error');
    } finally {
      setLoading(false);
    }
  }

  async function handleStopSegment(segId: number, bgName?: string) {
    if (!confirm(`آیا از پایان بازی «${bgName || 'بردگیم'}» و بازگرداندن آن به قفسه اطمینان دارید؟ میز و سایر بازی‌های فعال باز خواهند ماند.`)) {
      return;
    }

    setStoppingSegmentId(segId);
    try {
      if (effectiveSessionId) {
        await api.sessions.stopSegment(effectiveSessionId, segId);
      } else if (table?.id) {
        await api.tables.stopSegment(table.id, segId);
      }
      showToast(`بازی «${bgName || 'بردگیم'}» با موفقیت پایان یافت و به قفسه بازگشت`, 'success');
      onSuccess();
      loadBoardgames();
    } catch (err: any) {
      showToast(err.message || 'خطا در توقف بازی', 'error');
    } finally {
      setStoppingSegmentId(null);
    }
  }

  async function handleConfirmSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedGameId) {
      showToast('لطفاً بازی مورد نظر را انتخاب یا اسکن کنید', 'error');
      return;
    }

    if (!effectiveSessionId && !table?.id) {
      showToast('شناسه نشست یا میز یافت نشد', 'error');
      return;
    }

    setSubmitting(true);
    try {
      const payload = {
        new_boardgame_id: Number(selectedGameId),
        boardgame_id: Number(selectedGameId),
        game_id: Number(selectedGameId),
        mode: gameMode,
        add_simultaneous: gameMode === 'add',
        notes: notes.trim() || undefined,
      };

      if (gameMode === 'add') {
        if (effectiveSessionId) {
          await api.sessions.addGame(effectiveSessionId, payload);
        } else if (table?.id) {
          await api.tables.addGame(table.id, payload);
        }
        showToast(`بردگیم «${selectedGame?.persian_name || selectedGame?.name || 'جدید'}» به عنوان بازی همزمان به میز اضافه شد`, 'success');
      } else {
        if (effectiveSessionId) {
          await api.sessions.changeGame(effectiveSessionId, payload);
        } else if (table?.id) {
          await api.tables.changeGame(table.id, payload);
        }
        showToast(`بازی قبلی با موفقیت به «${selectedGame?.persian_name || selectedGame?.name || 'جدید'}» تغییر یافت`, 'success');
      }

      onSuccess();
      onClose();
    } catch (err: any) {
      showToast(err.message || 'خطا در ثبت بازی', 'error');
    } finally {
      setSubmitting(false);
    }
  }

  if (!isOpen) return null;

  const normSearch = normalizeSearch(search);
  const filteredGames = boardgames.filter((bg) => {
    if (!normSearch) return true;
    const pName = normalizeSearch(bg.persian_name);
    const name = normalizeSearch(bg.name);
    const engName = normalizeSearch(bg.english_name);
    const cat = normalizeSearch(bg.category);
    const qr = normalizeSearch(bg.qr_code_identifier);
    const shelf = normalizeSearch(bg.shelf_position?.label);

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
    <>
      <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-fadeIn">
        <div className="bg-white rounded-2xl shadow-2xl max-w-lg w-full p-6 border border-slate-100 max-h-[92vh] overflow-y-auto">
          {/* Header */}
          <div className="flex items-center justify-between pb-3 border-b border-slate-100 mb-4">
            <div className="flex items-center gap-2">
              <span className="text-2xl">🎲</span>
              <div>
                <h2 className="font-extrabold text-base text-slate-900">
                  مدیریت و تغییر بردگیم میز {toPersianDigits(effectiveTableNumber)}
                </h2>
                <p className="text-xs text-slate-500">
                  بازی‌های فعلی: <span className="font-bold text-amber-900">{effectiveCurrentGameName}</span>
                </p>
              </div>
            </div>
            <button onClick={onClose} className="p-1.5 text-slate-400 hover:text-slate-700 rounded-lg">
              ✕
            </button>
          </div>

          {/* Active Boardgames on Table */}
          {activeSegments.length > 0 && (
            <div className="mb-4 p-3 bg-slate-50 border border-slate-200 rounded-xl space-y-2">
              <div className="text-[11px] font-bold text-slate-700 flex items-center gap-1.5">
                <span>🎯</span> بازی‌های در حال اجرای فعال روی این میز:
              </div>
              <div className="flex flex-wrap gap-2">
                {activeSegments.map((seg) => (
                  <div
                    key={seg.id}
                    className="flex items-center justify-between gap-2 p-2 bg-white rounded-lg border border-amber-200 text-xs font-medium shadow-2xs w-full sm:w-auto"
                  >
                    <span className="font-bold text-amber-950 flex items-center gap-1">
                      <span>🎲</span> {seg.boardgame_name || 'بردگیم'}
                    </span>
                    <button
                      type="button"
                      disabled={stoppingSegmentId === seg.id}
                      onClick={() => handleStopSegment(seg.id, seg.boardgame_name)}
                      className="px-2 py-0.5 bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 rounded text-[10px] font-bold transition-all disabled:opacity-50"
                      title="پایان این بازی و آزادسازی آن به قفسه"
                    >
                      {stoppingSegmentId === seg.id ? '...' : '⏹ پایان این بازی'}
                    </button>
                  </div>
                ))}
              </div>
            </div>
          )}

          <form onSubmit={handleConfirmSubmit} className="space-y-4">
            {/* Mode Selection */}
            <div className="p-3 bg-amber-50/80 border border-amber-200 rounded-xl space-y-2.5">
              <label className="block text-xs font-bold text-amber-950">
                ⚙️ نوع اقدام بازی جدید:
              </label>
              <div className="grid grid-cols-2 gap-2 text-xs">
                <button
                  type="button"
                  onClick={() => setGameMode('add')}
                  className={`p-2.5 rounded-lg border text-right font-bold transition-all flex flex-col gap-1 ${
                    gameMode === 'add'
                      ? 'bg-amber-800 text-white border-amber-800 shadow-xs'
                      : 'bg-white text-slate-700 border-slate-200 hover:bg-amber-50/50'
                  }`}
                >
                  <span className="flex items-center gap-1.5">
                    <span>➕</span> افزودن بازی همزمان
                  </span>
                  <span className={`text-[10px] font-normal leading-tight ${gameMode === 'add' ? 'text-amber-100' : 'text-slate-500'}`}>
                    بازی قبلی حفظ شده و بازی جدید نیز اضافه می‌شود (مثلاً ۲ به ۲ شطرنج و تخته)
                  </span>
                </button>

                <button
                  type="button"
                  onClick={() => setGameMode('replace')}
                  className={`p-2.5 rounded-lg border text-right font-bold transition-all flex flex-col gap-1 ${
                    gameMode === 'replace'
                      ? 'bg-amber-800 text-white border-amber-800 shadow-xs'
                      : 'bg-white text-slate-700 border-slate-200 hover:bg-amber-50/50'
                  }`}
                >
                  <span className="flex items-center gap-1.5">
                    <span>🔄</span> تعویض بازی قبلی
                  </span>
                  <span className={`text-[10px] font-normal leading-tight ${gameMode === 'replace' ? 'text-amber-100' : 'text-slate-500'}`}>
                    بازی قبلی بسته شده و به قفسه بازگردانده می‌شود، سپس بازی جدید فعال می‌گردد.
                  </span>
                </button>
              </div>
            </div>

            {/* Select Boardgame */}
            <div>
              <div className="flex items-center justify-between mb-1.5">
                <label className="block text-xs font-bold text-slate-700">
                  {gameMode === 'add' ? 'انتخاب بردگیم برای افزودن به میز:' : 'انتخاب بردگیم جایگزین:'}
                </label>
                <button
                  type="button"
                  onClick={() => setQrScannerOpen(true)}
                  className="py-1 px-2.5 bg-amber-600 hover:bg-amber-700 text-white rounded-lg text-xs font-bold transition-all flex items-center gap-1.5 shadow-2xs"
                >
                  <span>📷</span> اسکن QR بازی
                </button>
              </div>

              {/* Selected Game Card */}
              {selectedGame && (
                <div className="p-3 bg-amber-600 text-white rounded-xl mb-2.5 flex items-center justify-between shadow-xs">
                  <div>
                    <div className="font-extrabold text-xs">{selectedGame.persian_name || selectedGame.name}</div>
                    <div className="text-[10px] text-white/90 font-mono mt-0.5">
                      {selectedGame.qr_code_identifier} • {selectedGame.category}
                      {selectedGame.english_name && ` • ${selectedGame.english_name}`}
                    </div>
                  </div>
                  <div className="flex items-center gap-1.5">
                    {selectedGame.shelf_position && (
                      <div className="text-[10px] bg-amber-800 px-2 py-0.5 rounded text-white font-bold">
                        📍 {selectedGame.shelf_position.label}
                      </div>
                    )}
                    <button
                      type="button"
                      onClick={() => {
                        setSelectedGame(null);
                        setSelectedGameId('');
                      }}
                      className="w-5 h-5 rounded-full bg-black/20 hover:bg-black/40 flex items-center justify-center text-white text-[10px]"
                      title="حذف انتخاب"
                    >
                      ✕
                    </button>
                  </div>
                </div>
              )}

              <div className="relative mb-2">
                <input
                  type="text"
                  placeholder="جستجوی نام یا کد QR بازی..."
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  className="w-full px-3 py-2 pl-7 text-xs bg-slate-50 border border-slate-200 rounded-xl focus:bg-white font-medium"
                />
                {search && (
                  <button
                    type="button"
                    onClick={() => setSearch('')}
                    className="absolute left-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 text-xs"
                  >
                    ✕
                  </button>
                )}
              </div>

              {loading ? (
                <div className="text-xs text-slate-400 py-3 text-center">در حال بارگذاری لیست بازی‌ها...</div>
              ) : (
                <div className="max-h-48 overflow-y-auto space-y-1 border border-slate-100 rounded-xl p-1.5 bg-slate-50/50 mb-2">
                  {filteredGames.length === 0 ? (
                    <div className="text-xs text-slate-400 py-3 text-center">بازی با این مشخصات یافت نشد</div>
                  ) : (
                    filteredGames.map((bg) => {
                      const isSel = selectedGameId === bg.id;
                      return (
                        <div
                          key={bg.id}
                          onClick={() => {
                            setSelectedGameId(bg.id);
                            setSelectedGame(bg);
                          }}
                          className={`p-2 rounded-lg cursor-pointer text-xs flex items-center justify-between transition-all ${
                            isSel
                              ? 'bg-amber-600 text-white font-bold'
                              : 'bg-white hover:bg-amber-50 text-slate-800 border border-slate-100'
                          }`}
                        >
                          <div className="flex items-center gap-1.5">
                            <span>🎲</span>
                            <div>
                              <span className="font-bold">{bg.persian_name || bg.name}</span>
                              {bg.english_name && (
                                <span className={`text-[10px] mr-1 ${isSel ? 'text-white/80' : 'text-slate-400'}`}>
                                  ({bg.english_name})
                                </span>
                              )}
                              <span className={`text-[10px] font-mono mr-1.5 px-1 py-0.2 rounded ${isSel ? 'bg-white/20' : 'bg-slate-100 text-slate-500'}`}>
                                {bg.qr_code_identifier}
                              </span>
                            </div>
                          </div>
                          {bg.shelf_position && (
                            <span className={`text-[10px] px-1.5 py-0.5 rounded ${isSel ? 'bg-amber-800 text-white' : 'bg-slate-100 text-slate-600'}`}>
                              {bg.shelf_position.label}
                            </span>
                          )}
                        </div>
                      );
                    })
                  )}
                </div>
              )}
            </div>

            <div>
              <label className="block text-xs font-bold text-slate-700 mb-1">توضیحات یا یادداشت (اختیاری):</label>
              <input
                type="text"
                placeholder="دلیل تغییر یا افزودن بازی، درخواست بازیکنان و..."
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                className="w-full px-3 py-2 text-xs bg-slate-50 border border-slate-200 rounded-xl focus:bg-white"
              />
            </div>

            <div className="flex gap-2 pt-2 border-t border-slate-100">
              <button
                type="button"
                onClick={onClose}
                className="flex-1 py-2.5 px-3 bg-slate-100 hover:bg-slate-200 text-slate-600 rounded-xl text-xs font-bold"
              >
                انصراف
              </button>
              <button
                type="submit"
                disabled={submitting || !selectedGameId}
                className="flex-1 py-2.5 px-3 bg-amber-800 hover:bg-amber-900 text-white rounded-xl text-xs font-bold shadow-xs disabled:opacity-50 flex items-center justify-center gap-1.5"
              >
                {submitting ? 'در حال ثبت...' : gameMode === 'add' ? '➕ تایید و افزودن بازی' : '🔄 تایید و تعویض بازی'}
              </button>
            </div>
          </form>
        </div>
      </div>

      <QrScannerModal
        isOpen={qrScannerOpen}
        onClose={() => setQrScannerOpen(false)}
        onScanSuccess={(game) => {
          setSelectedGameId(game.id);
          setSelectedGame(game);
          setSearch('');
        }}
        availableGames={boardgames}
        title={`اسکن QR بازی برای میز ${toPersianDigits(effectiveTableNumber)}`}
      />
    </>
  );
}
