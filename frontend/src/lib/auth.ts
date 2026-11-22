import { User, UserRole } from '@/types';

// In-memory fallback for mobile browsers in Private/Incognito or restricted WebViews
// where localStorage.setItem may throw QuotaExceededError or SecurityError
let memoryToken: string | null = null;
let memoryUser: User | null = null;

export function getStoredUser(): User | null {
  if (typeof window === 'undefined') return null;
  try {
    const userJson = localStorage.getItem('user') || sessionStorage.getItem('user');
    if (userJson) {
      return JSON.parse(userJson) as User;
    }
  } catch {
    // Fallback to memory store if storage access is restricted
  }
  return memoryUser;
}

export function getStoredToken(): string | null {
  if (typeof window === 'undefined') return null;
  try {
    const tok = localStorage.getItem('token') || sessionStorage.getItem('token');
    if (tok) return tok;
  } catch {
    // Fallback to memory store
  }
  return memoryToken;
}

export const getToken = getStoredToken;

export function setAuth(token: string, user: User) {
  memoryToken = token;
  memoryUser = user;
  if (typeof window === 'undefined') return;
  try {
    localStorage.setItem('token', token);
    localStorage.setItem('user', JSON.stringify(user));
  } catch {
    // Fallback to sessionStorage if localStorage is blocked (e.g. mobile Safari private mode)
  }
  try {
    sessionStorage.setItem('token', token);
    sessionStorage.setItem('user', JSON.stringify(user));
  } catch {
    // Ignored
  }
  try {
    window.dispatchEvent(new Event('auth_updated'));
  } catch {
    // Ignored
  }
}

export function clearAuth() {
  memoryToken = null;
  memoryUser = null;
  if (typeof window === 'undefined') return;
  try {
    localStorage.removeItem('token');
    localStorage.removeItem('user');
  } catch {
    // Ignored
  }
  try {
    sessionStorage.removeItem('token');
    sessionStorage.removeItem('user');
  } catch {
    // Ignored
  }
  try {
    window.dispatchEvent(new Event('auth_updated'));
  } catch {
    // Ignored
  }
}

export function hasRole(requiredRoles: UserRole[], userRole?: UserRole): boolean {
  if (!userRole) return false;
  if (userRole === 'admin') return true;
  return requiredRoles.includes(userRole);
}

export function canAccessManagement(userRole?: UserRole): boolean {
  return userRole === 'admin' || userRole === 'manager';
}

export function isSuperAdmin(userRole?: UserRole): boolean {
  return userRole === 'admin';
}

export function isSalonRole(userRole?: UserRole | string): boolean {
  return userRole === 'salon';
}

export function canRemoveTableItems(userRole?: UserRole | string): boolean {
  return userRole !== 'salon';
}

export function canAccessRoute(pathname: string, userRole?: UserRole | string): boolean {
  if (!userRole || userRole !== 'salon') return true;
  const clean = (pathname || '/').replace(/\/+$/, '') || '/';
  return clean === '/' || clean === '/reservations' || clean === '/customers' || clean === '/login';
}

export function getRoleLabel(userRole?: string): string {
  const labels: Record<string, string> = {
    admin: 'مدیر کل',
    manager: 'مدیر کافه',
    staff: 'پرسنل / بازی‌یار',
    salon: 'سالن دار',
  };
  return (userRole && labels[userRole]) || userRole || 'پرسنل';
}
