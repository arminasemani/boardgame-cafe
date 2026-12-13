'use client';

import { currencyLabel, toDisplay, toBase } from '@/lib/utils';

export interface SettingsModalsProps {
  printerModalOpen: boolean;
  setPrinterModalOpen: (open: boolean) => void;
  editingPrinter: any;
  printerForm: any;
  setPrinterForm: (form: any) => void;
  savingPrinter: boolean;
  handleSavePrinter: (event: any) => void;
  handleDiscoverUsbPrinters: () => void;
  handleDiscoverOsPrinters: () => void;
  discoveringUsb: boolean;
  discoveringOs: boolean;
  usbDevices: any[];
  osPrinters: any[];
  osPrinterError: string | null;
  methodModalOpen: boolean;
  setMethodModalOpen: (open: boolean) => void;
  editingMethod: any;
  methodForm: any;
  setMethodForm: (form: any) => void;
  savingMethod: boolean;
  handleSaveMethod: (event: any) => void;
  tierModalOpen: boolean;
  setTierModalOpen: (open: boolean) => void;
  editingTier: any;
  tierForm: any;
  setTierForm: (form: any) => void;
  savingTier: boolean;
  handleSaveTier: (event: any) => void;
  normalCafeMode: boolean;
}

/**
 * The three "add / edit" modals (printer, payment method, membership tier)
 * extracted from the ~2.1k-line settings page.
 */
export default function SettingsModals(props: SettingsModalsProps) {
  const {
    printerModalOpen,
    setPrinterModalOpen,
    editingPrinter,
    printerForm,
    setPrinterForm,
    savingPrinter,
    handleSavePrinter,
    handleDiscoverUsbPrinters,
    handleDiscoverOsPrinters,
    discoveringUsb,
    discoveringOs,
    usbDevices,
    osPrinters,
    osPrinterError,
    methodModalOpen,
    setMethodModalOpen,
    editingMethod,
    methodForm,
    setMethodForm,
    savingMethod,
    handleSaveMethod,
    tierModalOpen,
    setTierModalOpen,
    editingTier,
    tierForm,
    setTierForm,
    savingTier,
    handleSaveTier,
    normalCafeMode,
  } = props;

  return (
    <>
      {/* ========================================================================= */}
      {/* MODAL 1: Add / Edit Kitchen Printer */}
      {/* ========================================================================= */}
      {printerModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-fadeIn">
          <div className="bg-white rounded-2xl shadow-2xl max-w-lg w-full p-6 border border-slate-100 space-y-4 text-xs">
            <div className="flex items-center justify-between pb-3 border-b border-slate-100">
              <h3 className="font-extrabold text-sm text-slate-900 flex items-center gap-2">
                <span>🖨️</span>
                <span>{editingPrinter ? 'ویرایش چاپگر آشپزخانه' : 'افزودن چاپگر جدید برای آشپزخانه'}</span>
              </h3>
              <button
                type="button"
                onClick={() => setPrinterModalOpen(false)}
                className="p-1 text-slate-400 hover:text-slate-700"
              >
                ✕
              </button>
            </div>

            <form onSubmit={handleSavePrinter} className="space-y-3.5">
              <div>
                <label className="block font-bold text-slate-700 mb-1">نام چاپگر (عنوان):</label>
                <input
                  type="text"
                  required
                  placeholder="مثلاً: چاپگر آشپزخانه ۱، پرینتر بار سرد"
                  value={printerForm.name}
                  onChange={(e) => setPrinterForm({ ...printerForm, name: e.target.value })}
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-bold text-slate-700 mb-1">نوع اتصال:</label>
                  <select
                    value={printerForm.connection_type}
                    onChange={(e) => setPrinterForm({ ...printerForm, connection_type: e.target.value as any })}
                    className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
                  >
                    <option value="network">چاپگر شبکه (Network TCP/IP)</option>
                    <option value="usb">چاپگر USB (اتصال مستقیم به سرور)</option>
                    <option value="os">چاپگر سیستم‌عامل (Devices &amp; Printers)</option>
                    <option value="browser">چاپگر مرورگر (Web Print Dialog)</option>
                  </select>
                </div>

                <div>
                  <label className="block font-bold text-slate-700 mb-1">عرض کاغذ حرارتی:</label>
                  <select
                    value={printerForm.paper_width}
                    onChange={(e) => setPrinterForm({ ...printerForm, paper_width: e.target.value })}
                    className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
                  >
                    <option value="80mm">۸۰ میلی‌متر (استاندارد)</option>
                    <option value="58mm">۵۸ میلی‌متر (کوچک)</option>
                  </select>
                </div>
              </div>

              {printerForm.connection_type === 'network' && (
                <div className="grid grid-cols-3 gap-3 p-3 bg-slate-50 border border-slate-200 rounded-xl">
                  <div className="col-span-2">
                    <label className="block font-bold text-slate-700 mb-1">آدرس IP چاپگر:</label>
                    <input
                      type="text"
                      required
                      placeholder="192.168.1.100"
                      value={printerForm.ip_address}
                      onChange={(e) => setPrinterForm({ ...printerForm, ip_address: e.target.value })}
                      className="w-full px-3 py-2 bg-white border border-slate-200 rounded-xl font-mono text-left"
                    />
                  </div>
                  <div>
                    <label className="block font-bold text-slate-700 mb-1">پورت (Port):</label>
                    <input
                      type="number"
                      required
                      value={printerForm.port}
                      onChange={(e) => setPrinterForm({ ...printerForm, port: Number(e.target.value) })}
                      className="w-full px-3 py-2 bg-white border border-slate-200 rounded-xl font-mono text-left"
                    />
                  </div>
                </div>
              )}


              
              {printerForm.connection_type === 'os' && (
                <div className="p-3 bg-emerald-50/70 border border-emerald-200 rounded-xl space-y-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-extrabold text-emerald-950">چاپگرهای متصل سیستم‌عامل (Devices &amp; Printers)</span>
                    <button
                      type="button"
                      onClick={handleDiscoverOsPrinters}
                      disabled={discoveringOs}
                      className="px-2.5 py-1 bg-emerald-700 hover:bg-emerald-800 disabled:opacity-50 text-white rounded-lg text-[11px] font-bold"
                    >
                      {discoveringOs ? 'در حال دریافت...' : '🔄 بروزرسانی لیست چاپگرها'}
                    </button>
                  </div>

                  {osPrinterError && (
                    <div className="p-2 rounded-lg bg-rose-50 border border-rose-200 text-[11px] font-bold text-rose-700">
                      {osPrinterError}
                    </div>
                  )}

                  {osPrinters.length > 0 && (
                    <div>
                      <label className="block font-bold text-slate-700 mb-1">انتخاب چاپگر متصل:</label>
                      <select
                        value={printerForm.os_printer_name}
                        onChange={(e) => {
                          const name = e.target.value;
                          setPrinterForm({
                            ...printerForm,
                            os_printer_name: name,
                            name: printerForm.name || name,
                          });
                        }}
                        className="w-full px-2.5 py-2 bg-white border border-emerald-200 rounded-xl text-xs font-bold"
                      >
                        <option value="">-- یک چاپگر از Devices &amp; Printers انتخاب کنید --</option>
                        {osPrinters.map((op, idx) => (
                          <option key={idx} value={op.name}>
                            {op.name} {op.is_default ? '(پیش‌فرض سیستم)' : ''} — {op.status_fa || op.status}
                          </option>
                        ))}
                      </select>
                    </div>
                  )}

                  <div>
                    <label className="block font-bold text-slate-700 mb-1">نام چاپگر در سیستم‌عامل:</label>
                    <input
                      type="text"
                      required
                      placeholder="مثلاً: POS-80C یا EPSON TM-T88V"
                      value={printerForm.os_printer_name}
                      onChange={(e) => setPrinterForm({ ...printerForm, os_printer_name: e.target.value })}
                      className="w-full px-3 py-2 bg-white border border-slate-200 rounded-xl font-mono text-left"
                    />
                  </div>
                </div>
              )}

              {printerForm.connection_type === 'usb' && (
                <div className="p-3 bg-indigo-50/70 border border-indigo-200 rounded-xl space-y-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-extrabold text-indigo-950">تنظیمات چاپگر USB (سمت سرور)</span>
                    <button
                      type="button"
                      onClick={handleDiscoverUsbPrinters}
                      disabled={discoveringUsb}
                      className="px-2.5 py-1 bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white rounded-lg text-[11px] font-bold"
                    >
                      {discoveringUsb ? 'در حال جستجو...' : '🔍 جستجوی چاپگرهای USB'}
                    </button>
                  </div>

                  {usbDevices.length > 0 && (
                    <div>
                      <label className="block font-bold text-slate-700 mb-1">انتخاب از دستگاه‌های شناسایی‌شده:</label>
                      <select
                        onChange={(e) => {
                          const idx = Number(e.target.value);
                          if (isNaN(idx) || !usbDevices[idx]) return;
                          const d = usbDevices[idx];
                          setPrinterForm({
                            ...printerForm,
                            usb_device_path: d.usb_device_path || '',
                            usb_vendor_id: d.usb_vendor_id || '',
                            usb_product_id: d.usb_product_id || '',
                            usb_interface: Number(d.usb_interface || 0),
                          });
                        }}
                        className="w-full px-2.5 py-1.5 bg-white border border-indigo-200 rounded-lg text-xs"
                        defaultValue=""
                      >
                        <option value="">-- انتخاب چاپگر USB --</option>
                        {usbDevices.map((d, i) => (
                          <option key={i} value={i}>{d.label}</option>
                        ))}
                      </select>
                    </div>
                  )}

                  <div>
                    <label className="block font-bold text-slate-700 mb-1">مسیر دستگاه USB (پیشنهادی در لینوکس/داکر):</label>
                    <input
                      type="text"
                      placeholder="/dev/usb/lp0"
                      value={printerForm.usb_device_path}
                      onChange={(e) => setPrinterForm({ ...printerForm, usb_device_path: e.target.value })}
                      className="w-full px-3 py-2 bg-white border border-slate-200 rounded-xl font-mono text-left"
                    />
                  </div>
                  <div className="grid grid-cols-3 gap-2">
                    <div>
                      <label className="block font-bold text-slate-700 mb-1">Vendor ID:</label>
                      <input
                        type="text"
                        placeholder="0x04b8"
                        value={printerForm.usb_vendor_id}
                        onChange={(e) => setPrinterForm({ ...printerForm, usb_vendor_id: e.target.value })}
                        className="w-full px-2.5 py-1.5 bg-white border border-slate-200 rounded-lg font-mono text-left"
                      />
                    </div>
                    <div>
                      <label className="block font-bold text-slate-700 mb-1">Product ID:</label>
                      <input
                        type="text"
                        placeholder="0x0202"
                        value={printerForm.usb_product_id}
                        onChange={(e) => setPrinterForm({ ...printerForm, usb_product_id: e.target.value })}
                        className="w-full px-2.5 py-1.5 bg-white border border-slate-200 rounded-lg font-mono text-left"
                      />
                    </div>
                    <div>
                      <label className="block font-bold text-slate-700 mb-1">Interface:</label>
                      <input
                        type="number"
                        min={0}
                        value={printerForm.usb_interface}
                        onChange={(e) => setPrinterForm({ ...printerForm, usb_interface: Number(e.target.value) })}
                        className="w-full px-2.5 py-1.5 bg-white border border-slate-200 rounded-lg font-mono text-left"
                      />
                    </div>
                  </div>
                </div>
              )}

              <div>
                <label className="block font-bold text-slate-700 mb-1">یادداشت / مکان فیزیکی:</label>
                <input
                  type="text"
                  placeholder="مثلاً: مستقر در کانتر بوفه"
                  value={printerForm.notes}
                  onChange={(e) => setPrinterForm({ ...printerForm, notes: e.target.value })}
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
                />
              </div>

              <div className="p-3 bg-amber-50/70 border border-amber-200/80 rounded-xl space-y-2">
                <label className="flex items-center gap-2 cursor-pointer font-bold text-amber-950">
                  <input
                    type="checkbox"
                    checked={printerForm.is_kitchen_selected}
                    onChange={(e) => setPrinterForm({ ...printerForm, is_kitchen_selected: e.target.checked })}
                    className="w-4 h-4 rounded text-amber-800"
                  />
                  <span>دریافت و چاپ خودکار فیش‌های تغییرات آشپزخانه</span>
                </label>

                <label className="flex items-center gap-2 cursor-pointer font-bold text-emerald-950">
                  <input
                    type="checkbox"
                    checked={printerForm.is_invoice_selected}
                    onChange={(e) => setPrinterForm({ ...printerForm, is_invoice_selected: e.target.checked })}
                    className="w-4 h-4 rounded text-emerald-800"
                  />
                  <span>استفاده به عنوان چاپگر حرارتی پیش‌فرض فاکتور (و جایگزین خودکار POS)</span>
                </label>

                <label className="flex items-center gap-2 cursor-pointer font-bold text-slate-700">
                  <input
                    type="checkbox"
                    checked={printerForm.is_active}
                    onChange={(e) => setPrinterForm({ ...printerForm, is_active: e.target.checked })}
                    className="w-4 h-4 rounded text-emerald-800"
                  />
                  <span>وضعیت فعال چاپگر در سیستم</span>
                </label>
              </div>

              <div className="flex gap-2 pt-2 border-t border-slate-100">
                <button
                  type="button"
                  onClick={() => setPrinterModalOpen(false)}
                  className="flex-1 py-2 bg-slate-100 hover:bg-slate-200 text-slate-600 rounded-xl font-bold"
                >
                  انصراف
                </button>
                <button
                  type="submit"
                  disabled={savingPrinter}
                  className="flex-1 py-2 bg-amber-800 hover:bg-amber-900 text-white rounded-xl font-bold shadow-xs disabled:opacity-50"
                >
                  {savingPrinter ? 'در حال ثبت...' : 'ذخیره چاپگر'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* ========================================================================= */}
      {/* MODAL 2: Add / Edit Payment Method */}
      {/* ========================================================================= */}
      {methodModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-fadeIn">
          <div className="bg-white rounded-2xl shadow-2xl max-w-md w-full p-6 border border-slate-100 space-y-4 text-xs">
            <div className="flex items-center justify-between pb-3 border-b border-slate-100">
              <h3 className="font-extrabold text-sm text-slate-900 flex items-center gap-2">
                <span>💳</span>
                <span>{editingMethod ? 'ویرایش روش پرداخت' : 'افزودن روش پرداخت جدید'}</span>
              </h3>
              <button
                type="button"
                onClick={() => setMethodModalOpen(false)}
                className="p-1 text-slate-400 hover:text-slate-700"
              >
                ✕
              </button>
            </div>

            <form onSubmit={handleSaveMethod} className="space-y-3.5">
              <div>
                <label className="block font-bold text-slate-700 mb-1">نام نمایشی روش پرداخت (فارسی):</label>
                <input
                  type="text"
                  required
                  placeholder="مثلاً: کارت‌خوان، وجه نقد، انتقال بانکی، اسنپ‌پی"
                  value={methodForm.name}
                  onChange={(e) => setMethodForm({ ...methodForm, name: e.target.value })}
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl font-bold"
                />
              </div>

              <div>
                <label className="block font-bold text-slate-700 mb-1">شناسه یکتا (کد انگلیسی):</label>
                <input
                  type="text"
                  required
                  placeholder="مثلاً: card, cash, bank_transfer, online"
                  value={methodForm.code}
                  onChange={(e) => setMethodForm({ ...methodForm, code: e.target.value })}
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl font-mono text-left"
                />
              </div>

              <div>
                <label className="block font-bold text-slate-700 mb-1">پورت POS (کارتخوان شبکه - اختیاری):</label>
                <input
                  type="text"
                  placeholder="مثلاً: 192.168.1.100:9100"
                  value={methodForm.pos_port}
                  onChange={(e) => setMethodForm({ ...methodForm, pos_port: e.target.value })}
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl font-mono text-left"
                  dir="ltr"
                />
                <span className="text-[10px] text-slate-400 mt-1 block">
                  در صورت خالی بودن، هنگام تسویه با این روش به صورت خودکار از چاپگر حرارتی پیش‌فرض فاکتور استفاده می‌شود.
                </span>
              </div>

              <div>
                <label className="block font-bold text-slate-700 mb-1">توضیحات (اختیاری):</label>
                <input
                  type="text"
                  placeholder="مثلاً: پرداخت از طریق دستگاه پوز بانک سامان"
                  value={methodForm.description}
                  onChange={(e) => setMethodForm({ ...methodForm, description: e.target.value })}
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl"
                />
              </div>

              <div className="p-3 bg-slate-50 border border-slate-200 rounded-xl">
                <label className="flex items-center gap-2 cursor-pointer font-bold text-slate-800">
                  <input
                    type="checkbox"
                    checked={methodForm.is_active}
                    onChange={(e) => setMethodForm({ ...methodForm, is_active: e.target.checked })}
                    className="w-4 h-4 rounded text-amber-800"
                  />
                  <span>فعال جهت انتخاب در تسویه‌ها و فاکتورها</span>
                </label>
              </div>

              <div className="flex gap-2 pt-2 border-t border-slate-100">
                <button
                  type="button"
                  onClick={() => setMethodModalOpen(false)}
                  className="flex-1 py-2 bg-slate-100 hover:bg-slate-200 text-slate-600 rounded-xl font-bold"
                >
                  انصراف
                </button>
                <button
                  type="submit"
                  disabled={savingMethod}
                  className="flex-1 py-2 bg-amber-800 hover:bg-amber-900 text-white rounded-xl font-bold shadow-xs disabled:opacity-50"
                >
                  {savingMethod ? 'در حال ثبت...' : 'ذخیره روش پرداخت'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* ========================================================================= */}
      {/* MODAL 3: Add / Edit Membership Tier */}
      {/* ========================================================================= */}
      {tierModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-fadeIn">
          <div className="bg-white rounded-2xl shadow-2xl max-w-lg w-full p-6 border border-slate-100 space-y-4 text-xs max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between pb-3 border-b border-slate-100">
              <h3 className="font-extrabold text-sm text-slate-900 flex items-center gap-2">
                <span>⭐</span>
                <span>{editingTier ? 'ویرایش سطح عضویت باشگاه' : 'افزودن سطح عضویت جدید'}</span>
              </h3>
              <button
                type="button"
                onClick={() => setTierModalOpen(false)}
                className="p-1 text-slate-400 hover:text-slate-700"
              >
                ✕
              </button>
            </div>

            <form onSubmit={handleSaveTier} className="space-y-3.5">
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-bold text-slate-700 mb-1">نام سطح (فارسی):</label>
                  <input
                    type="text"
                    required
                    placeholder="مثلاً: برنزی، نقره‌ای، VIP"
                    value={tierForm.persian_name}
                    onChange={(e) => setTierForm({ ...tierForm, persian_name: e.target.value })}
                    className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl font-bold"
                  />
                </div>

                <div>
                  <label className="block font-bold text-slate-700 mb-1">شناسه انگلیسی (Code):</label>
                  <input
                    type="text"
                    placeholder="Bronze, Silver, VIP..."
                    value={tierForm.name}
                    onChange={(e) => setTierForm({ ...tierForm, name: e.target.value })}
                    className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl font-mono text-left"
                  />
                </div>
              </div>

              <div>
                <label className="block font-bold text-slate-700 mb-1">نوع سطح عضویت:</label>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                  <button
                    type="button"
                    onClick={() => setTierForm({ ...tierForm, tier_type: 'purchase' })}
                    className={`p-2.5 rounded-xl border text-right transition-all ${
                      tierForm.tier_type === 'purchase'
                        ? 'bg-purple-50 border-purple-400 text-purple-950 ring-2 ring-purple-400/30 font-bold'
                        : 'bg-slate-50 border-slate-200 text-slate-600'
                    }`}
                  >
                    <div className="font-extrabold">👑 خریدنی / اشتراکی</div>
                    <div className="text-[10px] text-slate-500 mt-0.5">بالاترین اولویت (۱)</div>
                  </button>

                  <button
                    type="button"
                    onClick={() => setTierForm({ ...tierForm, tier_type: 'attendance' })}
                    className={`p-2.5 rounded-xl border text-right transition-all ${
                      tierForm.tier_type === 'attendance'
                        ? 'bg-emerald-50 border-emerald-400 text-emerald-950 ring-2 ring-emerald-400/30 font-bold'
                        : 'bg-slate-50 border-slate-200 text-slate-600'
                    }`}
                  >
                    <div className="font-extrabold">🗓️ حضور محور</div>
                    <div className="text-[10px] text-slate-500 mt-0.5">اولویت دوم (۲) بر اساس تعداد حضور</div>
                  </button>

                  <button
                    type="button"
                    onClick={() => setTierForm({ ...tierForm, tier_type: 'points' })}
                    className={`p-2.5 rounded-xl border text-right transition-all ${
                      tierForm.tier_type === 'points'
                        ? 'bg-blue-50 border-blue-400 text-blue-950 ring-2 ring-blue-400/30 font-bold'
                        : 'bg-slate-50 border-slate-200 text-slate-600'
                    }`}
                  >
                    <div className="font-extrabold">⭐ امتیاز محور</div>
                    <div className="text-[10px] text-slate-500 mt-0.5">اولویت سوم (۳) بر اساس امتیاز</div>
                  </button>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                {tierForm.tier_type === 'points' ? (
                  <div>
                    <label className="block font-bold text-slate-700 mb-1">حداقل امتیاز مورد نیاز:</label>
                    <input
                      type="number"
                      min="0"
                      required
                      value={tierForm.min_points}
                      onChange={(e) => setTierForm({ ...tierForm, min_points: Number(e.target.value) })}
                      className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl font-mono text-left font-bold"
                    />
                  </div>
                ) : tierForm.tier_type === 'attendance' ? (
                  <div className="grid grid-cols-2 gap-2">
                    <div>
                      <label className="block font-bold text-slate-700 mb-1">تعداد حضور لازم:</label>
                      <input
                        type="number"
                        min="1"
                        required
                        value={tierForm.min_visits}
                        onChange={(e) => setTierForm({ ...tierForm, min_visits: Number(e.target.value) })}
                        className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl font-mono text-left font-bold"
                      />
                    </div>
                    <div>
                      <label className="block font-bold text-slate-700 mb-1">بازه زمانی:</label>
                      <select
                        value={tierForm.visit_period}
                        onChange={(e) => setTierForm({ ...tierForm, visit_period: e.target.value as 'week' | 'month' })}
                        className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl font-bold"
                      >
                        <option value="week">هفتگی (۷ روز)</option>
                        <option value="month">ماهانه (۳۰ روز)</option>
                      </select>
                    </div>
                  </div>
                ) : (
                  <div>
                    <label className="block font-bold text-slate-700 mb-1">هزینه اشتراک / حداقل خرید ({currencyLabel()}):</label>
                    <input
                      type="number"
                      min="0"
                      step="any"
                      required
                      value={toDisplay(tierForm.min_spend)}
                      onChange={(e) => setTierForm({ ...tierForm, min_spend: toBase(Number(e.target.value)) })}
                      className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl font-mono text-left font-bold"
                    />
                  </div>
                )}

                <div>
                  <label className="block font-bold text-slate-700 mb-1">{normalCafeMode ? 'درصد تخفیف باشگاه مشتریان (٪):' : 'درصد تخفیف ورودی بردگیم (٪):'}</label>
                  <input
                    type="number"
                    min="0"
                    max="100"
                    required
                    value={tierForm.discount_percent}
                    onChange={(e) => setTierForm({ ...tierForm, discount_percent: Number(e.target.value) })}
                    className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl font-mono text-left font-bold text-amber-900"
                  />
                </div>
              </div>

              <div>
                <label className="block font-bold text-slate-700 mb-1">توضیحات و شرایط ارتقا:</label>
                <textarea
                  rows={2}
                  placeholder="شرایط احراز سطح یا توضیحات کلی برای نمایش به پرسنل و مشتری"
                  value={tierForm.description}
                  onChange={(e) => setTierForm({ ...tierForm, description: e.target.value })}
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl text-xs"
                />
              </div>

              <div>
                <label className="block font-bold text-slate-700 mb-1">مزایا و امکانات سطح (Benefits):</label>
                <textarea
                  rows={2}
                  placeholder="مثلاً: ۱۰٪ تخفیف ورودی، یک نوشیدنی رایگان ماهانه، اولویت رزرو"
                  value={tierForm.benefits}
                  onChange={(e) => setTierForm({ ...tierForm, benefits: e.target.value })}
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl text-xs"
                />
              </div>

              <div className="grid grid-cols-2 gap-3 items-center p-3 bg-slate-50 border border-slate-200 rounded-xl">
                <div>
                  <label className="block font-bold text-slate-700 mb-1">اولویت نمایش (ترتیب):</label>
                  <input
                    type="number"
                    value={tierForm.display_order}
                    onChange={(e) => setTierForm({ ...tierForm, display_order: Number(e.target.value) })}
                    className="w-full px-3 py-1.5 bg-white border border-slate-200 rounded-xl font-mono text-left"
                  />
                </div>

                <div className="pt-4">
                  <label className="flex items-center gap-2 cursor-pointer font-bold text-slate-800">
                    <input
                      type="checkbox"
                      checked={tierForm.is_active}
                      onChange={(e) => setTierForm({ ...tierForm, is_active: e.target.checked })}
                      className="w-4 h-4 rounded text-amber-800"
                    />
                    <span>وضعیت فعال سطح</span>
                  </label>
                </div>
              </div>

              <div className="flex gap-2 pt-2 border-t border-slate-100">
                <button
                  type="button"
                  onClick={() => setTierModalOpen(false)}
                  className="flex-1 py-2 bg-slate-100 hover:bg-slate-200 text-slate-600 rounded-xl font-bold"
                >
                  انصراف
                </button>
                <button
                  type="submit"
                  disabled={savingTier}
                  className="flex-1 py-2 bg-amber-800 hover:bg-amber-900 text-white rounded-xl font-bold shadow-xs disabled:opacity-50"
                >
                  {savingTier ? 'در حال ثبت...' : 'ذخیره سطح عضویت'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </>
  );
}
