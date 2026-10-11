import './globals.css';
import type { Metadata } from 'next';
import Header from '@/components/Header';
import Sidebar from '@/components/Sidebar';
import MobileBottomNav from '@/components/MobileBottomNav';
import ToastContainer from '@/components/Toast';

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
      <body className="bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-slate-100 min-h-screen flex flex-col font-vazir antialiased transition-colors">
        <Header />
        <div className="flex-1 flex w-full">
          <Sidebar />
          <main className="flex-1 p-4 md:p-6 lg:p-8 max-w-7xl mx-auto w-full pb-24 lg:pb-8 overflow-y-auto">
            {children}
          </main>
        </div>
        <MobileBottomNav />
        <ToastContainer />
      </body>
    </html>
  );
}
