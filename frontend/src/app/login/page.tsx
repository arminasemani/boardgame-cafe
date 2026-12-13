'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';
import { api } from '@/lib/api';
import { setAuth } from '@/lib/auth';
import { showToast } from '@/components/Toast';

/**
 * Normalizes mobile keyboard inputs:
 * - Converts Persian (۰-۹) and Arabic-Indic (٠-٩) digits to standard ASCII (0-9)
 * - Strips invisible zero-width characters (\u200b-\u200f, \ufeff) inserted by mobile keyboards
 */
function normalizeMobileCredential(val: string): string {
  if (!val) return '';
  return val
    .replace(/[\u200B-\u200F\uFEFF]/g, '')
    .replace(/[۰-۹]/g, (d) => String(d.charCodeAt(0) - 1776))
    .replace(/[٠-٩]/g, (d) => String(d.charCodeAt(0) - 1632));
}

export default function LoginPage() {
  const router = useRouter();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);

  async function handleLogin(u: string, p: string) {
    const cleanUsername = normalizeMobileCredential(u).trim();
    const cleanPassword = normalizeMobileCredential(p);
    if (!cleanUsername || !cleanPassword) {
      showToast('لطفاً نام کاربری و رمز عبور را وارد کنید', 'error');
      return;
    }

    setLoading(true);
    try {
      const res = await api.auth.login({ username: cleanUsername, password: cleanPassword });
      setAuth(res.access_token, res.user);
      showToast(`خوش آمدید، ${res.user.full_name}`, 'success');
      router.push('/');
    } catch (err: any) {
      showToast(err.message || 'نام کاربری یا رمز عبور اشتباه است', 'error');
    } finally {
      setLoading(false);
    }
  }

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    handleLogin(username, password);
  }

  return (
    <div className="min-h-[80vh] flex items-center justify-center p-4">
      <div className="bg-[var(--bg-surface)] rounded-xl border border-[var(--border-default)] shadow-soft p-6 sm:p-8 max-w-md w-full transition-colors">
        {/* Logo and Cafe Branding */}
        <div className="text-center mb-8">
          <div className="w-16 h-16 rounded-xl bg-claude-coral mx-auto flex items-center justify-center text-3xl shadow-2xs ring-1 ring-black/5 mb-4 text-white">
            🎲
          </div>
          <h1 className="font-display font-medium text-3xl text-[var(--text-primary)] tracking-tight leading-tight">
            ورود به سامانه کافه بردگیم
          </h1>
          <p className="text-xs text-[var(--text-muted)] mt-2 font-medium leading-relaxed">
            مدیریت هوشمند میزها، بازی‌ها، سفارشات و باشگاه مشتریان
          </p>
        </div>

        {/* Login Form */}
        <form onSubmit={handleSubmit} className="space-y-5" noValidate>
          <div>
            <label htmlFor="login-username" className="block text-xs font-semibold text-[var(--text-tertiary)] mb-1.5">
              نام کاربری
            </label>
            <input
              id="login-username"
              name="username"
              type="text"
              required
              dir="ltr"
              inputMode="text"
              autoComplete="username"
              autoCapitalize="none"
              autoCorrect="off"
              spellCheck={false}
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="admin"
              className="w-full px-4 py-3 text-sm bg-[var(--bg-subtle)] border border-[var(--border-default)] text-[var(--text-primary)] rounded-lg focus:bg-[var(--bg-elevated)] focus:outline-none focus:ring-2 focus:ring-[var(--brand-primary)] focus:border-[var(--brand-primary)] transition-all text-left font-mono"
            />
          </div>

          <div>
            <label htmlFor="login-password" className="block text-xs font-semibold text-[var(--text-tertiary)] mb-1.5">
              رمز عبور
            </label>
            <div className="relative">
              <input
                id="login-password"
                name="password"
                type={showPassword ? 'text' : 'password'}
                required
                dir="ltr"
                inputMode="text"
                autoComplete="current-password"
                autoCapitalize="none"
                autoCorrect="off"
                spellCheck={false}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                className="w-full pl-4 pr-11 py-3 text-sm bg-[var(--bg-subtle)] border border-[var(--border-default)] text-[var(--text-primary)] rounded-lg focus:bg-[var(--bg-elevated)] focus:outline-none focus:ring-2 focus:ring-[var(--brand-primary)] focus:border-[var(--brand-primary)] transition-all text-left font-mono"
              />
              <button
                type="button"
                onClick={() => setShowPassword((prev) => !prev)}
                className="absolute inset-y-0 right-0 px-3.5 flex items-center text-[var(--text-muted)] hover:text-[var(--text-primary)] text-sm focus:outline-none"
                aria-label={showPassword ? 'مخفی کردن رمز عبور' : 'نمایش رمز عبور'}
                title={showPassword ? 'مخفی کردن رمز عبور' : 'نمایش رمز عبور'}
              >
                {showPassword ? '🙈' : '👁️'}
              </button>
            </div>
          </div>

          <button
            type="submit"
            disabled={loading}
            className="w-full py-3.5 px-4 bg-[var(--brand-primary)] hover:bg-[var(--brand-primary-hover)] text-white rounded-lg text-sm font-semibold shadow-2xs transition-all active:scale-[0.99] disabled:opacity-50"
          >
            {loading ? 'در حال بررسی اعتبار...' : 'ورود به داشبورد مدیریت'}
          </button>
        </form>
      </div>
    </div>
  );
}
