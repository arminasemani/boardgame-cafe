'use client';

import { useState, useEffect } from 'react';
import { api } from '@/lib/api';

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
  const [enabled, setEnabled] = useState<boolean>(false);

  useEffect(() => {
    setEnabled(getStoredNormalCafeMode());

    let active = true;
    api.settings
      .get()
      .then((s: any) => {
        if (!active || s === null || s === undefined) return;
        const flag = Boolean(s?.normal_cafe_mode);
        setEnabled(flag);
        try {
          localStorage.setItem(STORAGE_KEY, flag ? 'true' : 'false');
        } catch {}
      })
      .catch(() => {});

    const onUpdated = () => {
      setEnabled(getStoredNormalCafeMode());
    };
    window.addEventListener('cafe_mode_updated', onUpdated);
    window.addEventListener('storage', onUpdated);
    return () => {
      active = false;
      window.removeEventListener('cafe_mode_updated', onUpdated);
      window.removeEventListener('storage', onUpdated);
    };
  }, []);

  return enabled;
}
