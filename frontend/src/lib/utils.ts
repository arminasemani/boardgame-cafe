export function toPersianDigits(n: number | string): string {
  if (n === null || n === undefined) return '';
  const str = String(n);
  const persianDigits = ['۰', '۱', '۲', '۳', '۴', '۵', '۶', '۷', '۸', '۹'];
  return str.replace(/[0-9]/g, (w) => persianDigits[+w]);
}

export function formatPrice(price: number): string {
  if (price === undefined || price === null) return '۰ تومان';
  const formatted = Math.round(price).toLocaleString('fa-IR');
  return `${formatted} تومان`;
}

export function formatDurationPersian(minutes: number): string {
  if (!minutes && minutes !== 0) return '';
  const totalMin = Math.round(minutes);
  const hours = Math.floor(totalMin / 60);
  const mins = totalMin % 60;
  if (hours > 0 && mins > 0) {
    return `${toPersianDigits(hours)} ساعت و ${toPersianDigits(mins)} دقیقه`;
  } else if (hours > 0) {
    return `${toPersianDigits(hours)} ساعت`;
  } else {
    return `${toPersianDigits(mins)} دقیقه`;
  }
}

/**
 * Safely parses any date/datetime ISO string.
 * If timezone is omitted, treats it as UTC (standard for backend API timestamps).
 */
export function parseDate(isoString: string): Date {
  let iso = isoString.trim();
  if (!iso.endsWith('Z') && !/[+-]\d{2}:?\d{2}$/.test(iso)) {
    iso += 'Z';
  }
  return new Date(iso);
}

export function formatTime(isoString: string): string {
  if (!isoString) return '';
  try {
    const d = parseDate(isoString);
    if (isNaN(d.getTime())) return isoString;
    return d.toLocaleTimeString('fa-IR', { hour: '2-digit', minute: '2-digit' });
  } catch {
    return isoString;
  }
}

export function formatDateShamsi(isoString: string): string {
  if (!isoString) return '';
  try {
    const d = parseDate(isoString);
    if (isNaN(d.getTime())) return isoString;
    return d.toLocaleDateString('fa-IR', { year: 'numeric', month: '2-digit', day: '2-digit' });
  } catch {
    return isoString;
  }
}

export function formatDateTime(isoString: string): string {
  if (!isoString) return '';
  try {
    const d = parseDate(isoString);
    if (isNaN(d.getTime())) return isoString;
    const dateStr = d.toLocaleDateString('fa-IR', { year: 'numeric', month: '2-digit', day: '2-digit' });
    const timeStr = d.toLocaleTimeString('fa-IR', { hour: '2-digit', minute: '2-digit' });
    return `${dateStr} - ${timeStr}`;
  } catch {
    return isoString;
  }
}

export function formatDate(isoString: string): string {
  if (!isoString) return '';
  try {
    const d = parseDate(isoString);
    if (isNaN(d.getTime())) return isoString;
    return d.toLocaleDateString('fa-IR', { year: 'numeric', month: '2-digit', day: '2-digit' });
  } catch {
    return isoString;
  }
}

/**
 * Converts an ISO datetime string into local YYYY-MM-DDTHH:mm format
 * for HTML5 <input type="datetime-local"> without timezone shifts.
 */
export function toDatetimeLocalString(isoString?: string | null): string {
  if (!isoString) return '';
  try {
    const d = parseDate(isoString);
    if (isNaN(d.getTime())) return '';
    const pad = (n: number) => String(n).padStart(2, '0');
    const YYYY = d.getFullYear();
    const MM = pad(d.getMonth() + 1);
    const DD = pad(d.getDate());
    const hh = pad(d.getHours());
    const mm = pad(d.getMinutes());
    return `${YYYY}-${MM}-${DD}T${hh}:${mm}`;
  } catch {
    return '';
  }
}

/**
 * Converts a local datetime-local value (YYYY-MM-DDTHH:mm) back into UTC ISO string for backend
 */
export function fromDatetimeLocalString(localValue?: string | null): string | null {
  if (!localValue) return null;
  try {
    const d = new Date(localValue);
    if (isNaN(d.getTime())) return null;
    return d.toISOString();
  } catch {
    return null;
  }
}

export const tableStatusLabels: Record<string, { label: string; bg: string; text: string; dot: string }> = {
  Available: { label: 'خالی و آماده', bg: 'bg-emerald-50 border-emerald-200', text: 'text-emerald-700', dot: 'bg-emerald-500' },
  Occupied: { label: 'در حال بازی', bg: 'bg-rose-50 border-rose-200', text: 'text-rose-700', dot: 'bg-rose-500' },
  'Non-boardgame': { label: 'غیر بردگیم', bg: 'bg-purple-50 border-purple-200', text: 'text-purple-700', dot: 'bg-purple-500' },
  'غیر بردگیم': { label: 'غیر بردگیم', bg: 'bg-purple-50 border-purple-200', text: 'text-purple-700', dot: 'bg-purple-500' },
  Reserved: { label: 'رزرو شده', bg: 'bg-amber-50 border-amber-200', text: 'text-amber-700', dot: 'bg-amber-500' },
  Cleaning: { label: 'در حال نظافت', bg: 'bg-sky-50 border-sky-200', text: 'text-sky-700', dot: 'bg-sky-500' },
  'Out of service': { label: 'خارج از سرویس', bg: 'bg-slate-100 border-slate-300', text: 'text-slate-600', dot: 'bg-slate-400' },
};

export const boardgameStatusLabels: Record<string, { label: string; color: string }> = {
  Available: { label: 'موجود در قفسه', color: 'bg-emerald-100 text-emerald-800' },
  'In Use': { label: 'روی میز (در حال بازی)', color: 'bg-rose-100 text-rose-800' },
  Reserved: { label: 'رزرو شده', color: 'bg-amber-100 text-amber-800' },
  Maintenance: { label: 'نیاز به تعمیر/بررسی', color: 'bg-orange-100 text-orange-800' },
  Missing: { label: 'کسری قطعات / مفقود', color: 'bg-gray-100 text-gray-800' },
};

export const reservationStatusLabels: Record<string, { label: string; color: string }> = {
  Pending: { label: 'در انتظار تایید', color: 'bg-yellow-100 text-yellow-800' },
  Confirmed: { label: 'تایید شده', color: 'bg-blue-100 text-blue-800' },
  Active: { label: 'حضور یافته / جاری', color: 'bg-emerald-100 text-emerald-800' },
  Completed: { label: 'تکمیل شده', color: 'bg-gray-100 text-gray-800' },
  Cancelled: { label: 'لغو شده', color: 'bg-red-100 text-red-800' },
  'No-show': { label: 'عدم مراجعه', color: 'bg-purple-100 text-purple-800' },
};

export const membershipColors: Record<string, { bg: string; text: string; badge: string }> = {
  برنزی: { bg: 'bg-amber-100', text: 'text-amber-800', badge: 'bg-amber-700' },
  'نقره‌ای': { bg: 'bg-slate-200', text: 'text-slate-800', badge: 'bg-slate-500' },
  طلایی: { bg: 'bg-yellow-100', text: 'text-yellow-800', badge: 'bg-yellow-600' },
  پلاتینیومی: { bg: 'bg-cyan-100', text: 'text-cyan-800', badge: 'bg-cyan-600' },
};
