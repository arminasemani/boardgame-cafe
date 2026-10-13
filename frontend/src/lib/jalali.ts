/**
 * Pure TypeScript Jalali (Shamsi) Calendar Conversion and Formatting Utility
 * Zero external dependencies.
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
  if (days >= 36525) {
    days--;
    gy += 100 * Math.floor(days / 36524);
    days %= 36524;
    if (days >= 366) days++;
  }
  gy += 4 * Math.floor(days / 1461);
  days %= 1461;
  gy += Math.floor((days - 1) / 365);
  if (days > 365) days = (days - 1) % 365;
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
  jy += Math.floor((days - 1) / 365);
  if (days > 365) days = (days - 1) % 365;
  const jm = days < 186 ? 1 + Math.floor(days / 31) : 7 + Math.floor((days - 186) / 30);
  const jd = 1 + (days < 186 ? days % 31 : (days - 186) % 30);
  return [jy, jm, jd];
}

export function getDaysInJalaliMonth(jy: number, jm: number): number {
  if (jm <= 6) return 31;
  if (jm <= 11) return 30;
  // Is Jalali leap year?
  const [gy, gm, gd] = jalaliToGregorian(jy, 12, 30);
  const [backJy] = gregorianToJalali(gy, gm, gd);
  return backJy === jy ? 30 : 29;
}

export function toJalaliParts(date: Date | string): {
  jy: number;
  jm: number;
  jd: number;
  hour: number;
  minute: number;
  second: number;
} {
  const d = typeof date === 'string' ? new Date(date) : date;
  if (isNaN(d.getTime())) {
    const now = new Date();
    const [jy, jm, jd] = gregorianToJalali(now.getFullYear(), now.getMonth() + 1, now.getDate());
    return { jy, jm, jd, hour: now.getHours(), minute: now.getMinutes(), second: now.getSeconds() };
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
}

export function fromJalaliParts(
  jy: number,
  jm: number,
  jd: number,
  hour: number = 0,
  minute: number = 0
): Date {
  const [gy, gm, gd] = jalaliToGregorian(jy, jm, jd);
  return new Date(gy, gm - 1, gd, hour, minute, 0, 0);
}

export function toJalaliDisplay(isoString?: string | null, includeTime: boolean = true): string {
  if (!isoString) return '';
  try {
    const parts = toJalaliParts(isoString);
    const monthName = JALALI_MONTH_NAMES[parts.jm - 1] || '';
    const pad = (n: number) => String(n).padStart(2, '0');
    if (!includeTime) {
      return `${parts.jd} ${monthName} ${parts.jy}`;
    }
    return `${parts.jd} ${monthName} ${parts.jy} - ${pad(parts.hour)}:${pad(parts.minute)}`;
  } catch {
    return isoString || '';
  }
}

export function toJalaliDateString(isoString?: string | null): string {
  if (!isoString) return '';
  try {
    const parts = toJalaliParts(isoString);
    const pad = (n: number) => String(n).padStart(2, '0');
    return `${parts.jy}/${pad(parts.jm)}/${pad(parts.jd)}`;
  } catch {
    return isoString || '';
  }
}
