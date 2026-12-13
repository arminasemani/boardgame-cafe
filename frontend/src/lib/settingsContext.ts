'use client';

import { createContext, useContext } from 'react';

export type CurrencyModeValue = 'toman' | 'rial';

export type SettingsContextValue = {
  /** Latest settings payload from `GET /settings` (null until first load). */
  settings: any | null;
  /** Normal Cafe Mode flag, kept in sync with the backend and localStorage. */
  normalCafeMode: boolean;
  /** Display currency unit, kept in sync with the backend and localStorage. */
  currencyMode: CurrencyModeValue;
  /** Return cached settings, awaiting the in-flight request if needed. */
  getSettings: (force?: boolean) => Promise<any | null>;
  /** Force a refetch (used after saving settings). */
  refresh: () => Promise<any | null>;
};

export const SettingsContext = createContext<SettingsContextValue | null>(null);

export function useSettingsContext(): SettingsContextValue | null {
  return useContext(SettingsContext);
}
