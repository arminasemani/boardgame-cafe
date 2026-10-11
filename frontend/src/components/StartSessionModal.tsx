'use client';

import { useState, useEffect } from 'react';
import { api } from '@/lib/api';
import { Boardgame, Customer, TableVisual } from '@/types';
import { showToast } from '@/components/Toast';
import { toPersianDigits } from '@/lib/utils';
import QrScannerModal from '@/components/QrScannerModal';

interface StartSessionModalProps {
  table: TableVisual;
  isOpen: boolean;
  onClose: () => void;
  onSuccess: () => void;
  preselectedGame?: Boardgame | null;
}

export default function StartSessionModal({
  table,
  isOpen,
  onClose,
  onSuccess,
  preselectedGame = null,
}: StartSessionModalProps) {
  const [boardgames, setBoardgames] = useState<Boardgame[]>([]);
  const [selectedGame, setSelectedGame] = useState<Boardgame | null>(null);
  const [searchGame, setSearchGame] = useState('');
  const [players, setPlayers] = useState(4);
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [selectedCustomer, setSelectedCustomer] = useState<Customer | null>(null);
  const [searchCustomer, setSearchCustomer] = useState('');
  const [notes, setNotes] = useState('');
  const [loading, setLoading] = useState(false);
  const [qrScannerOpen, setQrScannerOpen] = useState(false);

  useEffect(() => {
    if (isOpen) {
      loadBoardgames();
      loadCustomers();
      setPlayers(table.capacity || 4);
      setSelectedGame(preselectedGame || null);
      setSelectedCustomer(null);
      setSearchGame('');
      setSearchCustomer('');
      setNotes('');
      setQrScannerOpen(false);
    }
  }, [isOpen, preselectedGame]);

  async function loadBoardgames() {
    try {
      const data = await api.boardgames.list({ status: 'Available' });
      setBoardgames(data);
    } catch {
      // Ignored
    }
  }

  async function loadCustomers() {
    try {
      const data = await api.customers.list();
      setCustomers(data);
    } catch {
      // Ignored
    }
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedGame) {
      showToast('لطفاً یک بازی را انتخاب یا اسکن کنید', 'error');
      return;
    }

    setLoading(true);
    try {
      await api.sessions.start({
        table_id: table.id,
        boardgame_id: selectedGame.id,
        number_of_players: players,
        customer_id: selectedCustomer?.id,
        notes: notes || undefined,
      });
      showToast(`بازی ${selectedGame.persian_name} روی میز ${table.table_number} آغاز شد`, 'success');
      onSuccess();
      onClose();
    } catch (err: any) {
      showToast(err.message || 'خطا در شروع بازی', 'error');
    } finally {
      setLoading(false);
    }
  }

  if (!isOpen) return null;

  const filteredGames = boardgames.filter((g) =>
    g.persian_name.toLowerCase().includes(searchGame.toLowerCase()) ||
    g.name.toLowerCase().includes(searchGame.toLowerCase()) ||
    g.category.toLowerCase().includes(searchGame.toLowerCase()) ||
    g.qr_code_identifier.toLowerCase().includes(searchGame.toLowerCase())
  );

  const filteredCustomers = searchCustomer
    ? customers.filter((c) =>
        c.name.toLowerCase().includes(searchCustomer.toLowerCase()) ||
        c.phone.includes(searchCustomer)
      )
    : [];

  return (
    <>
      <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-fadeIn">
        <div className="bg-white rounded-2xl shadow-2xl max-w-lg w-full p-6 max-h-[90vh] overflow-y-auto border border-slate-100">
          <div className="flex items-center justify-between pb-4 border-b border-slate-100 mb-5">
            <div className="flex items-center gap-2">
              <span className="text-2xl">🎲</span>
              <div>
                <h2 className="font-extrabold text-lg text-slate-900">
                  شروع بازی روی میز {toPersianDigits(table.table_number)}
                </h2>
                <p className="text-xs text-slate-500">انتخاب یا اسکن بردگیم، تعداد بازیکنان و مشتری</p>
              </div>
            </div>
            <button onClick={onClose} className="p-2 text-slate-400 hover:text-slate-700 rounded-lg">
              ✕
            </button>
          </div>

          <form onSubmit={handleSubmit} className="space-y-5">
            {/* 1. Select Boardgame with QR Scanner */}
            <div>
              <div className="flex items-center justify-between mb-2">
                <label className="block text-xs font-bold text-slate-700">
                  ۱. انتخاب یا اسکن بردگیم:
                </label>
                <button
                  type="button"
                  onClick={() => setQrScannerOpen(true)}
                  className="py-1 px-3 bg-amber-500 hover:bg-amber-600 text-white rounded-xl text-xs font-bold transition-all flex items-center gap-1.5 shadow-xs"
                >
                  <span>📷</span> اسکن QR کد بردگیم
                </button>
              </div>

              {/* Selected Game Banner */}
              {selectedGame && (
                <div className="p-3.5 bg-gradient-to-l from-amber-500 to-amber-600 text-white rounded-2xl mb-3 flex items-center justify-between shadow-sm animate-fadeIn">
                  <div className="flex items-center gap-3">
                    <span className="text-2xl">🎲</span>
                    <div>
                      <div className="font-extrabold text-sm">{selectedGame.persian_name}</div>
                      <div className="text-[11px] text-white/90 flex flex-wrap items-center gap-1.5 mt-0.5">
                        <span className="bg-black/20 px-1.5 py-0.5 rounded font-mono font-bold">
                          {selectedGame.qr_code_identifier}
                        </span>
                        <span>•</span>
                        <span>{selectedGame.category}</span>
                        <span>•</span>
                        <span>{toPersianDigits(selectedGame.min_players)} تا {toPersianDigits(selectedGame.max_players)} نفره</span>
                      </div>
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    {selectedGame.shelf_position && (
                      <div className="text-[11px] bg-white/20 px-2 py-1 rounded-lg text-white font-medium">
                        📍 {selectedGame.shelf_position.label}
                      </div>
                    )}
                    <button
                      type="button"
                      onClick={() => setSelectedGame(null)}
                      className="w-7 h-7 rounded-full bg-black/20 hover:bg-black/40 flex items-center justify-center text-white text-xs font-bold transition-colors"
                      title="حذف انتخاب"
                    >
                      ✕
                    </button>
                  </div>
                </div>
              )}

              <input
                type="text"
                placeholder="جستجوی نام، کد QR یا دسته‌بندی بازی..."
                value={searchGame}
                onChange={(e) => setSearchGame(e.target.value)}
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-xl mb-2 focus:bg-white focus:outline-hidden focus:ring-2 focus:ring-amber-500 font-medium"
              />
              <div className="max-h-36 overflow-y-auto space-y-1.5 border border-slate-100 rounded-xl p-2 bg-slate-50/50">
                {filteredGames.length === 0 ? (
                  <div className="text-center py-4 text-xs text-slate-400">بازی قابل انتخابی یافت نشد</div>
                ) : (
                  filteredGames.map((game) => {
                    const isSelected = selectedGame?.id === game.id;
                    return (
                      <div
                        key={game.id}
                        onClick={() => setSelectedGame(game)}
                        className={`p-2.5 rounded-xl cursor-pointer text-xs flex items-center justify-between transition-all ${
                          isSelected
                            ? 'bg-amber-500 text-white font-bold shadow-xs'
                            : 'bg-white hover:bg-slate-100 text-slate-800 border border-slate-100'
                        }`}
                      >
                        <div className="flex items-center gap-2">
                          <span className="text-sm">🎲</span>
                          <div>
                            <div className="font-bold flex items-center gap-1.5">
                              <span>{game.persian_name}</span>
                              <span className={`text-[10px] font-mono px-1 py-0.2 rounded ${isSelected ? 'bg-white/20 text-white' : 'bg-slate-100 text-slate-500'}`}>
                                {game.qr_code_identifier}
                              </span>
                            </div>
                            <div className={`text-[10px] ${isSelected ? 'text-white/80' : 'text-slate-400'}`}>
                              {game.category} • {toPersianDigits(game.min_players)} تا {toPersianDigits(game.max_players)} نفره
                            </div>
                          </div>
                        </div>
                        {game.shelf_position && (
                          <div
                            className={`text-[10px] px-2 py-0.5 rounded-md ${
                              isSelected ? 'bg-amber-600 text-white' : 'bg-slate-100 text-slate-600'
                            }`}
                          >
                            {game.shelf_position.label}
                          </div>
                        )}
                      </div>
                    );
                  })
                )}
              </div>
            </div>

            {/* 2. Number of Players */}
            <div>
              <label className="block text-xs font-bold text-slate-700 mb-2">
                ۲. تعداد بازیکنان:
              </label>
              <div className="flex items-center gap-4 bg-slate-50 border border-slate-200 p-2 rounded-xl justify-between">
                <button
                  type="button"
                  onClick={() => setPlayers((p) => Math.max(1, p - 1))}
                  className="w-10 h-10 rounded-lg bg-white border border-slate-300 font-bold text-lg text-slate-700 hover:bg-slate-100"
                >
                  -
                </button>
                <div className="text-center font-extrabold text-lg text-slate-800">
                  {toPersianDigits(players)} نفر
                </div>
                <button
                  type="button"
                  onClick={() => setPlayers((p) => Math.min(12, p + 1))}
                  className="w-10 h-10 rounded-lg bg-white border border-slate-300 font-bold text-lg text-slate-700 hover:bg-slate-100"
                >
                  +
                </button>
              </div>
            </div>

            {/* 3. Optional Customer */}
            <div>
              <label className="block text-xs font-bold text-slate-700 mb-1">
                ۳. مشتری (اختیاری جهت اعمال تخفیف و امتیاز باشگاه):
              </label>
              <input
                type="text"
                placeholder="جستجوی نام یا شماره موبایل مشتری..."
                value={searchCustomer}
                onChange={(e) => setSearchCustomer(e.target.value)}
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-xl mb-1.5 focus:bg-white focus:outline-hidden focus:ring-2 focus:ring-amber-500 font-medium"
              />
              {filteredCustomers.length > 0 && (
                <div className="max-h-28 overflow-y-auto space-y-1 border border-slate-100 rounded-xl p-1.5 bg-slate-50/50 mb-2">
                  {filteredCustomers.map((cust) => (
                    <div
                      key={cust.id}
                      onClick={() => {
                        setSelectedCustomer(cust);
                        setSearchCustomer(cust.name);
                      }}
                      className="p-2 rounded-lg text-xs bg-white hover:bg-amber-50 cursor-pointer flex justify-between items-center border border-slate-100"
                    >
                      <span className="font-bold text-slate-800">{cust.name}</span>
                      <span className="text-slate-400 font-mono">{toPersianDigits(cust.phone)}</span>
                    </div>
                  ))}
                </div>
              )}
              {selectedCustomer && (
                <div className="p-2 bg-emerald-50 border border-emerald-200 rounded-xl text-xs text-emerald-800 flex justify-between items-center">
                  <span>
                    مشتری انتخاب‌شده: <strong>{selectedCustomer.name}</strong> ({selectedCustomer.membership_level?.persian_name || 'عادی'})
                  </span>
                  <button
                    type="button"
                    onClick={() => {
                      setSelectedCustomer(null);
                      setSearchCustomer('');
                    }}
                    className="text-rose-600 font-bold hover:underline"
                  >
                    حذف
                  </button>
                </div>
              )}
            </div>

            {/* Notes */}
            <div>
              <label className="block text-xs font-bold text-slate-700 mb-1">یادداشت (اختیاری):</label>
              <input
                type="text"
                placeholder="توضیحات تکمیلی..."
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-xl focus:bg-white focus:outline-hidden focus:ring-2 focus:ring-amber-500"
              />
            </div>

            {/* Action Buttons */}
            <div className="pt-2 flex gap-3">
              <button
                type="button"
                onClick={onClose}
                className="flex-1 py-3 px-4 border border-slate-200 rounded-xl text-sm font-bold text-slate-600 hover:bg-slate-50 transition-colors"
              >
                انصراف
              </button>
              <button
                type="submit"
                disabled={loading || !selectedGame}
                className="flex-2 py-3 px-4 bg-emerald-600 hover:bg-emerald-700 text-white rounded-xl text-sm font-extrabold shadow-md transition-all disabled:opacity-50 disabled:cursor-not-allowed flex items-center justify-center gap-2"
              >
                {loading ? 'در حال ثبت...' : 'شروع بازی و فعال‌سازی میز'}
              </button>
            </div>
          </form>
        </div>
      </div>

      {/* QR Scanner Submodal */}
      <QrScannerModal
        isOpen={qrScannerOpen}
        onClose={() => setQrScannerOpen(false)}
        onScanSuccess={(scannedGame) => {
          setSelectedGame(scannedGame);
          setSearchGame('');
        }}
        availableGames={boardgames}
        title={`اسکن QR کد بردگیم برای میز ${toPersianDigits(table.table_number)}`}
      />
    </>
  );
}
