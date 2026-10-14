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
      <div className="bg-white dark:bg-slate-900 rounded-3xl shadow-elevated border border-slate-200/80 dark:border-slate-800 p-6 sm:p-8 max-w-md w-full transition-colors">
        {/* Logo and Cafe Branding */}
        <div className="text-center mb-8">
          <div className="w-16 h-16 rounded-2xl bg-gradient-to-tr from-amber-600 via-amber-500 to-rose-500 mx-auto flex items-center justify-center text-3xl shadow-md ring-4 ring-amber-500/15 mb-4 text-white">
            🎲
          </div>
          <h1 className="text-2xl font-black text-slate-900 dark:text-slate-50 tracking-tight">
            ورود به سامانه کافه بردگیم
          </h1>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-1.5 font-medium">
            مدیریت هوشمند میزها، بازی‌ها، سفارشات و باشگاه مشتریان
          </p>
        </div>

        {/* Login Form */}
        <form onSubmit={handleSubmit} className="space-y-5" noValidate>
          <div>
            <label htmlFor="login-username" className="block text-xs font-bold text-slate-700 dark:text-slate-300 mb-1.5">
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
              className="w-full px-4 py-3 text-sm bg-slate-50 dark:bg-slate-800/90 border border-slate-200 dark:border-slate-700 text-slate-900 dark:text-slate-100 rounded-xl focus:bg-white dark:focus:bg-slate-800 focus:outline-none focus:ring-2 focus:ring-amber-500 transition-all text-left font-mono"
            />
          </div>

          <div>
            <label htmlFor="login-password" className="block text-xs font-bold text-slate-700 dark:text-slate-300 mb-1.5">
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
                className="w-full pl-4 pr-11 py-3 text-sm bg-slate-50 dark:bg-slate-800/90 border border-slate-200 dark:border-slate-700 text-slate-900 dark:text-slate-100 rounded-xl focus:bg-white dark:focus:bg-slate-800 focus:outline-none focus:ring-2 focus:ring-amber-500 transition-all text-left font-mono"
              />
              <button
                type="button"
                onClick={() => setShowPassword((prev) => !prev)}
                className="absolute inset-y-0 right-0 px-3.5 flex items-center text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 text-sm focus:outline-none"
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
            className="w-full py-3.5 px-4 bg-gradient-to-l from-amber-700 to-amber-800 hover:from-amber-800 hover:to-amber-900 dark:from-amber-600 dark:to-amber-700 dark:hover:from-amber-500 dark:hover:to-amber-600 text-white rounded-xl text-sm font-extrabold shadow-md hover:shadow-lg transition-all active:scale-[0.99] disabled:opacity-50"
          >
            {loading ? 'در حال بررسی اعتبار...' : 'ورود به داشبورد مدیریت'}
          </button>
        </form>
      </div>
    </div>
  );
}
