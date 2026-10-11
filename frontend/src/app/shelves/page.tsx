'use client';

import { useState, useEffect } from 'react';
import { api } from '@/lib/api';
import { Shelf, Boardgame } from '@/types';
import { toPersianDigits } from '@/lib/utils';
import { showToast } from '@/components/Toast';
import { canAccessManagement, getStoredUser } from '@/lib/auth';

export default function ShelvesPage() {
  const [shelves, setShelves] = useState<Shelf[]>([]);
  const [boardgames, setBoardgames] = useState<Boardgame[]>([]);
  const [loading, setLoading] = useState(true);

  // Add Shelf Modal
  const [isAddOpen, setIsAddOpen] = useState(false);
  const [newShelfName, setNewShelfName] = useState('');
  const [newLevels, setNewLevels] = useState(3);
  const [newPositions, setNewPositions] = useState(5);
  const [newDesc, setNewDesc] = useState('');

  const currentUser = getStoredUser();
  const isMgmt = canAccessManagement(currentUser?.role);

  useEffect(() => {
    loadData();
  }, []);

  async function loadData() {
    setLoading(true);
    try {
      const [shelvesData, gamesData] = await Promise.all([
        api.shelves.list(),
        api.boardgames.list(),
      ]);
      setShelves(shelvesData);
      setBoardgames(gamesData);
    } catch {
      // Ignored
    } finally {
      setLoading(false);
    }
  }

  async function handleCreateShelf(e: React.FormEvent) {
    e.preventDefault();
    if (!newShelfName) return;
    try {
      await api.shelves.create({
        name: newShelfName,
        levels: newLevels,
        positions_per_level: newPositions,
        description: newDesc || undefined,
      });
      showToast(`قفسه '${newShelfName}' با موفقیت تعریف شد`, 'success');
      setIsAddOpen(false);
      setNewShelfName('');
      loadData();
    } catch (err: any) {
      showToast(err.message || 'خطا در ثبت قفسه', 'error');
    }
  }


  async function handleAddSlot(shelfId: number, level: number) {
    try {
      await api.shelves.createPosition(shelfId, { level: Number(level) });
      showToast(`جایگاه خالی جدید با موفقیت به طبقه ${toPersianDigits(level)} افزوده شد`, "success");
      loadData();
    } catch (err: any) {
      showToast(err.message || "خطا در افزودن جایگاه خالی", "error");
    }
  }

  async function handleDeleteShelf(shelfId: number, name: string) {
    if (!confirm(`آیا از حذف قفسه "${name}" اطمینان دارید؟ در صورت وجود بردگیم، موقعیت فیزیکی آن‌ها خالی خواهد شد.`)) return;
    try {
      await api.shelves.delete(shelfId);
      showToast(`قفسه "${name}" با موفقیت حذف شد`, "success");
      loadData();
    } catch (err: any) {
      showToast(err.message || "خطا در حذف قفسه", "error");
    }
  }

  // Helper map: position_id -> boardgame
  const positionGameMap: Record<number, Boardgame> = {};
  boardgames.forEach((g) => {
    if (g.shelf_position_id) {
      positionGameMap[g.shelf_position_id] = g;
    }
  });

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
        <div>
          <h2 className="text-xl font-extrabold text-slate-800">قفسه‌ها و مدیریت موقعیت فیزیکی بازی‌ها</h2>
          <p className="text-xs text-slate-500 mt-1">مشاهده طبقات، جایگاه‌های پر و خالی برای دسترسی سریع پرسنل به بردگیم‌ها</p>
        </div>
        {isMgmt && (
          <button
            onClick={() => setIsAddOpen(true)}
            className="py-2.5 px-4 bg-amber-800 hover:bg-amber-900 text-white rounded-xl text-xs font-bold transition-all shadow-xs flex items-center gap-1.5"
          >
            <span>➕</span> تعریف قفسه جدید
          </button>
        )}
      </div>

      {loading ? (
        <div className="py-20 text-center text-slate-400 text-sm">در حال دریافت ساختار قفسه‌ها...</div>
      ) : (
        <div className="space-y-8">
          {shelves.map((shelf) => {
            // Group positions by level
            const levelsMap: Record<number, any[]> = {};
            (shelf.positions || []).forEach((pos) => {
              if (!levelsMap[pos.level]) levelsMap[pos.level] = [];
              levelsMap[pos.level].push(pos);
            });

            return (
              <div key={shelf.id} className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs">
                <div className="flex items-center justify-between border-b border-slate-100 pb-3 mb-4">
                  <div>
                    <h3 className="font-black text-lg text-slate-900">{shelf.name}</h3>
                    {shelf.description && <p className="text-xs text-slate-500">{shelf.description}</p>}
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="text-xs px-3 py-1 bg-amber-50 text-amber-900 font-bold rounded-lg border border-amber-200">
                      {toPersianDigits(shelf.positions?.length || 0)} جایگاه فیزیکی
                    </span>
                    {isMgmt && (
                      <button
                        onClick={() => handleDeleteShelf(shelf.id, shelf.name)}
                        className="py-1 px-2.5 bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 rounded-lg text-xs font-bold transition-all flex items-center gap-1"
                        title="حذف کامل این قفسه"
                      >
                        <span>🗑️</span> حذف قفسه
                      </button>
                    )}
                  </div>
                </div>

                {/* Shelf Levels Visualization */}
                <div className="space-y-4">
                  {Object.entries(levelsMap).sort(([a], [b]) => Number(a) - Number(b)).map(([lvlNum, positions]) => (
                    <div key={lvlNum} className="bg-slate-50/70 p-3.5 rounded-xl border border-slate-200/70">
                      <div className="flex items-center justify-between mb-2.5">
                        <div className="text-xs font-extrabold text-slate-700 flex items-center gap-2">
                          <span className="w-5 h-5 rounded-md bg-amber-700 text-white flex items-center justify-center text-[10px]">
                            {toPersianDigits(lvlNum)}
                          </span>
                          <span>طبقه {toPersianDigits(lvlNum)}:</span>
                        </div>
                        {isMgmt && (
                          <button
                            onClick={() => handleAddSlot(shelf.id, Number(lvlNum))}
                            className="py-1 px-2.5 bg-amber-100/90 hover:bg-amber-200 text-amber-900 rounded-lg text-[11px] font-bold transition-all flex items-center gap-1 shadow-2xs"
                            title="افزودن جایگاه خالی جدید به این طبقه"
                          >
                            <span>➕</span> افزودن جای خالی
                          </button>
                        )}
                      </div>

                      {/* Positions in this level */}
                      <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-5 gap-2.5">
                        {positions.map((pos) => {
                          const game = positionGameMap[pos.id];
                          const isOccupied = pos.is_occupied || !!game;
                          return (
                            <div
                              key={pos.id}
                              className={`p-3 rounded-xl border transition-all text-right flex flex-col justify-between min-h-[90px] ${
                                isOccupied
                                  ? 'bg-white border-amber-200 shadow-2xs'
                                  : 'bg-slate-100/60 border-dashed border-slate-300 text-slate-400'
                              }`}
                            >
                              <div className="flex items-center justify-between text-[10px] mb-1">
                                <span className="font-bold text-slate-600">
                                  جایگاه {toPersianDigits(pos.position)}
                                </span>
                                {isOccupied ? (
                                  <span className="w-2 h-2 rounded-full bg-emerald-500" title="دارای بردگیم" />
                                ) : (
                                  <span className="text-[10px] text-slate-400">خالی</span>
                                )}
                              </div>

                              {game ? (
                                <div className="mt-1">
                                  <div className="font-black text-xs text-slate-900 truncate" title={game.persian_name}>
                                    {game.persian_name}
                                  </div>
                                  <div className="text-[10px] text-slate-400 font-mono truncate">{game.qr_code_identifier}</div>
                                  <div className="mt-1 text-[9px] px-1.5 py-0.5 rounded-md inline-block bg-slate-100 text-slate-600">
                                    {game.status === 'In Use' ? '🎮 روی میز' : '📦 در قفسه'}
                                  </div>
                                </div>
                              ) : (
                                <div className="text-[11px] text-slate-400 text-center py-2">
                                  فضای خالی
                                </div>
                              )}
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Add Shelf Modal */}
      {isAddOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs">
          <div className="bg-white rounded-2xl shadow-xl max-w-sm w-full p-6 border border-slate-100">
            <h3 className="font-extrabold text-base text-slate-800 mb-4">تعریف قفسه جدید</h3>
            <form onSubmit={handleCreateShelf} className="space-y-3.5 text-xs">
              <div>
                <label className="block font-bold text-slate-700 mb-1">نام قفسه:</label>
                <input
                  type="text"
                  required
                  placeholder="مثلاً: قفسه F (بازی‌های استراتژیک)"
                  value={newShelfName}
                  onChange={(e) => setNewShelfName(e.target.value)}
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
                />
              </div>

              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="block font-bold text-slate-700 mb-1">تعداد طبقات:</label>
                  <input
                    type="number"
                    min="1"
                    max="10"
                    required
                    value={newLevels}
                    onChange={(e) => setNewLevels(Number(e.target.value))}
                    className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
                  />
                </div>
                <div>
                  <label className="block font-bold text-slate-700 mb-1">جایگاه در هر طبقه:</label>
                  <input
                    type="number"
                    min="1"
                    max="20"
                    required
                    value={newPositions}
                    onChange={(e) => setNewPositions(Number(e.target.value))}
                    className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
                  />
                </div>
              </div>

              <div>
                <label className="block font-bold text-slate-700 mb-1">توضیحات (اختیاری):</label>
                <textarea
                  rows={2}
                  value={newDesc}
                  onChange={(e) => setNewDesc(e.target.value)}
                  placeholder="موقعیت در سالن..."
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
                />
              </div>

              <div className="flex gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setIsAddOpen(false)}
                  className="flex-1 py-2 font-bold text-slate-600 bg-slate-100 rounded-xl"
                >
                  انصراف
                </button>
                <button
                  type="submit"
                  className="flex-1 py-2 font-bold text-white bg-amber-800 rounded-xl hover:bg-amber-900"
                >
                  ایجاد قفسه
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
