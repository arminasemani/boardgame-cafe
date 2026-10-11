'use client';

import { useState, useEffect, useMemo } from 'react';
import Link from 'next/link';
import { api } from '@/lib/api';
import { Boardgame, ShelfPosition } from '@/types';
import { toPersianDigits, boardgameStatusLabels } from '@/lib/utils';
import { showToast } from '@/components/Toast';
import { canAccessManagement, getStoredUser } from '@/lib/auth';

export default function BoardgamesPage() {
  const [boardgames, setBoardgames] = useState<Boardgame[]>([]);
  const [availablePositions, setAvailablePositions] = useState<ShelfPosition[]>([]);
  const [loading, setLoading] = useState(true);

  // Filters
  const [search, setSearch] = useState('');
  const [category, setCategory] = useState('');
  const [status, setStatus] = useState('');
  const [players, setPlayers] = useState('');

  // Modals
  const [selectedGame, setSelectedGame] = useState<Boardgame | null>(null);
  const [isAddEditOpen, setIsAddEditOpen] = useState(false);
  const [editingGame, setEditingGame] = useState<Boardgame | null>(null);

  // Form State
  const [formName, setFormName] = useState('');
  const [formPersianName, setFormPersianName] = useState('');
  const [formCategory, setFormCategory] = useState('استراتژی');
  const [formDifficulty, setFormDifficulty] = useState('متوسط');
  const [formMinPlayers, setFormMinPlayers] = useState(2);
  const [formMaxPlayers, setFormMaxPlayers] = useState(4);
  const [formPlayTime, setFormPlayTime] = useState(45);
  const [formShelfPositionId, setFormShelfPositionId] = useState<number | undefined>();
  const [formStatus, setFormStatus] = useState('Available');
  const [formDescription, setFormDescription] = useState('');

  const currentUser = getStoredUser();
  const categoriesList = useMemo(() => {
    return Array.from(new Set(boardgames.map((b) => b.category))).filter(Boolean);
  }, [boardgames]);

  const isMgmt = canAccessManagement(currentUser?.role);

  useEffect(() => {
    loadGames();
    loadPositions();
  }, [category, status, players]);

  async function loadGames() {
    setLoading(true);
    try {
      const data = await api.boardgames.list({
        search: search || undefined,
        category: category || undefined,
        status: status || undefined,
        players: players ? parseInt(players) : undefined,
      });
      setBoardgames(data);
    } catch {
      // Ignored
    } finally {
      setLoading(false);
    }
  }

  async function loadPositions() {
    try {
      const data = await api.shelves.getAvailablePositions();
      setAvailablePositions(data);
    } catch {
      // Ignored
    }
  }

  function handleOpenCreate() {
    setEditingGame(null);
    setFormName('');
    setFormPersianName('');
    setFormCategory('استراتژی');
    setFormDifficulty('متوسط');
    setFormMinPlayers(2);
    setFormMaxPlayers(4);
    setFormPlayTime(45);
    setFormShelfPositionId(undefined);
    setFormStatus('Available');
    setFormDescription('');
    setIsAddEditOpen(true);
  }

  function handleOpenEdit(game: Boardgame) {
    setEditingGame(game);
    setFormName(game.english_name || game.name);
    setFormPersianName(game.persian_name);
    setFormCategory(game.category);
    setFormDifficulty(game.difficulty);
    setFormMinPlayers(game.min_players);
    setFormMaxPlayers(game.max_players);
    setFormPlayTime(game.estimated_play_time);
    setFormShelfPositionId(game.shelf_position_id);
    setFormStatus(game.status);
    setFormDescription(game.description || '');
    setIsAddEditOpen(true);
  }

  async function handleSaveGame(e: React.FormEvent) {
    e.preventDefault();
    try {
      const payload = {
        name: formName || formPersianName,
        persian_name: formPersianName,
        english_name: formName,
        category: formCategory,
        difficulty: formDifficulty,
        min_players: formMinPlayers,
        max_players: formMaxPlayers,
        estimated_play_time: formPlayTime,
        shelf_position_id: formShelfPositionId ? Number(formShelfPositionId) : null,
        status: formStatus,
        description: formDescription,
      };

      if (editingGame) {
        await api.boardgames.update(editingGame.id, payload);
        showToast(`بردگیم '${formPersianName}' بروزرسانی شد`, 'success');
      } else {
        await api.boardgames.create(payload);
        showToast(`بردگیم جدید '${formPersianName}' ثبت شد`, 'success');
      }
      setIsAddEditOpen(false);
      loadGames();
    } catch (err: any) {
      showToast(err.message || 'خطا در ثبت اطلاعات بردگیم', 'error');
    }
  }

  async function handleDeleteGame(gameId: number) {
    if (!confirm('آیا از حذف این بردگیم اطمینان دارید؟')) return;
    try {
      await api.boardgames.delete(gameId);
      showToast('بردگیم با موفقیت حذف شد', 'success');
      loadGames();
    } catch (err: any) {
      showToast(err.message || 'خطا در حذف بردگیم', 'error');
    }
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
        <div>
          <h2 className="text-xl font-extrabold text-slate-800">آرشیو و انبار بردگیم‌ها</h2>
          <p className="text-xs text-slate-500 mt-1">مدیریت موجودی، موقعیت دقیق در قفسه‌ها، کدهای QR و فیلترها</p>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          <Link
            href="/boardgames/qr-catalog"
            className="py-2.5 px-3.5 bg-slate-100 hover:bg-slate-200 text-slate-800 rounded-xl text-xs font-bold transition-all flex items-center gap-1.5"
          >
            <span>🏷️</span> چاپ کاتالوگ QR
          </Link>
          {isMgmt && (
            <button
              onClick={handleOpenCreate}
              className="py-2.5 px-4 bg-amber-800 hover:bg-amber-900 text-white rounded-xl text-xs font-bold transition-all shadow-xs flex items-center gap-1.5"
            >
              <span>➕</span> افزودن بازی جدید
            </button>
          )}
        </div>
      </div>

      {/* Filter and Search Bar */}
      <div className="bg-white p-4 rounded-2xl border border-slate-200 shadow-xs space-y-3">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          {/* Search */}
          <div>
            <label className="block text-[11px] font-bold text-slate-500 mb-1">جستجوی عنوان بازی:</label>
            <div className="flex gap-2">
              <input
                type="text"
                placeholder="نام فارسی، انگلیسی یا کد QR..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && loadGames()}
                className="w-full px-3 py-2 text-xs bg-slate-50 border border-slate-200 rounded-xl"
              />
              <button
                onClick={loadGames}
                className="px-3 py-2 bg-slate-900 text-white text-xs font-bold rounded-xl"
              >
                جستجو
              </button>
            </div>
          </div>

          {/* Category */}
          <div>
            <label className="block text-[11px] font-bold text-slate-500 mb-1">دسته‌بندی:</label>
            <select
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="w-full px-3 py-2 text-xs bg-slate-50 border border-slate-200 rounded-xl"
            >
              <option value="">همه دسته‌ها</option>
              {categoriesList.map((cat) => (
                <option key={cat} value={cat}>{cat}</option>
              ))}
            </select>
          </div>

          {/* Status */}
          <div>
            <label className="block text-[11px] font-bold text-slate-500 mb-1">وضعیت فیزیکی:</label>
            <select
              value={status}
              onChange={(e) => setStatus(e.target.value)}
              className="w-full px-3 py-2 text-xs bg-slate-50 border border-slate-200 rounded-xl"
            >
              <option value="">همه وضعیت‌ها</option>
              <option value="Available">موجود در قفسه</option>
              <option value="In Use">روی میز (در حال بازی)</option>
              <option value="Reserved">رزرو شده</option>
              <option value="Maintenance">نیاز به تعمیر</option>
              <option value="Missing">کسری قطعات</option>
            </select>
          </div>

          {/* Players */}
          <div>
            <label className="block text-[11px] font-bold text-slate-500 mb-1">تعداد نفرات بازی:</label>
            <select
              value={players}
              onChange={(e) => setPlayers(e.target.value)}
              className="w-full px-3 py-2 text-xs bg-slate-50 border border-slate-200 rounded-xl"
            >
              <option value="">هر تعداد</option>
              <option value="2">۲ نفره</option>
              <option value="3">۳ نفره</option>
              <option value="4">۴ نفره</option>
              <option value="5">۵ نفره</option>
              <option value="6">۶ نفره یا بیشتر</option>
            </select>
          </div>
        </div>
      </div>

      {/* Boardgames Grid */}
      {loading ? (
        <div className="py-20 text-center text-slate-400 text-sm">در حال دریافت لیست بازی‌ها...</div>
      ) : boardgames.length === 0 ? (
        <div className="py-20 text-center bg-white rounded-2xl border border-slate-200 text-slate-400 text-sm">
          هیچ بردگیمی با فیلترهای انتخابی یافت نشد
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
          {boardgames.map((g) => {
            const stCfg = boardgameStatusLabels[g.status] || boardgameStatusLabels.Available;
            return (
              <div
                key={g.id}
                className="bg-white rounded-2xl border border-slate-200 p-4 shadow-xs flex flex-col justify-between hover:border-slate-300 transition-all"
              >
                <div>
                  <div className="flex items-start justify-between gap-2 mb-2">
                    <div>
                      <h3 className="font-black text-base text-slate-900 leading-snug">{g.persian_name}</h3>
                      <div className="text-[11px] text-slate-400 font-medium">{g.english_name || g.name}</div>
                    </div>
                    <span className="font-mono text-[10px] font-bold px-2 py-0.5 bg-slate-100 text-slate-600 rounded-md">
                      {g.qr_code_identifier}
                    </span>
                  </div>

                  <p className="text-xs text-slate-500 line-clamp-2 my-2 leading-relaxed">{g.description}</p>

                  <div className="space-y-1.5 my-3 text-xs bg-slate-50 p-2.5 rounded-xl border border-slate-100">
                    <div className="flex justify-between text-slate-600">
                      <span>👥 نفرات:</span>
                      <span className="font-bold text-slate-800">
                        {toPersianDigits(g.min_players)} تا {toPersianDigits(g.max_players)} نفر
                      </span>
                    </div>
                    <div className="flex justify-between text-slate-600">
                      <span>⏱️ زمان تقریبی:</span>
                      <span className="font-bold text-slate-800">{toPersianDigits(g.estimated_play_time)} دقیقه</span>
                    </div>
                    <div className="flex justify-between text-slate-600">
                      <span>🎯 دسته‌بندی / سختی:</span>
                      <span className="font-bold text-slate-800">{g.category} ({g.difficulty})</span>
                    </div>
                    <div className="flex justify-between text-slate-600 pt-1 border-t border-slate-200/60">
                      <span>📍 موقعیت در قفسه:</span>
                      <span className="font-bold text-amber-900 text-[11px]">
                        {g.shelf_position?.label || 'نامشخص'}
                      </span>
                    </div>
                  </div>
                </div>

                <div>
                  <div className="flex items-center justify-between pt-2 border-t border-slate-100 mb-3">
                    <span className={`text-[11px] font-bold px-2.5 py-0.5 rounded-full ${stCfg.color}`}>
                      {stCfg.label}
                    </span>
                    <span className="text-[10px] text-slate-400">
                      {toPersianDigits(g.times_played)} بار بازی شده
                    </span>
                  </div>

                  <div className="flex gap-2">
                    <button
                      onClick={async () => {
                        const detail = await api.boardgames.get(g.id);
                        setSelectedGame(detail);
                      }}
                      className="flex-1 py-2 px-3 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-xl text-xs font-bold transition-all text-center"
                    >
                      جزئیات و QR
                    </button>
                    {isMgmt && (
                      <>
                        <button
                          onClick={() => handleOpenEdit(g)}
                          className="p-2 bg-slate-100 hover:bg-amber-100 text-slate-600 hover:text-amber-900 rounded-xl text-xs"
                          title="ویرایش"
                        >
                          ✏️
                        </button>
                        <button
                          onClick={() => handleDeleteGame(g.id)}
                          className="p-2 bg-slate-100 hover:bg-rose-100 text-slate-600 hover:text-rose-900 rounded-xl text-xs"
                          title="حذف"
                        >
                          🗑️
                        </button>
                      </>
                    )}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* View QR & Details Modal */}
      {selectedGame && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs">
          <div className="bg-white rounded-3xl shadow-2xl max-w-sm w-full p-6 text-center border border-slate-100">
            <h3 className="font-black text-lg text-slate-900 mb-1">{selectedGame.persian_name}</h3>
            <div className="text-xs text-slate-400 mb-4 font-mono">{selectedGame.english_name}</div>

            {selectedGame.qr_svg && (
              <div className="p-4 bg-white border border-slate-200 rounded-2xl inline-block mx-auto mb-4 shadow-xs">
                <img src={selectedGame.qr_svg} alt="QR Code" className="w-48 h-48 mx-auto" />
                <div className="text-xs font-mono font-bold text-slate-600 mt-2">
                  کد: {selectedGame.qr_code_identifier}
                </div>
              </div>
            )}

            <div className="bg-slate-50 p-3 rounded-xl border border-slate-200 text-xs text-right space-y-1 mb-4">
              <div><strong>جایگاه:</strong> {selectedGame.shelf_position?.label || 'ثبت نشده'}</div>
              <div><strong>تعداد بازیکن:</strong> {toPersianDigits(selectedGame.min_players)} تا {toPersianDigits(selectedGame.max_players)} نفر</div>
              <div><strong>مدت تقریبی:</strong> {toPersianDigits(selectedGame.estimated_play_time)} دقیقه</div>
            </div>

            <button
              onClick={() => setSelectedGame(null)}
              className="w-full py-2.5 bg-slate-900 hover:bg-slate-800 text-white rounded-xl text-xs font-bold"
            >
              بستن
            </button>
          </div>
        </div>
      )}

      {/* Add / Edit Game Modal */}
      {isAddEditOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs">
          <div className="bg-white rounded-2xl shadow-xl max-w-lg w-full p-6 max-h-[90vh] overflow-y-auto border border-slate-100">
            <h3 className="font-black text-lg text-slate-800 mb-4">
              {editingGame ? `ویرایش بازی '${editingGame.persian_name}'` : 'افزودن بردگیم جدید به انبار'}
            </h3>
            <form onSubmit={handleSaveGame} className="space-y-3.5 text-xs">
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-bold text-slate-700 mb-1">نام فارسی:</label>
                  <input
                    type="text"
                    required
                    value={formPersianName}
                    onChange={(e) => setFormPersianName(e.target.value)}
                    placeholder="مثلاً: کاتان"
                    className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
                  />
                </div>
                <div>
                  <label className="block font-bold text-slate-700 mb-1">نام انگلیسی / اورجینال:</label>
                  <input
                    type="text"
                    value={formName}
                    onChange={(e) => setFormName(e.target.value)}
                    placeholder="e.g. Catan"
                    className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl text-left"
                  />
                </div>
              </div>

              <div className="grid grid-cols-3 gap-2">
                <div>
                  <label className="block font-bold text-slate-700 mb-1">حداقل بازیکن:</label>
                  <input
                    type="number"
                    min="1"
                    required
                    value={formMinPlayers}
                    onChange={(e) => setFormMinPlayers(Number(e.target.value))}
                    className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
                  />
                </div>
                <div>
                  <label className="block font-bold text-slate-700 mb-1">حداکثر بازیکن:</label>
                  <input
                    type="number"
                    min="1"
                    required
                    value={formMaxPlayers}
                    onChange={(e) => setFormMaxPlayers(Number(e.target.value))}
                    className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
                  />
                </div>
                <div>
                  <label className="block font-bold text-slate-700 mb-1">زمان تخمینی (دقیقه):</label>
                  <input
                    type="number"
                    min="5"
                    required
                    value={formPlayTime}
                    onChange={(e) => setFormPlayTime(Number(e.target.value))}
                    className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-bold text-slate-700 mb-1">دسته‌بندی:</label>
                  <select
                    value={formCategory}
                    onChange={(e) => setFormCategory(e.target.value)}
                    className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
                  >
                    <option value="استراتژی">استراتژی</option>
                    <option value="خانوادگی">خانوادگی</option>
                    <option value="دورهمی">دورهمی</option>
                    <option value="کارتی">کارتی</option>
                    <option value="معمایی">معمایی</option>
                  </select>
                </div>
                <div>
                  <label className="block font-bold text-slate-700 mb-1">میزان پیچیدگی:</label>
                  <select
                    value={formDifficulty}
                    onChange={(e) => setFormDifficulty(e.target.value)}
                    className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
                  >
                    <option value="آسان">آسان</option>
                    <option value="متوسط">متوسط</option>
                    <option value="سخت">سخت</option>
                    <option value="بسیار پیچیده">بسیار پیچیده</option>
                  </select>
                </div>
              </div>

              <div>
                <label className="block font-bold text-slate-700 mb-1">موقعیت فیزیکی در قفسه:</label>
                <select
                  value={formShelfPositionId || ''}
                  onChange={(e) => setFormShelfPositionId(e.target.value ? Number(e.target.value) : undefined)}
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
                >
                  <option value="">بدون جایگاه مشخص</option>
                  {editingGame?.shelf_position && (
                    <option value={editingGame.shelf_position.id}>
                      {editingGame.shelf_position.label} (جایگاه فعلی)
                    </option>
                  )}
                  {availablePositions.map((pos) => (
                    <option key={pos.id} value={pos.id}>
                      {pos.label}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block font-bold text-slate-700 mb-1">وضعیت بازی:</label>
                <select
                  value={formStatus}
                  onChange={(e) => setFormStatus(e.target.value)}
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
                >
                  <option value="Available">موجود در قفسه</option>
                  <option value="In Use">در حال بازی</option>
                  <option value="Reserved">رزرو شده</option>
                  <option value="Maintenance">نیاز به بررسی</option>
                  <option value="Missing">کسری قطعات</option>
                </select>
              </div>

              <div>
                <label className="block font-bold text-slate-700 mb-1">توضیحات و خلاصه داستان بازی:</label>
                <textarea
                  rows={3}
                  value={formDescription}
                  onChange={(e) => setFormDescription(e.target.value)}
                  placeholder="خلاصه‌ای از سبک بازی و قوانین کلی..."
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
                />
              </div>

              <div className="flex gap-2 pt-3">
                <button
                  type="button"
                  onClick={() => setIsAddEditOpen(false)}
                  className="flex-1 py-2.5 font-bold text-slate-600 bg-slate-100 rounded-xl"
                >
                  انصراف
                </button>
                <button
                  type="submit"
                  className="flex-1 py-2.5 font-bold text-white bg-amber-800 rounded-xl hover:bg-amber-900"
                >
                  ذخیره اطلاعات
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
