'use client';

import { Invoice } from '@/types';
import {
  toPersianDigits,
  formatPrice,
  formatNumber,
  formatDateTime,
  toJalaliDateString,
  toJalaliDisplay,
  currencyLabel,
} from '@/lib/utils';

export interface InvoicePrintModalsProps {
  showTablePrintModal: boolean;
  setShowTablePrintModal: (open: boolean) => void;
  showReceiptPrintModal: boolean;
  setShowReceiptPrintModal: (open: boolean) => void;
  viewInvoice: Invoice | null;
  setViewInvoice: (invoice: Invoice | null) => void;
  triggerBrowserPrint: () => void;
  handlePrintSingleInvoice: (invoice: Invoice) => void;
  handleExportSingleInvoiceExcel: (invoice: Invoice) => void;
  settings: any;
  user: any;
  normalCafeMode: boolean;
  startDate: string;
  endDate: string;
  filteredInvoices: Invoice[];
  validInvoices: Invoice[];
  voidedInvoicesCount: number;
  selectedInvoicesList: Invoice[];
  totalFilteredGameFees: number;
  totalFilteredOrdersFees: number;
  totalFilteredNonBoardgameCafeFees: number;
  totalFilteredDiscounts: number;
  totalFilteredNetRevenue: number;
  boardgameTeamShare: number;
  gameShareRate: number;
  cafeShareRate: number;
  getTableDisplayName: (table?: any) => string;
  getPaymentMethodDisplayName: (code?: string) => string;
  extractPlayersFromInvoice: (invoice: Invoice, defaultNonMemberRate?: number) => any[];
  groupDisplayInvoiceItems: (items: any[]) => any[];
}

/**
 * The three print/preview modals that used to live inline in the ~4.4k-line
 * invoices page. They are pure render code driven entirely by props, so the
 * page file stays focused on data loading and filtering.
 */
export default function InvoicePrintModals(props: InvoicePrintModalsProps) {
  const {
    showTablePrintModal,
    setShowTablePrintModal,
    showReceiptPrintModal,
    setShowReceiptPrintModal,
    viewInvoice,
    setViewInvoice,
    triggerBrowserPrint,
    handlePrintSingleInvoice,
    handleExportSingleInvoiceExcel,
    settings,
    user,
    normalCafeMode,
    startDate,
    endDate,
    filteredInvoices,
    validInvoices,
    voidedInvoicesCount,
    selectedInvoicesList,
    totalFilteredGameFees,
    totalFilteredOrdersFees,
    totalFilteredNonBoardgameCafeFees,
    totalFilteredDiscounts,
    totalFilteredNetRevenue,
    boardgameTeamShare,
    gameShareRate,
    cafeShareRate,
    getTableDisplayName,
    getPaymentMethodDisplayName,
    extractPlayersFromInvoice,
    groupDisplayInvoiceItems,
  } = props;

  return (
    <>
      {/* ========================================================================= */}
      {/* 1. TABLE REPORT PRINT MODAL (Requirement Section 2) */}
      {/* ========================================================================= */}
      {showTablePrintModal && (
        <div className="print-modal-root fixed inset-0 z-50 flex items-center justify-center p-2 sm:p-4 bg-slate-950/80 backdrop-blur-xs overflow-y-auto print:p-0 print:bg-transparent print:static">
          <style media="print">{`@page { size: A4 landscape; margin: 6mm 7mm; }`}</style>
          <div className="printable-modal-box bg-white rounded-3xl shadow-2xl max-w-5xl w-full p-6 sm:p-8 border border-slate-200 my-4 max-h-[92vh] overflow-y-auto print:max-w-none print:w-full print:p-0 print:border-none print:shadow-none print:m-0 print:overflow-visible">
            {/* Top Toolbar (Hidden during print) */}
            <div className="flex items-center justify-between pb-4 border-b border-slate-200 mb-6 print:hidden">
              <div className="flex items-center gap-2.5">
                <span className="text-2xl">📊</span>
                <div>
                  <h2 className="font-black text-lg text-slate-900">پیش‌نمایش چاپ جدولی صورت‌حساب‌ها</h2>
                  <p className="text-xs text-slate-500">
                    گزارش جامع {toPersianDigits(filteredInvoices.length)} فاکتور در بازه زمانی تعیین‌شده آماده چاپ رسمی
                  </p>
                </div>
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={triggerBrowserPrint}
                  className="py-2.5 px-5 bg-amber-800 hover:bg-amber-900 text-white rounded-xl text-xs font-bold shadow-md transition-all flex items-center gap-2"
                >
                  <span>🖨️</span> چاپ جدول فاکتورها (Print)
                </button>
                <button
                  type="button"
                  onClick={() => setShowTablePrintModal(false)}
                  className="py-2.5 px-4 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-xl text-xs font-bold"
                >
                  بستن
                </button>
              </div>
            </div>

            {/* Printable Report Document (Rendered for both preview & print) */}
            <div className="space-y-5 print:space-y-4 font-vazir text-slate-900" dir="rtl">
              {/* Header Box */}
              <div className="border-b-2 border-slate-900 pb-4 flex items-center justify-between">
                <div>
                  <h1 className="text-xl font-black text-slate-950">{normalCafeMode ? '☕' : '🎲'} {settings?.cafe_name || (normalCafeMode ? "کافه" : "کافه بردگیم")}</h1>
                  <h2 className="text-sm font-bold text-slate-700 mt-1">گزارش آماری و جدولی صورت‌حساب‌های فروش</h2>
                </div>
                <div className="text-left text-xs font-mono space-y-1">
                  <div>
                    بازه زمانی: <strong>{startDate ? toJalaliDateString(startDate) : 'ابتدا'}</strong> تا <strong>{endDate ? toJalaliDateString(endDate) : 'اکنون'}</strong>
                  </div>
                  <div className="text-[11px] text-slate-500">
                    تاریخ چاپ: {formatDateTime(new Date().toISOString())}
                  </div>
                </div>
              </div>

              {/* Summary KPIs Strip */}
              <div className="grid grid-cols-2 sm:grid-cols-5 gap-2.5 bg-slate-50 border border-slate-200 rounded-xl p-3 text-xs">
                <div>
                  <span className="text-slate-500 block text-[11px]">تعداد فاکتورهای معتبر:</span>
                  <strong className="text-sm font-mono text-slate-900">{toPersianDigits(validInvoices.length)} فاکتور</strong>
                  {voidedInvoicesCount > 0 && (
                    <span className="text-[10px] text-rose-600 block">({toPersianDigits(voidedInvoicesCount)} باطل‌شده)</span>
                  )}
                </div>
                {!normalCafeMode && (
                  <div>
                    <span className="text-slate-500 block text-[11px]">مجموع خدمات بردگیم:</span>
                    <strong className="text-sm font-mono text-slate-900">{formatPrice(totalFilteredGameFees)}</strong>
                  </div>
                )}
                <div>
                  <span className="text-slate-500 block text-[11px]">مجموع سفارشات کافه:</span>
                  <strong className="text-sm font-mono text-slate-900">{formatPrice(totalFilteredOrdersFees)}</strong>
                  {!normalCafeMode && totalFilteredNonBoardgameCafeFees > 0 && (
                    <span className="text-[10px] text-purple-700 block font-medium">({formatPrice(totalFilteredNonBoardgameCafeFees)} غیر بردگیم)</span>
                  )}
                </div>
                {!normalCafeMode && (
                  <div>
                    <span className="text-amber-900 block text-[11px] font-bold">سهم بردگیم ({toPersianDigits(Math.round(gameShareRate * 100))}٪ بازی + {toPersianDigits(Math.round(cafeShareRate * 100))}٪ کافه):</span>
                    <strong className="text-sm font-mono text-amber-950 font-black">{formatPrice(boardgameTeamShare)}</strong>
                  </div>
                )}
                <div>
                  <span className="text-slate-500 block text-[11px]">مجموع درآمد خالص:</span>
                  <strong className="text-base font-black font-mono text-emerald-800">{formatPrice(totalFilteredNetRevenue)}</strong>
                </div>
              </div>

              {/* Main Invoices Table (Guaranteed 100% Page Fit with Fixed Column Proportions) */}
              <div className="table-report-print-wrapper border border-slate-300 rounded-xl overflow-x-auto print:overflow-visible print:border-black print:rounded-none">
                <table className="invoices-report-table w-full text-right text-[11px] print:text-[7.5pt] border-collapse" style={{ tableLayout: 'fixed', width: '100%' }}>
                  <colgroup>
                    <col style={{ width: '3%' }} />
                    <col style={{ width: '14.5%' }} />
                    <col style={{ width: '10.5%' }} />
                    <col style={{ width: '7.5%' }} />
                    <col style={{ width: '11.5%' }} />
                    <col style={{ width: '10%' }} />
                    <col style={{ width: '10%' }} />
                    <col style={{ width: '8%' }} />
                    <col style={{ width: '11%' }} />
                    <col style={{ width: '8%' }} />
                    <col style={{ width: '6%' }} />
                  </colgroup>
                  <thead className="bg-slate-100 border-b-2 border-slate-400 print:border-black text-slate-800 print:text-black font-extrabold text-[11px] print:text-[7.5pt]">
                    <tr>
                      <th className="p-1.5 print:p-1 text-center font-extrabold border-l border-slate-200 print:border-black">#</th>
                      <th className="p-1.5 print:p-1 text-center font-extrabold border-l border-slate-200 print:border-black">شماره فاکتور</th>
                      <th className="p-1.5 print:p-1 text-center font-extrabold border-l border-slate-200 print:border-black">تاریخ و ساعت</th>
                      <th className="p-1.5 print:p-1 text-center font-extrabold border-l border-slate-200 print:border-black">میز</th>
                      <th className="p-1.5 print:p-1 text-right font-extrabold border-l border-slate-200 print:border-black">طرف حساب / مشتری</th>
                      {!normalCafeMode && <th className="p-1.5 print:p-1 text-left font-extrabold border-l border-slate-200 print:border-black">هزینه بازی ({currencyLabel()})</th>}
                      <th className="p-1.5 print:p-1 text-left font-extrabold border-l border-slate-200 print:border-black">سفارشات ({currencyLabel()})</th>
                      <th className="p-1.5 print:p-1 text-left font-extrabold border-l border-slate-200 print:border-black">تخفیف ({currencyLabel()})</th>
                      <th className="p-1.5 print:p-1 text-left font-extrabold border-l border-slate-200 print:border-black">مبلغ نهایی ({currencyLabel()})</th>
                      <th className="p-1.5 print:p-1 text-center font-extrabold border-l border-slate-200 print:border-black">پرداخت</th>
                      <th className="p-1.5 print:p-1 text-center font-extrabold">وضعیت</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-200 print:divide-black">
                    {filteredInvoices.map((inv, idx) => {
                      const isVoid = inv.is_voided || inv.status === 'VOID' || inv.status === 'CANCELLED';
                      return (
                        <tr
                          key={inv.id}
                          className={`table-row-avoid-break print:break-inside-avoid ${isVoid ? 'bg-rose-50/40 text-slate-400 print:text-black' : idx % 2 === 1 ? 'bg-slate-50/50' : 'bg-white'}`}
                          style={{ pageBreakInside: 'avoid', breakInside: 'avoid' }}
                        >
                          <td className="p-1.5 print:p-1 text-center font-mono text-[10px] print:text-[7.5pt] border-l border-slate-200 print:border-black">{toPersianDigits(idx + 1)}</td>
                          <td className="print-wrap p-1.5 print:p-1 text-center font-mono font-bold text-slate-900 print:text-black border-l border-slate-200 print:border-black break-all">
                            <span className={isVoid ? 'line-through text-slate-400 print:text-black' : ''}>{inv.invoice_number}</span>
                          </td>
                          <td className="print-wrap p-1.5 print:p-1 text-center font-mono text-[10px] print:text-[6.8pt] border-l border-slate-200 print:border-black">{formatDateTime(inv.created_at)}</td>
                          <td className="p-1.5 print:p-1 text-center font-bold border-l border-slate-200 print:border-black">
                            {getTableDisplayName(inv.table)}
                            {inv.is_non_boardgame && !normalCafeMode && (
                              <span className="mr-1 text-[9px] print:text-[6.5pt] px-1 py-0.5 rounded bg-purple-100 text-purple-800 font-bold print:border print:border-black print:bg-transparent print:text-black inline-block">
                                غیر بردگیم
                              </span>
                            )}
                          </td>
                          <td className="p-1.5 print:p-1 text-right font-medium border-l border-slate-200 print:border-black">{inv.customer ? inv.customer.name : 'مشتری مهمان'}</td>
                          {!normalCafeMode && <td className="print-num p-1.5 print:p-1 font-mono text-left border-l border-slate-200 print:border-black">{formatNumber(inv.game_service_fee || 0)}</td>}
                          <td className="print-num p-1.5 print:p-1 font-mono text-left border-l border-slate-200 print:border-black">{formatNumber(inv.orders_fee || 0)}</td>
                          <td className="print-num p-1.5 print:p-1 font-mono text-left text-emerald-800 print:text-black border-l border-slate-200 print:border-black">
                            {inv.discount_amount > 0 ? `-${formatNumber(inv.discount_amount)}` : '۰'}
                          </td>
                          <td className="print-num p-1.5 print:p-1 font-mono font-black text-slate-950 print:text-black border-l border-slate-200 print:border-black">
                            <span className={isVoid ? 'line-through text-slate-400 print:text-black' : ''}>{formatNumber(inv.final_amount || 0)}</span>
                          </td>
                          <td className="p-1.5 print:p-1 text-center font-medium border-l border-slate-200 print:border-black">
                            {getPaymentMethodDisplayName(inv.payment_method)}
                          </td>
                          <td className="p-1.5 print:p-1 text-center">
                            {isVoid ? (
                              <span className="px-1 py-0.5 rounded text-[10px] print:text-[7pt] font-bold bg-rose-100 text-rose-800 print:border print:border-black print:bg-transparent print:text-black">باطل</span>
                            ) : inv.status === 'PAID' || inv.payment_status === 'paid' ? (
                              <span className="px-1 py-0.5 rounded text-[10px] print:text-[7pt] font-bold bg-emerald-100 text-emerald-800 print:border print:border-black print:bg-transparent print:text-black">تسویه</span>
                            ) : (
                              <span className="px-1 py-0.5 rounded text-[10px] print:text-[7pt] font-bold bg-amber-100 text-amber-800 print:border print:border-black print:bg-transparent print:text-black">{inv.status}</span>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                  {/* Totals Summary Footer */}
                  <tfoot
                    className="bg-slate-100 border-t-2 border-slate-400 print:border-black font-extrabold text-slate-900 print:text-black text-[11px] print:text-[7.5pt]"
                    style={{ pageBreakInside: 'avoid', breakInside: 'avoid' }}
                  >
                    <tr>
                      <td colSpan={5} className="p-2 print:p-1 text-right font-black border-l border-slate-300 print:border-black">
                        جمع کل فاکتورهای معتبر ({toPersianDigits(validInvoices.length)} فاکتور):
                      </td>
                      <td className="print-num p-2 print:p-1 font-mono text-left border-l border-slate-300 print:border-black">{formatNumber(totalFilteredGameFees || 0)}</td>
                      <td className="print-num p-2 print:p-1 font-mono text-left border-l border-slate-300 print:border-black">{formatNumber(totalFilteredOrdersFees || 0)}</td>
                      <td className="print-num p-2 print:p-1 font-mono text-left text-emerald-800 print:text-black border-l border-slate-300 print:border-black">-{formatNumber(totalFilteredDiscounts || 0)}</td>
                      <td className="print-num p-2 print:p-1 font-mono font-black text-xs print:text-[7.2pt] text-emerald-950 print:text-black text-left border-l border-slate-300 print:border-black">
                        {formatNumber(totalFilteredNetRevenue || 0)}
                      </td>
                      <td colSpan={2} className="p-2 print:p-1 text-center text-slate-500 print:text-black font-medium">
                        {currencyLabel()}
                      </td>
                    </tr>
                  </tfoot>
                </table>
              </div>
              {/* Signatures Footer */}
              <div className="pt-6 flex justify-between items-end text-xs border-t border-slate-200 mt-6">
                <div>
                  <div className="font-bold text-slate-800">مسئول گزارش‌گیری / صندوق‌دار:</div>
                  <div className="text-slate-500 mt-1">{user?.full_name || user?.username || 'مدیر سیستم'}</div>
                </div>
                <div className="text-left">
                  <div className="font-bold text-slate-800">امضا و تایید مدیریت کافه:</div>
                  <div className="h-10 border-b border-dashed border-slate-300 w-44 mt-2"></div>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* ========================================================================= */}
      {/* 2. RECEIPT SLIPS PRINT PREVIEW MODAL (Standard 80mm / 58mm POS Paper)     */}
      {/* ========================================================================= */}
      {showReceiptPrintModal && (
        <div className="print-modal-root fixed inset-0 z-50 flex items-center justify-center p-3 sm:p-4 bg-slate-900/60 backdrop-blur-xs animate-fadeIn print:p-0 print:bg-transparent print:static">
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
          <div className="printable-modal-box bg-white rounded-2xl shadow-2xl max-w-xl sm:max-w-2xl w-full max-h-[90vh] flex flex-col border border-slate-200 overflow-hidden print:max-w-none print:w-full print:border-none print:shadow-none print:m-0 print:overflow-visible">
            
            {/* Sticky Header: ALWAYS visible regardless of scroll */}
            <div className="p-3.5 sm:p-4 border-b border-slate-200 bg-white z-20 flex items-center justify-between shrink-0 print:hidden shadow-2xs">
              <div className="flex items-center gap-2">
                <span className="text-xl">🖨️</span>
                <div>
                  <h2 className="font-extrabold text-sm sm:text-base text-slate-900 flex items-center gap-2">
                    <span>پیش‌نمایش چاپ فیش حرارتی (POS)</span>
                    <span className="text-[11px] font-bold px-2 py-0.5 rounded-full bg-amber-100 text-amber-900 border border-amber-200">
                      {toPersianDigits(selectedInvoicesList.length)} فیش آماده چاپ
                    </span>
                  </h2>
                  <p className="text-[11px] text-slate-500 mt-0.5 hidden sm:block">
                    قالب استاندارد کاغذ رول حرارتی (۸۰ میلی‌متری / ۵۸ میلی‌متری) ویژه چاپگرهای فیش‌زن و POS
                  </p>
                </div>
              </div>
              
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={triggerBrowserPrint}
                  className="py-2 px-3 sm:px-4 bg-amber-800 hover:bg-amber-900 text-white rounded-xl text-xs font-bold shadow-xs flex items-center gap-1.5 transition-all"
                >
                  <span>🖨️</span>
                  <span>چاپ در فیش‌پرینتر (POS)</span>
                </button>
                <button
                  type="button"
                  onClick={() => setShowReceiptPrintModal(false)}
                  className="py-2 px-3 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-xl text-xs font-bold transition-all"
                  title="بستن پنجره"
                >
                  ✕ بستن
                </button>
              </div>
            </div>

            {/* Scrollable Receipts Container (Standard 80mm POS Slip Preview & Print) */}
            <div id="receipts-print-container" className="flex-1 overflow-y-auto p-3 sm:p-5 space-y-4 bg-slate-100/70 print:bg-white print:p-0 print:space-y-0 print:overflow-visible" dir="rtl">
              {selectedInvoicesList.map((inv, idx) => {
                const isVoidSlip = inv.is_voided || inv.status === 'VOID' || inv.status === 'CANCELLED';
                return (
                <div
                  key={inv.id}
                  className={`print-receipt-item max-w-[310px] mx-auto p-3.5 bg-white border border-slate-300 rounded-xl shadow-xs text-[11px] font-vazir relative print:shadow-none print:border-black print:rounded-none ${
                    idx < selectedInvoicesList.length - 1 ? 'break-after-page print:break-after-page mb-4 print:mb-0' : ''
                  }`}
                  style={{
                    pageBreakAfter: idx < selectedInvoicesList.length - 1 ? 'always' : 'auto',
                    breakAfter: idx < selectedInvoicesList.length - 1 ? 'page' : 'auto',
                    pageBreakInside: 'avoid',
                    breakInside: 'avoid'
                  }}
                >
                  {/* POS Slip Header */}
                  <div className="text-center border-b-2 border-slate-900 print:border-black pb-2 mb-2">
                    {selectedInvoicesList.length > 1 && (
                      <div className="text-[9px] font-mono font-bold text-slate-500 print:text-black mb-0.5">
                        فیش {toPersianDigits(idx + 1)} از {toPersianDigits(selectedInvoicesList.length)}
                      </div>
                    )}
                    <h3 className="text-sm sm:text-base font-black text-slate-900 print:text-black">{settings?.cafe_name || (normalCafeMode ? 'کافه' : 'کافه بردگیم')}</h3>
                    <p className="text-[10px] font-bold text-slate-600 print:text-black">فیش تسویه حساب مشتری</p>
                    <div className="mt-1.5 pt-1.5 border-t border-dashed border-slate-400 print:border-black text-[10px] text-slate-800 print:text-black space-y-0.5 text-right">
                      <div className="flex justify-between items-center">
                        <span>فاکتور: <strong className="font-mono">{inv.invoice_number}</strong></span>
                        <span>میز: <strong>{getTableDisplayName(inv.table)}</strong></span>
                      </div>
                      <div className="flex justify-between items-center">
                        <span>تاریخ: <strong className="font-mono">{toJalaliDisplay(inv.created_at, true)}</strong></span>
                        <span>پرداخت: <strong>{getPaymentMethodDisplayName(inv.payment_method)}</strong></span>
                      </div>
                      <div className="flex justify-between items-center">
                        <span>مشتری: <strong>{inv.customer ? inv.customer.name : 'مهمان'}</strong></span>
                        {inv.customer?.phone && (
                          <span className="font-mono">{toPersianDigits(inv.customer.phone)}</span>
                        )}
                      </div>
                    </div>
                  </div>

                  {/* Voided Status Banner if Voided */}
                  {isVoidSlip && (
                    <div className="mb-2 p-1.5 rounded border-2 border-rose-700 print:border-black bg-rose-50 print:bg-transparent text-rose-900 print:text-black text-[10px] font-bold text-center">
                      <div>🚫 فاکتور باطل شده (فاقد اعتبار)</div>
                      {inv.void_reason && <div className="font-normal mt-0.5">علت: {inv.void_reason}</div>}
                    </div>
                  )}

                  {/* Compact 4-Column POS Items Table (Fits 80mm / 58mm Roll) */}
                  <table className="pos-receipt-table w-full text-right text-[10px] mb-2 border-collapse border border-slate-400 print:border-black" style={{ tableLayout: 'fixed', width: '100%' }}>
                    <colgroup>
                      <col style={{ width: '36%' }} />
                      <col style={{ width: '14%' }} />
                      <col style={{ width: '24%' }} />
                      <col style={{ width: '26%' }} />
                    </colgroup>
                    <thead>
                      <tr className="bg-slate-100 border-b border-slate-400 print:border-black text-slate-900 print:text-black font-extrabold">
                        <th className="p-1 border-l border-slate-300 print:border-black">شرح کالا/خدمات</th>
                        <th className="p-1 border-l border-slate-300 print:border-black text-center">تعداد</th>
                        <th className="p-1 border-l border-slate-300 print:border-black text-left">فی</th>
                        <th className="p-1 text-left">جمع ({currencyLabel()})</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-200 print:divide-black">
                      {inv.items && inv.items.length > 0 ? (() => {
                        const gsItems = inv.items.filter((it) => it.item_type === 'game_service');
                        const prodItems = groupDisplayInvoiceItems(inv.items.filter((it) => it.item_type !== 'game_service'));
                        const invPlayers = extractPlayersFromInvoice(inv, settings?.non_member_hourly_rate || 80000);
                        const totalGsFee = gsItems.reduce((acc, it) => acc + Number(it.total_price || 0), 0);
                        const playerCount = invPlayers.length > 0 ? invPlayers.length : gsItems.length;
                        const avgGsUnit = playerCount > 0 ? Math.round(totalGsFee / playerCount) : totalGsFee;

                        return (
                          <>
                            {gsItems.length > 0 && (
                              <>
                                <tr>
                                  <td className="p-1 border-l border-slate-300 print:border-black break-words">
                                    <div className="font-extrabold">ورودی بردگیم</div>
                                  </td>
                                  <td className="p-1 border-l border-slate-300 print:border-black text-center font-mono">
                                    {toPersianDigits(playerCount)} نفر
                                  </td>
                                  <td className="print-num p-1 border-l border-slate-300 print:border-black text-left font-mono">
                                    {formatNumber(avgGsUnit || 0)}
                                  </td>
                                  <td className="print-num p-1 text-left font-mono font-bold">
                                    {formatNumber(totalGsFee || 0)}
                                  </td>
                                </tr>
                                {invPlayers.length >= 1 && invPlayers.length <= 5 && (
                                  <tr className="players-subrow bg-slate-50/70 print:bg-transparent">
                                    <td colSpan={4} className="p-1 border-t border-dashed border-slate-300 print:border-black">
                                      <table className="w-full text-[8.5px] print:text-[6.8pt]" style={{ tableLayout: 'fixed', width: '100%' }}>
                                        <colgroup>
                                          <col style={{ width: '48%' }} />
                                          <col style={{ width: '22%' }} />
                                          <col style={{ width: '30%' }} />
                                        </colgroup>
                                        <thead>
                                          <tr className="text-slate-600 print:text-black border-b border-slate-200 print:border-black/40">
                                            <th className="py-0.5 text-right font-bold border-0">بازیکن</th>
                                            <th className="py-0.5 text-center font-bold border-0">مدت</th>
                                            <th className="py-0.5 text-left font-bold border-0">مبلغ ({currencyLabel()})</th>
                                          </tr>
                                        </thead>
                                        <tbody>
                                          {invPlayers.map((pl, pIdx) => (
                                            <tr key={pIdx} className="border-t border-slate-100 print:border-black/20">
                                              <td className="py-0.5 border-0 break-words">
                                                {pl.name || `بازیکن ${toPersianDigits(pIdx + 1)}`}{' '}
                                                <span className="text-[7.5px]">({pl.membershipStatus === 'member' ? 'عضو' : 'غیرعضو'})</span>
                                              </td>
                                              <td className="py-0.5 text-center font-mono border-0">
                                                {toPersianDigits(pl.duration)} {pl.durationUnit === 'hours' ? 'س' : 'د'}
                                              </td>
                                              <td className="print-num py-0.5 text-left font-mono font-bold border-0">
                                                {formatNumber(pl.finalAmount || 0)}
                                              </td>
                                            </tr>
                                          ))}
                                        </tbody>
                                      </table>
                                    </td>
                                  </tr>
                                )}
                              </>
                            )}
                            {prodItems.map((it, itemIdx) => {
                              const unitP = it.unit_price || (it.quantity ? Math.round((it.total_price || 0) / it.quantity) : it.total_price);
                              return (
                                <tr key={it.key || it.id || `prod-${itemIdx}`}>
                                  <td className="p-1 border-l border-slate-300 print:border-black break-words">
                                    <div>{it.title}</div>
                                    {it.notes && (
                                      <div className="text-[8.5px] text-slate-500 print:text-black">{it.notes}</div>
                                    )}
                                  </td>
                                  <td className="p-1 border-l border-slate-300 print:border-black text-center font-mono whitespace-nowrap">
                                    {toPersianDigits(it.quantity)} عدد
                                  </td>
                                  <td className="p-1 border-l border-slate-300 print:border-black text-left font-mono whitespace-nowrap">
                                    {formatNumber(unitP || 0)}
                                  </td>
                                  <td className="p-1 text-left font-mono font-bold whitespace-nowrap">
                                    {formatNumber(it.total_price || 0)}
                                  </td>
                                </tr>
                              );
                            })}
                          </>
                        );
                      })() : (
                        <tr>
                          <td className="p-1 border-l border-slate-300 print:border-black">خدمات بازی بردگیم</td>
                          <td className="p-1 border-l border-slate-300 print:border-black text-center font-mono">۱</td>
                          <td className="p-1 border-l border-slate-300 print:border-black text-left font-mono">{formatNumber(inv.game_service_fee || 0)}</td>
                          <td className="p-1 text-left font-mono font-bold">{formatNumber(inv.game_service_fee || 0)}</td>
                        </tr>
                      )}
                    </tbody>
                  </table>

                  {/* Totals Summary */}
                  <div className="border-t-2 border-slate-800 print:border-black pt-1.5 space-y-1 text-[11px]">
                    <div className="flex justify-between text-slate-600 print:text-black">
                      <span>جمع خدمات بازی:</span>
                      <span className="font-mono">{formatPrice(inv.game_service_fee || 0)}</span>
                    </div>
                    <div className="flex justify-between text-slate-600 print:text-black">
                      <span>جمع سفارشات بوفه:</span>
                      <span className="font-mono">{formatPrice(inv.orders_fee || 0)}</span>
                    </div>
                    {inv.discount_amount > 0 && (
                      <div className="flex justify-between text-emerald-800 print:text-black font-bold">
                        <span>تخفیف اعمال‌شده:</span>
                        <span className="font-mono">- {formatPrice(inv.discount_amount)}</span>
                      </div>
                    )}
                    {inv.tax_enabled && inv.tax_amount > 0 ? (
                      <div className="flex justify-between text-amber-800 print:text-black font-medium">
                        <span>{inv.tax_label || "مالیات ارزش افزوده"} ({toPersianDigits(inv.tax_rate)}٪):</span>
                        <span className="font-mono">+{formatPrice(inv.tax_amount)}</span>
                      </div>
                    ) : (
                      <div className="flex justify-between text-slate-400 print:text-black text-[10px]">
                        <span>وضعیت مالیات:</span>
                        <span>بدون مالیات</span>
                      </div>
                    )}
                    <div className="flex justify-between items-center text-xs sm:text-sm font-black text-slate-900 print:text-black pt-1 border-t border-slate-200 print:border-black">
                      <span>مبلغ قابل پرداخت نهایی:</span>
                      <span className="font-mono text-sm sm:text-base font-black">{formatPrice(inv.final_amount)}</span>
                    </div>
                    {(inv.points_earned || 0) > 0 && (
                      <div className="flex justify-between items-center text-[10px] text-amber-800 print:text-black font-bold pt-0.5">
                        <span>امتیاز وفاداری کسب‌شده:</span>
                        <span className="font-mono">⭐ {toPersianDigits(inv.points_earned)} امتیاز</span>
                      </div>
                    )}
                  </div>


                  <div className="text-center text-[10px] text-slate-400 print:text-black mt-3 border-t border-dashed border-slate-200 print:border-black pt-1.5">
                    از همراهی و انتخاب شما سپاسگزاریم • {settings?.cafe_name || (normalCafeMode ? 'کافه' : 'کافه بردگیم')}
                  </div>
                </div>
                );
              })}
            </div>

            {/* Sticky Bottom Actions Bar */}
            <div className="p-3 border-t border-slate-200 bg-slate-50 flex items-center justify-between text-xs print:hidden shrink-0">
              <span className="text-[11px] text-slate-500 font-medium hidden sm:inline">
                پیش‌نمایش بهینه جهت چاپ رول و کاغذ فاکتور
              </span>
              <div className="flex items-center gap-2 w-full sm:w-auto justify-end">
                <button
                  type="button"
                  onClick={() => setShowReceiptPrintModal(false)}
                  className="py-1.5 px-4 bg-white border border-slate-200 hover:bg-slate-100 text-slate-700 rounded-xl text-xs font-bold transition-all"
                >
                  بستن
                </button>
                <button
                  type="button"
                  onClick={triggerBrowserPrint}
                  className="py-1.5 px-5 bg-amber-800 hover:bg-amber-900 text-white rounded-xl text-xs font-bold shadow-xs flex items-center gap-1.5 transition-all"
                >
                  <span>🖨️</span> چاپ همه رسیدها
                </button>
              </div>
            </div>

          </div>
        </div>
      )}

      {/* Single Detail Modal */}
      {viewInvoice && (
        <div className="print-modal-root fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-fadeIn print:p-0 print:bg-transparent print:static">
          <style media="print">{`@page { size: 80mm auto; margin: 1.5mm 2mm; } html, body { width: 80mm !important; max-width: 100% !important; margin: 0 auto !important; padding: 0 !important; }`}</style>
          <div className="printable-modal-box printable-receipt-card bg-white rounded-2xl shadow-2xl max-w-lg w-full p-6 border border-slate-100 max-h-[90vh] overflow-y-auto text-xs space-y-4 print:max-w-none print:w-full print:border-black print:shadow-none">
            <div className="flex items-center justify-between pb-3 border-b border-slate-100">
              <div className="flex items-center gap-2">
                <span className="text-2xl">🧾</span>
                <div>
                  <h2 className="font-black text-base text-slate-900">
                    فاکتور شماره {viewInvoice.invoice_number}
                  </h2>
                  <p className="text-slate-500 font-mono text-[11px]">{formatDateTime(viewInvoice.created_at)}</p>
                </div>
              </div>
              <button onClick={() => setViewInvoice(null)} className="p-1.5 text-slate-400 hover:text-slate-700 rounded-lg">
                ✕
              </button>
            </div>

            {(viewInvoice.is_voided || viewInvoice.status === 'VOID' || viewInvoice.status === 'CANCELLED') && (
              <div className="p-3 bg-rose-50 border border-rose-200 rounded-xl text-rose-900 space-y-1">
                <div className="font-extrabold flex items-center gap-1">
                  <span>🚫</span> این فاکتور ابطال یا لغو گردیده است:
                </div>
                <div>دلیل: {viewInvoice.void_reason || '—'}</div>
                <div className="text-[10px] text-rose-700 font-mono">تاریخ ابطال: {formatDateTime(viewInvoice.voided_at || '')}</div>
              </div>
            )}

            {/* Items */}
            <div className="space-y-2">
              <div className="font-extrabold text-slate-800">اقلام و خدمات فاکتور:</div>
              <div className="divide-y divide-slate-100 border border-slate-200 rounded-xl overflow-hidden bg-slate-50/50">
                {viewInvoice.items?.map((item) => (
                  <div key={item.id} className="p-2.5 flex justify-between items-center text-[11px]">
                    <div>
                      <span className="font-bold text-slate-900">{item.title}</span>
                      {item.actual_minutes !== undefined && item.actual_minutes !== null && (
                        <span className="text-slate-500 mr-1.5">
                          ({toPersianDigits(item.actual_minutes)} دقیقه حضور ← {toPersianDigits(item.billable_minutes || 0)} دقیقه مشمول)
                        </span>
                      )}
                    </div>
                    <div className="text-left font-mono font-bold text-slate-800">
                      {formatPrice(item.total_price)}
                    </div>
                  </div>
                ))}
              </div>
            </div>

            {/* Calculations Summary */}
            <div className="space-y-2 bg-slate-50 p-3 rounded-xl border border-slate-200 text-[11px]">
              <div className="flex justify-between text-slate-600">
                <span>جمع هزینه خدمات بازی:</span>
                <span className="font-mono">{formatPrice(viewInvoice.game_service_fee || 0)}</span>
              </div>
              <div className="flex justify-between text-slate-600">
                <span>جمع سفارشات کافه:</span>
                <span className="font-mono">{formatPrice(viewInvoice.orders_fee || 0)}</span>
              </div>
              {viewInvoice.discount_amount > 0 && (
                <div className="flex justify-between text-emerald-700 font-bold">
                  <span>تخفیف اعمال‌شده:</span>
                  <span className="font-mono">- {formatPrice(viewInvoice.discount_amount)}</span>
                </div>
              )}
              <div className="flex justify-between text-slate-700 font-bold pt-1 border-t border-slate-200">
                <span>جمع جزء (مبنای مشمول مالیات):</span>
                <span className="font-mono">{formatPrice(viewInvoice.taxable_base || Math.max(0, (viewInvoice.subtotal || 0) - (viewInvoice.discount_amount || 0)))}</span>
              </div>
              {viewInvoice.tax_enabled && viewInvoice.tax_amount > 0 ? (
                <div className="flex justify-between text-amber-800 font-bold">
                  <span>{viewInvoice.tax_label || "مالیات ارزش افزوده"} ({toPersianDigits(viewInvoice.tax_rate)}٪):</span>
                  <span className="font-mono">+{formatPrice(viewInvoice.tax_amount)}</span>
                </div>
              ) : (
                <div className="flex justify-between text-slate-400 text-[10px]">
                  <span>وضعیت مالیات:</span>
                  <span>بدون مالیات (غیرفعال)</span>
                </div>
              )}
              <div className="flex justify-between text-slate-900 font-black text-sm pt-2 border-t border-slate-200">
                <span>مبلغ نهایی پرداختی:</span>
                <span className="font-mono text-rose-700">{formatPrice(viewInvoice.final_amount)}</span>
              </div>
            </div>

            {viewInvoice.notes && (
              <div className="p-2.5 bg-slate-50 rounded-xl text-slate-600 text-[11px] print:hidden">
                <strong>یادداشت:</strong> {viewInvoice.notes}
              </div>
            )}

            <div className="pt-2 flex justify-between items-center border-t border-slate-100 print:hidden">
              <button
                type="button"
                onClick={() => {
                  const target = viewInvoice;
                  setViewInvoice(null);
                  handlePrintSingleInvoice(target);
                }}
                className="py-2 px-4 bg-amber-800 hover:bg-amber-900 text-white rounded-xl font-bold text-xs flex items-center gap-1.5 shadow-2xs"
              >
                <span>🖨️</span> چاپ / ذخیره فایل PDF
              </button>
              <button
                type="button"
                onClick={() => handleExportSingleInvoiceExcel(viewInvoice)}
                className="py-2 px-4 bg-emerald-700 hover:bg-emerald-800 text-white rounded-xl font-bold text-xs flex items-center gap-1.5 shadow-2xs"
                title="دانلود فایل اکسل این فاکتور شامل tblInvoices و tblItems"
              >
                <span>📥</span> خروجی اکسل
              </button>
              <button
                type="button"
                onClick={() => setViewInvoice(null)}
                className="py-2 px-5 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-xl font-bold text-xs"
              >
                بستن
              </button>
            </div>
          </div>
        </div>
      )}

    </>
  );
}
