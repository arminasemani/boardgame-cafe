'use client';

import { useState, useEffect } from 'react';
import { api } from '@/lib/api';
import { TableVisual, GameServiceItem, SessionGameService } from '@/types';
import { showToast } from '@/components/Toast';
import { toPersianDigits, formatPrice, formatDateTime, useCurrencyMode } from '@/lib/utils';

interface TableGameServicesModalProps {
  table: TableVisual;
  isOpen: boolean;
  onClose: () => void;
  onSuccess: () => void;
}

export default function TableGameServicesModal({
  table,
  isOpen,
  onClose,
  onSuccess,
}: TableGameServicesModalProps) {
  useCurrencyMode();
  const [catalog, setCatalog] = useState<GameServiceItem[]>([]);
  const [tableServices, setTableServices] = useState<SessionGameService[]>([]);
  const [loading, setLoading] = useState(false);

  // Form State
  const [selectedServiceId, setSelectedServiceId] = useState<number | ''>('');
  const [quantity, setQuantity] = useState(1);
  const [selectedParticipantId, setSelectedParticipantId] = useState<number | ''>('');
  const [notes, setNotes] = useState('');
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (isOpen) {
      loadData();
    }
  }, [isOpen, table.id]);

  async function loadData() {
    setLoading(true);
    try {
      const [catList, tblSvcs] = await Promise.all([
        api.gameServices.list({ is_active: true }),
        api.gameServices.listTableServices(table.id),
      ]);
      setCatalog(catList);
      setTableServices(tblSvcs);
    } catch (err: any) {
      showToast(err.message || 'خطا در بارگذاری خدمات بازی', 'error');
    } finally {
      setLoading(false);
    }
  }

  async function handleAddService(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedServiceId) {
      showToast('لطفاً نوع خدمت بازی را انتخاب کنید', 'error');
      return;
    }

    setSubmitting(true);
    try {
      await api.gameServices.addServiceToTable(table.id, {
        game_service_id: Number(selectedServiceId),
        quantity: Number(quantity) || 1,
        participant_id: selectedParticipantId ? Number(selectedParticipantId) : undefined,
        notes: notes.trim() || undefined,
      });
      showToast('خدمت با موفقیت به میز اضافه شد', 'success');
      setSelectedServiceId('');
      setQuantity(1);
      setSelectedParticipantId('');
      setNotes('');
      await loadData();
      onSuccess();
    } catch (err: any) {
      showToast(err.message || 'خطا در افزودن خدمت به میز', 'error');
    } finally {
      setSubmitting(false);
    }
  }

  async function handleRemoveService(serviceId: number, serviceName: string) {
    if (!confirm(`آیا از حذف خدمت «${serviceName}» از میز اطمینان دارید؟`)) return;

    try {
      await api.gameServices.removeServiceFromTable(table.id, serviceId);
      showToast('خدمت با موفقیت از میز حذف شد', 'success');
      await loadData();
      onSuccess();
    } catch (err: any) {
      showToast(err.message || 'خطا در حذف خدمت', 'error');
    }
  }

  if (!isOpen) return null;

  const totalServicesPrice = tableServices.reduce((acc, s) => acc + (s.total_price || 0), 0);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-fadeIn">
      <div className="bg-white rounded-2xl shadow-2xl max-w-xl w-full p-6 border border-slate-100 flex flex-col max-h-[90vh]">
        {/* Header */}
        <div className="flex items-center justify-between pb-3 border-b border-slate-100 shrink-0">
          <div className="flex items-center gap-2">
            <span className="text-2xl">🎭</span>
            <div>
              <h2 className="font-extrabold text-base text-slate-900">
                خدمات بردگیم، مافیا و ایونت‌ها • میز {toPersianDigits(table.table_number)}
              </h2>
              <p className="text-xs text-slate-500">
                ثبت ورودی بازی‌های گروهی، مافیا، ایونت‌ها و آموزش‌های ویژه
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="p-1.5 text-slate-400 hover:text-slate-700 hover:bg-slate-100 rounded-lg text-sm"
          >
            ✕
          </button>
        </div>

        {/* Content */}
        <div className="overflow-y-auto flex-1 py-4 space-y-4">
          {/* Add Service Form */}
          <form onSubmit={handleAddService} className="p-3.5 bg-purple-50/70 border border-purple-200 rounded-xl space-y-3">
            <div className="font-bold text-xs text-purple-950 flex items-center gap-1.5">
              <span>➕</span> افزودن خدمت بازی / ورودی به میز:
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
              <div>
                <label className="block text-[11px] font-bold text-slate-700 mb-1">انتخاب خدمت:</label>
                <select
                  value={selectedServiceId}
                  onChange={(e) => setSelectedServiceId(e.target.value ? Number(e.target.value) : '')}
                  required
                  className="w-full px-3 py-1.5 text-xs bg-white border border-slate-200 rounded-xl font-medium"
                >
                  <option value="">-- انتخاب خدمت بازی --</option>
                  {catalog.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.name} ({formatPrice(item.price)} • سهم کافه: {toPersianDigits(item.cafe_share_percent)}٪)
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-[11px] font-bold text-slate-700 mb-1">تعداد نفرات / آیتم:</label>
                <input
                  type="number"
                  min="1"
                  max="50"
                  value={quantity}
                  onChange={(e) => setQuantity(Number(e.target.value) || 1)}
                  className="w-full px-3 py-1.5 text-xs bg-white border border-slate-200 rounded-xl font-mono"
                />
              </div>

              <div>
                <label className="block text-[11px] font-bold text-slate-700 mb-1">تخصیص به بازیکن (اختیاری):</label>
                <select
                  value={selectedParticipantId}
                  onChange={(e) => setSelectedParticipantId(e.target.value ? Number(e.target.value) : '')}
                  className="w-full px-3 py-1.5 text-xs bg-white border border-slate-200 rounded-xl font-medium"
                >
                  <option value="">عمومی / کل میز</option>
                  {table.participants?.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name || p.player_name || 'بازیکن'}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-[11px] font-bold text-slate-700 mb-1">یادداشت (اختیاری):</label>
                <input
                  type="text"
                  placeholder="مثلاً: سناریو بازپرس"
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  className="w-full px-3 py-1.5 text-xs bg-white border border-slate-200 rounded-xl"
                />
              </div>
            </div>

            <div className="flex justify-end pt-1">
              <button
                type="submit"
                disabled={submitting || !selectedServiceId}
                className="py-1.5 px-4 bg-purple-700 hover:bg-purple-800 disabled:opacity-50 text-white rounded-xl text-xs font-bold transition-all shadow-2xs"
              >
                {submitting ? 'در حال ثبت...' : 'ثبت روی میز'}
              </button>
            </div>
          </form>

          {/* Current Table Services List */}
          <div>
            <div className="flex items-center justify-between mb-2">
              <span className="font-extrabold text-xs text-slate-800">
                خدمات ثبت‌شده روی میز ({toPersianDigits(tableServices.length)} مورد):
              </span>
              <span className="text-xs font-black text-purple-900 bg-purple-100 px-2 py-0.5 rounded-lg border border-purple-200">
                جمع کل: {formatPrice(totalServicesPrice)}
              </span>
            </div>

            {loading ? (
              <div className="text-center py-6 text-xs text-slate-400">در حال بارگذاری...</div>
            ) : tableServices.length === 0 ? (
              <div className="text-center py-6 text-xs text-slate-400 bg-slate-50 border border-slate-100 rounded-xl">
                هنوز خدمت بازی یا ایونتی روی این میز ثبت نشده است.
              </div>
            ) : (
              <div className="space-y-2">
                {tableServices.map((s) => (
                  <div
                    key={s.id}
                    className="p-3 bg-white border border-slate-200 rounded-xl flex items-center justify-between gap-3 text-xs shadow-2xs"
                  >
                    <div className="space-y-1">
                      <div className="flex items-center gap-2">
                        <span className="font-black text-slate-900">{s.game_service_name}</span>
                        <span className="px-1.5 py-0.5 rounded-md bg-purple-100 text-purple-900 font-bold text-[10px]">
                          {toPersianDigits(s.quantity)} عدد
                        </span>
                        {s.participant_name && (
                          <span className="px-1.5 py-0.5 rounded-md bg-slate-100 text-slate-700 font-medium text-[10px]">
                            👤 {s.participant_name}
                          </span>
                        )}
                      </div>
                      <div className="text-[11px] text-slate-500 flex items-center gap-3">
                        <span>قیمت واحد: {formatPrice(s.unit_price)}</span>
                        {s.notes && <span>• {s.notes}</span>}
                        <span className="font-mono text-[10px] text-slate-400">({formatDateTime(s.created_at)})</span>
                      </div>
                    </div>

                    <div className="flex items-center gap-3 shrink-0">
                      <span className="font-black font-mono text-purple-950 text-sm">
                        {formatPrice(s.total_price)}
                      </span>
                      <button
                        type="button"
                        onClick={() => handleRemoveService(s.id, s.game_service_name || 'خدمت')}
                        className="p-1.5 text-rose-500 hover:text-rose-700 hover:bg-rose-50 rounded-lg text-xs"
                        title="حذف خدمت از میز"
                      >
                        🗑️
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Footer */}
        <div className="pt-3 border-t border-slate-100 flex justify-end shrink-0">
          <button
            type="button"
            onClick={onClose}
            className="py-2 px-5 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-xl text-xs font-bold"
          >
            بستن
          </button>
        </div>
      </div>
    </div>
  );
}
