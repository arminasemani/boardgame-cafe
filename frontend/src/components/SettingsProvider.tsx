'use client';

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { api } from '@/lib/api';
import { SettingsContext } from '@/lib/settingsContext';
import {
  CURRENCY_STORAGE_KEY,
  getStoredCurrencyMode,
  normalizeCurrencyMode,
  setCurrencyMode,
} from '@/lib/currency';
import { getStoredNormalCafeMode, setStoredNormalCafeMode } from '@/lib/cafeMode';

const SETTINGS_TTL_MS = 30000;

/**
 * Single source of truth for the settings payload on the client.
 *
 * Before this provider, every component that used `useNormalCafeMode()` (plus
 * Header, CurrencyProvider and several pages) fetched `GET /settings` on its
 * own, producing 5–9+ identical requests per page mount. Now the layout mounts
 * this provider once: it fetches settings a single time, deduplicates
 * concurrent callers, caches for a short TTL, and exposes the values via
 * context. It also keeps the currency unit and Normal Cafe Mode flag in sync
 * with localStorage and the cross-tab custom events.
 */
export default function SettingsProvider({ children }: { children: React.ReactNode }) {
  const [settings, setSettings] = useState<any | null>(null);
  const [normalCafeMode, setNormalCafeModeState] = useState<boolean>(() => getStoredNormalCafeMode());
  const [currencyMode, setCurrencyModeState] = useState<'toman' | 'rial'>(() => getStoredCurrencyMode());

  const settingsRef = useRef<any | null>(null);
  const lastFetchedAt = useRef<number>(0);
  const inFlight = useRef<Promise<any | null> | null>(null);

  const applySettings = useCallback((data: any) => {
    if (!data) return;
    settingsRef.current = data;
    lastFetchedAt.current = Date.now();
    setSettings(data);

    if (data.normal_cafe_mode !== undefined) {
      const flag = Boolean(data.normal_cafe_mode);
      setNormalCafeModeState(flag);
      setStoredNormalCafeMode(flag);
    }
    if (data.currency_mode !== undefined) {
      const mode = normalizeCurrencyMode(data.currency_mode);
      setCurrencyModeState(mode);
      setCurrencyMode(mode, { broadcast: false });
    }
    if (data.cafe_name) {
      try {
        localStorage.setItem('cafe_name', data.cafe_name);
      } catch {
        // Ignore storage errors
      }
    }
  }, []);

  const getSettings = useCallback(
    (force = false): Promise<any | null> => {
      const fresh =
        settingsRef.current !== null && Date.now() - lastFetchedAt.current < SETTINGS_TTL_MS;
      if (!force && fresh) {
        return Promise.resolve(settingsRef.current);
      }
      if (inFlight.current) {
        return inFlight.current;
      }
      const request = api.settings
        .get()
        .then((data: any) => {
          applySettings(data);
          return data;
        })
        .catch(() => settingsRef.current)
        .finally(() => {
          inFlight.current = null;
        });
      inFlight.current = request;
      return request;
    },
    [applySettings]
  );

  const refresh = useCallback(() => getSettings(true), [getSettings]);

  useEffect(() => {
    // Instant apply from localStorage so a hard refresh keeps the chosen unit.
    setCurrencyMode(getStoredCurrencyMode(), { broadcast: false });
    getSettings();

    const onCafeModeUpdated = () => {
      setNormalCafeModeState(getStoredNormalCafeMode());
    };
    const onCurrencyUpdated = (event: Event) => {
      const detail = (event as CustomEvent)?.detail;
      setCurrencyModeState(normalizeCurrencyMode(detail?.currency_mode ?? getStoredCurrencyMode()));
    };
    const onStorage = (event: StorageEvent) => {
      if (event.key === CURRENCY_STORAGE_KEY) {
        setCurrencyModeState(normalizeCurrencyMode(event.newValue));
      }
      if (event.key === 'normal_cafe_mode') {
        setNormalCafeModeState(getStoredNormalCafeMode());
      }
    };
    const onAuthUpdated = () => {
      getSettings(true);
    };

    window.addEventListener('cafe_mode_updated', onCafeModeUpdated);
    window.addEventListener('currency_mode_updated', onCurrencyUpdated);
    window.addEventListener('storage', onStorage);
    window.addEventListener('auth_updated', onAuthUpdated);
    return () => {
      window.removeEventListener('cafe_mode_updated', onCafeModeUpdated);
      window.removeEventListener('currency_mode_updated', onCurrencyUpdated);
      window.removeEventListener('storage', onStorage);
      window.removeEventListener('auth_updated', onAuthUpdated);
    };
  }, [getSettings]);

  const value = useMemo(
    () => ({ settings, normalCafeMode, currencyMode, getSettings, refresh }),
    [settings, normalCafeMode, currencyMode, getSettings, refresh]
  );

  return <SettingsContext.Provider value={value}>{children}</SettingsContext.Provider>;
}
