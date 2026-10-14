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


/**
 * Pure TypeScript Jalali (Shamsi) Calendar Conversion and Formatting Utility
 * Zero external dependencies. Fully resilient against null, undefined, empty, or malformed inputs.
 */

export const JALALI_MONTH_NAMES = [
  'فروردین',
  'اردیبهشت',
  'خرداد',
  'تیر',
  'مرداد',
  'شهریور',
  'مهر',
  'آبان',
  'آذر',
  'دی',
  'بهمن',
  'اسفند',
];

export function jalaliToGregorian(jy: number, jm: number, jd: number): [number, number, number] {
  let gy = jy <= 979 ? 621 : 1600;
  jy -= jy <= 979 ? 0 : 979;
  let days =
    365 * jy +
    Math.floor(jy / 33) * 8 +
    Math.floor(((jy % 33) + 3) / 4) +
    78 +
    jd +
    (jm < 7 ? (jm - 1) * 31 : (jm - 7) * 30 + 186);
  gy += 400 * Math.floor(days / 146097);
  days %= 146097;
  if (days > 36524) {
    days--;
    gy += 100 * Math.floor(days / 36524);
    days %= 36524;
    if (days >= 365) days++;
  }
  gy += 4 * Math.floor(days / 1461);
  days %= 1461;
  if (days > 365) {
    gy += Math.floor((days - 1) / 365);
    days = (days - 1) % 365;
  }
  let gd = days + 1;
  const sal_a = [
    0,
    31,
    (gy % 4 === 0 && gy % 100 !== 0) || gy % 400 === 0 ? 29 : 28,
    31,
    30,
    31,
    30,
    31,
    31,
    30,
    31,
    30,
    31,
  ];
  let gm = 0;
  for (gm = 0; gm < 13; gm++) {
    const v = sal_a[gm];
    if (gd <= v) break;
    gd -= v;
  }
  return [gy, gm, gd];
}

export function gregorianToJalali(gy: number, gm: number, gd: number): [number, number, number] {
  const g_d_m = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334];
  let jy = gy <= 1600 ? 0 : 979;
  gy -= gy <= 1600 ? 621 : 1600;
  const gy2 = gm > 2 ? gy + 1 : gy;
  let days =
    365 * gy +
    Math.floor((gy2 + 3) / 4) -
    Math.floor((gy2 + 99) / 100) +
    Math.floor((gy2 + 399) / 400) -
    80 +
    gd +
    g_d_m[gm - 1];
  jy += 33 * Math.floor(days / 12053);
  days %= 12053;
  jy += 4 * Math.floor(days / 1461);
  days %= 1461;
  if (days > 365) {
    jy += Math.floor((days - 1) / 365);
    days = (days - 1) % 365;
  }
  const jm = days < 186 ? 1 + Math.floor(days / 31) : 7 + Math.floor((days - 186) / 30);
  const jd = 1 + (days < 186 ? days % 31 : (days - 186) % 30);
  return [jy, jm, jd];
}

export function getDaysInJalaliMonth(jy: number, jm: number): number {
  if (isNaN(jy) || isNaN(jm)) return 30;
  if (jm <= 6) return 31;
  if (jm <= 11) return 30;
  try {
    const [gy, gm, gd] = jalaliToGregorian(jy, 12, 30);
    const [backJy] = gregorianToJalali(gy, gm, gd);
    return backJy === jy ? 30 : 29;
  } catch {
    return 29;
  }
}

export function toJalaliParts(date?: Date | string | null): {
  jy: number;
  jm: number;
  jd: number;
  hour: number;
  minute: number;
  second: number;
} {
  try {
    if (!date) {
      const now = new Date();
      const [jy, jm, jd] = gregorianToJalali(now.getFullYear(), now.getMonth() + 1, now.getDate());
      return { jy, jm, jd, hour: now.getHours(), minute: now.getMinutes(), second: now.getSeconds() };
    }

    let d: Date;
    if (date instanceof Date) {
      d = isNaN(date.getTime()) ? new Date() : date;
    } else if (typeof date === 'string') {
      const s = date.trim();
      if (!s) {
        const now = new Date();
        const [jy, jm, jd] = gregorianToJalali(now.getFullYear(), now.getMonth() + 1, now.getDate());
        return { jy, jm, jd, hour: now.getHours(), minute: now.getMinutes(), second: now.getSeconds() };
      }
      const m = s.match(/^(\d{4})[\/-](\d{1,2})[\/-](\d{1,2})/);
      if (m && Number(m[1]) > 1300 && Number(m[1]) < 1500) {
        return {
          jy: Number(m[1]),
          jm: Number(m[2]),
          jd: Number(m[3]),
          hour: 12,
          minute: 0,
          second: 0,
        };
      }
      let iso = s;
      if (iso.includes(' ') && !iso.includes('T')) {
        iso = iso.replace(' ', 'T');
      }
      if (!iso.endsWith('Z') && !/[+-]\d{2}:?\d{2}$/.test(iso)) {
        iso += 'Z';
      }
      d = new Date(iso);
      if (isNaN(d.getTime())) {
        d = new Date(s);
      }
      if (isNaN(d.getTime())) {
        d = new Date();
      }
    } else {
      d = new Date();
    }

    const [jy, jm, jd] = gregorianToJalali(d.getFullYear(), d.getMonth() + 1, d.getDate());
    return {
      jy,
      jm,
      jd,
      hour: d.getHours(),
      minute: d.getMinutes(),
      second: d.getSeconds(),
    };
  } catch {
    const now = new Date();
    const [jy, jm, jd] = gregorianToJalali(now.getFullYear(), now.getMonth() + 1, now.getDate());
    return { jy, jm, jd, hour: now.getHours(), minute: now.getMinutes(), second: now.getSeconds() };
  }
}

export function fromJalaliParts(
  jy: number,
  jm: number,
  jd: number,
  hour: number = 0,
  minute: number = 0
): Date {
  try {
    const safeJy = isNaN(jy) ? 1405 : jy;
    const safeJm = isNaN(jm) ? 1 : Math.max(1, Math.min(12, jm));
    const maxDays = getDaysInJalaliMonth(safeJy, safeJm);
    const safeJd = isNaN(jd) ? 1 : Math.max(1, Math.min(maxDays, jd));
    const safeHour = isNaN(hour) ? 0 : Math.max(0, Math.min(23, hour));
    const safeMinute = isNaN(minute) ? 0 : Math.max(0, Math.min(59, minute));
    const [gy, gm, gd] = jalaliToGregorian(safeJy, safeJm, safeJd);
    return new Date(gy, gm - 1, gd, safeHour, safeMinute, 0, 0);
  } catch {
    return new Date();
  }
}

export function toJalaliDisplay(isoString?: string | null, includeTime: boolean = true): string {
  if (!isoString) return '';
  try {
    const parts = toJalaliParts(isoString);
    const monthName = JALALI_MONTH_NAMES[parts.jm - 1] || '';
    const pad = (n: number) => String(n).padStart(2, '0');
    if (!includeTime) {
      return parts.jd + ' ' + monthName + ' ' + parts.jy;
    }
    return parts.jd + ' ' + monthName + ' ' + parts.jy + ' - ' + pad(parts.hour) + ':' + pad(parts.minute);
  } catch {
    return String(isoString || '');
  }
}

export function toJalaliDateString(isoString?: string | null): string {
  if (!isoString) return '';
  try {
    const parts = toJalaliParts(isoString);
    const pad = (n: number) => String(n).padStart(2, '0');
    return parts.jy + '/' + pad(parts.jm) + '/' + pad(parts.jd);
  } catch {
    return String(isoString || '');
  }
}
