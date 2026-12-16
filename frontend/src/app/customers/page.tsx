'use client';

import { confirmAction } from '@/components/ui/ConfirmDialog';

import { useState, useEffect } from 'react';
import { api } from '@/lib/api';
import { Customer, CustomerDetailOut, MembershipLevel } from '@/types';
import { toPersianDigits, formatPrice, formatDate, formatDateTime, membershipColors, useCurrencyMode } from '@/lib/utils';
import { showToast } from '@/components/Toast';
import { useNormalCafeMode } from '@/lib/cafeMode';
import { canAccessManagement, getStoredUser, isSalonRole } from '@/lib/auth';

export default function CustomersPage() {
  useCurrencyMode();
  const normalCafeMode = useNormalCafeMode();
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [levels, setLevels] = useState<MembershipLevel[]>([]);
  const [loading, setLoading] = useState(true);

  // Filters
  const [search, setSearch] = useState('');
  const [levelFilter, setLevelFilter] = useState('');
  const [exportingExcel, setExportingExcel] = useState(false);

  // Modals
  const [isRegisterOpen, setIsRegisterOpen] = useState(false);
  const [selectedCustDetail, setSelectedCustDetail] = useState<CustomerDetailOut | null>(null);

  // Form State
  const [formName, setFormName] = useState('');
  const [formPhone, setFormPhone] = useState('');
  const [formPoints, setFormPoints] = useState(0);
  const [formNotes, setFormNotes] = useState('');
  const [submitting, setSubmitting] = useState(false);

  // Upgrade Customer Subscription State
  const [upgradeCust, setUpgradeCust] = useState<Customer | CustomerDetailOut | null>(null);
  const [purchaseTiers, setPurchaseTiers] = useState<MembershipLevel[]>([]);
  const [selectedTierId, setSelectedTierId] = useState<number | null>(null);
  const [submittingUpgradeCust, setSubmittingUpgradeCust] = useState(false);

  // Adjust Points State
  const [adjustPointsCust, setAdjustPointsCust] = useState<Customer | CustomerDetailOut | null>(null);
  const [pointsChange, setPointsChange] = useState<number>(50);
  const [pointsAction, setPointsAction] = useState<"add" | "subtract">("add");
  const [pointsReason, setPointsReason] = useState("");
  const [submittingPoints, setSubmittingPoints] = useState(false);

  const currentUser = getStoredUser();
  const isMgmt = canAccessManagement(currentUser?.role);
  const isSalon = isSalonRole(currentUser?.role);

  useEffect(() => {
    loadCustomers();
    loadLevels();
  }, [levelFilter]);

  async function loadCustomers() {
    setLoading(true);
    try {
      const data = await api.customers.list({
        search: search || undefined,
        membership_level_id: levelFilter ? Number(levelFilter) : undefined,
      });
      setCustomers(data);
    } catch {
      // Ignored
    } finally {
      setLoading(false);
    }
  }

  async function loadLevels() {
    try {
      const lvls = await api.customers.getMembershipLevels();
      setLevels(lvls);
    } catch {
      // Ignored
    }
  }

  async function handleRegister(e: React.FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    try {
      await api.customers.create({
        name: formName,
        phone: formPhone,
        points: formPoints || 0,
        notes: formNotes || undefined,
      });
      showToast(`مشتری جدید '${formName}' با موفقیت ثبت شد`, 'success');
      setIsRegisterOpen(false);
      setFormName('');
      setFormPhone('');
      setFormNotes('');
      setFormPoints(0);
      loadCustomers();
    } catch (err: any) {
      showToast(err.message || 'خطا در ثبت مشتری', 'error');
    } finally {
      setSubmitting(false);
    }
  }

  async function handleViewProfile(customerId: number) {
    try {
      const detail = await api.customers.get(customerId);
      setSelectedCustDetail(detail);
    } catch (err: any) {
      showToast(err.message || 'خطا در دریافت پروفایل مشتری', 'error');
    }
  }


  async function openUpgradeCustomer(c: Customer | CustomerDetailOut) {
    setUpgradeCust(c);
    try {
      const allLevels: MembershipLevel[] = await api.customers.getMembershipLevels({ active_only: true });
      const pTiers = allLevels.filter((lvl) => (lvl.tier_type === 'purchase') || (lvl.name.toLowerCase() in { gold: 1, platinum: 1 }));
      setPurchaseTiers(pTiers);
      if (pTiers.length > 0) {
        const currentMatch = pTiers.find((t) => t.id === c.membership_level_id);
        setSelectedTierId(currentMatch ? currentMatch.id : pTiers[0].id);
      } else {
        setSelectedTierId(null);
      }
    } catch {
      setPurchaseTiers([]);
      setSelectedTierId(null);
    }
  }


  async function handleRemovePaidLevel(cust: Customer | CustomerDetailOut) {
    if (!await confirmAction(`آیا از حذف سطح خریدنی مشتری «${cust.name}» و بازگشت او به سطوح خودکار (حضور محور / امتیاز محور) مطمئن هستید؟`)) {
      return;
    }
    try {
      const updated = await api.customers.removePaidLevel(cust.id);
      const newLbl = updated?.membership_level?.persian_name || 'بدون سطح';
      showToast(`سطح خریدنی حذف شد و سطح جدید مشتری به «${newLbl}» محاسبه گردید`, 'success');
      setUpgradeCust(null);
      loadCustomers();
      if (selectedCustDetail && selectedCustDetail.id === cust.id) {
        handleViewProfile(cust.id);
      }
    } catch (err: any) {
      showToast(err.message || 'خطا در حذف سطح خریدنی مشتری', 'error');
    }
  }

  async function handleConfirmUpgradeCustomer(e: React.FormEvent) {
    e.preventDefault();
    if (!upgradeCust || !selectedTierId) return;

    setSubmittingUpgradeCust(true);
    try {
      const targetTier = purchaseTiers.find((t) => t.id === selectedTierId);
      await api.customers.upgradeSubscription(upgradeCust.id, selectedTierId);
      const lvlPersian = targetTier?.persian_name || 'اشتراک';
      showToast(`اشتراک مشتری "${upgradeCust.name}" با موفقیت به سطح ${lvlPersian} ارتقا یافت`, 'success');
      setUpgradeCust(null);
      await loadCustomers();
      if (selectedCustDetail && selectedCustDetail.id === upgradeCust.id) {
        handleViewProfile(upgradeCust.id);
      }
    } catch (err: any) {
      showToast(err.message || 'خطا در ارتقای اشتراک مشتری', 'error');
    } finally {
      setSubmittingUpgradeCust(false);
    }
  }

  function openAdjustPoints(c: Customer | CustomerDetailOut) {
    setAdjustPointsCust(c);
    setPointsChange(50);
    setPointsAction("add");
    setPointsReason("");
  }

  async function handleConfirmAdjustPoints(e: React.FormEvent) {
    e.preventDefault();
    if (!adjustPointsCust || pointsChange <= 0) return;

    const delta = pointsAction === "add" ? pointsChange : -pointsChange;
    setSubmittingPoints(true);
    try {
      await api.customers.adjustPoints(
        adjustPointsCust.id,
        delta,
        pointsReason.trim() || (pointsAction === "add" ? "افزایش دستی امتیاز" : "کاهش دستی امتیاز")
      );
      showToast(
        `امتیاز مشتری "${adjustPointsCust.name}" با موفقیت ${pointsAction === "add" ? "افزایش" : "کاهش"} یافت`,
        "success"
      );
      setAdjustPointsCust(null);
      await loadCustomers();
      if (selectedCustDetail && selectedCustDetail.id === adjustPointsCust.id) {
        handleViewProfile(adjustPointsCust.id);
      }
    } catch (err: any) {
      showToast(err.message || "خطا در تغییر امتیاز مشتری", "error");
    } finally {
      setSubmittingPoints(false);
    }
  }


  async function handleExportCustomersExcel() {
    setExportingExcel(true);
    try {
      const dateTag = new Date().toISOString().slice(0, 10);
      await api.customers.exportExcel(
        {
          search: search.trim() || undefined,
          membership_level_id: levelFilter ? Number(levelFilter) : undefined,
        },
        `club_customers_${dateTag}.xlsx`
      );
      showToast('فایل اکسل لیست مشتریان و سطوح عضویت دانلود شد', 'success');
    } catch (err: any) {
      showToast(err.message || 'خطا در دریافت خروجی اکسل مشتریان', 'error');
    } finally {
      setExportingExcel(false);
    }
  }

  async function handleDeleteCustomer(id: number, name: string) {
    if (!await confirmAction({
      title: 'حذف مشتری',
      description: `مشتری «${name}» و کلیه سوابق او حذف خواهند شد.`,
      confirmLabel: 'حذف مشتری',
      tone: 'danger',
      requireText: name,
    })) return;
    try {
      await api.customers.delete(id);
      showToast(`مشتری '${name}' با موفقیت حذف شد`, 'info');
      setSelectedCustDetail(null);
      loadCustomers();
    } catch (err: any) {
      showToast(err.message || 'خطا در حذف مشتری', 'error');
    }
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
        <div>
          <h2 className="text-xl font-extrabold text-slate-800">باشگاه مشتریان و سامانه CRM</h2>
          <p className="text-xs text-slate-500 mt-1">مدیریت اعضا، سوابق بازی‌ها، سطوح عضویت و امتیازات وفاداری</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {!isSalon && (
          <button
            type="button"
            onClick={handleExportCustomersExcel}
            disabled={exportingExcel}
            className="py-2.5 px-4 bg-teal-700 hover:bg-teal-800 text-white rounded-xl text-xs font-bold transition-all shadow-xs flex items-center gap-1.5 disabled:opacity-50"
          >
            <span>📥</span> {exportingExcel ? 'در حال تولید اکسل...' : 'خروجی اکسل (.xlsx)'}
          </button>
          )}
          <button
            onClick={() => setIsRegisterOpen(true)}
            className="py-2.5 px-4 bg-amber-800 hover:bg-amber-900 text-white rounded-xl text-xs font-bold transition-all shadow-xs flex items-center gap-1.5"
          >
            <span>➕</span> عضویت مشتری جدید
          </button>
        </div>
      </div>

      {/* Filter and Search Bar */}
      <div className="bg-white p-4 rounded-2xl border border-slate-200 shadow-xs flex flex-col sm:flex-row gap-3">
        <div className="flex-1 flex gap-2">
          <input
            type="text"
            placeholder="جستجوی نام یا شماره تماس مشتری..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && loadCustomers()}
            className="w-full px-3 py-2 text-xs bg-slate-50 border border-slate-200 rounded-xl"
          />
          <button
            onClick={loadCustomers}
            className="px-4 py-2 bg-slate-900 text-white text-xs font-bold rounded-xl"
          >
            جستجو
          </button>
        </div>
        <div className="w-full sm:w-56">
          <select
            value={levelFilter}
            onChange={(e) => setLevelFilter(e.target.value)}
            className="w-full px-3 py-2 text-xs bg-slate-50 border border-slate-200 rounded-xl"
          >
            <option value="">همه سطوح عضویت</option>
            {levels.map((lvl) => (
              <option key={lvl.id} value={lvl.id}>
                {isSalon ? `سطح ${lvl.persian_name}` : `سطح ${lvl.persian_name} (${lvl.tier_type === 'attendance' ? `حضور محور - ${toPersianDigits(lvl.min_visits || 0)} حضور/${lvl.visit_period === 'week' ? 'هفته' : 'ماه'}` : (lvl.tier_type === 'purchase' || (lvl.tier_type !== 'points' && (lvl.name.toLowerCase() === 'gold' || lvl.name.toLowerCase() === 'platinum' || lvl.persian_name === 'طلایی' || lvl.persian_name === 'پلاتینیومی'))) ? 'اشتراک خریدنی' : `امتیاز محور - ${toPersianDigits(lvl.min_points)}+ امتیاز`})`}
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Customers List Table */}
      <div className="bg-white rounded-2xl border border-slate-200 shadow-xs overflow-hidden">
        {loading ? (
          <div className="py-20 text-center text-slate-400 text-sm">در حال بارگذاری مشتریان...</div>
        ) : customers.length === 0 ? (
          <div className="py-16 text-center text-slate-400 text-sm">مشتری با این مشخصات یافت نشد</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-right text-xs">
              <thead className="bg-slate-50 text-slate-500 font-bold border-b border-slate-200">
                <tr>
                  <th className="py-3.5 px-4">نام مشتری</th>
                  <th className="py-3.5 px-4">شماره موبایل</th>
                  <th className="py-3.5 px-4">سطح عضویت</th>
                  {!isSalon && (
                    <>
                      <th className="py-3.5 px-4">امتیاز وفاداری</th>
                      <th className="py-3.5 px-4">تعداد مراجعه</th>
                      {!normalCafeMode && <th className="py-3.5 px-4">ساعت بازی</th>}
                      <th className="py-3.5 px-4">مجموع خرید</th>
                      <th className="py-3.5 px-4 text-center">عملیات</th>
                    </>
                  )}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {customers.map((c) => {
                  const lvlName = c.membership_level?.persian_name || 'برنزی';
                  const clr = membershipColors[lvlName] || membershipColors['برنزی'];
                  return (
                    <tr key={c.id} className="hover:bg-slate-50/80 transition-colors">
                      <td className="py-3.5 px-4 font-black text-slate-900">{c.name}</td>
                      <td className="py-3.5 px-4 font-mono text-slate-600">{toPersianDigits(c.phone)}</td>
                      <td className="py-3.5 px-4">
                        <span className={`px-2.5 py-0.5 rounded-full font-bold text-[11px] ${clr.bg} ${clr.text}`}>
                          {lvlName}
                        </span>
                      </td>
                      {!isSalon && (
                        <>
                      <td className="py-3.5 px-4 font-bold text-amber-900">
                        {toPersianDigits(c.points)} ⭐
                      </td>
                      <td className="py-3.5 px-4 text-slate-700 font-medium">
                        {toPersianDigits(c.total_visits)} بار
                      </td>
                      {!normalCafeMode && (
                        <td className="py-3.5 px-4 text-slate-700 font-medium">
                          {toPersianDigits(c.total_game_hours)} ساعت
                        </td>
                      )}
                      <td className="py-3.5 px-4 font-bold text-emerald-800">
                        {formatPrice(c.total_spending)}
                      </td>
                      <td className="py-3.5 px-4 text-center">
                        <div className="flex items-center justify-center gap-1.5">
                          <button
                            onClick={() => handleViewProfile(c.id)}
                            className="py-1.5 px-2.5 bg-amber-50 hover:bg-amber-100 text-amber-900 rounded-lg text-xs font-bold transition-all"
                          >
                            مشاهده سوابق
                          </button>
                          <button
                            onClick={() => openUpgradeCustomer(c)}
                            className="py-1.5 px-2.5 bg-amber-50 hover:bg-amber-100 text-amber-900 border border-amber-200 rounded-lg text-xs font-bold transition-all flex items-center gap-1 shadow-2xs"
                            title="ارتقا به اشتراک طلایی یا پلاتینیومی"
                          >
                            <span>👑</span> ارتقای اشتراک
                          </button>
                          <button
                            onClick={() => openAdjustPoints(c)}
                            className="py-1.5 px-2.5 bg-amber-100/70 hover:bg-amber-200 text-amber-950 rounded-lg text-xs font-bold transition-all flex items-center gap-1 shadow-2xs"
                            title="افزایش یا کاهش امتیاز مشتری"
                          >
                            <span>⭐</span> تغییر امتیاز
                          </button>
                          {isMgmt && (
                            <button
                              onClick={() => handleDeleteCustomer(c.id, c.name)}
                              className="p-1.5 text-slate-400 hover:text-rose-600 hover:bg-rose-50 rounded-lg transition-colors"
                              title="حذف مشتری"
                            >
                              🗑️
                            </button>
                          )}
                        </div>
                      </td>
                        </>
                      )}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Customer Full Profile History Modal */}
      {selectedCustDetail && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs">
          <div className="bg-white rounded-3xl shadow-2xl max-w-2xl w-full p-6 max-h-[90vh] overflow-y-auto border border-slate-100 text-xs">
            <div className="flex items-center justify-between pb-4 border-b border-slate-100 mb-4">
              <div className="flex items-center gap-3">
                <span className="w-12 h-12 rounded-2xl bg-amber-100 text-amber-900 flex items-center justify-center text-xl font-bold">
                  👤
                </span>
                <div>
                  <h3 className="font-black text-lg text-slate-900">{selectedCustDetail.name}</h3>
                  <div className="text-slate-400 font-mono text-xs">{toPersianDigits(selectedCustDetail.phone)}</div>
                </div>
              </div>
              <button
                onClick={() => setSelectedCustDetail(null)}
                className="p-2 text-slate-400 hover:text-slate-700 rounded-lg"
              >
                ✕
              </button>
            </div>

            {/* Quick Metrics */}
            <div className="grid grid-cols-4 gap-2.5 my-4 bg-slate-50 p-3 rounded-2xl border border-slate-200/80 text-center">
              <div>
                <div className="text-[10px] text-slate-400 font-bold">سطح عضویت</div>
                <div className="text-sm font-black text-amber-900 mt-0.5">
                  {selectedCustDetail.membership_level?.persian_name || 'برنزی'}
                </div>
                <button
                  type="button"
                  onClick={() => openUpgradeCustomer(selectedCustDetail)}
                  className="mt-1 text-[9px] text-amber-950 bg-amber-100/90 hover:bg-amber-200 px-1.5 py-0.5 rounded font-bold transition-all inline-block border border-amber-300"
                  title="ارتقا به سطح اشتراک طلایی یا پلاتینیومی"
                >
                  👑 ارتقای اشتراک
                </button>
              </div>
              <div>
                <div className="text-[10px] text-slate-400 font-bold">امتیاز وفاداری</div>
                <div className="text-sm font-black text-amber-700 mt-0.5">
                  {toPersianDigits(selectedCustDetail.points)} ⭐
                </div>
                <button
                  type="button"
                  onClick={() => openAdjustPoints(selectedCustDetail)}
                  className="mt-1 text-[9px] text-amber-900 bg-amber-100/90 hover:bg-amber-200 px-1.5 py-0.5 rounded font-bold transition-all inline-block"
                  title="تغییر امتیاز این مشتری"
                >
                  ✏️ تغییر امتیاز
                </button>
              </div>
              {!normalCafeMode && (
                <div>
                  <div className="text-[10px] text-slate-400 font-bold">کل ساعت بازی</div>
                  <div className="text-sm font-black text-slate-800 mt-0.5">
                    {toPersianDigits(selectedCustDetail.total_game_hours)} ساعت
                  </div>
                </div>
              )}
              <div>
                <div className="text-[10px] text-slate-400 font-bold">مجموع هزینه</div>
                <div className="text-sm font-black text-emerald-700 mt-0.5">
                  {formatPrice(selectedCustDetail.total_spending)}
                </div>
              </div>
            </div>

            {/* Recent Sessions */}
            {!normalCafeMode && (
            <div className="space-y-2 mb-4">
              <h4 className="font-extrabold text-slate-800 text-xs flex items-center gap-1.5">
                <span>🎮</span> تاریخچه نشست‌های بازی بردگیم:
              </h4>
              {selectedCustDetail.recent_sessions && selectedCustDetail.recent_sessions.length > 0 ? (
                <div className="space-y-1.5 max-h-36 overflow-y-auto">
                  {selectedCustDetail.recent_sessions.map((s: any) => (
                    <div key={s.id} className="p-2.5 rounded-xl bg-slate-50 border border-slate-200 flex justify-between items-center text-[11px]">
                      <div>
                        <span className="font-bold text-slate-800">{s.boardgame_name}</span>
                        <span className="text-slate-400 mr-2">میز {toPersianDigits(s.table_number)} ({toPersianDigits(s.number_of_players)} نفره)</span>
                      </div>
                      <div className="font-bold text-rose-700">
                        {toPersianDigits(s.duration_minutes || 0)} دقیقه
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="p-3 text-center text-slate-400 bg-slate-50 rounded-xl text-[11px]">هنوز سابقه بازی ثبت نشده است</div>
              )}
            </div>
            )}

            {/* Points Transactions */}
            <div className="space-y-2 mb-4">
              <h4 className="font-extrabold text-slate-800 text-xs flex items-center gap-1.5">
                <span>⭐</span> گردش امتیازات باشگاه:
              </h4>
              {selectedCustDetail.points_transactions && selectedCustDetail.points_transactions.length > 0 ? (
                <div className="space-y-1 max-h-28 overflow-y-auto">
                  {selectedCustDetail.points_transactions.map((tx: any) => (
                    <div key={tx.id} className="p-2 rounded-lg bg-slate-50 flex justify-between items-center text-[11px]">
                      <span className="text-slate-600">{tx.reason}</span>
                      <span className={`font-bold ${tx.points_change >= 0 ? 'text-emerald-600' : 'text-rose-600'}`}>
                        {tx.points_change >= 0 ? `+${toPersianDigits(tx.points_change)}` : toPersianDigits(tx.points_change)} امتیاز
                      </span>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="p-2 text-center text-slate-400 bg-slate-50 rounded-xl text-[11px]">گردش امتیازی موجود نیست</div>
              )}
            </div>

            <div className="flex gap-2">
              <button
                onClick={() => setSelectedCustDetail(null)}
                className="flex-1 py-2.5 bg-slate-900 text-white rounded-xl text-xs font-bold hover:bg-slate-800"
              >
                بستن پرونده
              </button>
              {isMgmt && (
                <button
                  onClick={() => handleDeleteCustomer(selectedCustDetail.id, selectedCustDetail.name)}
                  className="py-2.5 px-4 bg-rose-50 text-rose-700 border border-rose-200 rounded-xl text-xs font-bold hover:bg-rose-100"
                >
                  حذف پرونده مشتری
                </button>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Register Customer Modal */}
      {isRegisterOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs">
          <div className="bg-white rounded-2xl shadow-xl max-w-sm w-full p-6 border border-slate-100">
            <h3 className="font-extrabold text-base text-slate-800 mb-4">ثبت‌نام مشتری جدید</h3>
            <form onSubmit={handleRegister} className="space-y-3.5 text-xs">
              <div>
                <label className="block font-bold text-slate-700 mb-1">نام و نام خانوادگی:</label>
                <input
                  type="text"
                  required
                  placeholder="مثلاً: علی رضایی"
                  value={formName}
                  onChange={(e) => setFormName(e.target.value)}
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
                />
              </div>
              <div>
                <label className="block font-bold text-slate-700 mb-1">شماره همراه (شناسه یکتا):</label>
                <input
                  type="text"
                  required
                  placeholder="0912xxxxxxx"
                  value={formPhone}
                  onChange={(e) => setFormPhone(e.target.value)}
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl text-left"
                />
              </div>
              {!isSalon && (
                <>
              <div>
                <label className="block font-bold text-slate-700 mb-1">امتیاز اولیه هدیه (اختیاری):</label>
                <input
                  type="number"
                  min="0"
                  value={formPoints}
                  onChange={(e) => setFormPoints(Number(e.target.value))}
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
                />
              </div>
              <div>
                <label className="block font-bold text-slate-700 mb-1">یادداشت و علایق بازی:</label>
                <input
                  type="text"
                  placeholder="علاقه‌مند به بازی‌های کارتی، قهوه و..."
                  value={formNotes}
                  onChange={(e) => setFormNotes(e.target.value)}
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
                />
              </div>
                </>
              )}

              <div className="flex gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setIsRegisterOpen(false)}
                  className="flex-1 py-2 font-bold text-slate-600 bg-slate-100 rounded-xl"
                >
                  انصراف
                </button>
                <button
                  type="submit"
                  disabled={submitting}
                  className="flex-1 py-2 font-bold text-white bg-amber-800 rounded-xl hover:bg-amber-900 disabled:opacity-50"
                >
                  {submitting ? 'در حال ثبت...' : 'ثبت مشتری'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    
      {/* Upgrade Customer Subscription Modal */}
      {upgradeCust && (
        <div className="fixed inset-0 z-60 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-fadeIn">
          <div className="bg-white rounded-2xl shadow-2xl max-w-md w-full p-5 border border-slate-100 text-xs space-y-3.5 max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between pb-3 border-b border-slate-100">
              <h3 className="font-extrabold text-sm text-slate-900 flex items-center gap-1.5">
                <span>👑</span> ارتقای اشتراک مشتری: {upgradeCust.name}
              </h3>
              <button
                type="button"
                onClick={() => setUpgradeCust(null)}
                className="p-1 text-slate-400 hover:text-slate-700"
              >
                ✕
              </button>
            </div>

            <div className="bg-amber-50/70 border border-amber-200/80 rounded-xl p-2.5 text-slate-700 space-y-1">
              <div className="text-[11px] text-slate-600">
                سطح فعلی: <strong className="text-amber-950">{upgradeCust.membership_level?.persian_name || 'بدون سطح (عضو عادی)'}</strong>
              </div>
              <div className="text-[10px] text-slate-500">
                اولویت سطوح باشگاه: خریدنی &gt; حضور محور &gt; امتیاز محور. تا زمانی که اشتراک خریدنی فعال است، قوانین حضور یا امتیاز سطح مشتری را تغییر نمی‌دهند.
              </div>
              {upgradeCust.membership_level && (
                upgradeCust.membership_level.tier_type === 'purchase' ||
                ['gold', 'platinum'].includes((upgradeCust.membership_level.name || '').toLowerCase())
              ) && (
                <div className="pt-2">
                  <button
                    type="button"
                    onClick={() => handleRemovePaidLevel(upgradeCust)}
                    className="w-full py-1.5 px-3 bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 rounded-lg text-[11px] font-bold transition-colors"
                  >
                    🗑️ حذف سطح خریدنی و بازگشت به سطوح حضور محور / امتیاز محور
                  </button>
                </div>
              )}
            </div>

            {purchaseTiers.length === 0 ? (
              <div className="p-4 bg-slate-50 border border-dashed border-slate-200 rounded-xl text-center space-y-1.5">
                <span className="text-xl">⚠️</span>
                <div className="font-bold text-slate-700 text-xs">هیچ سطح اشتراک خریدنی فعالی تعریف نشده است</div>
                <p className="text-[11px] text-slate-400">
                  جهت تعریف اشتراک‌های خریدنی یا VIP، به بخش «تنظیمات &gt; سطوح باشگاه مشتریان» مراجعه فرمایید.
                </p>
                <div className="pt-2">
                  <button
                    type="button"
                    onClick={() => setUpgradeCust(null)}
                    className="py-1.5 px-4 bg-slate-200 hover:bg-slate-300 text-slate-700 font-bold rounded-xl"
                  >
                    بستن
                  </button>
                </div>
              </div>
            ) : (
              <form onSubmit={handleConfirmUpgradeCustomer} className="space-y-3">
                <div>
                  <label className="block text-[11px] font-bold text-slate-700 mb-1.5">انتخاب سطح اشتراک خریدنی:</label>
                  <div className="space-y-2 max-h-56 overflow-y-auto p-1">
                    {purchaseTiers.map((tier) => {
                      const isSelected = selectedTierId === tier.id;
                      return (
                        <div
                          key={tier.id}
                          onClick={() => setSelectedTierId(tier.id)}
                          className={`p-3 rounded-xl border text-right cursor-pointer transition-all space-y-1 ${
                            isSelected
                              ? 'bg-indigo-50/90 border-purple-400 text-purple-950 ring-2 ring-purple-400/30 shadow-2xs font-bold'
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
                </div>

                <div className="flex gap-2 pt-2 border-t border-slate-100">
                  <button
                    type="button"
                    onClick={() => setUpgradeCust(null)}
                    className="flex-1 py-2 font-bold text-slate-600 bg-slate-100 hover:bg-slate-200 rounded-xl"
                  >
                    انصراف
                  </button>
                  <button
                    type="submit"
                    disabled={submittingUpgradeCust || !selectedTierId}
                    className="flex-1 py-2 font-bold text-white bg-amber-600 hover:bg-amber-700 rounded-xl shadow-2xs transition-all disabled:opacity-50"
                  >
                    {submittingUpgradeCust ? 'در حال ثبت...' : 'تایید ارتقای اشتراک'}
                  </button>
                </div>
              </form>
            )}
          </div>
        </div>
      )}

      {/* Adjust Points Modal */}
      {adjustPointsCust && (
        <div className="fixed inset-0 z-60 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-fadeIn">
          <div className="bg-white rounded-2xl shadow-2xl max-w-sm w-full p-5 border border-slate-100 text-xs">
            <div className="flex items-center justify-between pb-3 border-b border-slate-100 mb-3">
              <h3 className="font-extrabold text-sm text-slate-900 flex items-center gap-1.5">
                <span>⭐</span> تغییر امتیاز مشتری: {adjustPointsCust.name}
              </h3>
              <button
                type="button"
                onClick={() => setAdjustPointsCust(null)}
                className="p-1 text-slate-400 hover:text-slate-700"
              >
                ✕
              </button>
            </div>

            <div className="bg-amber-50/70 border border-amber-200/80 rounded-xl p-2.5 mb-3 text-center">
              <span className="text-[11px] text-slate-500">امتیاز فعلی مشتری: </span>
              <strong className="text-sm font-black text-amber-900 font-mono">
                {toPersianDigits(adjustPointsCust.points)} امتیاز
              </strong>
            </div>

            <form onSubmit={handleConfirmAdjustPoints} className="space-y-3">
              <div>
                <label className="block text-[11px] font-bold text-slate-700 mb-1">نوع عملیات:</label>
                <div className="grid grid-cols-2 gap-2">
                  <button
                    type="button"
                    onClick={() => setPointsAction("add")}
                    className={`py-2 px-3 rounded-xl border text-center font-bold flex items-center justify-center gap-1.5 transition-all ${
                      pointsAction === "add"
                        ? "bg-teal-600 text-white border-emerald-600 shadow-2xs"
                        : "bg-slate-50 border-slate-200 text-slate-700 hover:bg-slate-100"
                    }`}
                  >
                    <span>➕</span> افزایش امتیاز
                  </button>
                  <button
                    type="button"
                    onClick={() => setPointsAction("subtract")}
                    className={`py-2 px-3 rounded-xl border text-center font-bold flex items-center justify-center gap-1.5 transition-all ${
                      pointsAction === "subtract"
                        ? "bg-rose-600 text-white border-rose-600 shadow-2xs"
                        : "bg-slate-50 border-slate-200 text-slate-700 hover:bg-slate-100"
                    }`}
                  >
                    <span>➖</span> کاهش امتیاز
                  </button>
                </div>
              </div>

              <div>
                <label className="block text-[11px] font-bold text-slate-700 mb-1">
                  میزان امتیاز {pointsAction === "add" ? "جهت افزایش" : "جهت کسر"}:
                </label>
                <input
                  type="number"
                  min="1"
                  required
                  value={pointsChange}
                  onChange={(e) => setPointsChange(Math.max(1, Number(e.target.value)))}
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl font-mono text-left font-bold"
                />
              </div>

              <div>
                <label className="block text-[11px] font-bold text-slate-700 mb-1">دلیل تغییر (اختیاری):</label>
                <input
                  type="text"
                  placeholder="مثلاً: هدیه سالگرد، جایزه مسابقه، اصلاح فاکتور..."
                  value={pointsReason}
                  onChange={(e) => setPointsReason(e.target.value)}
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
                />
              </div>

              <div className="flex gap-2 pt-2 border-t border-slate-100">
                <button
                  type="button"
                  onClick={() => setAdjustPointsCust(null)}
                  className="flex-1 py-2 font-bold text-slate-600 bg-slate-100 hover:bg-slate-200 rounded-xl"
                >
                  انصراف
                </button>
                <button
                  type="submit"
                  disabled={submittingPoints}
                  className={`flex-1 py-2 font-bold text-white rounded-xl shadow-2xs transition-all disabled:opacity-50 ${
                    pointsAction === "add" ? "bg-teal-600 hover:bg-teal-700" : "bg-rose-600 hover:bg-rose-700"
                  }`}
                >
                  {submittingPoints ? "در حال ثبت..." : `ثبت ${pointsAction === "add" ? "افزایش" : "کاهش"} امتیاز`}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

</div>
  );
}
