import { User, UserRole } from '@/types';

export function getStoredUser(): User | null {
  if (typeof window === 'undefined') return null;
  const userJson = localStorage.getItem('user');
  if (!userJson) return null;
  try {
    return JSON.parse(userJson) as User;
  } catch {
    return null;
  }
}

export function getStoredToken(): string | null {
  if (typeof window === 'undefined') return null;
  return localStorage.getItem('token');
}

export const getToken = getStoredToken;

export function setAuth(token: string, user: User) {
  localStorage.setItem('token', token);
  localStorage.setItem('user', JSON.stringify(user));
}

export function clearAuth() {
  localStorage.removeItem('token');
  localStorage.removeItem('user');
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
