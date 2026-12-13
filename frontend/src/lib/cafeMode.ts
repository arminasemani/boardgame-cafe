'use client';

import { useState, useEffect } from 'react';
import { useSettingsContext } from '@/lib/settingsContext';

const STORAGE_KEY = 'normal_cafe_mode';

export const BOARDGAME_ONLY_ROUTE_PREFIXES = [
  '/boardgames',
  '/game-services',
  '/shelves',
];

export function isRouteBlockedInNormalCafeMode(pathname: string): boolean {
  const clean = (pathname || '/').replace(/\/+$/, '') || '/';
  return BOARDGAME_ONLY_ROUTE_PREFIXES.some(
    (pref) => clean === pref || clean.startsWith(pref + '/')
  );
}

export function getStoredNormalCafeMode(): boolean {
  if (typeof window === 'undefined') return false;
  try {
    return localStorage.getItem(STORAGE_KEY) === 'true';
  } catch {
    return false;
  }
}

export function setStoredNormalCafeMode(enabled: boolean): void {
  if (typeof window === 'undefined') return;
  try {
    localStorage.setItem(STORAGE_KEY, enabled ? 'true' : 'false');
  } catch {
    // Ignored
  }
  try {
    window.dispatchEvent(new CustomEvent('cafe_mode_updated', { detail: { normal_cafe_mode: enabled } }));
  } catch {
    // Ignored
  }
}

export function useNormalCafeMode(): boolean {
  // Read from the single settings provider when available. The local state is
  // only a fallback for the (rare) case a component renders outside the
  // provider, and it still tracks the localStorage flag without fetching.
  const context = useSettingsContext();
  const [storedEnabled, setStoredEnabled] = useState<boolean>(false);

  useEffect(() => {
    setStoredEnabled(getStoredNormalCafeMode());

    const onUpdated = () => {
      setStoredEnabled(getStoredNormalCafeMode());
    };
    window.addEventListener('cafe_mode_updated', onUpdated);
    window.addEventListener('storage', onUpdated);
    return () => {
      window.removeEventListener('cafe_mode_updated', onUpdated);
      window.removeEventListener('storage', onUpdated);
    };
  }, []);

  return context ? context.normalCafeMode : storedEnabled;
}
