'use client';

import { useState, useEffect } from 'react';
import { api } from '@/lib/api';
import { Boardgame, TableVisual, GameSessionSegment } from '@/types';
import { showToast } from '@/components/Toast';
import { toPersianDigits } from '@/lib/utils';
import QrScannerModal from '@/components/QrScannerModal';

interface ChangeGameModalProps {
  table?: TableVisual | null;
  sessionId?: number;
  tableNumber?: string | number;
  currentGameName?: string;
  isOpen: boolean;
  onClose: () => void;
  onSuccess: () => void;
}

export default function ChangeGameModal({
  table,
  sessionId,
  tableNumber,
  currentGameName,
  isOpen,
  onClose,
  onSuccess,
}: ChangeGameModalProps) {
  const [boardgames, setBoardgames] = useState<Boardgame[]>([]);
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [stoppingSegmentId, setStoppingSegmentId] = useState<number | null>(null);
  const [search, setSearch] = useState('');
  const [selectedGameId, setSelectedGameId] = useState<number | ''>('');
  const [selectedGame, setSelectedGame] = useState<Boardgame | null>(null);
  const [gameMode, setGameMode] = useState<'add' | 'replace'>('add');
  const [notes, setNotes] = useState('');
  const [qrScannerOpen, setQrScannerOpen] = useState(false);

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
      const data = await api.boardgames.list({ status: 'Available' });
      setBoardgames(data);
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
        showToast(`بردگیم «${selectedGame?.persian_name || 'جدید'}» به عنوان بازی همزمان به میز اضافه شد`, 'success');
      } else {
        if (effectiveSessionId) {
          await api.sessions.changeGame(effectiveSessionId, payload);
        } else if (table?.id) {
          await api.tables.changeGame(table.id, payload);
        }
        showToast(`بازی قبلی با موفقیت به «${selectedGame?.persian_name || 'جدید'}» تغییر یافت`, 'success');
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

  const filteredGames = boardgames.filter(
    (bg) =>
      bg.persian_name.toLowerCase().includes(search.toLowerCase()) ||
      bg.name.toLowerCase().includes(search.toLowerCase()) ||
      bg.qr_code_identifier.toLowerCase().includes(search.toLowerCase())
  );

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
                    <div className="font-extrabold text-xs">{selectedGame.persian_name}</div>
                    <div className="text-[10px] text-white/90 font-mono mt-0.5">
                      {selectedGame.qr_code_identifier} • {selectedGame.category}
                    </div>
                  </div>
                  {selectedGame.shelf_position && (
                    <div className="text-[10px] bg-amber-800 px-2 py-0.5 rounded text-white font-bold">
                      📍 {selectedGame.shelf_position.label}
                    </div>
                  )}
                </div>
              )}

              <input
                type="text"
                placeholder="جستجوی نام یا کد QR بازی..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                className="w-full px-3 py-2 text-xs bg-slate-50 border border-slate-200 rounded-xl mb-2 focus:bg-white font-medium"
              />
              {loading ? (
                <div className="text-xs text-slate-400 py-3 text-center">در حال بارگذاری لیست بازی‌ها...</div>
              ) : (
                <select
                  required
                  value={selectedGameId}
                  onChange={(e) => {
                    const id = e.target.value ? Number(e.target.value) : '';
                    setSelectedGameId(id);
                    setSelectedGame(boardgames.find((b) => b.id === id) || null);
                  }}
                  className="w-full px-3 py-2 text-xs bg-slate-50 border border-slate-200 rounded-xl focus:bg-white font-medium"
                >
                  <option value="">انتخاب بازی ({toPersianDigits(filteredGames.length)} بازی در دسترس)...</option>
                  {filteredGames.map((bg) => (
                    <option key={bg.id} value={bg.id}>
                      {bg.persian_name} ({bg.name}) [{bg.qr_code_identifier}] — {toPersianDigits(bg.min_players)} تا {toPersianDigits(bg.max_players)} نفره
                    </option>
                  ))}
                </select>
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
