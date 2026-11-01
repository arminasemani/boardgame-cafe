'use client';

import { useState, useEffect } from 'react';
import { api } from '@/lib/api';
import { TableVisual, SessionParticipant, Customer, MembershipLevel, PaymentMethod } from '@/types';
import { showToast } from '@/components/Toast';
import { toPersianDigits, formatPrice, formatDateTime, toDatetimeLocalString, fromDatetimeLocalString } from '@/lib/utils';
import ShamsiDateTimePicker from '@/components/ShamsiDateTimePicker';

interface TablePlayersModalProps {
  table: TableVisual;
  isOpen: boolean;
  onClose: () => void;
  onSuccess: () => void;
}

export default function TablePlayersModal({
  table,
  isOpen,
  onClose,
  onSuccess,
}: TablePlayersModalProps) {
  const sessionId = table.current_session_id || (table as any)?.active_session?.id || (table.participants && table.participants.length > 0 ? table.participants[0]?.session_id : undefined);
  const [participants, setParticipants] = useState<SessionParticipant[]>(table.participants || []);
  const [loading, setLoading] = useState(false);
  const [customers, setCustomers] = useState<Customer[]>([]);

  // Add Player State
  const [showAddPlayer, setShowAddPlayer] = useState(false);
  const [newPlayerName, setNewPlayerName] = useState('');
  const [newPlayerPhone, setNewPlayerPhone] = useState('');
  const [selectedCustomerId, setSelectedCustomerId] = useState<number | ''>('');
  const [addingPlayer, setAddingPlayer] = useState(false);

  // Edit Player State
  const [editingParticipant, setEditingParticipant] = useState<SessionParticipant | null>(null);
  const [editName, setEditName] = useState('');
  const [editPhone, setEditPhone] = useState('');
  const [editJoinTime, setEditJoinTime] = useState('');
  const [editLeaveTime, setEditLeaveTime] = useState('');
  const [isPlayerActive, setIsPlayerActive] = useState(true);
  const [savingEdit, setSavingEdit] = useState(false);

  // Join Club State
  const [joinClubParticipant, setJoinClubParticipant] = useState<SessionParticipant | null>(null);
  const [joinClubName, setJoinClubName] = useState('');
  const [joinClubPhone, setJoinClubPhone] = useState('');
  const [submittingJoinClub, setSubmittingJoinClub] = useState(false);

  // Upgrade Subscription State
  const [upgradeParticipant, setUpgradeParticipant] = useState<SessionParticipant | null>(null);
  const [purchasableLevels, setPurchasableLevels] = useState<MembershipLevel[]>([]);
  const [selectedTierId, setSelectedTierId] = useState<number | null>(null);
  const [loadingLevels, setLoadingLevels] = useState(false);
  const [upgradePhone, setUpgradePhone] = useState('');
  const [upgradeName, setUpgradeName] = useState('');
  const [submittingUpgrade, setSubmittingUpgrade] = useState(false);

  // Early Settle State
  const [settlingParticipant, setSettlingParticipant] = useState<SessionParticipant | null>(null);
  const [paymentMethods, setPaymentMethods] = useState<PaymentMethod[]>([]);
  const [settleMethod, setSettleMethod] = useState<string>('card');
  const [settleNotes, setSettleNotes] = useState('');
  const [submittingSettle, setSubmittingSettle] = useState(false);
  const [settledPlayerResult, setSettledPlayerResult] = useState<any | null>(null);
  const [cafeName, setCafeName] = useState<string>('کافه بردگیم');

  useEffect(() => {
    try {
      const cached = localStorage.getItem('cafe_name');
      if (cached) setCafeName(cached);
    } catch (_) {}
  }, [isOpen]);

  useEffect(() => {
    if (isOpen) {
      if (table.participants && table.participants.length > 0) {
        setParticipants(table.participants);
      }
      loadParticipants();
      loadCustomers();
      api.paymentMethods.list({ active_only: true }).then((list) => {
        setPaymentMethods(list || []);
        if (list && list.length > 0) {
          setSettleMethod(list[0].code);
        }
      }).catch(() => {});
    }
  }, [isOpen, table.id, (table as any)?.current_session_id]);

  async function loadParticipants() {
    const effId = sessionId || (table as any).current_session_id || (table.participants && table.participants.length > 0 ? (table.participants[0] as any)?.session_id : undefined);
    setLoading(true);
    try {
      const fetchPlayersPromise = effId
        ? api.sessions.getPlayers(effId)
        : (table.id ? api.tables.getPlayers(table.id).catch(() => []) : Promise.resolve([]));

      const [playerData, tableServices] = await Promise.all([
        fetchPlayersPromise.catch(() => []),
        table.id ? api.gameServices.listTableServices(table.id).catch(() => []) : Promise.resolve([]),
      ]);

      const baseList = (Array.isArray(playerData) && playerData.length > 0)
        ? playerData
        : (table.participants || []);

      if (Array.isArray(baseList) && baseList.length > 0) {
        const merged = baseList.map((p) => {
          const matchedServices = (tableServices || []).filter(
            (s: any) => s.participant_id === p.id && !s.is_paid
          );
          const svcSum = matchedServices.reduce((sum: number, s: any) => sum + (s.total_price || 0), 0);
          const existingSvcFee = p.game_services_fee || 0;
          const finalSvcFee = Math.max(existingSvcFee, svcSum);
          const finalAllocatedServices =
            (p.allocated_game_services && p.allocated_game_services.length > 0)
              ? p.allocated_game_services
              : matchedServices.map((s: any) => ({
                  id: s.id,
                  name: s.game_service_name || s.name || 'خدمت بازی',
                  quantity: s.quantity,
                  unit_price: s.unit_price,
                  total_price: s.total_price,
                }));

          const hourlyFee = p.game_fee !== undefined ? p.game_fee : Math.max(0, (p.total_charge || 0) - (p.orders_fee || 0) - finalSvcFee);
          const ordersFee = p.orders_fee || 0;
          const totalWithAll = hourlyFee + ordersFee + finalSvcFee;

          return {
            ...p,
            session_id: p.session_id || effId,
            game_fee: hourlyFee,
            orders_fee: ordersFee,
            game_services_fee: finalSvcFee,
            allocated_game_services: finalAllocatedServices,
            total_with_orders: totalWithAll,
            total_charge: totalWithAll,
          };
        });
        setParticipants(merged);
      }
    } catch (err: any) {
      console.error('Error loading participants:', err);
      if (table.participants && table.participants.length > 0) {
        setParticipants(table.participants);
      }
    } finally {
      setLoading(false);
    }
  }

  async function loadCustomers() {
    try {
      const list = await api.customers.list();
      setCustomers(list);
    } catch {}
  }

  async function handleTogglePausePlayer(p: SessionParticipant) {
    const effSessionId = sessionId || (table as any).current_session_id || p.session_id;
    if (!effSessionId) return;
    try {
      const isStopped = p.is_paused || p.status === 'paused' || !!p.leave_time || !!p.left_at;
      if (isStopped) {
        await api.sessions.resumePlayer(effSessionId, p.id);
        showToast(`تایمر بازی برای ${p.name || 'بازیکن'} ادامه یافت`, 'success');
      } else {
        await api.sessions.pausePlayer(effSessionId, p.id);
        showToast(`تایمر بازی برای ${p.name || 'بازیکن'} متوقف شد`, 'info');
      }
      await loadParticipants();
      onSuccess();
    } catch (err: any) {
      showToast(err.message || 'خطا در تغییر وضعیت بازیکن', 'error');
    }
  }

  async function handleRemovePlayerWithoutSettle(p: SessionParticipant) {
    const effSessionId = sessionId || (table as any).current_session_id || p.session_id;
    if (!effSessionId) {
      showToast('نشست فعال یافت نشد', 'error');
      return;
    }
    const pName = p.name || p.player_name || 'این بازیکن';
    if (!confirm(`آیا از حذف بازیکن «${pName}» بدون تسویه اطمینان دارید؟ ورودی این بازیکن کاملاً از صورت‌حساب کسر خواهد شد (استفاده در صورت ثبت اشتباه تعداد).`)) {
      return;
    }
    try {
      await api.sessions.removePlayer(effSessionId, p.id);
      showToast(`بازیکن «${pName}» با موفقیت حذف شد و ورودی او از فاکتور کسر گردید`, 'success');
      await loadParticipants();
      onSuccess();
    } catch (err: any) {
      showToast(err.message || 'خطا در حذف بازیکن', 'error');
    }
  }

  async function handleAddPlayer(e: React.FormEvent) {
    e.preventDefault();
    const effSessionId = sessionId || (table as any).current_session_id;
    if (!effSessionId) {
      showToast('نشست فعال روی میز یافت نشد', 'error');
      return;
    }
    if (!newPlayerName.trim()) {
      showToast('نام بازیکن الزامی است', 'error');
      return;
    }

    setAddingPlayer(true);
    try {
      await api.sessions.addPlayer(effSessionId, {
        customer_id: selectedCustomerId ? Number(selectedCustomerId) : undefined,
        name: newPlayerName.trim(),
        player_name: newPlayerName.trim(),
        phone: newPlayerPhone.trim() || undefined,
        player_phone: newPlayerPhone.trim() || undefined,
      });
      showToast('بازیکن جدید با زمان ورود فعلی به میز افزوده شد', 'success');
      setNewPlayerName('');
      setNewPlayerPhone('');
      setSelectedCustomerId('');
      setShowAddPlayer(false);
      await loadParticipants();
      onSuccess();
    } catch (err: any) {
      showToast(err.message || 'خطا در افزودن بازیکن', 'error');
    } finally {
      setAddingPlayer(false);
    }
  }

  function openEditModal(p: SessionParticipant) {
    setEditingParticipant(p);
    setEditName(p.name || p.player_name || '');
    setEditPhone(p.phone || p.player_phone || '');
    const jTime = p.join_time || p.joined_at;
    const lTime = p.leave_time || p.left_at;
    setEditJoinTime(jTime ? new Date(jTime).toISOString() : new Date().toISOString());
    const hasLeave = Boolean(lTime && p.status !== 'active');
    setIsPlayerActive(!hasLeave);
    setEditLeaveTime(hasLeave && lTime ? new Date(lTime).toISOString() : '');
  }

  async function handleSaveEdit(e: React.FormEvent) {
    e.preventDefault();
    const effSessionId = sessionId || editingParticipant?.session_id;
    if (!effSessionId || !editingParticipant) return;
    if (!editJoinTime) {
      showToast('زمان ورود الزامی است', 'error');
      return;
    }
    if (!isPlayerActive && editLeaveTime && new Date(editJoinTime) > new Date(editLeaveTime)) {
      showToast('زمان ورود نمی‌تواند پس از زمان خروج باشد', 'error');
      return;
    }

    setSavingEdit(true);
    try {
      await api.sessions.updatePlayer(effSessionId, editingParticipant.id, {
        name: editName.trim(),
        player_name: editName.trim(),
        phone: editPhone.trim() || undefined,
        player_phone: editPhone.trim() || undefined,
        join_time: editJoinTime ? new Date(editJoinTime).toISOString() : undefined,
        leave_time: isPlayerActive ? null : (editLeaveTime ? new Date(editLeaveTime).toISOString() : null),
        is_active: isPlayerActive,
      });
      showToast('زمان و وضعیت بازیکن با موفقیت به‌روزرسانی شد', 'success');
      setEditingParticipant(null);
      await loadParticipants();
      onSuccess();
    } catch (err: any) {
      showToast(err.message || 'خطا در ویرایش زمان بازیکن', 'error');
    } finally {
      setSavingEdit(false);
    }
  }

  async function openUpgradeModal(p: SessionParticipant) {
    setUpgradeParticipant(p);
    setUpgradeName(p.name || p.player_name || '');
    setUpgradePhone(p.phone || p.player_phone || '');
    setLoadingLevels(true);
    try {
      const allLevels: MembershipLevel[] = await api.customers.getMembershipLevels({ active_only: true });
      const pTiers = (allLevels || []).filter(
        (lvl) => lvl.is_active && ((lvl.tier_type === 'purchase') || (lvl.name.toLowerCase() in { gold: 1, platinum: 1 }) || Number(lvl.min_spend || 0) > 0)
      );
      const effectiveTiers = pTiers.length > 0 ? pTiers : (allLevels || []).filter(lvl => lvl.is_active);
      setPurchasableLevels(effectiveTiers);
      if (effectiveTiers.length > 0) {
        const match = effectiveTiers.find((t) => t.id === p.customer?.membership_level_id);
        setSelectedTierId(match ? match.id : effectiveTiers[0].id);
      } else {
        setSelectedTierId(null);
      }
    } catch (err) {
      console.error(err);
      setPurchasableLevels([]);
      setSelectedTierId(null);
    } finally {
      setLoadingLevels(false);
    }
  }

  async function handleConfirmUpgrade(e: React.FormEvent) {
    e.preventDefault();
    const effSessionId = sessionId || (table as any).current_session_id || upgradeParticipant?.session_id;
    if (!upgradeParticipant || !effSessionId || !selectedTierId) {
      showToast('لطفاً یک سطح اشتراک را انتخاب فرمایید', 'error');
      return;
    }

    const selectedTier = purchasableLevels.find((t) => t.id === selectedTierId);
    if (!selectedTier) {
      showToast('سطح اشتراک انتخاب‌شده نامعتبر است', 'error');
      return;
    }

    setSubmittingUpgrade(true);
    try {
      await api.sessions.upgradePlayerSubscription(effSessionId, upgradeParticipant.id, {
        level_id: selectedTier.id,
        level_name: selectedTier.name,
        phone: upgradePhone.trim() || undefined,
        name: upgradeName.trim() || undefined,
      });
      showToast(`اشتراک بازیکن "${upgradeName || upgradeParticipant.name}" با موفقیت به سطح «${selectedTier.persian_name}» ارتقا یافت`, 'success');
      setUpgradeParticipant(null);
      await loadParticipants();
      onSuccess();
    } catch (err: any) {
      showToast(err.message || 'خطا در ارتقای اشتراک بازیکن', 'error');
    } finally {
      setSubmittingUpgrade(false);
    }
  }

  function openJoinClub(p: SessionParticipant) {
    setJoinClubParticipant(p);
    setJoinClubName(p.name || p.player_name || '');
    setJoinClubPhone(p.phone || p.player_phone || '');
  }

  async function handleConfirmJoinClub(e: React.FormEvent) {
    e.preventDefault();
    const effSessionId = sessionId || (table as any).current_session_id || joinClubParticipant?.session_id;
    if (!effSessionId || !joinClubParticipant) return;
    if (!joinClubPhone.trim()) {
      showToast('شماره همراه الزامی است', 'error');
      return;
    }

    setSubmittingJoinClub(true);
    try {
      await api.sessions.registerPlayerToClub(effSessionId, joinClubParticipant.id, {
        name: joinClubName.trim() || undefined,
        phone: joinClubPhone.trim(),
      });
      showToast(`بازیکن '${joinClubName}' با موفقیت به عنوان عضو باشگاه ثبت شد`, 'success');
      setJoinClubParticipant(null);
      await loadParticipants();
      onSuccess();
    } catch (err: any) {
      showToast(err.message || 'خطا در ثبت عضویت باشگاه', 'error');
    } finally {
      setSubmittingJoinClub(false);
    }
  }

  async function handleSettleEarly(e: React.FormEvent) {
    e.preventDefault();
    const effSessionId = sessionId || settlingParticipant?.session_id || table.current_session_id;
    if (!effSessionId || !settlingParticipant) return;

    setSubmittingSettle(true);
    try {
      const res = await api.sessions.settlePlayer(effSessionId, settlingParticipant.id, {
        payment_method: settleMethod,
        notes: settleNotes.trim() || undefined,
        include_orders: true,
        include_game_services: true,
      });
      showToast(res.message || `خروج و تسویه حساب بازیکن '${settlingParticipant.name}' ثبت شد`, 'success');
      const latestPart = participants.find((x) => x.id === settlingParticipant.id) || settlingParticipant;
      setSettledPlayerResult({
        ...res,
        participant: latestPart,
        method: settleMethod,
        notes: settleNotes.trim() || res?.notes || undefined,
      });
      setSettlingParticipant(null);
      setSettleNotes('');
      await loadParticipants();
      onSuccess();
    } catch (err: any) {
      showToast(err.message || 'خطا در تسویه بازیکن', 'error');
    } finally {
      setSubmittingSettle(false);
    }
  }

  if (!isOpen) return null;

  // Show all active and paused/stopped unsettled participants (only exclude settled/completed)
  const activeParticipants = (participants || []).filter(
    (p) => p.status !== 'completed' && !p.is_settled
  );
  const activeCount = activeParticipants.filter((p) => p.status === 'active' && !p.leave_time).length;

  return (
    <div className={`${settledPlayerResult ? 'print-modal-root' : 'print:hidden'} fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-fadeIn print:p-0 print:bg-transparent print:static`}>
      <div className="printable-modal-box bg-white rounded-2xl shadow-2xl max-w-2xl w-full p-6 border border-slate-100 max-h-[92vh] overflow-y-auto print:max-w-none print:w-full print:p-0 print:border-none print:shadow-none print:m-0 print:overflow-visible">
        <div className="flex items-center justify-between pb-3 border-b border-slate-100 mb-4 print:hidden">
          <div className="flex items-center gap-2">
            <span className="text-2xl">👥</span>
            <div>
              <h2 className="font-extrabold text-base text-slate-900">
                مدیریت بازیکنان میز {toPersianDigits(table.table_number)}
              </h2>
              <p className="text-xs text-slate-500">
                بردگیم: <span className="font-bold text-amber-900">{table.current_boardgame_name || 'در حال بازی'}</span> | نرخ: ۸۰,۰۰۰ تومان/ساعت/نفر
              </p>
            </div>
          </div>
          <button onClick={onClose} className="p-1.5 text-slate-400 hover:text-slate-700 rounded-lg">
            ✕
          </button>
        </div>

        {/* Action Header */}
        <div className="flex items-center justify-between mb-3 print:hidden">
          <div className="text-xs font-bold text-slate-700 flex items-center gap-2">
            <span>لیست بازیکنان ({toPersianDigits(participants.length)} نفر کل):</span>
            <span className="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 text-[10px] font-extrabold">
              {toPersianDigits(activeCount)} فعال در حال حاضر
            </span>
          </div>
          <button
            type="button"
            onClick={() => setShowAddPlayer(!showAddPlayer)}
            className="py-1.5 px-3 bg-amber-800 hover:bg-amber-900 text-white rounded-xl text-xs font-bold shadow-2xs transition-all flex items-center gap-1.5"
          >
            <span>➕</span> افزودن بازیکن جدید
          </button>
        </div>

        {/* Add Player Box */}
        {showAddPlayer && (
          <form onSubmit={handleAddPlayer} className="p-3.5 bg-amber-50/70 border border-amber-200 rounded-xl mb-4 text-xs space-y-3 animate-fadeIn print:hidden">
            <div className="font-bold text-amber-950 flex items-center gap-1">
              <span>➕</span> ورود بازیکن جدید به میز فعال
            </div>
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="block text-[11px] font-bold text-slate-700 mb-1">نام بازیکن:</label>
                <input
                  type="text"
                  required
                  placeholder="مثلاً: سارا احمدی یا مهمان"
                  value={newPlayerName}
                  onChange={(e) => setNewPlayerName(e.target.value)}
                  className="w-full px-2.5 py-1.5 bg-white border border-slate-200 rounded-lg"
                />
              </div>
              <div>
                <label className="block text-[11px] font-bold text-slate-700 mb-1">شماره تماس (اختیاری):</label>
                <input
                  type="text"
                  placeholder="0912xxxxxxx"
                  value={newPlayerPhone}
                  onChange={(e) => setNewPlayerPhone(e.target.value)}
                  className="w-full px-2.5 py-1.5 bg-white border border-slate-200 rounded-lg font-mono text-left"
                />
              </div>
            </div>

            <div>
              <label className="block text-[11px] font-bold text-slate-700 mb-1">عضویت در باشگاه مشتریان (اختیاری):</label>
              <select
                value={selectedCustomerId}
                onChange={(e) => {
                  const val = e.target.value;
                  setSelectedCustomerId(val ? Number(val) : '');
                  if (val) {
                    const found = customers.find((c) => c.id === Number(val));
                    if (found) {
                      setNewPlayerName(found.name);
                      setNewPlayerPhone(found.phone || '');
                    }
                  }
                }}
                className="w-full px-2.5 py-1.5 bg-white border border-slate-200 rounded-lg"
              >
                <option value="">بازیکن مهمان (بدون عضویت باشگاه)...</option>
                {customers.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name} — {c.phone || 'بدون شماره'} {c.is_club_member ? `(عضو باشگاه: ${toPersianDigits(c.points)} امتیاز)` : '(مشتری عادی)'}
                  </option>
                ))}
              </select>
            </div>

            <div className="flex gap-2 justify-end pt-1">
              <button
                type="button"
                onClick={() => setShowAddPlayer(false)}
                className="py-1 px-3 bg-slate-100 hover:bg-slate-200 text-slate-600 rounded-lg font-bold"
              >
                انصراف
              </button>
              <button
                type="submit"
                disabled={addingPlayer}
                className="py-1 px-3 bg-amber-800 hover:bg-amber-900 text-white rounded-lg font-bold disabled:opacity-50"
              >
                {addingPlayer ? 'در حال ثبت...' : 'ثبت ورود بازیکن'}
              </button>
            </div>
          </form>
        )}

        {/* Participants Table (Active un-settled players only - Requirement 2-2) */}
        {loading ? (
          <div className="py-8 text-center text-xs text-slate-400">در حال بارگذاری لیست بازیکنان...</div>
        ) : activeParticipants.length === 0 ? (
          <div className="py-8 text-center text-xs text-slate-400 bg-slate-50 border border-dashed border-slate-200 rounded-xl">
            هیچ بازیکن فعالی برای این میز وجود ندارد (تمام بازیکنان تسویه شده یا خارج شده‌اند).
          </div>
        ) : (
          <div className="space-y-2">
            {activeParticipants.map((p) => {
              const isSettled = p.status === 'completed' || p.is_settled;
              const name = p.name || p.player_name || 'بازیکن';
              const phone = p.phone || p.player_phone;
              const jTime = p.join_time || p.joined_at;
              const lTime = p.leave_time || p.left_at;
              const isClub = p.is_club_member;

              return (
                <div
                  key={p.id}
                  className={`p-3.5 rounded-xl border text-xs flex flex-col lg:flex-row lg:items-center justify-between gap-3 overflow-hidden ${
                    isSettled ? 'bg-slate-50 border-slate-200 opacity-80' : 'bg-white border-amber-200/90 shadow-2xs'
                  }`}
                >
                  <div className="space-y-1 flex-1 min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="font-extrabold text-slate-900 text-sm">{name}</span>
                      {phone && <span className="text-slate-400 font-mono text-[10px]">({toPersianDigits(phone)})</span>}
                      {isClub ? (
                        <div className="flex items-center gap-1.5 flex-wrap">
                          <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${
                            p.membership_level_name === 'پلاتینیومی'
                              ? 'bg-purple-100 text-purple-900 border-purple-300'
                              : p.membership_level_name === 'طلایی'
                              ? 'bg-amber-100 text-amber-950 border-amber-300'
                              : 'bg-amber-50 text-amber-900 border-amber-200'
                          }`}>
                            {p.membership_level_name === 'پلاتینیومی' ? '💎 پلاتینیومی (۱۵٪)' : p.membership_level_name === 'طلایی' ? '👑 طلایی (۱۰٪)' : '⭐ عضو باشگاه'}
                          </span>
                          {p.membership_level_name !== 'پلاتینیومی' && (
                            <button
                              type="button"
                              onClick={() => openUpgradeModal(p, p.membership_level_name === 'طلایی' ? 'Platinum' : 'Gold')}
                              className="px-2 py-0.5 rounded-full text-[10px] bg-amber-50 hover:bg-amber-100 text-amber-900 border border-amber-300 font-bold transition-all flex items-center gap-0.5"
                              title="ارتقا به اشتراک طلایی یا پلاتینیومی"
                            >
                              <span>👑</span> {p.membership_level_name === 'طلایی' ? 'ارتقا به پلاتینیومی' : 'ارتقا به طلایی/پلاتین'}
                            </button>
                          )}
                        </div>
                      ) : (
                        <div className="flex items-center gap-1.5 flex-wrap">
                          <span className="px-2 py-0.5 rounded-full text-[10px] bg-slate-100 text-slate-600 font-medium">
                            👤 مهمان
                          </span>
                          <button
                            type="button"
                            onClick={() => openJoinClub(p)}
                            className="px-2 py-0.5 rounded-full text-[10px] bg-emerald-50 hover:bg-emerald-100 text-emerald-800 border border-emerald-300 font-bold transition-all"
                            title="ثبت در باشگاه مشتریان"
                          >
                            ⭐ عضویت در باشگاه
                          </button>
                          <button
                            type="button"
                            onClick={() => openUpgradeModal(p, 'Gold')}
                            className="px-2 py-0.5 rounded-full text-[10px] bg-amber-50 hover:bg-amber-100 text-amber-900 border border-amber-300 font-bold transition-all flex items-center gap-0.5"
                            title="خرید اشتراک طلایی یا پلاتینیومی برای این بازیکن"
                          >
                            <span>👑</span> ارتقا به طلایی/پلاتین
                          </button>
                        </div>
                      )}
                      {isSettled ? (
                        <span className="px-2 py-0.5 rounded-md text-[10px] bg-slate-200 text-slate-700 font-bold">
                          تسویه‌شده و خارج
                        </span>
                      ) : p.is_paused || p.status === 'paused' ? (
                        <span className="px-2 py-0.5 rounded-md text-[10px] bg-amber-100 text-amber-900 font-bold flex items-center gap-1 border border-amber-300">
                          <span>⏸️</span> زمان متوقف‌شده
                        </span>
                      ) : lTime ? (
                        <span className="px-2 py-0.5 rounded-md text-[10px] bg-amber-100 text-amber-900 font-bold">
                          خروج ثبت‌شده (در انتظار تسویه)
                        </span>
                      ) : (
                        <span className="px-2 py-0.5 rounded-md text-[10px] bg-emerald-100 text-emerald-800 font-bold animate-pulse">
                          در حال بازی
                        </span>
                      )}
                    </div>

                    <div className="text-[11px] text-slate-500 flex flex-wrap gap-x-3 gap-y-0.5">
                      <span>ورود: <strong className="font-mono text-slate-700">{formatDateTime(jTime || '')}</strong></span>
                      {lTime && <span>خروج: <strong className="font-mono text-slate-700">{formatDateTime(lTime)}</strong></span>}
                      {p.actual_minutes !== undefined && (
                        <span>
                          حضور واقعی: <strong className="text-slate-800">{toPersianDigits(p.actual_minutes)} دقیقه</strong>
                        </span>
                      )}
                      {p.billable_minutes !== undefined && (
                        <span>
                          مشمول (گرد ۳۰): <strong className="text-amber-900">{toPersianDigits(p.billable_minutes)} دقیقه</strong>
                        </span>
                      )}
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center justify-end gap-1.5 shrink-0 max-w-full">
                    <div className="text-left font-mono font-bold text-slate-900 pl-2 shrink-0">
                      <div>{formatPrice(p.total_with_orders || p.total_charge || 0)}</div>
                      {(p.game_services_fee || 0) > 0 && (
                        <div className="text-[10px] text-purple-900 font-bold">
                          (شامل {formatPrice(p.game_services_fee || 0)} خدمات)
                        </div>
                      )}
                      {(p.orders_fee || 0) > 0 && (
                        <div className="text-[10px] text-amber-800 font-normal">
                          (شامل {formatPrice(p.orders_fee || 0)} کافه)
                        </div>
                      )}
                    </div>
                    <button
                      type="button"
                      onClick={() => openUpgradeModal(p, p.membership_level_name === 'طلایی' ? 'Platinum' : 'Gold')}
                      className="py-1 px-2 text-amber-900 bg-amber-50 hover:bg-amber-100 border border-amber-200 rounded-lg text-[11px] font-bold flex items-center gap-1 transition-all whitespace-nowrap"
                      title="ارتقا به سطح اشتراک طلایی یا پلاتینیومی"
                    >
                      <span>👑</span> ارتقا
                    </button>
                    {!isSettled && (
                      <button
                        type="button"
                        onClick={() => handleTogglePausePlayer(p)}
                        className={`py-1 px-2 rounded-lg text-[11px] font-bold flex items-center gap-1 border transition-all whitespace-nowrap ${
                          p.is_paused || p.status === 'paused' || p.leave_time || p.left_at
                            ? 'bg-emerald-50 hover:bg-emerald-100 text-emerald-800 border-emerald-300'
                            : 'bg-amber-50 hover:bg-amber-100 text-amber-800 border-amber-300'
                        }`}
                        title={p.is_paused || p.status === 'paused' || p.leave_time || p.left_at ? 'ادامه مجدد زمان بازی این بازیکن' : 'توقف موقت زمان این بازیکن'}
                      >
                        <span>{p.is_paused || p.status === 'paused' || p.leave_time || p.left_at ? '▶️' : '⏸️'}</span>
                        {p.is_paused || p.status === 'paused' || p.leave_time || p.left_at ? 'ادامه بازی' : 'توقف بازی'}
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => openEditModal(p)}
                      className="py-1 px-2 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-lg text-[11px] font-bold flex items-center gap-1 whitespace-nowrap"
                      title="ویرایش زمان ورود و خروج"
                    >
                      <span>✏️</span> ویرایش
                    </button>
                    {!isSettled && (
                      <button
                        type="button"
                        onClick={() => handleRemovePlayerWithoutSettle(p)}
                        className="p-1 text-rose-500 hover:text-rose-700 hover:bg-rose-50 rounded-lg text-xs"
                        title="حذف بازیکن بدون تسویه (کسر ورودی در صورت ثبت اشتباه تعداد)"
                      >
                        🗑️
                      </button>
                    )}
                    {!isSettled && (
                      <button
                        type="button"
                        onClick={() => setSettlingParticipant(p)}
                        className="py-1 px-2.5 bg-rose-600 hover:bg-rose-700 text-white rounded-lg text-[11px] font-bold shadow-2xs whitespace-nowrap flex items-center gap-1"
                        title="تسویه زودهنگام و خروج این بازیکن"
                      >
                        <span>⚡</span> تسویه زودهنگام
                      </button>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}

        {/* Edit Times Modal Sub-dialog */}
        {editingParticipant && (
          <div className="fixed inset-0 z-60 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs">
            <form onSubmit={handleSaveEdit} className="bg-white rounded-2xl p-5 max-w-sm w-full border border-slate-100 shadow-xl space-y-3 text-xs">
              <div className="font-extrabold text-sm text-slate-900 pb-2 border-b border-slate-100">
                ✏️ ویرایش زمان‌های بازیکن: {editingParticipant.name || editingParticipant.player_name}
              </div>
              <div>
                <label className="block text-[11px] font-bold text-slate-700 mb-1">نام بازیکن:</label>
                <input
                  type="text"
                  required
                  value={editName}
                  onChange={(e) => setEditName(e.target.value)}
                  className="w-full px-2.5 py-1.5 bg-slate-50 border border-slate-200 rounded-lg"
                />
              </div>
              <div>
                <label className="block text-[11px] font-bold text-slate-700 mb-1">شماره تماس:</label>
                <input
                  type="text"
                  value={editPhone}
                  onChange={(e) => setEditPhone(e.target.value)}
                  className="w-full px-2.5 py-1.5 bg-slate-50 border border-slate-200 rounded-lg font-mono text-left"
                />
              </div>
              <ShamsiDateTimePicker
                label="زمان ورود (شمسی):"
                required
                value={editJoinTime}
                onChange={(iso) => setEditJoinTime(iso)}
              />
              {/* وضعیت فعال بودن بازیکن و زمان خروج */}
              <div className="bg-slate-50 border border-slate-200/80 rounded-xl p-3 space-y-2.5">
                <label className="flex items-center gap-2 cursor-pointer select-none">
                  <input
                    type="checkbox"
                    checked={isPlayerActive}
                    onChange={(e) => {
                      const active = e.target.checked;
                      setIsPlayerActive(active);
                      if (active) {
                        setEditLeaveTime('');
                      }
                    }}
                    className="w-4 h-4 text-emerald-600 rounded border-slate-300 focus:ring-emerald-500 cursor-pointer"
                  />
                  <div className="flex flex-col">
                    <span className="font-bold text-[11px] text-slate-800">
                      بازیکن هم‌اکنون فعال و حاضر است (خالی بودن زمان خروج)
                    </span>
                    <span className="text-[10px] text-slate-500">
                      تایمر بازی برای این بازیکن محاسبه و جاری می‌ماند
                    </span>
                  </div>
                </label>

                {isPlayerActive ? (
                  <div className="flex items-center gap-1.5 px-2.5 py-1.5 bg-emerald-50 border border-emerald-200 rounded-lg text-emerald-700 text-[11px] font-medium">
                    <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse"></span>
                    <span>وضعیت: <strong>فعال سر میز</strong> (زمان خروج خالی ثبت خواهد شد)</span>
                  </div>
                ) : (
                  <div className="space-y-1 pt-1 border-t border-slate-200/60">
                    <div className="flex items-center justify-between">
                      <label className="block text-[11px] font-bold text-slate-700">ثبت زمان خروج (شمسی):</label>
                      <button
                        type="button"
                        onClick={() => {
                          setIsPlayerActive(true);
                          setEditLeaveTime('');
                        }}
                        className="text-[10px] text-emerald-600 font-bold hover:underline"
                      >
                        تغییر به بازیکن فعال
                      </button>
                    </div>
                    <ShamsiDateTimePicker
                      value={editLeaveTime}
                      onChange={(iso) => setEditLeaveTime(iso)}
                    />
                    <p className="text-[10px] text-slate-400">با ثبت زمان خروج، تایمر این بازیکن در زمان مشخص‌شده متوقف می‌شود.</p>
                  </div>
                )}
              </div>

              <div className="flex gap-2 pt-2 border-t border-slate-100">
                <button
                  type="button"
                  onClick={() => setEditingParticipant(null)}
                  className="flex-1 py-1.5 px-3 bg-slate-100 hover:bg-slate-200 text-slate-600 rounded-lg font-bold"
                >
                  انصراف
                </button>
                <button
                  type="submit"
                  disabled={savingEdit}
                  className="flex-1 py-1.5 px-3 bg-amber-800 hover:bg-amber-900 text-white rounded-lg font-bold disabled:opacity-50"
                >
                  {savingEdit ? 'در حال ثبت...' : 'ذخیره تغییرات'}
                </button>
              </div>
            </form>
          </div>
        )}

                {/* Upgrade Subscription Modal Sub-dialog */}
        {upgradeParticipant && (
          <div className="fixed inset-0 z-60 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-fadeIn">
            <form onSubmit={handleConfirmUpgrade} className="bg-white rounded-2xl p-5 max-w-sm w-full border border-slate-100 shadow-xl space-y-3.5 text-xs">
              <div className="flex items-center justify-between pb-2 border-b border-slate-100">
                <h3 className="font-extrabold text-sm text-slate-900 flex items-center gap-1.5">
                  <span>👑</span> ارتقای بازیکن به اشتراک طلایی یا پلاتینیومی
                </h3>
                <button
                  type="button"
                  onClick={() => setUpgradeParticipant(null)}
                  className="p-1 text-slate-400 hover:text-slate-700"
                >
                  ✕
                </button>
              </div>

              <div className="bg-amber-50/70 border border-amber-200/80 rounded-xl p-2.5 text-slate-700 space-y-1">
                <div>بازیکن: <strong className="text-slate-900 font-black">{upgradeParticipant.name || upgradeParticipant.player_name}</strong></div>
                <div className="text-[10px] text-amber-900 font-medium">
                  سطوح طلایی و پلاتینیومی اشتراک خریدنی هستند و با امتیاز تغییر نمی‌کنند. تخفیف اختصاصی فوراً روی ورودی بازی این بازیکن اعمال خواهد شد.
                </div>
              </div>

              <div>
                <label className="block font-bold text-slate-700 mb-1.5">انتخاب سطح اشتراک خریدنی:</label>
                {loadingLevels ? (
                  <div className="p-4 bg-slate-50 border border-slate-200 rounded-xl text-center text-slate-500 font-medium">
                    در حال بارگذاری سطوح اشتراک...
                  </div>
                ) : purchasableLevels.length === 0 ? (
                  <div className="p-4 bg-slate-50 border border-dashed border-slate-200 rounded-xl text-center space-y-1.5">
                    <span className="text-xl">⚠️</span>
                    <div className="font-bold text-slate-700 text-xs">هیچ سطح اشتراک خریدنی فعالی تعریف نشده است</div>
                    <p className="text-[11px] text-slate-400">
                      جهت تعریف اشتراک‌های خریدنی یا VIP، به بخش «تنظیمات &gt; سطوح باشگاه مشتریان» مراجعه فرمایید.
                    </p>
                  </div>
                ) : (
                  <div className="space-y-2 max-h-60 overflow-y-auto p-1">
                    {purchasableLevels.map((tier) => {
                      const isSelected = selectedTierId === tier.id;
                      return (
                        <div
                          key={tier.id}
                          onClick={() => setSelectedTierId(tier.id)}
                          className={`p-3 rounded-xl border text-right cursor-pointer transition-all space-y-1.5 ${
                            isSelected
                              ? 'bg-purple-50/90 border-purple-400 text-purple-950 ring-2 ring-purple-400/30 shadow-2xs font-bold'
                              : 'bg-slate-50/60 border-slate-200 text-slate-700 hover:bg-slate-100'
                          }`}
                        >
                          <div className="flex items-center justify-between">
                            <span className="font-black text-xs flex items-center gap-1.5">
                              <span>👑</span> {tier.persian_name}
                              <span className="text-[10px] text-slate-400 font-mono font-normal">({tier.name})</span>
                            </span>
                            <span className="text-[11px] text-purple-800 font-bold bg-white px-2 py-0.5 rounded border border-purple-200">
                              {toPersianDigits(tier.discount_percent)}٪ تخفیف ورودی
                            </span>
                          </div>

                          {tier.min_spend && tier.min_spend > 0 ? (
                            <div className="text-[10px] text-slate-500 font-mono">
                              هزینه اشتراک / خرید: {formatPrice(tier.min_spend)}
                            </div>
                          ) : null}

                          {(tier.description || tier.benefits || tier.perk_description) && (
                            <div className="text-[10px] text-slate-600 line-clamp-2 leading-relaxed">
                              {tier.benefits || tier.description || tier.perk_description}
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>

              {(!upgradeParticipant.customer_id || !upgradeParticipant.phone) && (
                <div>
                  <label className="block font-bold text-slate-700 mb-1">شماره تلفن همراه (جهت ثبت اشتراک):</label>
                  <input
                    type="tel"
                    required
                    dir="ltr"
                    placeholder="0912xxxxxxx"
                    value={upgradePhone}
                    onChange={(e) => setUpgradePhone(e.target.value)}
                    className="w-full px-2.5 py-1.5 bg-slate-50 border border-slate-200 rounded-lg text-xs font-mono text-left"
                  />
                </div>
              )}

              <div className="flex gap-2 pt-2 border-t border-slate-100">
                <button
                  type="button"
                  onClick={() => setUpgradeParticipant(null)}
                  className="flex-1 py-1.5 px-3 bg-slate-100 hover:bg-slate-200 text-slate-600 rounded-lg font-bold"
                >
                  انصراف
                </button>
                <button
                  type="submit"
                  disabled={submittingUpgrade}
                  className="flex-1 py-1.5 px-3 bg-amber-700 hover:bg-amber-800 text-white rounded-lg font-bold shadow-2xs transition-all disabled:opacity-50"
                >
                  {submittingUpgrade ? 'در حال ثبت...' : 'تایید و ارتقای اشتراک'}
                </button>
              </div>
            </form>
          </div>
        )}

        {/* Join Club Modal Sub-dialog (Requirement 1-1) */}
        {joinClubParticipant && (
          <div className="fixed inset-0 z-60 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs">
            <form onSubmit={handleConfirmJoinClub} className="bg-white rounded-2xl p-5 max-w-sm w-full border border-slate-100 shadow-xl space-y-3 text-xs animate-fadeIn">
              <div className="font-extrabold text-sm text-slate-900 pb-2 border-b border-slate-100 flex items-center gap-1.5">
                <span>⭐</span> ثبت‌نام بازیکن در باشگاه مشتریان
              </div>
              <p className="text-slate-600 text-[11px] leading-relaxed">
                با ثبت اطلاعات، این بازیکن به باشگاه مشتریان متصل شده و امتیازات فاکتور و تخفیف سطح عضویت به او تعلق می‌گیرد:
              </p>
              <div>
                <label className="block text-[11px] font-bold text-slate-700 mb-1">نام و نام خانوادگی:</label>
                <input
                  type="text"
                  required
                  placeholder="نام بازیکن..."
                  value={joinClubName}
                  onChange={(e) => setJoinClubName(e.target.value)}
                  className="w-full px-2.5 py-1.5 bg-slate-50 border border-slate-200 rounded-lg text-xs"
                />
              </div>
              <div>
                <label className="block text-[11px] font-bold text-slate-700 mb-1">شماره تلفن همراه (الزامی):</label>
                <input
                  type="tel"
                  required
                  placeholder="0912xxxxxxx"
                  value={joinClubPhone}
                  onChange={(e) => setJoinClubPhone(e.target.value)}
                  className="w-full px-2.5 py-1.5 bg-slate-50 border border-slate-200 rounded-lg text-xs font-mono text-left"
                  dir="ltr"
                />
              </div>
              <div className="flex gap-2 pt-2 border-t border-slate-100">
                <button
                  type="button"
                  onClick={() => setJoinClubParticipant(null)}
                  className="flex-1 py-1.5 px-3 bg-slate-100 hover:bg-slate-200 text-slate-600 rounded-lg font-bold"
                >
                  انصراف
                </button>
                <button
                  type="submit"
                  disabled={submittingJoinClub}
                  className="flex-1 py-1.5 px-3 bg-emerald-800 hover:bg-emerald-900 text-white rounded-lg font-bold shadow-2xs disabled:opacity-50"
                >
                  {submittingJoinClub ? 'در حال ثبت...' : 'ثبت عضویت'}
                </button>
              </div>
            </form>
          </div>
        )}

        {/* Settled Player Printable Receipt Modal */}
        {settledPlayerResult && (() => {
          const pObj = settledPlayerResult.participant || {};
          const hourlyFee = settledPlayerResult.hourly_game_fee ?? settledPlayerResult.game_service_charge ?? 0;
          const bMins = settledPlayerResult.billable_minutes || pObj.billable_minutes || 0;
          const hourlyRateEst = bMins > 0 && hourlyFee > 0 ? Math.round(hourlyFee / (bMins / 60)) : 80000;
          const allocServices = pObj.allocated_game_services || [];
          const allocOrders = pObj.allocated_order_items || [];
          const matchedPm = paymentMethods.find((m) => m.code === settledPlayerResult.method);
          const pmLabel = matchedPm ? matchedPm.name : (settledPlayerResult.method === 'card' ? 'کارت‌خوان بانکی' : settledPlayerResult.method === 'cash' ? 'وجه نقد' : settledPlayerResult.method === 'points' ? 'امتیاز باشگاه' : settledPlayerResult.method);
          let rIdx = 1;

          return (
            <div className="fixed inset-0 z-60 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-fadeIn print:p-0 print:bg-transparent print:static">
              <style media="print">{`
                @page {
                  size: 80mm auto;
                  margin: 1.5mm 2mm;
                }
                html, body {
                  width: 80mm !important;
                  max-width: 100% !important;
                  margin: 0 auto !important;
                  padding: 0 !important;
                }
              `}</style>
              <div className="printable-modal-box bg-white rounded-2xl p-5 max-w-md w-full border border-slate-100 shadow-2xl text-xs space-y-4 print:max-w-none print:w-full print:p-0 print:border-none print:shadow-none">
                <div id="printable-player-receipt" className="printable-receipt-card max-w-[310px] mx-auto p-3.5 border border-slate-300 rounded-xl bg-white space-y-2.5 font-vazir print:m-0 print:border-black print:rounded-none" dir="rtl">
                  <div className="text-center border-b-2 border-slate-800 print:border-black pb-2">
                    <h3 className="font-black text-base text-slate-900 print:text-black">{cafeName}</h3>
                    <p className="text-[10px] font-bold text-slate-600 print:text-black mt-0.5">فیش تسویه اختصاصی بازیکن (POS)</p>
                    <div className="mt-2 pt-1.5 border-t border-dashed border-slate-400 print:border-black text-[10px] text-slate-800 print:text-black space-y-0.5 text-right">
                      <div className="flex justify-between items-center">
                        <span>فاکتور: <strong className="font-mono">{settledPlayerResult.invoice_number}</strong></span>
                        <span>میز: <strong>{table.name ? `${table.name} (${toPersianDigits(table.table_number)})` : `میز ${toPersianDigits(table.table_number)}`}</strong></span>
                      </div>
                      <div className="flex justify-between items-center">
                        <span>بازیکن: <strong>{pObj.name || settledPlayerResult.name || 'بازیکن'}</strong></span>
                        <span>تاریخ: <strong className="font-mono">{formatDateTime(new Date().toISOString())}</strong></span>
                      </div>
                    </div>
                  </div>

                  {/* Compact 4-Column POS Itemized Table */}
                  <table className="pos-receipt-table w-full text-right text-[10px] border-collapse border border-slate-400 print:border-black" style={{ tableLayout: 'fixed', width: '100%' }}>
                    <colgroup>
                      <col style={{ width: '38%' }} />
                      <col style={{ width: '14%' }} />
                      <col style={{ width: '22%' }} />
                      <col style={{ width: '26%' }} />
                    </colgroup>
                    <thead>
                      <tr className="bg-slate-100 border-b border-slate-400 print:border-black font-extrabold text-slate-900 print:text-black">
                        <th className="p-1 border-l border-slate-300 print:border-black">شرح کالا/خدمات</th>
                        <th className="p-1 border-l border-slate-300 print:border-black text-center">تعداد/مدت</th>
                        <th className="p-1 border-l border-slate-300 print:border-black text-left">فی</th>
                        <th className="p-1 text-left">جمع (تومان)</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-200 print:divide-black">
                      <tr>
                        <td className="p-1 border-l border-slate-300 print:border-black break-words">ورودی بازی ({pObj.name || settledPlayerResult.name})</td>
                        <td className="p-1 border-l border-slate-300 print:border-black text-center font-mono">{toPersianDigits(bMins)}د</td>
                        <td className="p-1 border-l border-slate-300 print:border-black text-left font-mono">{Math.round(hourlyRateEst || 0).toLocaleString('fa-IR')}</td>
                        <td className="p-1 text-left font-mono font-bold">{Math.round(hourlyFee || 0).toLocaleString('fa-IR')}</td>
                      </tr>

                      {allocServices.length > 0 ? (
                        allocServices.map((svc: any) => (
                          <tr key={`svc-${svc.id}`}>
                            <td className="p-1 border-l border-slate-300 print:border-black break-words">{svc.name}</td>
                            <td className="p-1 border-l border-slate-300 print:border-black text-center font-mono">{toPersianDigits(svc.quantity || 1)}</td>
                            <td className="p-1 border-l border-slate-300 print:border-black text-left font-mono">{Math.round(svc.unit_price || ((svc.total_price || 0) / (svc.quantity || 1))).toLocaleString('fa-IR')}</td>
                            <td className="p-1 text-left font-mono font-bold">{Math.round(svc.total_price || 0).toLocaleString('fa-IR')}</td>
                          </tr>
                        ))
                      ) : (settledPlayerResult.extra_game_services_fee || 0) > 0 ? (
                        <tr>
                          <td className="p-1 border-l border-slate-300 print:border-black">خدمات مافیا و رویدادها</td>
                          <td className="p-1 border-l border-slate-300 print:border-black text-center font-mono">۱</td>
                          <td className="p-1 border-l border-slate-300 print:border-black text-left font-mono">{Math.round(settledPlayerResult.extra_game_services_fee || 0).toLocaleString('fa-IR')}</td>
                          <td className="p-1 text-left font-mono font-bold">{Math.round(settledPlayerResult.extra_game_services_fee || 0).toLocaleString('fa-IR')}</td>
                        </tr>
                      ) : null}

                      {allocOrders.length > 0 ? (
                        allocOrders.map((ord: any) => (
                          <tr key={`ord-${ord.id}`}>
                            <td className="p-1 border-l border-slate-300 print:border-black break-words">{ord.product_name || ord.title}</td>
                            <td className="p-1 border-l border-slate-300 print:border-black text-center font-mono">{toPersianDigits(ord.quantity || 1)}</td>
                            <td className="p-1 border-l border-slate-300 print:border-black text-left font-mono">{Math.round(ord.unit_price || ((ord.total_price || 0) / (ord.quantity || 1))).toLocaleString('fa-IR')}</td>
                            <td className="p-1 text-left font-mono font-bold">{Math.round(ord.total_price || 0).toLocaleString('fa-IR')}</td>
                          </tr>
                        ))
                      ) : (settledPlayerResult.orders_charge || 0) > 0 ? (
                        <tr>
                          <td className="p-1 border-l border-slate-300 print:border-black">سفارشات اختصاصی کافه</td>
                          <td className="p-1 border-l border-slate-300 print:border-black text-center font-mono">۱</td>
                          <td className="p-1 border-l border-slate-300 print:border-black text-left font-mono">{Math.round(settledPlayerResult.orders_charge || 0).toLocaleString('fa-IR')}</td>
                          <td className="p-1 text-left font-mono font-bold">{Math.round(settledPlayerResult.orders_charge || 0).toLocaleString('fa-IR')}</td>
                        </tr>
                      ) : null}
                    </tbody>
                  </table>

                  {/* Totals Summary */}
                  <div className="space-y-1.5 border-t-2 border-slate-800 print:border-black pt-2 text-[11px]">
                    {(settledPlayerResult.discount_amount || 0) > 0 && (
                      <div className="flex justify-between text-emerald-800 print:text-black font-bold">
                        <span>تخفیف باشگاه مشتریان:</span>
                        <span className="font-mono">- {formatPrice(settledPlayerResult.discount_amount)}</span>
                      </div>
                    )}
                    {(settledPlayerResult.tax_amount || 0) > 0 && (
                      <div className="flex justify-between text-amber-800 print:text-black font-medium">
                        <span>مالیات ارزش افزوده:</span>
                        <span className="font-mono">+ {formatPrice(settledPlayerResult.tax_amount)}</span>
                      </div>
                    )}
                    <div className="flex justify-between items-center text-sm font-black text-slate-900 print:text-black pt-1 border-t border-slate-200 print:border-black">
                      <span>مبلغ نهایی تسویه‌شده:</span>
                      <span className="font-mono text-base text-emerald-700 print:text-black">{formatPrice(settledPlayerResult.total_charge || settledPlayerResult.settled_fee)}</span>
                    </div>
                  </div>

                  <div className="flex justify-between items-center text-[10px] text-slate-600 print:text-black pt-1">
                    <span>روش پرداخت: <strong>{pmLabel}</strong></span>
                    {settledPlayerResult.points_earned > 0 && (
                      <span className="text-amber-800 print:text-black font-bold">⭐ امتیاز افزوده: {toPersianDigits(settledPlayerResult.points_earned)}</span>
                    )}
                  </div>

                  <div className="text-center text-[10px] text-slate-500 print:text-black pt-2 border-t border-dashed border-slate-300 print:border-black">
                    تسویه اختصاصی با موفقیت ثبت شد • با تشکر از حضور شما در {cafeName}
                  </div>
                </div>

                <div className="flex gap-2 pt-2 border-t border-slate-100 print:hidden">
                  <button
                    type="button"
                    onClick={() => setSettledPlayerResult(null)}
                    className="flex-1 py-2 font-bold text-slate-600 bg-slate-100 hover:bg-slate-200 rounded-xl"
                  >
                    بستن
                  </button>
                  <button
                    type="button"
                    onClick={() => window.print()}
                    className="flex-1 py-2 font-bold text-white bg-amber-800 hover:bg-amber-900 rounded-xl shadow-xs flex items-center justify-center gap-1.5"
                  >
                    <span>🖨️</span> چاپ فاکتور / PDF
                  </button>
                </div>
              </div>
            </div>
          );
        })()}

        {/* Early Settle Modal Sub-dialog */}
        {settlingParticipant && (() => {
          const sp = participants.find((x) => x.id === settlingParticipant.id) || settlingParticipant;
          const hourlyCost = sp.game_fee !== undefined ? sp.game_fee : Math.max(0, (sp.total_charge || 0) - (sp.orders_fee || 0) - (sp.game_services_fee || 0));
          const totalPayable = sp.total_with_orders !== undefined ? sp.total_with_orders : (hourlyCost + (sp.game_services_fee || 0) + (sp.orders_fee || 0));

          return (
          <div className="fixed inset-0 z-60 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs">
            <form onSubmit={handleSettleEarly} className="bg-white rounded-2xl p-5 max-w-sm w-full border border-slate-100 shadow-xl space-y-3 text-xs">
              <div className="font-extrabold text-sm text-slate-900 pb-2 border-b border-slate-100">
                🧾 تسویه اختصاصی و خروج بازیکن
              </div>
              <p className="text-slate-600 leading-relaxed text-[11px]">
                آیا از تسویه حساب و ثبت خروج بازیکن <strong>{settlingParticipant.name || settlingParticipant.player_name}</strong> اطمینان دارید؟
                فاکتور مستقل برای ورودی بازی و سفارشات اختصاصی او صادر شده و میز برای سایر بازیکنان باز خواهد ماند.
              </p>

              {/* Itemized Calculation for Early Settle (Requirement 1-2) */}
              <div className="p-3 bg-slate-50 rounded-xl border border-slate-200 space-y-1.5 text-[11px]">
                <div className="flex justify-between items-center">
                  <span className="text-slate-600">ورودی ساعتی بازی ({toPersianDigits(sp.billable_minutes || 0)} دقیقه):</span>
                  <span className="font-mono font-bold text-slate-800">{formatPrice(hourlyCost)}</span>
                </div>
                {(sp.game_services_fee || 0) > 0 && (
                  <>
                    <div className="flex justify-between items-center text-purple-950 font-bold border-t border-slate-200 pt-1">
                      <span>خدمات مافیا و رویدادها ({toPersianDigits(sp.allocated_game_services?.length || 0)} مورد):</span>
                      <span className="font-mono font-bold text-purple-900">{formatPrice(sp.game_services_fee)}</span>
                    </div>
                    {sp.allocated_game_services && sp.allocated_game_services.length > 0 && (
                      <div className="space-y-0.5 pl-2 text-[10px] text-purple-950 bg-purple-50/70 p-1.5 rounded-lg border border-purple-200">
                        {sp.allocated_game_services.map((svc: any) => (
                          <div key={svc.id} className="flex justify-between">
                            <span>{svc.name} ({toPersianDigits(svc.quantity)}×)</span>
                            <span className="font-mono font-bold">{formatPrice(svc.total_price)}</span>
                          </div>
                        ))}
                      </div>
                    )}
                  </>
                )}
                {(sp.orders_fee || 0) > 0 && (
                  <>
                    <div className="flex justify-between items-center text-amber-900 font-bold border-t border-slate-200 pt-1">
                      <span>سفارشات اختصاصی کافه ({toPersianDigits(sp.allocated_order_items?.length || 0)} قلم):</span>
                      <span className="font-mono">{formatPrice(sp.orders_fee)}</span>
                    </div>
                    {sp.allocated_order_items && sp.allocated_order_items.length > 0 && (
                      <div className="space-y-0.5 pl-2 text-[10px] text-slate-500">
                        {sp.allocated_order_items.map((it: any) => (
                          <div key={it.id} className="flex justify-between">
                            <span>{it.product_name} ({toPersianDigits(it.quantity)}×)</span>
                            <span className="font-mono">{formatPrice(it.total_price)}</span>
                          </div>
                        ))}
                      </div>
                    )}
                  </>
                )}
                <div className="flex justify-between items-center text-xs font-black text-slate-900 border-t border-slate-200 pt-1.5">
                  <span>مجموع قابل پرداخت:</span>
                  <span className="font-mono text-emerald-700 text-sm">{formatPrice(totalPayable)}</span>
                </div>
              </div>
              <div>
                <label className="block text-[11px] font-bold text-slate-700 mb-1">روش پرداخت:</label>
                {paymentMethods.length === 0 ? (
                  <div className="grid grid-cols-3 gap-1.5">
                    {[
                      { id: 'card', label: '💳 کارت‌خوان' },
                      { id: 'cash', label: '💵 نقد' },
                      { id: 'points', label: '⭐ امتیاز' },
                    ].map((m) => (
                      <button
                        key={m.id}
                        type="button"
                        onClick={() => setSettleMethod(m.id)}
                        className={`py-1.5 px-2 rounded-lg border text-center font-bold text-[11px] ${
                          settleMethod === m.id
                            ? 'bg-amber-800 text-white border-amber-800'
                            : 'bg-white border-slate-200 text-slate-700'
                        }`}
                      >
                        {m.label}
                      </button>
                    ))}
                  </div>
                ) : (
                  <div className="grid grid-cols-2 sm:grid-cols-3 gap-1.5">
                    {paymentMethods.map((m) => (
                      <button
                        key={m.id}
                        type="button"
                        onClick={() => setSettleMethod(m.code)}
                        className={`py-1.5 px-2 rounded-lg border text-center font-bold text-[11px] transition-all ${
                          settleMethod === m.code
                            ? 'bg-amber-800 text-white border-amber-800 shadow-xs'
                            : 'bg-white border-slate-200 text-slate-700 hover:bg-slate-50'
                        }`}
                      >
                        {m.name}
                      </button>
                    ))}
                  </div>
                )}
              </div>
              <div>
                <label className="block text-[11px] font-bold text-slate-700 mb-1">توضیحات (اختیاری):</label>
                <input
                  type="text"
                  placeholder="یادداشت تسویه..."
                  value={settleNotes}
                  onChange={(e) => setSettleNotes(e.target.value)}
                  className="w-full px-2.5 py-1.5 bg-slate-50 border border-slate-200 rounded-lg"
                />
              </div>
              <div className="flex gap-2 pt-2 border-t border-slate-100">
                <button
                  type="button"
                  onClick={() => setSettlingParticipant(null)}
                  className="flex-1 py-1.5 px-3 bg-slate-100 hover:bg-slate-200 text-slate-600 rounded-lg font-bold"
                >
                  انصراف
                </button>
                <button
                  type="submit"
                  disabled={submittingSettle}
                  className="flex-1 py-1.5 px-3 bg-rose-600 hover:bg-rose-700 text-white rounded-lg font-bold disabled:opacity-50"
                >
                  {submittingSettle ? 'در حال تسویه...' : 'صدور فاکتور و خروج'}
                </button>
              </div>
            </form>
          </div>
          );
        })()}

        <div className="mt-4 pt-3 border-t border-slate-100 flex justify-end print:hidden">
          <button
            type="button"
            onClick={onClose}
            className="py-2 px-5 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-xl text-xs font-bold"
          >
            بستن پنجره
          </button>
        </div>
      </div>
    </div>
  );
}
