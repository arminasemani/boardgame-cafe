import './globals.css';
import type { Metadata } from 'next';
import localFont from 'next/font/local';
import Header from '@/components/Header';
import Sidebar from '@/components/Sidebar';
import MobileBottomNav from '@/components/MobileBottomNav';
import ToastContainer from '@/components/Toast';
import AppGuard from '@/components/AppGuard';
import SettingsProvider from '@/components/SettingsProvider';
import { ConfirmDialogHost } from '@/components/ui/ConfirmDialog';

// Self-hosted Vazirmatn (variable) so startup never depends on fonts.googleapis.com.
// `optional` avoids a Tahoma→Vazirmatn swap flash; the preload usually wins the race.
const vazirmatn = localFont({
  src: '../fonts/Vazirmatn-Variable.ttf',
  weight: '100 900',
  style: 'normal',
  display: 'optional',
  variable: '--font-vazirmatn',
  preload: true,
  fallback: ['Tahoma', 'sans-serif'],
  adjustFontFallback: false,
});

export const metadata: Metadata = {
  title: 'سامانه مدیریت کافه بردگیم | Boardgame Café Management',
  description: 'سیستم جامع و هوشمند مدیریت میزها، بازی‌ها، رزرواسیون، مشتریان و سفارشات کافه بردگیم',
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="fa" dir="rtl" suppressHydrationWarning>
      <head>
        <script
          dangerouslySetInnerHTML={{
            __html: `
              try {
                var storedTheme = localStorage.getItem('theme');
                var prefersDark = window.matchMedia('(prefers-color-scheme: dark)').matches;
                if (storedTheme === 'dark' || (!storedTheme && prefersDark)) {
                  document.documentElement.classList.add('dark');
                } else {
                  document.documentElement.classList.remove('dark');
                }
              } catch (_) {}
            `,
          }}
        />
      </head>
      <body className={`${vazirmatn.variable} bg-[var(--bg-canvas)] text-[var(--text-primary)] app-shell flex flex-col font-vazir antialiased transition-colors duration-200`}>
        <SettingsProvider>
          <a
            href="#main-content"
            className="sr-only focus:not-sr-only focus:fixed focus:right-4 focus:top-4 focus:z-[100] focus:rounded-lg focus:bg-amber-800 focus:px-4 focus:py-2 focus:text-sm focus:font-bold focus:text-white"
          >
            پرش به محتوای اصلی
          </a>
          <Header />
          <div className="flex-1 flex w-full min-h-0 overflow-hidden">
            <Sidebar />
            <main id="main-content" className="flex-1 min-w-0 p-4 md:p-6 lg:p-8 max-w-7xl mx-auto w-full pb-24 lg:pb-10 overflow-y-auto">
              <AppGuard>{children}</AppGuard>
            </main>
          </div>
          <MobileBottomNav />
          <ToastContainer />
          <ConfirmDialogHost />
        </SettingsProvider>
      </body>
    </html>
  );
}
