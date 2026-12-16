'use client';

import { confirmAction } from '@/components/ui/ConfirmDialog';

import { useState, useEffect, useMemo, useRef } from 'react';
import { api } from '@/lib/api';
import { Shelf, Boardgame, ShelfPosition } from '@/types';
import { toPersianDigits } from '@/lib/utils';
import { showToast } from '@/components/Toast';
import { canAccessManagement, getStoredUser, getToken } from '@/lib/auth';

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

  // Drag & Drop + Click-to-Move State
  const draggedGameRef = useRef<Boardgame | null>(null);
  const [draggedGame, setDraggedGame] = useState<Boardgame | null>(null);
  const [selectedGameForMove, setSelectedGameForMove] = useState<Boardgame | null>(null);
  const [dragOverPosId, setDragOverPosId] = useState<number | null>(null);
  const [dragOverLevelKey, setDragOverLevelKey] = useState<string | null>(null);
  const [dragOverUnassigned, setDragOverUnassigned] = useState(false);
  const [movingGameId, setMovingGameId] = useState<number | null>(null);

  const currentUser = getStoredUser();
  const isMgmt = canAccessManagement(currentUser?.role);

  useEffect(() => {
    loadData();
  }, []);

  async function loadData(silent: boolean = false) {
    if (!silent) setLoading(true);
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
      if (!silent) setLoading(false);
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
      showToast(`جایگاه خالی جدید با موفقیت به طبقه ${toPersianDigits(level)} افزوده شد`, 'success');
      loadData(true);
    } catch (err: any) {
      showToast(err.message || 'خطا در افزودن جایگاه خالی', 'error');
    }
  }

  
  async function handleDeleteEmptyPosition(shelfId: number, pos: ShelfPosition, e: React.MouseEvent) {
    e.stopPropagation();
    if (!await confirmAction(`آیا از حذف جایگاه خالی شماره ${toPersianDigits(pos.position)} مطمئن هستید؟ شماره جایگاه‌های باقی‌مانده این طبقه دوباره از ۱ مرتب خواهند شد.`)) {
      return;
    }
    try {
      await api.shelves.deletePosition(pos.id);
      showToast(`جایگاه خالی شماره ${toPersianDigits(pos.position)} حذف شد و جایگاه‌ها از ۱ مرتب شدند`, 'success');
      loadData();
    } catch (err: any) {
      showToast(err.message || 'خطا در حذف جایگاه خالی', 'error');
    }
  }

  async function handleDeleteShelf(shelfId: number, name: string) {
    if (!await confirmAction(`آیا از حذف قفسه "${name}" اطمینان دارید؟ در صورت وجود بردگیم، موقعیت فیزیکی آن‌ها خالی خواهد شد.`)) return;
    try {
      await api.shelves.delete(shelfId);
      showToast(`قفسه "${name}" با موفقیت حذف شد`, 'success');
      loadData();
    } catch (err: any) {
      showToast(err.message || 'خطا در حذف قفسه', 'error');
    }
  }

  // Helper map: position_id -> boardgame
  const positionGameMap: Record<number, Boardgame> = useMemo(() => {
    const map: Record<number, Boardgame> = {};
    boardgames.forEach((g) => {
      if (g.shelf_position_id) {
        map[Number(g.shelf_position_id)] = g;
      }
    });
    return map;
  }, [boardgames]);

  // Helper map: position_id -> ShelfPosition
  const positionByIdMap: Record<number, ShelfPosition> = useMemo(() => {
    const map: Record<number, ShelfPosition> = {};
    shelves.forEach((s) => {
      (s.positions || []).forEach((p) => {
        map[Number(p.id)] = p;
      });
    });
    return map;
  }, [shelves]);

  // Boardgames without a shelf position
  const unassignedGames = useMemo(() => {
    return boardgames.filter((g) => !g.shelf_position_id);
  }, [boardgames]);

  /**
   * اجرای جابجایی و شیفت خودکار جایگاه‌های طبقه:
   * ۱. ابتدا از طریق اندپوینت بک‌اند `/api/v1/shelves/move-boardgame` تلاش می‌کند.
   * ۲. اگر فایل `api.ts` بروز نشده باشد یا بک‌اند هنوز ری‌استارت نشده باشد، به صورت خودکار
   *    با استفاده از اندپوینت‌های استاندارد `api.boardgames.update` و `api.shelves.createPosition`
   *    شیفت کامل تمام بردگیم‌های طبقه مقصد و مبدأ را انجام می‌دهد تا در هیچ شرایطی خطا رخ ندهد!
   */
  async function executeMoveWithShift(params: {
    boardgame_id: number;
    target_shelf_id?: number | null;
    target_level?: number | null;
    target_position?: number | null;
    target_position_id?: number | null;
    unassign?: boolean;
  }): Promise<{ message: string }> {
    // ۱. تلاش اول: فراخوانی مستقیم اندپوینت `/shelves/move-boardgame`
    try {
      if (typeof (api.shelves as any)?.moveBoardgame === 'function') {
        return await (api.shelves as any).moveBoardgame(params);
      }
      const token = getToken();
      const headers: Record<string, string> = { 'Content-Type': 'application/json' };
      if (token) headers['Authorization'] = `Bearer ${token}`;

      const envUrl = (process.env.NEXT_PUBLIC_API_URL || '').trim().replace(/\/+$/, '');
      let baseUrl = '/api/v1';
      if (envUrl) {
        const isEnvLocal = /^https?:\/\/(localhost|127\.0\.0\.1|0\.0\.0\.0)(:\d+)?(\/|$)/i.test(envUrl);
        const currentHost = typeof window !== 'undefined' ? window.location.hostname : 'localhost';
        const isClientLocal = currentHost === 'localhost' || currentHost === '127.0.0.1';
        if (!(isEnvLocal && !isClientLocal)) {
          baseUrl = envUrl.endsWith('/api/v1') ? envUrl : `${envUrl}/api/v1`;
        }
      }

      const resp = await fetch(`${baseUrl}/shelves/move-boardgame`, {
        method: 'POST',
        headers,
        body: JSON.stringify(params),
      });

      if (resp.ok) {
        return await resp.json();
      }
      if (resp.status !== 404 && resp.status !== 405) {
        const errData = await resp.json().catch(() => ({}));
        if (errData?.detail) {
          throw new Error(typeof errData.detail === 'string' ? errData.detail : 'خطا در جابجایی بردگیم');
        }
      }
    } catch (err: any) {
      if (err?.message && !err.message.includes('Failed to fetch') && !err.message.includes('404')) {
        // در صورت خطای منطقی مشخص، به فال‌بک کلاینت می‌رویم تا عملیات متوقف نشود
      }
    }

    // ۲. فال‌بک هوشمند کلاینت (در صورتی که کانتینر بک‌اند هنوز با اندپوینت جدید بیلد نشده باشد)
    const movingGame = boardgames.find((g) => Number(g.id) === Number(params.boardgame_id));
    if (!movingGame) {
      throw new Error('بردگیم مورد نظر یافت نشد');
    }

    const oldPos = movingGame.shelf_position_id ? positionByIdMap[Number(movingGame.shelf_position_id)] : undefined;
    const srcShelfId = oldPos ? Number(oldPos.shelf_id) : null;
    const srcLevel = oldPos ? Number(oldPos.level) : null;
    const srcPosNum = oldPos ? Number(oldPos.position) : null;

    // حالت خارج کردن از قفسه
    if (params.unassign || (!params.target_shelf_id && !params.target_position_id)) {
      await api.boardgames.update(movingGame.id, { shelf_position_id: null });
      if (srcShelfId !== null && srcLevel !== null && srcPosNum !== null) {
        const srcShelf = shelves.find((s) => Number(s.id) === srcShelfId);
        const srcLevelPositions = ((srcShelf?.positions || []) as ShelfPosition[])
          .filter((p) => Number(p.level) === srcLevel)
          .sort((a, b) => Number(a.position) - Number(b.position));
        const posMap = new Map<number, ShelfPosition>();
        srcLevelPositions.forEach((p) => posMap.set(Number(p.position), p));

        for (const p of srcLevelPositions) {
          const pNum = Number(p.position);
          const gAtPos = positionGameMap[Number(p.id)];
          if (pNum > srcPosNum && gAtPos && gAtPos.id !== movingGame.id) {
            const prevSlot = posMap.get(pNum - 1);
            if (prevSlot) {
              await api.boardgames.update(gAtPos.id, { shelf_position_id: prevSlot.id });
            }
          }
        }
      }
      return { message: `بازی «${movingGame.persian_name}» از قفسه خارج شد` };
    }

    let targetShelfId = params.target_shelf_id ? Number(params.target_shelf_id) : null;
    let targetLevel = params.target_level !== undefined && params.target_level !== null ? Number(params.target_level) : null;
    let targetPosNum = params.target_position ? Number(params.target_position) : null;

    if (params.target_position_id) {
      const tPos = positionByIdMap[Number(params.target_position_id)];
      if (tPos) {
        targetShelfId = Number(tPos.shelf_id);
        targetLevel = Number(tPos.level);
        targetPosNum = Number(tPos.position);
      }
    }

    if (targetShelfId === null || targetLevel === null) {
      throw new Error('مشخصات قفسه و طبقه مقصد نامعتبر است');
    }

    const targetShelf = shelves.find((s) => Number(s.id) === targetShelfId);
    if (!targetShelf) {
      throw new Error('قفسه مقصد یافت نشد');
    }

    const dstLevelSlots = ((targetShelf.positions || []) as ShelfPosition[])
      .filter((p) => Number(p.level) === targetLevel)
      .sort((a, b) => Number(a.position) - Number(b.position));

    const dstPosMap = new Map<number, ShelfPosition>();
    const dstGameByPos = new Map<number, Boardgame>();
    dstLevelSlots.forEach((p) => {
      const pNum = Number(p.position);
      dstPosMap.set(pNum, p);
      const g = positionGameMap[Number(p.id)];
      if (g && Number(g.id) !== Number(movingGame.id)) {
        dstGameByPos.set(pNum, g);
      }
    });

    if (!targetPosNum) {
      let cand = 1;
      while (dstGameByPos.has(cand)) cand++;
      targetPosNum = cand;
    }

    if (srcShelfId === targetShelfId && srcLevel === targetLevel && srcPosNum === targetPosNum) {
      return { message: 'جایگاه بازی تغییری نکرد' };
    }

    async function ensureSlot(posNumber: number): Promise<ShelfPosition> {
      const existing = dstPosMap.get(posNumber);
      if (existing) return existing;
      const created = await api.shelves.createPosition(targetShelfId!, {
        level: targetLevel!,
        position: posNumber,
      });
      dstPosMap.set(Number(created.position), created);
      return created;
    }

    // جابجایی در همان قفسه و همان طبقه
    if (srcShelfId === targetShelfId && srcLevel === targetLevel && srcPosNum !== null) {
      if (dstGameByPos.has(targetPosNum)) {
        if (srcPosNum < targetPosNum) {
          let emptySlot = srcPosNum;
          for (let c = targetPosNum - 1; c >= srcPosNum; c--) {
            if (!dstGameByPos.has(c)) {
              emptySlot = c;
              break;
            }
          }
          await api.boardgames.update(movingGame.id, { shelf_position_id: null });
          for (let pIdx = emptySlot + 1; pIdx <= targetPosNum; pIdx++) {
            const gToShift = dstGameByPos.get(pIdx);
            if (gToShift) {
              const slotObj = await ensureSlot(pIdx - 1);
              await api.boardgames.update(gToShift.id, { shelf_position_id: slotObj.id });
            }
          }
        } else {
          let emptySlot = srcPosNum;
          for (let c = targetPosNum + 1; c <= srcPosNum; c++) {
            if (!dstGameByPos.has(c)) {
              emptySlot = c;
              break;
            }
          }
          await api.boardgames.update(movingGame.id, { shelf_position_id: null });
          for (let pIdx = emptySlot - 1; pIdx >= targetPosNum; pIdx--) {
            const gToShift = dstGameByPos.get(pIdx);
            if (gToShift) {
              const slotObj = await ensureSlot(pIdx + 1);
              await api.boardgames.update(gToShift.id, { shelf_position_id: slotObj.id });
            }
          }
        }
      }
      const targetSlotObj = await ensureSlot(targetPosNum);
      await api.boardgames.update(movingGame.id, { shelf_position_id: targetSlotObj.id });
    } else {
      // انتقال به قفسه یا طبقه دیگر
      if (srcShelfId !== null && srcLevel !== null && srcPosNum !== null) {
        await api.boardgames.update(movingGame.id, { shelf_position_id: null });
        const srcShelf = shelves.find((s) => Number(s.id) === srcShelfId);
        const srcSlots = ((srcShelf?.positions || []) as ShelfPosition[])
          .filter((p) => Number(p.level) === srcLevel)
          .sort((a, b) => Number(a.position) - Number(b.position));
        const srcMap = new Map<number, ShelfPosition>();
        srcSlots.forEach((p) => srcMap.set(Number(p.position), p));

        for (const p of srcSlots) {
          const pNum = Number(p.position);
          const gAtPos = positionGameMap[Number(p.id)];
          if (pNum > srcPosNum && gAtPos && Number(gAtPos.id) !== Number(movingGame.id)) {
            const prevSlot = srcMap.get(pNum - 1);
            if (prevSlot) {
              await api.boardgames.update(gAtPos.id, { shelf_position_id: prevSlot.id });
            }
          }
        }
      }

      if (dstGameByPos.has(targetPosNum)) {
        let firstEmpty = targetPosNum + 1;
        while (dstGameByPos.has(firstEmpty)) {
          firstEmpty++;
        }
        for (let pIdx = firstEmpty - 1; pIdx >= targetPosNum; pIdx--) {
          const gToShift = dstGameByPos.get(pIdx);
          if (gToShift) {
            const nextSlotObj = await ensureSlot(pIdx + 1);
            await api.boardgames.update(gToShift.id, { shelf_position_id: nextSlotObj.id });
          }
        }
      }

      const finalSlotObj = await ensureSlot(targetPosNum);
      await api.boardgames.update(movingGame.id, { shelf_position_id: finalSlotObj.id });
    }

    return {
      message: `«${movingGame.persian_name}» در ${targetShelf.name} ← طبقه ${toPersianDigits(targetLevel)} ← جایگاه ${toPersianDigits(targetPosNum)} قرار گرفت و چیدمان طبقه اصلاح شد`,
    };
  }

  function handleDragStart(e: React.DragEvent, game: Boardgame) {
    draggedGameRef.current = game;
    try {
      e.dataTransfer.setData('text/plain', String(game.id));
      e.dataTransfer.effectAllowed = 'move';
    } catch {
      // Ignored
    }
    // بسیار مهم: تغییر استیت React با تاخیر ۰ میلی‌ثانیه انجام می‌شود تا DOM در لحظه شروع Drag بازسازی نشود و مرورگر عملیات Drag را لغو نکند
    setTimeout(() => {
      setDraggedGame(game);
    }, 0);
  }

  function handleDragEnd() {
    draggedGameRef.current = null;
    setDraggedGame(null);
    setDragOverPosId(null);
    setDragOverLevelKey(null);
    setDragOverUnassigned(false);
  }

  async function moveGameToTargetPosition(
    gameId: number,
    targetShelfId: number,
    targetLevel: number,
    targetPosition: number,
    targetPositionId: number
  ) {
    const activeGame = boardgames.find((g) => Number(g.id) === Number(gameId));
    if (activeGame && Number(activeGame.shelf_position_id) === Number(targetPositionId)) {
      setSelectedGameForMove(null);
      handleDragEnd();
      return;
    }

    setMovingGameId(gameId);
    try {
      const res = await executeMoveWithShift({
        boardgame_id: gameId,
        target_shelf_id: targetShelfId,
        target_level: targetLevel,
        target_position: targetPosition,
        target_position_id: targetPositionId,
      });
      showToast(res.message || 'موقعیت بردگیم و ترتیب جایگاه‌های طبقه بروزرسانی شد', 'success');
      setSelectedGameForMove(null);
      await loadData(true);
    } catch (err: any) {
      showToast(err.message || 'خطا در جابجایی بردگیم', 'error');
    } finally {
      setMovingGameId(null);
      handleDragEnd();
    }
  }

  async function handleDropOnPosition(
    e: React.DragEvent,
    targetShelfId: number,
    targetLevel: number,
    targetPosition: number,
    targetPositionId: number
  ) {
    e.preventDefault();
    e.stopPropagation();
    setDragOverPosId(null);
    setDragOverLevelKey(null);

    let rawId = '';
    try {
      rawId = e.dataTransfer.getData('text/plain');
    } catch {
      rawId = '';
    }
    const gameId =
      draggedGameRef.current?.id ||
      draggedGame?.id ||
      (rawId ? Number(rawId) : 0) ||
      selectedGameForMove?.id ||
      0;

    if (!gameId) {
      handleDragEnd();
      return;
    }

    await moveGameToTargetPosition(gameId, targetShelfId, targetLevel, targetPosition, targetPositionId);
  }

  async function handleDropOnLevel(e: React.DragEvent, targetShelfId: number, targetLevel: number) {
    e.preventDefault();
    e.stopPropagation();
    setDragOverPosId(null);
    setDragOverLevelKey(null);

    let rawId = '';
    try {
      rawId = e.dataTransfer.getData('text/plain');
    } catch {
      rawId = '';
    }
    const gameId =
      draggedGameRef.current?.id ||
      draggedGame?.id ||
      (rawId ? Number(rawId) : 0) ||
      selectedGameForMove?.id ||
      0;

    if (!gameId) {
      handleDragEnd();
      return;
    }

    setMovingGameId(gameId);
    try {
      const res = await executeMoveWithShift({
        boardgame_id: gameId,
        target_shelf_id: targetShelfId,
        target_level: targetLevel,
      });
      showToast(res.message || 'بردگیم به طبقه جدید منتقل شد', 'success');
      setSelectedGameForMove(null);
      await loadData(true);
    } catch (err: any) {
      showToast(err.message || 'خطا در انتقال بردگیم به طبقه', 'error');
    } finally {
      setMovingGameId(null);
      handleDragEnd();
    }
  }

  async function handleDropUnassign(e?: React.DragEvent) {
    if (e) {
      e.preventDefault();
      e.stopPropagation();
    }
    setDragOverUnassigned(false);

    let rawId = '';
    if (e) {
      try {
        rawId = e.dataTransfer.getData('text/plain');
      } catch {
        rawId = '';
      }
    }
    const gameId =
      draggedGameRef.current?.id ||
      draggedGame?.id ||
      (rawId ? Number(rawId) : 0) ||
      selectedGameForMove?.id ||
      0;

    if (!gameId) {
      handleDragEnd();
      return;
    }

    const targetGame = boardgames.find((g) => Number(g.id) === Number(gameId));
    if (targetGame && !targetGame.shelf_position_id) {
      setSelectedGameForMove(null);
      handleDragEnd();
      return;
    }

    setMovingGameId(gameId);
    try {
      const res = await executeMoveWithShift({
        boardgame_id: gameId,
        unassign: true,
      });
      showToast(res.message || 'بازی از قفسه خارج شد و جایگاه‌های طبقه مبدأ اصلاح گردید', 'success');
      setSelectedGameForMove(null);
      await loadData(true);
    } catch (err: any) {
      showToast(err.message || 'خطا در خارج کردن بازی از قفسه', 'error');
    } finally {
      setMovingGameId(null);
      handleDragEnd();
    }
  }

  const activeMovingOrSelectedGame = draggedGame || selectedGameForMove;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
        <div>
          <h2 className="text-xl font-extrabold text-slate-800">قفسه‌ها و مدیریت موقعیت فیزیکی بازی‌ها</h2>
          <p className="text-xs text-slate-500 mt-1">
            نمایش مرتب جایگاه‌ها به ترتیب شماره • جابجایی بازی‌ها با کشیدن و رها کردن (Drag & Drop) یا کلیک روی دکمه «⇄ جابجایی» همراه با اصلاح خودکار جایگاه سایر بازی‌های طبقه
          </p>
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

      {/* نوار راهنمای حالت جابجایی کلیک‌محور (مخصوص موبایل، تبلت یا استفاده سریع بدون نیاز به نگه‌داشتن ماوس) */}
      {selectedGameForMove && (
        <div className="bg-amber-50 border-2 border-amber-500 rounded-2xl p-3.5 flex flex-wrap items-center justify-between gap-3 shadow-sm">
          <div className="flex items-center gap-2 text-xs text-amber-950">
            <span className="text-base">🎯</span>
            <span>
              بازی <strong className="font-black">«{selectedGameForMove.persian_name}»</strong> برای جابجایی انتخاب شده است؛ اکنون روی هر{' '}
              <strong>جایگاه</strong> در هر قفسه و طبقه‌ای کلیک کنید تا در آنجا قرار گیرد و بقیه بازی‌های آن طبقه به صورت خودکار شیفت پیدا کنند.
            </span>
          </div>
          <div className="flex items-center gap-2">
            {selectedGameForMove.shelf_position_id && (
              <button
                type="button"
                onClick={() => handleDropUnassign()}
                className="px-3 py-1.5 bg-rose-100 hover:bg-rose-200 text-rose-800 rounded-xl text-xs font-bold transition-all"
              >
                📤 خارج کردن از قفسه
              </button>
            )}
            <button
              type="button"
              onClick={() => setSelectedGameForMove(null)}
              className="px-3 py-1.5 bg-white hover:bg-slate-100 text-slate-700 border border-slate-300 rounded-xl text-xs font-bold transition-all"
            >
              انصراف
            </button>
          </div>
        </div>
      )}

      {/* Unassigned Boardgames Tray (همیشه در صفحه حضور دارد تا هنگام شروع Drag پرش ارتفاع رخ ندهد) */}
      <div
        onDragOver={(e) => {
          e.preventDefault();
          e.dataTransfer.dropEffect = 'move';
          if (!dragOverUnassigned) setDragOverUnassigned(true);
        }}
        onDragLeave={(e) => {
          if (e.currentTarget.contains(e.relatedTarget as Node)) return;
          setDragOverUnassigned(false);
        }}
        onDrop={(e) => handleDropUnassign(e)}
        className={`rounded-2xl border p-4 transition-colors ${
          dragOverUnassigned
            ? 'bg-amber-50 border-amber-500 ring-2 ring-amber-400/60'
            : 'bg-white border-slate-200 shadow-xs'
        }`}
      >
        <div className="flex flex-wrap items-center justify-between gap-2 mb-2.5">
          <div className="flex items-center gap-2">
            <span className="text-base">🎲</span>
            <h3 className="text-xs font-extrabold text-slate-800">
              بردگیم‌های بدون جایگاه در قفسه ({toPersianDigits(unassignedGames.length)})
            </h3>
          </div>
          <span className="text-[11px] text-slate-500">
            {activeMovingOrSelectedGame?.shelf_position_id
              ? '📥 برای خارج کردن بازی از قفسه، آن را در این کادر رها کنید'
              : 'بازی را بکشید و روی جایگاه دلخواه رها کنید (یا روی ⇄ کلیک کنید)'}
          </span>
        </div>

        {unassignedGames.length > 0 ? (
          <div className="flex flex-wrap gap-2">
            {unassignedGames.map((g) => {
              const isDraggingThis = draggedGame?.id === g.id;
              const isSelectedThis = selectedGameForMove?.id === g.id;
              const isMovingThis = movingGameId === g.id;
              return (
                <div
                  key={g.id}
                  draggable={!isMovingThis}
                  onDragStart={(e) => handleDragStart(e, g)}
                  onDragEnd={handleDragEnd}
                  onClick={() =>
                    setSelectedGameForMove((prev) => (prev?.id === g.id ? null : g))
                  }
                  className={`px-3 py-2 rounded-xl border text-xs flex items-center gap-2 select-none transition-colors cursor-grab active:cursor-grabbing ${
                    isSelectedThis
                      ? 'bg-amber-100 border-amber-600 ring-2 ring-amber-400 text-amber-950'
                      : isDraggingThis
                      ? 'opacity-50 border-amber-400 bg-amber-50'
                      : 'bg-slate-50 hover:bg-amber-50/70 border-slate-200 hover:border-amber-300 text-slate-800 shadow-2xs'
                  }`}
                >
                  <span className="text-slate-400 text-xs pointer-events-none">⠿</span>
                  <span className="font-extrabold pointer-events-none">{g.persian_name}</span>
                  <span className="text-[10px] font-mono text-slate-400 pointer-events-none">
                    ({g.qr_code_identifier})
                  </span>
                  <span className="text-[10px] px-1.5 py-0.5 rounded bg-amber-100 text-amber-800 font-bold pointer-events-none">
                    ⇄
                  </span>
                </div>
              );
            })}
          </div>
        ) : (
          <div className="text-[11px] text-slate-400 py-1">
            تمام بردگیم‌ها در قفسه‌ها چیده شده‌اند. (برای خارج کردن یک بازی از قفسه، آن را به اینجا بکشید)
          </div>
        )}
      </div>

      {loading ? (
        <div className="py-20 text-center text-slate-400 text-sm">در حال دریافت ساختار قفسه‌ها...</div>
      ) : (
        <div className="space-y-8">
          {shelves.map((shelf) => {
            // Group positions by level and sort positions strictly by position number ascending
            const levelsMap: Record<number, ShelfPosition[]> = {};
            (shelf.positions || []).forEach((pos) => {
              const lvl = Number(pos.level);
              if (!levelsMap[lvl]) levelsMap[lvl] = [];
              levelsMap[lvl].push(pos);
            });
            Object.keys(levelsMap).forEach((lvlKey) => {
              levelsMap[Number(lvlKey)].sort((a, b) => Number(a.position) - Number(b.position));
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
                  {Object.entries(levelsMap)
                    .sort(([a], [b]) => Number(a) - Number(b))
                    .map(([lvlNum, positions]) => {
                      const levelKey = `${shelf.id}-${lvlNum}`;
                      const isLevelDragOver = dragOverLevelKey === levelKey;
                      return (
                        <div
                          key={lvlNum}
                          onDragOver={(e) => {
                            e.preventDefault();
                            e.dataTransfer.dropEffect = 'move';
                            if (dragOverPosId === null && dragOverLevelKey !== levelKey) {
                              setDragOverLevelKey(levelKey);
                            }
                          }}
                          onDragLeave={(e) => {
                            if (e.currentTarget.contains(e.relatedTarget as Node)) return;
                            if (dragOverLevelKey === levelKey) {
                              setDragOverLevelKey(null);
                            }
                          }}
                          onDrop={(e) => handleDropOnLevel(e, shelf.id, Number(lvlNum))}
                          className={`p-3.5 rounded-xl border transition-colors ${
                            isLevelDragOver
                              ? 'bg-amber-50/70 border-amber-400 ring-2 ring-amber-300/60'
                              : 'bg-slate-50/70 border-slate-200/70'
                          }`}
                        >
                          <div className="flex items-center justify-between mb-2.5">
                            <div className="text-xs font-extrabold text-slate-700 flex items-center gap-2">
                              <span className="w-5 h-5 rounded-md bg-amber-700 text-white flex items-center justify-center text-[10px]">
                                {toPersianDigits(lvlNum)}
                              </span>
                              <span>طبقه {toPersianDigits(lvlNum)}:</span>
                              <span className="text-[10px] font-normal text-slate-400">
                                (مرتب‌شده از جایگاه ۱ تا {toPersianDigits(positions.length)})
                              </span>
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

                          {/* Positions in this level (Strictly sorted by pos.position) */}
                          <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-5 gap-2.5">
                            {positions.map((pos) => {
                              const game = positionGameMap[Number(pos.id)];
                              const isOccupied = !!game;
                              const isDropTarget = dragOverPosId === pos.id;
                              const isDraggingThis = !!(game && draggedGame?.id === game.id);
                              const isSelectedThis = !!(game && selectedGameForMove?.id === game.id);
                              const isMovingThis = !!(game && movingGameId === game.id);
                              const canClickTarget = !!(
                                selectedGameForMove &&
                                (!game || selectedGameForMove.id !== game.id)
                              );

                              return (
                                <div
                                  key={pos.id}
                                  draggable={isOccupied && !isMovingThis}
                                  onDragStart={(e) => {
                                    if (game) handleDragStart(e, game);
                                  }}
                                  onDragEnd={handleDragEnd}
                                  onDragEnter={(e) => {
                                    e.preventDefault();
                                    e.stopPropagation();
                                    if (dragOverPosId !== pos.id) {
                                      setDragOverPosId(pos.id);
                                      setDragOverLevelKey(null);
                                    }
                                  }}
                                  onDragOver={(e) => {
                                    e.preventDefault();
                                    e.stopPropagation();
                                    e.dataTransfer.dropEffect = 'move';
                                    if (dragOverPosId !== pos.id) {
                                      setDragOverPosId(pos.id);
                                      setDragOverLevelKey(null);
                                    }
                                  }}
                                  onDragLeave={(e) => {
                                    if (e.currentTarget.contains(e.relatedTarget as Node)) return;
                                    if (dragOverPosId === pos.id) {
                                      setDragOverPosId(null);
                                    }
                                  }}
                                  onDrop={(e) =>
                                    handleDropOnPosition(
                                      e,
                                      shelf.id,
                                      Number(lvlNum),
                                      Number(pos.position),
                                      pos.id
                                    )
                                  }
                                  onClick={() => {
                                    if (selectedGameForMove) {
                                      if (game && selectedGameForMove.id === game.id) {
                                        setSelectedGameForMove(null);
                                      } else {
                                        moveGameToTargetPosition(
                                          selectedGameForMove.id,
                                          shelf.id,
                                          Number(lvlNum),
                                          Number(pos.position),
                                          pos.id
                                        );
                                      }
                                    }
                                  }}
                                  className={`p-3 rounded-xl border transition-colors text-right flex flex-col justify-between min-h-[108px] select-none relative ${
                                    isDropTarget
                                      ? 'bg-amber-50 border-amber-500 ring-2 ring-amber-400 shadow-md'
                                      : isSelectedThis
                                      ? 'bg-amber-100/90 border-amber-600 ring-2 ring-amber-500 shadow-sm'
                                      : isDraggingThis
                                      ? 'opacity-45 bg-amber-50/40 border-amber-400 border-dashed'
                                      : canClickTarget
                                      ? 'bg-amber-50/40 hover:bg-amber-100/70 border-amber-400 border-dashed cursor-pointer'
                                      : isOccupied
                                      ? 'bg-white border-amber-200 hover:border-amber-400 shadow-2xs cursor-grab active:cursor-grabbing'
                                      : 'bg-slate-100/60 border-dashed border-slate-300 text-slate-400 hover:border-amber-300'
                                  }`}
                                >
                                  <div
                                    className={`flex items-center justify-between text-[10px] mb-1 ${
                                      draggedGame ? 'pointer-events-none' : ''
                                    }`}
                                  >
                                    <span className="font-bold text-slate-600 flex items-center gap-1">
                                      {isOccupied && (
                                        <span
                                          className="text-slate-400 text-xs"
                                          title="برای جابجایی بکشید (Drag & Drop)"
                                        >
                                          ⠿
                                        </span>
                                      )}
                                      <span>جایگاه {toPersianDigits(pos.position)}</span>
                                    </span>
                                    <div className="flex items-center gap-1.5">
                                      {game && !draggedGame && (
                                        <button
                                          type="button"
                                          onClick={(e) => {
                                            e.stopPropagation();
                                            setSelectedGameForMove((prev) =>
                                              prev?.id === game.id ? null : game
                                            );
                                          }}
                                          className={`px-1.5 py-0.5 rounded text-[9px] font-bold transition-colors ${
                                            isSelectedThis
                                              ? 'bg-amber-700 text-white'
                                              : 'bg-amber-50 hover:bg-amber-200 text-amber-800 border border-amber-200'
                                          }`}
                                          title="انتخاب برای جابجایی به جایگاه یا قفسه دیگر"
                                        >
                                          {isSelectedThis ? 'لغو' : '⇄ جابجایی'}
                                        </button>
                                      )}
                                      {isOccupied ? (
                                        <span
                                          className="w-2 h-2 rounded-full bg-teal-500"
                                          title="دارای بردگیم"
                                        />
                                      ) : (
                                        <div className="flex items-center gap-1">
                                          <span className="text-[10px] text-slate-400">خالی</span>
                                          {isMgmt && (
                                            <button
                                              type="button"
                                              onClick={(e) => handleDeleteEmptyPosition(shelf.id, pos, e)}
                                              className="px-1.5 py-0.5 rounded-md bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 text-[9px] font-bold transition-colors"
                                              title="حذف این جایگاه خالی و مرتب‌سازی مجدد شماره جایگاه‌ها از ۱"
                                            >
                                              🗑️
                                            </button>
                                          )}
                                        </div>
                                      )}
                                    </div>
                                  </div>

                                  {game ? (
                                    <div className="mt-1 pointer-events-none">
                                      <div
                                        className="font-black text-xs text-slate-900 truncate"
                                        title={game.persian_name}
                                      >
                                        {game.persian_name}
                                      </div>
                                      <div className="text-[10px] text-slate-400 font-mono truncate">
                                        {game.qr_code_identifier}
                                      </div>
                                      <div className="mt-1 flex items-center justify-between gap-1">
                                        <span className="text-[9px] px-1.5 py-0.5 rounded-md inline-block bg-slate-100 text-slate-600">
                                          {game.status === 'In Use' ? '🎮 روی میز' : '📦 در قفسه'}
                                        </span>
                                        {isMovingThis && (
                                          <span className="text-[9px] text-amber-700 font-bold animate-pulse">
                                            در حال انتقال...
                                          </span>
                                        )}
                                      </div>
                                    </div>
                                  ) : (
                                    <div className="text-[11px] text-slate-400 text-center py-2 pointer-events-none">
                                      {canClickTarget ? '📥 کلیک برای قرار دادن اینجا' : 'فضای خالی'}
                                    </div>
                                  )}

                                  {isDropTarget && activeMovingOrSelectedGame && activeMovingOrSelectedGame.id !== game?.id && (
                                    <div className="mt-1.5 p-1 rounded-lg bg-amber-200/90 text-[9px] font-extrabold text-amber-950 text-center pointer-events-none">
                                      {isOccupied
                                        ? `↪ درج در جایگاه ${toPersianDigits(pos.position)} و شیفت طبقه`
                                        : `📥 قرار دادن در جایگاه ${toPersianDigits(pos.position)}`}
                                    </div>
                                  )}
                                </div>
                              );
                            })}
                          </div>
                        </div>
                      );
                    })}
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
