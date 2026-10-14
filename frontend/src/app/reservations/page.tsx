'use client';

import { useState, useEffect } from 'react';
import { api } from '@/lib/api';
import { Reservation, CafeTable, Boardgame } from '@/types';
import { toPersianDigits, reservationStatusLabels, toJalaliDisplay } from '@/lib/utils';
import { showToast } from '@/components/Toast';
import ShamsiDateTimePicker from '@/components/ShamsiDateTimePicker';

const TIME_OPTIONS = [
  '10:00', '10:30', '11:00', '11:30',
  '12:00', '12:30', '13:00', '13:30',
  '14:00', '14:30', '15:00', '15:30',
  '16:00', '16:30', '17:00', '17:30',
  '18:00', '18:30', '19:00', '19:30',
  '20:00', '20:30', '21:00', '21:30',
  '22:00', '22:30', '23:00', '23:30',
  '00:00'
];

function extractTime(isoString: string): string {
  if (!isoString) return '';
  if (isoString.includes('T')) {
    const timePart = isoString.split('T')[1];
    return timePart.slice(0, 5);
  }
  return isoString;
}

export default function ReservationsPage() {
  const [reservations, setReservations] = useState<Reservation[]>([]);
  const [tables, setTables] = useState<CafeTable[]>([]);
  const [boardgames, setBoardgames] = useState<Boardgame[]>([]);
  const [loading, setLoading] = useState(true);

  // Filters
  const [statusFilter, setStatusFilter] = useState('');
  const [phoneSearch, setPhoneSearch] = useState('');

  // Add Reservation Modal
  const [isAddOpen, setIsAddOpen] = useState(false);
  const [custName, setCustName] = useState('');
  const [custPhone, setCustPhone] = useState('');
  const [tableId, setTableId] = useState<number | ''>('');
  const [boardgameId, setBoardgameId] = useState<number | ''>('');
  const [peopleCount, setPeopleCount] = useState(4);
  const [resDate, setResDate] = useState(() => new Date().toISOString().split('T')[0]);
  const [resStartTime, setResStartTime] = useState('18:00');
  const [resEndTime, setResEndTime] = useState('20:30');
  const [notes, setNotes] = useState('');
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    loadData();
  }, [statusFilter]);

  async function loadData() {
    setLoading(true);
    try {
      const [resData, tblData, bgData] = await Promise.all([
        api.reservations.list({
          status: statusFilter || undefined,
          phone: phoneSearch || undefined,
        }),
        api.tables.list(),
        api.boardgames.list(),
      ]);
      setReservations(resData);
      setTables(tblData);
      setBoardgames(bgData);
      if (tblData.length > 0 && tableId === '') {
        setTableId(tblData[0].id);
      }
    } catch {
      // Ignored
    } finally {
      setLoading(false);
    }
  }

  async function handleCreateReservation(e: React.FormEvent) {
    e.preventDefault();
    if (!tableId) {
      showToast('لطفاً میز مورد نظر را انتخاب کنید', 'error');
      return;
    }

    if (resEndTime !== '00:00' && resStartTime >= resEndTime) {
      showToast('ساعت پایان باید بعد از ساعت شروع باشد', 'error');
      return;
    }

    setSubmitting(true);
    try {
      const startIso = `${resDate}T${resStartTime}:00`;
      let endDateStr = resDate;
      if (resEndTime === '00:00') {
        const dObj = new Date(`${resDate}T12:00:00Z`);
        dObj.setUTCDate(dObj.getUTCDate() + 1);
        endDateStr = dObj.toISOString().slice(0, 10);
      }
      const endIso = `${endDateStr}T${resEndTime}:00`;

      await api.reservations.create({
        customer_name: custName,
        customer_phone: custPhone,
        table_id: Number(tableId),
        boardgame_id: boardgameId ? Number(boardgameId) : null,
        number_of_people: peopleCount,
        reservation_date: resDate,
        start_time: startIso,
        end_time: endIso,
        notes: notes || undefined,
        status: 'Confirmed',
      });

      showToast(`رزرو برای ${custName} با موفقیت ثبت شد`, 'success');
      setIsAddOpen(false);
      setCustName('');
      setCustPhone('');
      setNotes('');
      loadData();
    } catch (err: any) {
      showToast(err.message || 'خطا در ثبت رزرو (بررسی تداخل میز یا بازی)', 'error');
    } finally {
      setSubmitting(false);
    }
  }

  async function handleStatusChange(resId: number, newStatus: string) {
    try {
      await api.reservations.update(resId, { status: newStatus });
      showToast('وضعیت رزرو بروز شد', 'success');
      loadData();
    } catch (err: any) {
      showToast(err.message || 'خطا در تغییر وضعیت', 'error');
    }
  }

  async function handleDelete(resId: number) {
    if (!confirm('آیا از حذف این رزرو اطمینان دارید؟')) return;
    try {
      await api.reservations.delete(resId);
      showToast('رزرو حذف شد', 'success');
      loadData();
    } catch (err: any) {
      showToast(err.message || 'خطا در حذف رزرو', 'error');
    }
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
        <div>
          <h2 className="text-xl font-extrabold text-slate-800">سامانه رزرواسیون میز و بردگیم</h2>
          <p className="text-xs text-slate-500 mt-1">مدیریت نوبت‌ها با جلوگیری هوشمند از تداخل زمانی میز و نسخه‌های فیزیکی بردگیم</p>
        </div>
        <button
          onClick={() => setIsAddOpen(true)}
          className="py-2.5 px-4 bg-amber-800 hover:bg-amber-900 text-white rounded-xl text-xs font-bold transition-all shadow-xs flex items-center gap-1.5"
        >
          <span>➕</span> ثبت رزرو جدید
        </button>
      </div>

      {/* Filter Tabs */}
      <div className="flex items-center gap-2 overflow-x-auto pb-2">
        {[
          { id: '', label: 'همه رزروها' },
          { id: 'Confirmed', label: 'تایید شده' },
          { id: 'Active', label: 'حضور یافته' },
          { id: 'Completed', label: 'تکمیل شده' },
          { id: 'Cancelled', label: 'لغو شده' },
          { id: 'No-show', label: 'عدم مراجعه' },
        ].map((f) => (
          <button
            key={f.id}
            onClick={() => setStatusFilter(f.id)}
            className={`px-4 py-2 rounded-xl text-xs font-bold shrink-0 transition-all ${
              statusFilter === f.id
                ? 'bg-amber-800 text-white shadow-xs'
                : 'bg-white border border-slate-200 text-slate-600 hover:bg-slate-50'
            }`}
          >
            {f.label}
          </button>
        ))}
      </div>

      {/* Reservations Table */}
      <div className="bg-white rounded-2xl border border-slate-200 shadow-xs overflow-hidden">
        {loading ? (
          <div className="py-20 text-center text-slate-400 text-sm">در حال بارگذاری رزروها...</div>
        ) : reservations.length === 0 ? (
          <div className="py-16 text-center text-slate-400 text-sm">هیچ رزروی در این بخش ثبت نشده است</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-right text-xs">
              <thead className="bg-slate-50 text-slate-500 font-bold border-b border-slate-200">
                <tr>
                  <th className="py-3.5 px-4">مشتری</th>
                  <th className="py-3.5 px-4">میز</th>
                  <th className="py-3.5 px-4">تاریخ و بازه زمانی</th>
                  <th className="py-3.5 px-4">تعداد نفرات</th>
                  <th className="py-3.5 px-4">بردگیم درخواستی</th>
                  <th className="py-3.5 px-4">وضعیت</th>
                  <th className="py-3.5 px-4 text-center">عملیات</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {reservations.map((r) => {
                  const st = reservationStatusLabels[r.status] || reservationStatusLabels.Confirmed;
                  const sTime = extractTime(r.start_time);
                  const eTime = extractTime(r.end_time);

                  return (
                    <tr key={r.id} className="hover:bg-slate-50/80 transition-colors">
                      <td className="py-3.5 px-4">
                        <div className="font-extrabold text-slate-900">{r.customer_name}</div>
                        <div className="text-[11px] text-slate-400 font-mono">{toPersianDigits(r.customer_phone)}</div>
                      </td>
                      <td className="py-3.5 px-4 font-bold text-slate-800">
                        {r.table?.name ? `${r.table.name} (میز ${toPersianDigits(r.table.table_number)})` : `میز ${toPersianDigits(r.table?.table_number || r.table_id)}`}
                      </td>
                      <td className="py-3.5 px-4">
                        <div className="font-bold text-slate-800">{toJalaliDisplay(r.reservation_date, false) || r.reservation_date}</div>
                        <div className="text-[11px] text-amber-950 font-bold bg-amber-50 px-2 py-0.5 rounded border border-amber-200/60 inline-block mt-0.5">
                          از ساعت {toPersianDigits(sTime)} تا ساعت {toPersianDigits(eTime)}
                        </div>
                      </td>
                      <td className="py-3.5 px-4 font-bold text-slate-700">
                        {toPersianDigits(r.number_of_people)} نفر
                      </td>
                      <td className="py-3.5 px-4 text-slate-600">
                        {r.boardgame?.persian_name ? (
                          <span className="font-bold text-slate-800">🎲 {r.boardgame.persian_name}</span>
                        ) : (
                          'بدون بازی خاص'
                        )}
                      </td>
                      <td className="py-3.5 px-4">
                        <select
                          value={r.status}
                          onChange={(e) => handleStatusChange(r.id, e.target.value)}
                          className={`text-[11px] font-bold px-2 py-1 rounded-lg border cursor-pointer ${st.color}`}
                        >
                          <option value="Pending">در انتظار</option>
                          <option value="Confirmed">تایید شده</option>
                          <option value="Active">حضور یافته</option>
                          <option value="Completed">تکمیل شده</option>
                          <option value="Cancelled">لغو شده</option>
                          <option value="No-show">عدم مراجعه</option>
                        </select>
                      </td>
                      <td className="py-3.5 px-4 text-center">
                        <button
                          onClick={() => handleDelete(r.id)}
                          className="p-1.5 text-slate-400 hover:text-rose-600 rounded-lg hover:bg-rose-50"
                          title="حذف رزرو"
                        >
                          🗑️
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Add Reservation Modal */}
      {isAddOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-fadeIn">
          <div className="bg-white rounded-2xl shadow-xl max-w-md w-full p-6 border border-slate-100 max-h-[92vh] overflow-y-auto">
            <div className="flex items-center justify-between pb-3 border-b border-slate-100 mb-4">
              <h3 className="font-extrabold text-base text-slate-900">ثبت رزرو میز و بردگیم کافه</h3>
              <button onClick={() => setIsAddOpen(false)} className="text-slate-400 hover:text-slate-700">✕</button>
            </div>

            <form onSubmit={handleCreateReservation} className="space-y-3.5 text-xs">
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-bold text-slate-700 mb-1">نام مشتری:</label>
                  <input
                    type="text"
                    required
                    placeholder="مثلاً: علی رضایی"
                    value={custName}
                    onChange={(e) => setCustName(e.target.value)}
                    className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
                  />
                </div>
                <div>
                  <label className="block font-bold text-slate-700 mb-1">شماره تماس:</label>
                  <input
                    type="text"
                    required
                    placeholder="0912xxxxxxx"
                    value={custPhone}
                    onChange={(e) => setCustPhone(e.target.value)}
                    className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl text-left font-mono"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-bold text-slate-700 mb-1">انتخاب میز:</label>
                  <select
                    value={tableId}
                    onChange={(e) => setTableId(Number(e.target.value))}
                    required
                    className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
                  >
                    {tables.map((t) => (
                      <option key={t.id} value={t.id}>
                        {t.name ? `${t.name} (میز ${toPersianDigits(t.table_number)})` : `میز شماره ${toPersianDigits(t.table_number)}`} (ظرفیت {toPersianDigits(t.capacity)} نفر)
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block font-bold text-slate-700 mb-1">تعداد نفرات:</label>
                  <input
                    type="number"
                    min="1"
                    max="20"
                    required
                    value={peopleCount}
                    onChange={(e) => setPeopleCount(Number(e.target.value))}
                    className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
                  />
                </div>
              </div>

              <div>
                <label className="block font-bold text-slate-700 mb-1">بردگیم درخواستی (بررسی موجودی نسخه‌ها):</label>
                <select
                  value={boardgameId}
                  onChange={(e) => setBoardgameId(e.target.value ? Number(e.target.value) : '')}
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
                >
                  <option value="">بدون رزرو بازی خاص</option>
                  {boardgames.map((g) => (
                    <option key={g.id} value={g.id}>
                      {g.persian_name} ({g.category}) — {toPersianDigits(g.total_copies || 1)} نسخه فیزیکی
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <ShamsiDateTimePicker
                  label="تاریخ رزرو (شمسی):"
                  required
                  includeTime={false}
                  value={resDate}
                  onChange={(iso) => {
                    if (iso) setResDate(iso.slice(0, 10));
                  }}
                />
              </div>

              {/* Touch-Friendly Time Picker (Requirement 7 & Section 14) */}
              <div className="grid grid-cols-2 gap-3 p-3 bg-amber-50/70 border border-amber-200/80 rounded-xl">
                <div>
                  <label className="block font-bold text-amber-950 mb-1 flex items-center gap-1">
                    <span>⏱️</span> ساعت شروع:
                  </label>
                  <select
                    value={resStartTime}
                    onChange={(e) => setResStartTime(e.target.value)}
                    className="w-full px-3 py-2 bg-white border border-amber-300 rounded-xl font-bold font-mono text-center text-sm shadow-2xs"
                  >
                    {TIME_OPTIONS.slice(0, -1).map((t) => (
                      <option key={t} value={t}>
                        ساعت {toPersianDigits(t)}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block font-bold text-amber-950 mb-1 flex items-center gap-1">
                    <span>⏱️</span> ساعت پایان:
                  </label>
                  <select
                    value={resEndTime}
                    onChange={(e) => setResEndTime(e.target.value)}
                    className="w-full px-3 py-2 bg-white border border-amber-300 rounded-xl font-bold font-mono text-center text-sm shadow-2xs"
                  >
                    {TIME_OPTIONS.slice(1).map((t) => (
                      <option key={t} value={t}>
                        ساعت {toPersianDigits(t)}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div>
                <label className="block font-bold text-slate-700 mb-1">یادداشت رزرو (اختیاری):</label>
                <input
                  type="text"
                  placeholder="مناسبت تولد، نیازمندی خاص و..."
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
                />
              </div>

              <div className="flex gap-2 pt-2 border-t border-slate-100">
                <button
                  type="button"
                  onClick={() => setIsAddOpen(false)}
                  className="flex-1 py-2.5 font-bold text-slate-600 bg-slate-100 hover:bg-slate-200 rounded-xl"
                >
                  انصراف
                </button>
                <button
                  type="submit"
                  disabled={submitting}
                  className="flex-1 py-2.5 font-bold text-white bg-amber-800 hover:bg-amber-900 rounded-xl shadow-xs disabled:opacity-50"
                >
                  {submitting ? 'در حال بررسی تداخل...' : 'ثبت رزرو'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
