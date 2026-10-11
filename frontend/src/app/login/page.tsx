'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';
import { api } from '@/lib/api';
import { setAuth } from '@/lib/auth';
import { showToast } from '@/components/Toast';

export default function LoginPage() {
  const router = useRouter();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);

  async function handleLogin(u: string, p: string) {
    setLoading(true);
    try {
      const res = await api.auth.login({ username: u, password: p });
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
      <div className="bg-white rounded-3xl shadow-xl border border-slate-200/80 p-8 max-w-md w-full">
        {/* Logo and Cafe Branding */}
        <div className="text-center mb-8">
          <div className="w-16 h-16 rounded-2xl bg-gradient-to-tr from-amber-600 to-rose-500 mx-auto flex items-center justify-center text-3xl shadow-md mb-3 text-white">
            🎲
          </div>
          <h1 className="text-2xl font-black text-slate-900">ورود به سامانه کافه بردگیم</h1>
          <p className="text-xs text-slate-500 mt-1">مدیریت هوشمند میزها، بازی‌ها و پرسنل</p>
        </div>

        {/* Login Form */}
        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-xs font-bold text-slate-700 mb-1.5">نام کاربری:</label>
            <input
              type="text"
              required
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="نام کاربری خود را وارد کنید"
              className="w-full px-4 py-3 text-sm bg-slate-50 border border-slate-200 rounded-xl focus:bg-white focus:outline-hidden focus:ring-2 focus:ring-amber-500 text-left font-mono"
            />
          </div>

          <div>
            <label className="block text-xs font-bold text-slate-700 mb-1.5">رمز عبور:</label>
            <input
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••"
              className="w-full px-4 py-3 text-sm bg-slate-50 border border-slate-200 rounded-xl focus:bg-white focus:outline-hidden focus:ring-2 focus:ring-amber-500 text-left font-mono"
            />
          </div>

          <button
            type="submit"
            disabled={loading}
            className="w-full py-3.5 px-4 bg-amber-800 hover:bg-amber-900 text-white rounded-xl text-sm font-extrabold shadow-md transition-all disabled:opacity-50"
          >
            {loading ? 'در حال بررسی...' : 'ورود به داشبورد'}
          </button>
        </form>
      </div>
    </div>
  );
}
