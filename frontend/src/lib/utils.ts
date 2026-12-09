export const TEHRAN_TIMEZONE = 'Asia/Tehran';
export const TEHRAN_OFFSET_MINUTES = 210; // GMT+03:30 (3 hours 30 minutes)
export const TEHRAN_OFFSET_MS = TEHRAN_OFFSET_MINUTES * 60 * 1000;

export {
  type CurrencyMode,
  CURRENCY_STORAGE_KEY,
  RIAL_PER_TOMAN,
  normalizeCurrencyMode,
  getCurrencyMode,
  getStoredCurrencyMode,
  setCurrencyMode,
  subscribeCurrencyMode,
  useCurrencyMode,
  useCurrency,
  currencyLabel,
  toDisplay,
  toBase,
  formatNumber,
  formatPrice,
} from './currency';

export function toPersianDigits(n: number | string): string {
  if (n === null || n === undefined) return '';
  const str = String(n);
  const persianDigits = ['۰', '۱', '۲', '۳', '۴', '۵', '۶', '۷', '۸', '۹'];
  return str.replace(/[0-9]/g, (w) => persianDigits[+w]);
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
 * If timezone is omitted on a full datetime string, treats it as UTC (standard for backend API timestamps).
 * For date-only strings (YYYY-MM-DD), anchors at 12:00 GMT+03:30 (Tehran) to avoid UTC midnight day shifts.
 */
export function parseDate(isoString: string): Date {
  let iso = String(isoString || '').trim();
  if (!iso) return new Date(NaN);
  if (/^\d{4}-\d{2}-\d{2}$/.test(iso)) {
    return new Date(`${iso}T12:00:00+03:30`);
  }
  if (iso.includes(' ') && !iso.includes('T')) {
    iso = iso.replace(' ', 'T');
  }
  if (!iso.endsWith('Z') && !/[+-]\d{2}:?\d{2}$/.test(iso)) {
    iso += 'Z';
  }
  return new Date(iso);
}

/**
 * Extracts exact wall-clock components in GMT+03:30 (Asia/Tehran) from any Date object,
 * regardless of the client browser, mobile OS, or server/Docker container timezone.
 */
export function getTehranWallClockParts(d: Date = new Date()): {
  gy: number;
  gm: number;
  gd: number;
  hour: number;
  minute: number;
  second: number;
} {
  const safeDate = isNaN(d.getTime()) ? new Date() : d;
  const shifted = new Date(safeDate.getTime() + TEHRAN_OFFSET_MS);
  return {
    gy: shifted.getUTCFullYear(),
    gm: shifted.getUTCMonth() + 1,
    gd: shifted.getUTCDate(),
    hour: shifted.getUTCHours(),
    minute: shifted.getUTCMinutes(),
    second: shifted.getUTCSeconds(),
  };
}

/**
 * Returns the current (or given) date as YYYY-MM-DD in GMT+03:30 (Tehran).
 */
export function getTehranDateString(d: Date = new Date()): string {
  const { gy, gm, gd } = getTehranWallClockParts(d);
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${gy}-${pad(gm)}-${pad(gd)}`;
}

/**
 * Returns the current (or given) time as HH:mm (or HH:mm:ss) in GMT+03:30 (Tehran).
 */
export function getTehranTimeString(d: Date = new Date(), includeSeconds: boolean = false): string {
  const { hour, minute, second } = getTehranWallClockParts(d);
  const pad = (n: number) => String(n).padStart(2, '0');
  if (includeSeconds) {
    return `${pad(hour)}:${pad(minute)}:${pad(second)}`;
  }
  return `${pad(hour)}:${pad(minute)}`;
}

export function formatTime(isoString: string): string {
  if (!isoString) return '';
  try {
    const d = parseDate(isoString);
    if (isNaN(d.getTime())) return isoString;
    return toPersianDigits(getTehranTimeString(d, false));
  } catch {
    return isoString;
  }
}

export function formatDateShamsi(isoString: string): string {
  if (!isoString) return '';
  try {
    const d = parseDate(isoString);
    if (isNaN(d.getTime())) return isoString;
    return toPersianDigits(toJalaliDateString(d.toISOString()));
  } catch {
    return isoString;
  }
}

export function formatDateTime(isoString: string): string {
  if (!isoString) return '';
  try {
    const d = parseDate(isoString);
    if (isNaN(d.getTime())) return isoString;
    const dateStr = toPersianDigits(toJalaliDateString(d.toISOString()));
    const timeStr = toPersianDigits(getTehranTimeString(d, false));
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
    return toPersianDigits(toJalaliDateString(d.toISOString()));
  } catch {
    return isoString;
  }
}

/**
 * Converts an ISO datetime string into Tehran (GMT+03:30) YYYY-MM-DDTHH:mm format
 * for HTML5 <input type="datetime-local">.
 */
export function toDatetimeLocalString(isoString?: string | null): string {
  if (!isoString) return '';
  try {
    const d = parseDate(isoString);
    if (isNaN(d.getTime())) return '';
    const { gy, gm, gd, hour, minute } = getTehranWallClockParts(d);
    const pad = (n: number) => String(n).padStart(2, '0');
    return `${gy}-${pad(gm)}-${pad(gd)}T${pad(hour)}:${pad(minute)}`;
  } catch {
    return '';
  }
}

/**
 * Converts a Tehran datetime-local value (YYYY-MM-DDTHH:mm) back into UTC ISO string for backend.
 */
export function fromDatetimeLocalString(localValue?: string | null): string | null {
  if (!localValue) return null;
  try {
    const trimmed = localValue.trim();
    const withTz = /[+-]\d{2}:?\d{2}$|Z$/.test(trimmed)
      ? trimmed
      : `${trimmed.length === 16 ? `${trimmed}:00` : trimmed}+03:30`;
    const d = new Date(withTz);
    if (isNaN(d.getTime())) return null;
    return d.toISOString();
  } catch {
    return null;
  }
}

export function getTableStatusConfig(
  status: string,
  normalCafeMode: boolean = false
): { label: string; bg: string; text: string; dot: string } {
  const base = tableStatusLabels[status] || tableStatusLabels.Available;
  if (!normalCafeMode) return base;
  if (status === 'Occupied' || status === 'Non-boardgame' || status === 'غیر بردگیم') {
    return { ...base, label: 'میز فعال' };
  }
  return base;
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
 * Zero external dependencies. Strictly anchored to GMT+03:30 (Asia/Tehran).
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
      const { gy, gm, gd, hour, minute, second } = getTehranWallClockParts(new Date());
      const [jy, jm, jd] = gregorianToJalali(gy, gm, gd);
      return { jy, jm, jd, hour, minute, second };
    }

    let d: Date;
    if (date instanceof Date) {
      d = isNaN(date.getTime()) ? new Date() : date;
    } else if (typeof date === 'string') {
      const s = date.trim();
      if (!s) {
        const { gy, gm, gd, hour, minute, second } = getTehranWallClockParts(new Date());
        const [jy, jm, jd] = gregorianToJalali(gy, gm, gd);
        return { jy, jm, jd, hour, minute, second };
      }
      // 1. Check if already a Jalali YYYY/MM/DD or YYYY-MM-DD string
      const mJalali = s.match(/^(\d{4})[\/-](\d{1,2})[\/-](\d{1,2})/);
      if (mJalali && Number(mJalali[1]) > 1300 && Number(mJalali[1]) < 1500) {
        return {
          jy: Number(mJalali[1]),
          jm: Number(mJalali[2]),
          jd: Number(mJalali[3]),
          hour: 12,
          minute: 0,
          second: 0,
        };
      }
      // 2. Check if a pure Gregorian date-only string YYYY-MM-DD (avoid UTC midnight shift!)
      const mGregDateOnly = s.match(/^(\d{4})-(\d{1,2})-(\d{1,2})$/);
      if (mGregDateOnly && Number(mGregDateOnly[1]) >= 1900) {
        const gy = Number(mGregDateOnly[1]);
        const gm = Number(mGregDateOnly[2]);
        const gd = Number(mGregDateOnly[3]);
        const [jy, jm, jd] = gregorianToJalali(gy, gm, gd);
        return { jy, jm, jd, hour: 12, minute: 0, second: 0 };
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

    const { gy, gm, gd, hour, minute, second } = getTehranWallClockParts(d);
    const [jy, jm, jd] = gregorianToJalali(gy, gm, gd);
    return {
      jy,
      jm,
      jd,
      hour,
      minute,
      second,
    };
  } catch {
    const { gy, gm, gd, hour, minute, second } = getTehranWallClockParts(new Date());
    const [jy, jm, jd] = gregorianToJalali(gy, gm, gd);
    return { jy, jm, jd, hour, minute, second };
  }
}

/**
 * Converts Jalali (jy, jm, jd, hour, minute) in GMT+03:30 (Tehran) into a Date object.
 */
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
    const pad = (n: number) => String(n).padStart(2, '0');
    return new Date(`${gy}-${pad(gm)}-${pad(gd)}T${pad(safeHour)}:${pad(safeMinute)}:00+03:30`);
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
