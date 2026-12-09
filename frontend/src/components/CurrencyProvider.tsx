'use client';

import { useEffect } from 'react';
import { api } from '@/lib/api';
import {
  CURRENCY_STORAGE_KEY,
  getStoredCurrencyMode,
  normalizeCurrencyMode,
  setCurrencyMode,
} from '@/lib/currency';

/**
 * Bootstraps the global currency display unit from localStorage (instant)
 * and from the backend setting (source of truth), then keeps it in sync
 * across tabs/components. Renders children unchanged.
 */
export default function CurrencyProvider({ children }: { children: React.ReactNode }) {
  useEffect(() => {
    // 1. Instant apply from localStorage so a hard refresh keeps the chosen unit.
    setCurrencyMode(getStoredCurrencyMode(), { broadcast: false });

    // 2. Authoritative value from the backend.
    let active = true;
    const syncFromServer = () => {
      api.settings
        .get()
        .then((settingsData: any) => {
          if (!active || !settingsData) return;
          setCurrencyMode(normalizeCurrencyMode(settingsData.currency_mode), { broadcast: false });
        })
        .catch(() => {
          // Ignore — keep localStorage value
        });
    };
    syncFromServer();

    const onUpdated = (event: Event) => {
      const detail = (event as CustomEvent)?.detail;
      if (detail?.currency_mode !== undefined) {
        setCurrencyMode(normalizeCurrencyMode(detail.currency_mode), {
          persist: false,
          broadcast: false,
        });
      }
    };
    const onStorage = (event: StorageEvent) => {
      if (event.key === CURRENCY_STORAGE_KEY) {
        setCurrencyMode(normalizeCurrencyMode(event.newValue), {
          persist: false,
          broadcast: false,
        });
      }
    };

    window.addEventListener('currency_mode_updated', onUpdated);
    window.addEventListener('storage', onStorage);
    window.addEventListener('auth_updated', syncFromServer);
    return () => {
      active = false;
      window.removeEventListener('currency_mode_updated', onUpdated);
      window.removeEventListener('storage', onStorage);
      window.removeEventListener('auth_updated', syncFromServer);
    };
  }, []);

  return <>{children}</>;
}
