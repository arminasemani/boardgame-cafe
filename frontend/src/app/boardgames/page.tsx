'use client';

import { confirmAction } from '@/components/ui/ConfirmDialog';

import { useState, useEffect, useMemo } from 'react';
import Link from 'next/link';
import { api } from '@/lib/api';
import { Boardgame, ShelfPosition, OwnershipType, GoogleSheetsSyncStatus } from '@/types';
import { toPersianDigits, boardgameStatusLabels, formatDateTime } from '@/lib/utils';
import { showToast } from '@/components/Toast';
import { canAccessManagement, getStoredUser } from '@/lib/auth';

const OWNERSHIP_TYPE_LABELS: Record<OwnershipType, string> = {
  cafe: '🏛️ متعلق به کافه',
  personnel: '👤 متعلق به پرسنل',
  club_member: '⭐ متعلق به عضو باشگاه',
  external: '🤝 شخص خارجی / امانی',
};

interface PersonnelOption {
  id: number;
  full_name: string;
  username?: string;
  role?: string;
}

export default function BoardgamesPage() {
  const [boardgames, setBoardgames] = useState<Boardgame[]>([]);
  const [availablePositions, setAvailablePositions] = useState<ShelfPosition[]>([]);
  const [personnelOptions, setPersonnelOptions] = useState<PersonnelOption[]>([]);
  const [staffProficiency, setStaffProficiency] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  // Filters
  const [search, setSearch] = useState('');
  const [category, setCategory] = useState('');
  const [status, setStatus] = useState('');
  const [players, setPlayers] = useState('');
  const [ownershipFilter, setOwnershipFilter] = useState('');
  const [originalFilter, setOriginalFilter] = useState('');
  const [staffFilter, setStaffFilter] = useState('');

  // Modals
  const [selectedGame, setSelectedGame] = useState<Boardgame | null>(null);
  const [isAddEditOpen, setIsAddEditOpen] = useState(false);
  const [editingGame, setEditingGame] = useState<Boardgame | null>(null);

  // Google Sheets Sync Modal & State
  const [isSheetsModalOpen, setIsSheetsModalOpen] = useState(false);
  const [sheetsStatus, setSheetsStatus] = useState<GoogleSheetsSyncStatus | null>(null);
  const [sheetUrlInput, setSheetUrlInput] = useState('');
  const [sheetTabInput, setSheetTabInput] = useState('Sheet1');
  const [sheetSyncEnabled, setSheetSyncEnabled] = useState(true);
  const [sheetIntervalInput, setSheetIntervalInput] = useState(60);
  const [sheetCredsInput, setSheetCredsInput] = useState('');
  const [syncingSheets, setSyncingSheets] = useState(false);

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
  const [formTotalCopies, setFormTotalCopies] = useState(1);
  const [formDescription, setFormDescription] = useState('');

  // New Ownership & Authenticity & Personnel Form State (بخش اول نیازمندی‌ها)
  const [formOwnershipType, setFormOwnershipType] = useState<OwnershipType>('cafe');
  const [formOwnerName, setFormOwnerName] = useState('کافه');
  const [formIsOriginal, setFormIsOriginal] = useState<boolean>(true);
  const [formPersonnelIds, setFormPersonnelIds] = useState<number[]>([]);
  const [personnelSearch, setPersonnelSearch] = useState('');

  const currentUser = getStoredUser();
  const categoriesList = useMemo(() => {
    return Array.from(new Set(boardgames.map((b) => b.category))).filter(Boolean);
  }, [boardgames]);

  const isMgmt = canAccessManagement(currentUser?.role);

  useEffect(() => {
    loadGames();
    loadPositions();
    loadPersonnelAndSheetsStatus();
  }, [category, status, players, ownershipFilter, originalFilter, staffFilter]);

  async function loadGames() {
    setLoading(true);
    try {
      const data = await api.boardgames.list({
        search: search || undefined,
        category: category || undefined,
        status: status || undefined,
        players: players ? parseInt(players) : undefined,
        ownership_type: ownershipFilter || undefined,
        is_original: originalFilter === 'true' ? true : originalFilter === 'false' ? false : undefined,
        staff_id: staffFilter ? parseInt(staffFilter) : undefined,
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

  async function loadPersonnelAndSheetsStatus() {
    try {
      const [usersData, empData, gsStatus, profData] = await Promise.all([
        api.users.list(true).catch(() => []),
        api.employees.list(true).catch(() => []),
        api.boardgames.getGoogleSheetsStatus().catch(() => null),
        api.boardgames.getStaffProficiency().catch(() => []),
      ]);
      setStaffProficiency(profData || []);

      const mergedMap = new Map<number, PersonnelOption>();
      for (const u of usersData || []) {
        if (u && u.is_active !== false) {
          mergedMap.set(Number(u.id), {
            id: Number(u.id),
            full_name: u.full_name || u.username,
            username: u.username,
            role: u.role,
          });
        }
      }
      for (const emp of (empData || []).filter((e: any) => e && !e.is_deleted && e.is_active !== false)) {
        const uid = emp.user_id ? Number(emp.user_id) : null;
        if (uid && mergedMap.has(uid)) continue;
        const targetId = uid || (mergedMap.has(Number(emp.id)) ? -Number(emp.id) : Number(emp.id));
        if (targetId && !mergedMap.has(targetId)) {
          mergedMap.set(targetId, {
            id: targetId,
            full_name: emp.full_name || emp.name,
            username: emp.username,
            role: emp.role || emp.role_title || 'staff',
          });
        }
      }
      setPersonnelOptions(Array.from(mergedMap.values()));

      if (gsStatus) {
        setSheetsStatus(gsStatus);
        setSheetUrlInput(gsStatus.spreadsheet_url || '');
        setSheetTabInput(gsStatus.sheet_name || 'Sheet1');
        setSheetSyncEnabled(Boolean(gsStatus.sync_enabled));
        setSheetIntervalInput(Number(gsStatus.sync_interval_seconds || 60));
      }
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
    setFormTotalCopies(1);
    setFormDescription('');
    setFormOwnershipType('cafe');
    setFormOwnerName('کافه');
    setFormIsOriginal(true);
    setFormPersonnelIds([]);
    setPersonnelSearch('');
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
    setFormTotalCopies(game.total_copies || 1);
    setFormDescription(game.description || '');
    setFormOwnershipType((game.ownership_type as OwnershipType) || 'cafe');
    setFormOwnerName(game.owner_name || 'کافه');
    setFormIsOriginal(game.is_original !== undefined ? Boolean(game.is_original) : true);
    const existingIds =
      Array.isArray(game.personnel_ids) && game.personnel_ids.length > 0
        ? game.personnel_ids
        : (game.personnel || []).map((p) => Number(p.user_id || p.id));
    setFormPersonnelIds(existingIds);
    setPersonnelSearch('');
    setIsAddEditOpen(true);
  }

  function togglePersonnelSelection(id: number) {
    setFormPersonnelIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    );
  }

  async function handleSaveGame(e: React.FormEvent) {
    e.preventDefault();
    try {
      const cleanOwnerName =
        (formOwnerName || '').trim() || (formOwnershipType === 'cafe' ? 'کافه' : 'نامشخص');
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
        total_copies: Math.max(1, Number(formTotalCopies || 1)),
        description: formDescription,
        owner_name: cleanOwnerName,
        ownership_type: formOwnershipType,
        is_original: formIsOriginal,
        personnel_ids: formPersonnelIds,
      };

      if (editingGame) {
        await api.boardgames.update(editingGame.id, payload);
        showToast(`بردگیم '${formPersianName}' بروزرسانی شد و در صف سینک Google Sheets قرار گرفت`, 'success');
      } else {
        await api.boardgames.create(payload);
        showToast(`بردگیم جدید '${formPersianName}' ثبت شد و در صف سینک Google Sheets قرار گرفت`, 'success');
      }
      setIsAddEditOpen(false);
      loadGames();
      loadPositions();
      loadPersonnelAndSheetsStatus();
    } catch (err: any) {
      showToast(err.message || 'خطا در ثبت اطلاعات بردگیم', 'error');
    }
  }

  async function handleDeleteGame(gameId: number) {
    if (!await confirmAction('آیا از حذف این بردگیم اطمینان دارید؟')) return;
    try {
      await api.boardgames.delete(gameId);
      showToast('بردگیم با موفقیت حذف شد', 'success');
      loadGames();
      loadPositions();
    } catch (err: any) {
      showToast(err.message || 'خطا در حذف بردگیم', 'error');
    }
  }

  async function handleSaveSheetsConfig(e: React.FormEvent) {
    e.preventDefault();
    setSyncingSheets(true);
    try {
      const updated = await api.boardgames.updateGoogleSheetsConfig({
        spreadsheet_url: sheetUrlInput.trim(),
        sheet_name: sheetTabInput.trim() || 'Sheet1',
        sync_enabled: sheetSyncEnabled,
        sync_interval_seconds: Math.max(10, Number(sheetIntervalInput || 60)),
        credentials_json: sheetCredsInput.trim() || undefined,
      });
      setSheetsStatus(updated);
      setSheetCredsInput('');
      showToast('تنظیمات اتصال همگام‌سازی Google Sheets با موفقیت ذخیره شد', 'success');
    } catch (err: any) {
      showToast(err.message || 'خطا در ذخیره تنظیمات گوگل شیت', 'error');
    } finally {
      setSyncingSheets(false);
    }
  }

  async function handlePushToSheets() {
    setSyncingSheets(true);
    try {
      const res = await api.boardgames.pushToGoogleSheets();
      showToast(res.message || 'ارسال اطلاعات بازی‌ها به Google Sheets انجام شد', 'success');
      await loadPersonnelAndSheetsStatus();
    } catch (err: any) {
      showToast(err.message || 'خطا در ارسال به Google Sheets', 'error');
    } finally {
      setSyncingSheets(false);
    }
  }

  async function handlePullFromSheets() {
    setSyncingSheets(true);
    try {
      const res = await api.boardgames.pullFromGoogleSheets();
      showToast(
        `دریافت از Google Sheets انجام شد (${toPersianDigits(res.updated_count || 0)} بازی آپدیت شد)`,
        'success'
      );
      await loadGames();
      await loadPersonnelAndSheetsStatus();
    } catch (err: any) {
      showToast(err.message || 'خطا در دریافت از Google Sheets', 'error');
    } finally {
      setSyncingSheets(false);
    }
  }

  const filteredPersonnelOptions = useMemo(() => {
    if (!personnelSearch.trim()) return personnelOptions;
    const q = personnelSearch.toLowerCase();
    return personnelOptions.filter(
      (p) =>
        (p.full_name || '').toLowerCase().includes(q) ||
        (p.username || '').toLowerCase().includes(q)
    );
  }, [personnelOptions, personnelSearch]);

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
        <div>
          <h2 className="text-xl font-extrabold text-slate-800">آرشیو و انبار بردگیم‌ها</h2>
          <p className="text-xs text-slate-500 mt-1">
            مدیریت موجودی، مالکیت و اصالت بازی‌ها، پرسنل آموزش‌دهنده (Many-to-Many) و همگام‌سازی دوطرفه با Google Sheets
          </p>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          <button
            type="button"
            onClick={() => {
              loadPersonnelAndSheetsStatus();
              setIsSheetsModalOpen(true);
            }}
            className={`py-2.5 px-3.5 rounded-xl text-xs font-bold transition-all flex items-center gap-1.5 border ${
              sheetsStatus?.sync_enabled
                ? 'bg-teal-50 hover:bg-teal-100 text-emerald-900 border-emerald-300'
                : 'bg-slate-100 hover:bg-slate-200 text-slate-800 border-slate-200'
            }`}
          >
            <span>📊</span>
            <span>همگام‌سازی Google Sheets</span>
            {sheetsStatus && sheetsStatus.pending_queue_count > 0 && (
              <span className="px-1.5 py-0.5 rounded-full bg-amber-200 text-amber-950 text-[10px] font-black">
                {toPersianDigits(sheetsStatus.pending_queue_count)} در صف
              </span>
            )}
          </button>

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

      {/* Mini Dashboard: Staff Teaching Proficiency */}
      {staffProficiency.length > 0 && (
        <div className="bg-white p-4 rounded-2xl border border-slate-200 shadow-xs">
          <div className="text-xs font-extrabold text-slate-700 mb-2.5 flex items-center gap-1.5">
            <span>🎓</span>
            <span>درصد تسلط و توانایی آموزش پرسنل (تعداد بازی قابل آموزش / کل بازی‌ها):</span>
          </div>
          <div className="flex flex-wrap gap-2">
            {staffProficiency.map((sp) => (
              <div
                key={sp.staff_id}
                className="px-3 py-1.5 rounded-xl bg-slate-50 border border-slate-200 text-xs flex items-center gap-2"
              >
                <span className="font-bold text-slate-800">{sp.full_name}:</span>
                <span className="font-extrabold text-indigo-700 bg-indigo-50 px-2 py-0.5 rounded-md border border-indigo-200">
                  {toPersianDigits(sp.proficiency_percent)}٪
                </span>
                <span className="text-[10px] text-slate-400">
                  ({toPersianDigits(sp.teachable_count)} از {toPersianDigits(sp.total_games)})
                </span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Filter and Search Bar */}
      <div className="bg-white p-4 rounded-2xl border border-slate-200 shadow-xs space-y-3">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-7 gap-3">
          {/* Search */}
          <div className="lg:col-span-2">
            <label className="block text-[11px] font-bold text-slate-500 mb-1">جستجوی عنوان یا مالک بازی:</label>
            <div className="flex gap-2">
              <input
                type="text"
                placeholder="نام فارسی، انگلیسی، مالک یا کد QR..."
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
            <label className="block text-[11px] font-bold text-slate-500 mb-1">ژانر / دسته‌بندی:</label>
            <select
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="w-full px-3 py-2 text-xs bg-slate-50 border border-slate-200 rounded-xl"
            >
              <option value="">همه ژانرها</option>
              {categoriesList.map((cat) => (
                <option key={cat} value={cat}>{cat}</option>
              ))}
            </select>
          </div>

          {/* Staff Trainer Filter */}
          <div>
            <label className="block text-[11px] font-bold text-slate-500 mb-1">پرسنل آموزش‌دهنده:</label>
            <select
              value={staffFilter}
              onChange={(e) => setStaffFilter(e.target.value)}
              className="w-full px-3 py-2 text-xs bg-slate-50 border border-slate-200 rounded-xl"
            >
              <option value="">همه پرسنل</option>
              {personnelOptions.map((p) => (
                <option key={p.id} value={String(p.id)}>{p.full_name}</option>
              ))}
            </select>
          </div>

          {/* Ownership Type */}
          <div>
            <label className="block text-[11px] font-bold text-slate-500 mb-1">نوع مالکیت:</label>
            <select
              value={ownershipFilter}
              onChange={(e) => setOwnershipFilter(e.target.value)}
              className="w-full px-3 py-2 text-xs bg-slate-50 border border-slate-200 rounded-xl"
            >
              <option value="">همه مالکیت‌ها</option>
              <option value="cafe">متعلق به کافه</option>
              <option value="personnel">متعلق به پرسنل</option>
              <option value="club_member">متعلق به عضو باشگاه</option>
              <option value="external">شخص خارجی / امانی</option>
            </select>
          </div>

          {/* Originality */}
          <div>
            <label className="block text-[11px] font-bold text-slate-500 mb-1">وضعیت اصالت (Original):</label>
            <select
              value={originalFilter}
              onChange={(e) => setOriginalFilter(e.target.value)}
              className="w-full px-3 py-2 text-xs bg-slate-50 border border-slate-200 rounded-xl"
            >
              <option value="">همه (اصلی و کپی)</option>
              <option value="true">اورجینال (بله / yes)</option>
              <option value="false">غیراورجینال (خیر / no)</option>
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
            const ownerTypeKey = (g.ownership_type as OwnershipType) || 'cafe';
            const isOrig = g.is_original !== false;
            const assignedPersonnel = g.personnel || [];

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
                    <div className="flex flex-col items-end gap-1">
                      <span className="font-mono text-[10px] font-bold px-2 py-0.5 bg-slate-100 text-slate-600 rounded-md">
                        #{toPersianDigits(g.id)} • {g.qr_code_identifier}
                      </span>
                      <span
                        className={`text-[10px] font-extrabold px-2 py-0.5 rounded-md ${
                          isOrig
                            ? 'bg-teal-50 text-emerald-800 border border-emerald-200'
                            : 'bg-amber-50 text-amber-800 border border-amber-200'
                        }`}
                      >
                        {isOrig ? '✨ اورجینال: بله' : '📦 اورجینال: خیر'}
                      </span>
                    </div>
                  </div>

                  <p className="text-xs text-slate-500 line-clamp-2 my-2 leading-relaxed">{g.description}</p>

                  <div className="space-y-1.5 my-3 text-xs bg-slate-50 p-2.5 rounded-xl border border-slate-100">
                    <div className="flex justify-between text-slate-600">
                      <span>👑 مالک بازی:</span>
                      <span className="font-bold text-slate-900">
                        {g.owner_name || 'کافه'}{' '}
                        <span className="text-[10px] text-slate-500 font-normal">
                          ({OWNERSHIP_TYPE_LABELS[ownerTypeKey]?.replace(/^[^\s]+\s/, '') || 'کافه'})
                        </span>
                      </span>
                    </div>
                    <div className="flex justify-between text-slate-600">
                      <span>👥 نفرات:</span>
                      <span className="font-bold text-slate-800">
                        {toPersianDigits(g.min_players)} تا {toPersianDigits(g.max_players)} نفر
                      </span>
                    </div>
                    <div className="flex justify-between text-slate-600">
                      <span>⏳ زمان تخمینی:</span>
                      <span className="font-bold text-slate-800">
                        {toPersianDigits(g.estimated_time ?? g.estimated_play_time)} دقیقه
                      </span>
                    </div>
                    <div className="flex justify-between text-slate-600">
                      <span>🎯 ژانر / سختی:</span>
                      <span className="font-bold text-slate-800">{g.category} ({g.difficulty})</span>
                    </div>
                    <div className="flex justify-between text-slate-600">
                      <span>⏱️ مجموع زمان بازی:</span>
                      <span className="font-bold text-slate-800 font-mono">
                        {toPersianDigits(Math.round(g.total_play_minutes || 0))} دقیقه ({toPersianDigits(g.times_played || 0)} نشست)
                      </span>
                    </div>
                    <div className="flex justify-between text-slate-600 pt-1 border-t border-slate-200/60">
                      <span>📍 موقعیت (Position):</span>
                      <span className="font-bold text-amber-900 text-[11px]">
                        {g.shelf_position?.label || g.position_display || 'نامشخص'}
                      </span>
                    </div>
                    <div className="pt-1 border-t border-slate-200/60">
                      <span className="text-slate-600 block mb-1">🎓 پرسنل آموزش‌دهنده:</span>
                      {assignedPersonnel.length === 0 ? (
                        <span className="text-[10px] text-slate-400">تخصیص داده نشده</span>
                      ) : (
                        <div className="flex flex-wrap gap-1">
                          {assignedPersonnel.map((p) => (
                            <span
                              key={p.id}
                              className="px-2 py-0.5 bg-indigo-50 text-indigo-900 border border-indigo-200 rounded-md text-[10px] font-bold"
                            >
                              {p.full_name}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>
                  </div>
                </div>

                <div>
                  <div className="flex items-center justify-between pt-2 border-t border-slate-100 mb-3">
                    <span className={`text-[11px] font-bold px-2.5 py-0.5 rounded-full ${stCfg.color}`}>
                      {stCfg.label}
                    </span>
                    <span className="text-[10px] font-mono text-slate-500">
                      is playing: <strong>{g.is_playing || g.status === 'In Use' ? 'yes' : 'no'}</strong>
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
          <div className="bg-white rounded-3xl shadow-2xl max-w-md w-full p-6 text-center border border-slate-100">
            <h3 className="font-black text-lg text-slate-900 mb-1">{selectedGame.persian_name}</h3>
            <div className="text-xs text-slate-400 mb-4 font-mono">
              #{selectedGame.id} • {selectedGame.english_name || selectedGame.name}
            </div>

            {selectedGame.qr_svg && (
              <div className="p-4 bg-white border border-slate-200 rounded-2xl inline-block mx-auto mb-4 shadow-xs">
                <img src={selectedGame.qr_svg} alt="QR Code" className="w-44 h-44 mx-auto" />
                <div className="text-xs font-mono font-bold text-slate-600 mt-2">
                  کد: {selectedGame.qr_code_identifier}
                </div>
              </div>
            )}

            <div className="bg-slate-50 p-3.5 rounded-xl border border-slate-200 text-xs text-right space-y-1.5 mb-4">
              <div>
                <strong>مالک بازی (Owener):</strong> {selectedGame.owner_name || 'کافه'} (
                {OWNERSHIP_TYPE_LABELS[(selectedGame.ownership_type as OwnershipType) || 'cafe']})
              </div>
              <div>
                <strong>اصالت بازی (Original):</strong>{' '}
                {selectedGame.is_original !== false ? 'بله (yes - نسخه اصلی)' : 'خیر (no - نسخه غیر اصلی)'}
              </div>
              <div>
                <strong>جایگاه (Position):</strong>{' '}
                {selectedGame.shelf_position?.label || selectedGame.position_display || 'ثبت نشده'}
              </div>
              <div>
                <strong>ژانر (Genre):</strong> {selectedGame.category} ({selectedGame.difficulty})
              </div>
              <div>
                <strong>زمان تخمینی (Estimated Time):</strong>{' '}
                {toPersianDigits(selectedGame.estimated_time ?? selectedGame.estimated_play_time)} دقیقه
              </div>
              <div>
                <strong>آمار اجرای بازی:</strong> {toPersianDigits(selectedGame.times_played || 0)} بار بازی شده • مجموع{' '}
                {toPersianDigits(Math.round(selectedGame.total_play_minutes || 0))} دقیقه
              </div>
              <div>
                <strong>پرسنل آموزش‌دهنده:</strong>{' '}
                {selectedGame.personnel && selectedGame.personnel.length > 0
                  ? selectedGame.personnel.map((p) => p.full_name).join('، ')
                  : 'تعیین نشده'}
              </div>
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
          <div className="bg-white rounded-2xl shadow-xl max-w-2xl w-full p-6 max-h-[92vh] overflow-y-auto border border-slate-100">
            <div className="flex items-center justify-between pb-3 border-b border-slate-100 mb-4">
              <h3 className="font-black text-base sm:text-lg text-slate-800">
                {editingGame ? `✏️ ویرایش بازی '${editingGame.persian_name}'` : '➕ افزودن بردگیم جدید به انبار'}
              </h3>
              <button
                type="button"
                onClick={() => setIsAddEditOpen(false)}
                className="text-slate-400 hover:text-slate-700 font-bold"
              >
                ✕
              </button>
            </div>

            <form onSubmit={handleSaveGame} className="space-y-4 text-xs">
              {/* Basic Titles */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block font-bold text-slate-700 mb-1">نام فارسی بازی:</label>
                  <input
                    type="text"
                    required
                    value={formPersianName}
                    onChange={(e) => setFormPersianName(e.target.value)}
                    placeholder="مثلاً: استعمارگران کاتان"
                    className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
                  />
                </div>
                <div>
                  <label className="block font-bold text-slate-700 mb-1">نام انگلیسی / بین‌المللی:</label>
                  <input
                    type="text"
                    value={formName}
                    onChange={(e) => setFormName(e.target.value)}
                    placeholder="e.g. Catan"
                    className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl text-left"
                  />
                </div>
              </div>

              {/* Section 1: Ownership & Originality Fields (بخش اول: فیلدهای مالکیت و اصالت) */}
              <div className="bg-amber-50/60 p-3.5 rounded-xl border border-amber-200/80 space-y-3">
                <div className="font-extrabold text-amber-950 flex items-center gap-1.5">
                  <span>👑 اطلاعات مالکیت و اصالت بازی (Ownership & Originality)</span>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                  <div>
                    <label className="block font-bold text-slate-700 mb-1">نوع مالکیت:</label>
                    <select
                      value={formOwnershipType}
                      onChange={(e) => {
                        const newType = e.target.value as OwnershipType;
                        setFormOwnershipType(newType);
                        if (newType === 'cafe' && (!formOwnerName || formOwnerName === 'نامشخص')) {
                          setFormOwnerName('کافه');
                        } else if (newType !== 'cafe' && formOwnerName === 'کافه') {
                          setFormOwnerName('');
                        }
                      }}
                      className="w-full px-3 py-2 bg-white border border-amber-300 rounded-xl font-bold text-slate-800"
                    >
                      <option value="cafe">کافه (متعلق به کافه)</option>
                      <option value="personnel">پرسنل کافه</option>
                      <option value="club_member">عضو باشگاه مشتریان</option>
                      <option value="external">شخص خارجی / امانی</option>
                    </select>
                  </div>

                  <div>
                    <label className="block font-bold text-slate-700 mb-1">نام مالک (Owener):</label>
                    <input
                      type="text"
                      required
                      value={formOwnerName}
                      onChange={(e) => setFormOwnerName(e.target.value)}
                      placeholder={formOwnershipType === 'cafe' ? 'کافه' : 'نام صاحب بازی را وارد کنید...'}
                      className="w-full px-3 py-2 bg-white border border-amber-300 rounded-xl font-bold"
                    />
                  </div>

                  <div>
                    <label className="block font-bold text-slate-700 mb-1">وضعیت اصالت (Original):</label>
                    <div className="grid grid-cols-2 gap-1.5 bg-white p-1 rounded-xl border border-amber-300">
                      <button
                        type="button"
                        onClick={() => setFormIsOriginal(true)}
                        className={`py-1.5 px-2 rounded-lg font-extrabold text-[11px] transition-all ${
                          formIsOriginal
                            ? 'bg-teal-700 text-white shadow-2xs'
                            : 'text-slate-600 hover:bg-slate-100'
                        }`}
                      >
                        ✓ بله (Yes)
                      </button>
                      <button
                        type="button"
                        onClick={() => setFormIsOriginal(false)}
                        className={`py-1.5 px-2 rounded-lg font-extrabold text-[11px] transition-all ${
                          !formIsOriginal
                            ? 'bg-amber-800 text-white shadow-2xs'
                            : 'text-slate-600 hover:bg-slate-100'
                        }`}
                      >
                        ✕ خیر (No)
                      </button>
                    </div>
                  </div>
                </div>
              </div>

              {/* Section 2: Many-to-Many Personnel Selection (لیست چندانتخابی پرسنل ارائه‌دهنده بازی) */}
              <div className="bg-indigo-50/50 p-3.5 rounded-xl border border-indigo-200/80 space-y-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="font-extrabold text-indigo-950 flex items-center gap-1.5">
                      <span>🎓 پرسنل مسلط به آموزش و ارائه بازی (Many-to-Many)</span>
                      <span className="px-2 py-0.5 rounded-full bg-indigo-100 text-indigo-900 text-[10px] font-bold">
                        {toPersianDigits(formPersonnelIds.length)} نفر انتخاب شده
                      </span>
                    </div>
                    <p className="text-[10px] text-indigo-800/80 mt-0.5">
                      پرسنلی که توانایی آموزش قوانین و گردانندگی این بازی را برای مشتریان دارند انتخاب نمایید:
                    </p>
                  </div>
                  <div className="flex items-center gap-2 text-[11px]">
                    <button
                      type="button"
                      onClick={() => setFormPersonnelIds(personnelOptions.map((p) => p.id))}
                      className="text-indigo-800 hover:underline font-bold"
                    >
                      انتخاب همه
                    </button>
                    <span className="text-slate-300">|</span>
                    <button
                      type="button"
                      onClick={() => setFormPersonnelIds([])}
                      className="text-rose-700 hover:underline font-bold"
                    >
                      پاکسازی
                    </button>
                  </div>
                </div>

                {personnelOptions.length > 4 && (
                  <input
                    type="text"
                    value={personnelSearch}
                    onChange={(e) => setPersonnelSearch(e.target.value)}
                    placeholder="🔍 جستجوی نام پرسنل..."
                    className="w-full px-2.5 py-1.5 bg-white border border-indigo-200 rounded-lg text-xs"
                  />
                )}

                {filteredPersonnelOptions.length === 0 ? (
                  <div className="py-3 text-center text-slate-400 bg-white rounded-lg border border-dashed border-indigo-200">
                    هیچ پرسنل فعالی یافت نشد.
                  </div>
                ) : (
                  <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-2 max-h-40 overflow-y-auto p-2 bg-white rounded-xl border border-indigo-200">
                    {filteredPersonnelOptions.map((person) => {
                      const isChecked = formPersonnelIds.includes(person.id);
                      return (
                        <label
                          key={person.id}
                          className={`flex items-center gap-2 p-2 rounded-lg border cursor-pointer select-none transition-all ${
                            isChecked
                              ? 'bg-indigo-50 border-indigo-400 text-indigo-950 font-bold shadow-2xs'
                              : 'bg-slate-50/60 border-slate-200 text-slate-700 hover:bg-slate-100'
                          }`}
                        >
                          <input
                            type="checkbox"
                            checked={isChecked}
                            onChange={() => togglePersonnelSelection(person.id)}
                            className="w-4 h-4 rounded text-indigo-700 focus:ring-indigo-500 cursor-pointer"
                          />
                          <div className="truncate">
                            <div className="truncate text-xs">{person.full_name}</div>
                            {person.role && (
                              <div className="text-[10px] text-slate-400 font-mono">{person.role}</div>
                            )}
                          </div>
                        </label>
                      );
                    })}
                  </div>
                )}
              </div>

              {/* Players, Playtime, Copies */}
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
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
                <div>
                  <label className="block font-bold text-slate-700 mb-1">تعداد نسخه فیزیکی:</label>
                  <input
                    type="number"
                    min="1"
                    required
                    value={formTotalCopies}
                    onChange={(e) => setFormTotalCopies(Math.max(1, Number(e.target.value)))}
                    className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
                  />
                </div>
              </div>

              {/* Genre, Difficulty, Shelf Position, Status */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block font-bold text-slate-700 mb-1">ژانر بازی (Genre):</label>
                  <select
                    value={formCategory}
                    onChange={(e) => setFormCategory(e.target.value)}
                    className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
                  >
                    <option value="انتزاعی و کلاسیک">انتزاعی و کلاسیک</option>
                    <option value="نقش مخفی بلوف و استنتاجی">نقش مخفی بلوف و استنتاجی</option>
                    <option value="خانوادگی و کارتی سبک">خانوادگی و کارتی سبک</option>
                    <option value="پارتی و دورهمی">پارتی و دورهمی</option>
                    <option value="استراتژیک و مدیریتی">استراتژیک و مدیریتی</option>
                    <option value="تزئینات و اکسسوری">تزئینات و اکسسوری</option>
                    <option value="کودک و نوجوان">کودک و نوجوان</option>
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

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block font-bold text-slate-700 mb-1">موقعیت فیزیکی در قفسه (Position):</label>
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
                    <option value="Available">موجود در قفسه (Available)</option>
                    <option value="In Use">در حال بازی روی میز (In Use)</option>
                    <option value="Reserved">رزرو شده (Reserved)</option>
                    <option value="Maintenance">نیاز به بررسی / تعمیر (Maintenance)</option>
                    <option value="Missing">کسری قطعات (Missing)</option>
                  </select>
                </div>
              </div>

              <div>
                <label className="block font-bold text-slate-700 mb-1">توضیحات و خلاصه داستان بازی:</label>
                <textarea
                  rows={2}
                  value={formDescription}
                  onChange={(e) => setFormDescription(e.target.value)}
                  placeholder="خلاصه‌ای از سبک بازی و قوانین کلی..."
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
                />
              </div>

              <div className="flex gap-2 pt-3 border-t border-slate-100">
                <button
                  type="button"
                  onClick={() => setIsAddEditOpen(false)}
                  className="flex-1 py-2.5 font-bold text-slate-600 bg-slate-100 rounded-xl"
                >
                  انصراف
                </button>
                <button
                  type="submit"
                  className="flex-1 py-2.5 font-bold text-white bg-amber-800 rounded-xl hover:bg-amber-900 shadow-xs"
                >
                  💾 ذخیره اطلاعات و همگام‌سازی با شیت
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Google Sheets Two-Way Sync Configuration & Control Modal */}
      {isSheetsModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs">
          <div className="bg-white rounded-2xl shadow-2xl max-w-2xl w-full p-6 max-h-[92vh] overflow-y-auto border border-slate-200 text-xs space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-slate-100">
              <div className="flex items-center gap-2">
                <span className="text-2xl">📊</span>
                <div>
                  <h3 className="font-black text-base text-slate-900">
                    همگام‌سازی لحظه‌ای دوطرفه با Google Sheets (Apps Script / API v4)
                  </h3>
                  <p className="text-[11px] text-slate-500">
                    پشتیبانی از Google Apps Script Web App (بدون نیاز به Google Cloud و credentials.json) یا Service Account
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setIsSheetsModalOpen(false)}
                className="text-slate-400 hover:text-slate-700 font-bold text-base"
              >
                ✕
              </button>
            </div>

            {/* Exact Columns Specification */}
            <div className="bg-slate-50 p-3 rounded-xl border border-slate-200 space-y-1.5">
              <div className="font-extrabold text-slate-800 text-[11px]">
                ترتیب دقیق ستون‌های Google Sheet (ردیف اول):
              </div>
              <div className="flex flex-wrap gap-1.5 font-mono text-[10px]" dir="ltr">
                {[
                  'Number (int)',
                  'Name (string)',
                  'Original (yes/no)',
                  'Owener (string)',
                  'Position (string)',
                  'Genre (string)',
                  'total playtime (minute)',
                  'session count (int)',
                  'is playing (yes/no)',
                ].map((col, idx) => (
                  <span
                    key={idx}
                    className="px-2 py-1 bg-white border border-slate-300 rounded-md font-bold text-slate-800"
                  >
                    {col}
                  </span>
                ))}
              </div>
            </div>

            {/* Live Connection & Queue Status */}
            {sheetsStatus && (
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 bg-teal-50/60 p-3 rounded-xl border border-emerald-200 text-[11px]">
                <div>
                  <span className="text-slate-500 block text-[10px]">وضعیت اعتبارنامه:</span>
                  <strong className={sheetsStatus.has_credentials ? 'text-emerald-800' : 'text-rose-700'}>
                    {sheetsStatus.has_credentials ? '✓ متصل (Service Account)' : '✕ تنظیم نشده'}
                  </strong>
                </div>
                <div>
                  <span className="text-slate-500 block text-[10px]">صف انتظار / خطا:</span>
                  <strong className="font-mono text-slate-900">
                    {toPersianDigits(sheetsStatus.pending_queue_count)} در صف /{' '}
                    {toPersianDigits(sheetsStatus.failed_queue_count)} خطا
                  </strong>
                </div>
                <div>
                  <span className="text-slate-500 block text-[10px]">آخرین Push به شیت:</span>
                  <strong className="font-mono text-[10px] text-slate-800">
                    {sheetsStatus.last_push_at ? formatDateTime(sheetsStatus.last_push_at) : '—'}
                  </strong>
                </div>
                <div>
                  <span className="text-slate-500 block text-[10px]">آخرین Pull از شیت:</span>
                  <strong className="font-mono text-[10px] text-slate-800">
                    {sheetsStatus.last_pull_at ? formatDateTime(sheetsStatus.last_pull_at) : '—'}
                  </strong>
                </div>
                {sheetsStatus.service_account_email && (
                  <div className="col-span-2 sm:col-span-4 pt-1 border-t border-emerald-200/60 flex items-center justify-between">
                    <span className="text-slate-600">ایمیل Service Account (باید در شیت Editor باشد):</span>
                    <code className="bg-white px-2 py-0.5 rounded border border-emerald-300 font-mono text-[10px] text-emerald-950">
                      {sheetsStatus.service_account_email}
                    </code>
                  </div>
                )}
                {sheetsStatus.last_error && (
                  <div className="col-span-2 sm:col-span-4 text-rose-700 bg-rose-50 p-2 rounded-lg border border-rose-200 text-[10px]">
                    <strong>آخرین خطای ثبت‌شده (در صف تلاش مجدد):</strong> {sheetsStatus.last_error}
                  </div>
                )}
              </div>
            )}

            {/* Manual Trigger Buttons */}
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                disabled={syncingSheets}
                onClick={handlePushToSheets}
                className="flex-1 py-2.5 px-4 bg-teal-700 hover:bg-teal-800 text-white rounded-xl font-bold flex items-center justify-center gap-1.5 shadow-xs disabled:opacity-50"
              >
                <span>📤</span> ارسال فوری همه بازی‌ها به شیت (Push)
              </button>
              <button
                type="button"
                disabled={syncingSheets}
                onClick={handlePullFromSheets}
                className="flex-1 py-2.5 px-4 bg-indigo-700 hover:bg-indigo-800 text-white rounded-xl font-bold flex items-center justify-center gap-1.5 shadow-xs disabled:opacity-50"
              >
                <span>📥</span> خواندن تغییرات از شیت به دیتابیس (Pull)
              </button>
            </div>

            {isMgmt && (
              <form onSubmit={handleSaveSheetsConfig} className="space-y-3 pt-3 border-t border-slate-200">
                <div className="flex items-center justify-between">
                  <span className="font-extrabold text-slate-800">تنظیمات اتصال Google Sheets:</span>
                  <label className="inline-flex items-center gap-2 cursor-pointer font-bold text-slate-700">
                    <input
                      type="checkbox"
                      checked={sheetSyncEnabled}
                      onChange={(e) => setSheetSyncEnabled(e.target.checked)}
                      className="w-4 h-4 rounded text-emerald-700"
                    />
                    <span>فعال بودن همگام‌سازی خودکار دوطرفه</span>
                  </label>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
                  <div className="sm:col-span-2">
                    <label className="block font-bold text-slate-700 mb-1">
                      لینک Web App اسکریپت گوگل (پیشنهادی - بدون Cloud) یا آدرس Google Sheet:
                    </label>
                    <input
                      type="text"
                      value={sheetUrlInput}
                      onChange={(e) => setSheetUrlInput(e.target.value)}
                      placeholder="https://script.google.com/macros/s/.../exec  یا  https://docs.google.com/spreadsheets/d/..."
                      className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl text-left font-mono text-[11px]"
                      dir="ltr"
                    />
                  </div>
                  <div>
                    <label className="block font-bold text-slate-700 mb-1">نام تب (Sheet Name):</label>
                    <input
                      type="text"
                      value={sheetTabInput}
                      onChange={(e) => setSheetTabInput(e.target.value)}
                      placeholder="Sheet1"
                      className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl text-left font-mono"
                      dir="ltr"
                    />
                  </div>
                  <div>
                    <label className="block font-bold text-slate-700 mb-1">بازه Cron دریافت (ثانیه):</label>
                    <input
                      type="number"
                      min="10"
                      max="3600"
                      value={sheetIntervalInput}
                      onChange={(e) => setSheetIntervalInput(Number(e.target.value))}
                      className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl text-center font-mono"
                    />
                  </div>
                </div>

                <div>
                  <label className="block font-bold text-slate-700 mb-1">
                    محتوای JSON فایل Service Account (`credentials.json`) — (در صورت استفاده از لینک Apps Script نیازی به پر کردن این بخش نیست):
                  </label>
                  <textarea
                    rows={3}
                    value={sheetCredsInput}
                    onChange={(e) => setSheetCredsInput(e.target.value)}
                    placeholder='{"type": "service_account", "project_id": "...", "private_key": "...", "client_email": "..."}'
                    className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl font-mono text-[10px] text-left"
                    dir="ltr"
                  />
                </div>

                <div className="flex justify-end gap-2 pt-2">
                  <button
                    type="button"
                    onClick={() => setIsSheetsModalOpen(false)}
                    className="py-2 px-4 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-xl font-bold"
                  >
                    بستن
                  </button>
                  <button
                    type="submit"
                    disabled={syncingSheets}
                    className="py-2 px-5 bg-amber-800 hover:bg-amber-900 text-white rounded-xl font-bold shadow-xs disabled:opacity-50"
                  >
                    ذخیره تنظیمات شیت
                  </button>
                </div>
              </form>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
