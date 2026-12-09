import { useSyncExternalStore } from 'react';

/**
 * UI currency display unit.
 *
 * IMPORTANT: The database and all backend/API values are ALWAYS stored in Toman.
 * This module only controls how amounts are formatted for display and how
 * amounts entered by the user are converted back to Toman before being sent
 * to the backend. Conversion rate: 1 Toman = 10 Rial.
 */
export type CurrencyMode = 'toman' | 'rial';

export const CURRENCY_STORAGE_KEY = 'currency_mode';
export const RIAL_PER_TOMAN = 10;

export const TOMAN_LABEL = 'تومان';
export const RIAL_LABEL = 'ریال';

let currentMode: CurrencyMode = 'toman';
const listeners = new Set<() => void>();

function emit(): void {
  listeners.forEach((listener) => {
    try {
      listener();
    } catch {
      // Ignore individual listener errors
    }
  });
}

export function normalizeCurrencyMode(value: unknown): CurrencyMode {
  return String(value ?? '').trim().toLowerCase() === 'rial' ? 'rial' : 'toman';
}

export function getCurrencyMode(): CurrencyMode {
  return currentMode;
}

export function getStoredCurrencyMode(): CurrencyMode {
  if (typeof window === 'undefined') return 'toman';
  try {
    return normalizeCurrencyMode(window.localStorage.getItem(CURRENCY_STORAGE_KEY));
  } catch {
    return 'toman';
  }
}

/**
 * Updates the global currency mode and notifies all subscribers so the UI
 * re-renders with the new unit. Persists to localStorage and (optionally)
 * broadcasts a window event for other tabs/components.
 */
export function setCurrencyMode(
  mode: CurrencyMode | string,
  opts?: { persist?: boolean; broadcast?: boolean }
): void {
  const next = normalizeCurrencyMode(mode);
  const persist = opts?.persist ?? true;
  const broadcast = opts?.broadcast ?? true;
  const changed = next !== currentMode;
  currentMode = next;

  if (persist && typeof window !== 'undefined') {
    try {
      window.localStorage.setItem(CURRENCY_STORAGE_KEY, next);
    } catch {
      // Ignore storage errors
    }
  }

  if (broadcast && typeof window !== 'undefined') {
    try {
      window.dispatchEvent(
        new CustomEvent('currency_mode_updated', { detail: { currency_mode: next } })
      );
    } catch {
      // Ignore broadcast errors
    }
  }

  if (changed) emit();
}

export function subscribeCurrencyMode(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

function getServerSnapshot(): CurrencyMode {
  return 'toman';
}

/**
 * React hook: returns the active currency mode and subscribes the calling
 * component so it re-renders whenever the mode changes.
 */
export function useCurrencyMode(): CurrencyMode {
  return useSyncExternalStore(subscribeCurrencyMode, getCurrencyMode, getServerSnapshot);
}

export function currencyLabel(mode: CurrencyMode = currentMode): string {
  return mode === 'rial' ? RIAL_LABEL : TOMAN_LABEL;
}

/**
 * Converts a base (Toman, DB) amount into the active display currency.
 * Rial = Toman * 10.
 */
export function toDisplay(tomanAmount: number | string | null | undefined): number {
  const n = Number(tomanAmount);
  if (!isFinite(n)) return 0;
  return currentMode === 'rial' ? n * RIAL_PER_TOMAN : n;
}

/**
 * Converts an amount entered in the active display currency back to the base
 * (Toman) value that must be stored/sent to the backend.
 * Toman = Rial / 10.
 */
export function toBase(displayAmount: number | string | null | undefined): number {
  const n = Number(displayAmount);
  if (!isFinite(n)) return 0;
  return currentMode === 'rial' ? n / RIAL_PER_TOMAN : n;
}

/**
 * Formats a base (Toman) amount as a localized number string without the unit.
 */
export function formatNumber(value: number | null | undefined): string {
  const n = Number(value);
  if (value === undefined || value === null || !isFinite(n)) return '۰';
  return Math.round(toDisplay(n)).toLocaleString('fa-IR');
}

/**
 * Formats a base (Toman) amount with the active currency label.
 */
export function formatPrice(price: number | null | undefined): string {
  if (price === undefined || price === null) return `۰ ${currencyLabel()}`;
  return `${formatNumber(price)} ${currencyLabel()}`;
}

/**
 * Convenience hook exposing the active currency helpers to components.
 */
export function useCurrency() {
  const mode = useCurrencyMode();
  return {
    mode,
    isRial: mode === 'rial',
    label: currencyLabel(mode),
    formatPrice,
    formatNumber,
    toDisplay,
    toBase,
  };
}
