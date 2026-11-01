'use client';

import { useState, useEffect, useRef } from 'react';
import { api } from '@/lib/api';
import { Boardgame } from '@/types';
import { showToast } from '@/components/Toast';
import { toPersianDigits } from '@/lib/utils';
import { decodeQrFromImageData } from '@/lib/qrDecoder';

interface QrScannerModalProps {
  isOpen: boolean;
  onClose: () => void;
  onScanSuccess: (game: Boardgame) => void;
  availableGames?: Boardgame[];
  title?: string;
}

export default function QrScannerModal({
  isOpen,
  onClose,
  onScanSuccess,
  availableGames = [],
  title = 'اسکن QR کد بردگیم',
}: QrScannerModalProps) {
  const [activeTab, setActiveTab] = useState<'camera' | 'upload' | 'manual'>('camera');
  const [manualCode, setManualCode] = useState('');
  const [isSearching, setIsSearching] = useState(false);
  const [cameraError, setCameraError] = useState<string | null>(null);
  const [facingMode, setFacingMode] = useState<'environment' | 'user'>('environment');
  const [isIOS, setIsIOS] = useState(false);
  const [isVideoPlaying, setIsVideoPlaying] = useState(false);

  const videoRef = useRef<HTMLVideoElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const scanIntervalRef = useRef<any>(null);
  const manualInputRef = useRef<HTMLInputElement | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  // Audio beep feedback using Web Audio API
  function playBeep() {
    try {
      const AudioCtx = window.AudioContext || (window as any).webkitAudioContext;
      if (!AudioCtx) return;
      const ctx = new AudioCtx();
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.type = 'sine';
      osc.frequency.setValueAtTime(880, ctx.currentTime);
      gain.gain.setValueAtTime(0.15, ctx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.01, ctx.currentTime + 0.18);
      osc.start();
      osc.stop(ctx.currentTime + 0.18);
    } catch {
      // Audio not permitted or not supported
    }
  }

  // Detect iOS environment
  useEffect(() => {
    if (typeof window !== 'undefined') {
      const userAgent = window.navigator.userAgent.toLowerCase();
      const isApple = /iphone|ipad|ipod/.test(userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
      setIsIOS(isApple);
    }
  }, []);

  // Lifecycle: handle camera start/stop
  useEffect(() => {
    if (isOpen && activeTab === 'camera') {
      startCamera();
    } else {
      stopCamera();
    }

    if (isOpen && activeTab === 'manual') {
      setTimeout(() => manualInputRef.current?.focus(), 150);
    }

    return () => {
      stopCamera();
    };
  }, [isOpen, activeTab, facingMode]);

  async function startCamera() {
    setCameraError(null);
    setIsVideoPlaying(false);
    stopCamera();

    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      setCameraError('دسترسی مستقیم به دوربین زنده توسط مرورگر پشتیبانی نمی‌شود (در آیفون بر روی شبکه محلی، از دکمه دوربین مستقیم زیر استفاده نمایید).');
      return;
    }

    try {
      let stream: MediaStream;
      // 1. Try mobile-friendly constraints for iOS & Android
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          video: {
            facingMode: facingMode === 'environment' ? 'environment' : 'user',
            width: { ideal: 640 },
            height: { ideal: 480 },
          },
          audio: false,
        });
      } catch (e1) {
        // 2. Fallback without resolution constraints
        try {
          stream = await navigator.mediaDevices.getUserMedia({
            video: { facingMode: facingMode === 'environment' ? 'environment' : 'user' },
            audio: false,
          });
        } catch (e2) {
          // 3. Fallback to basic video
          stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
        }
      }

      streamRef.current = stream;
      if (videoRef.current) {
        const video = videoRef.current;
        video.srcObject = stream;
        video.setAttribute('playsinline', 'true');
        video.setAttribute('webkit-playsinline', 'true');
        video.muted = true;

        video.onloadedmetadata = () => {
          video.play().then(() => {
            setIsVideoPlaying(true);
            startDetectionLoop();
          }).catch((err) => {
            console.warn('Video play rejected:', err);
            setIsVideoPlaying(true);
            startDetectionLoop();
          });
        };
      }
    } catch (err: any) {
      console.warn('Camera access error:', err);
      let msg = 'امکان دسترسی به دوربین زنده وجود ندارد. لطفاً مجوز دوربین را در مرورگر فعال کنید یا از گزینه عکاسی با دوربین آیفون استفاده نمایید.';
      if (err.name === 'NotAllowedError' || err.name === 'PermissionDeniedError') {
        msg = 'مجوز دسترسی به دوربین در تنظیمات سافاری تایید نشده است. از دکمه عکاسی مستقیم زیر استفاده کنید.';
      } else if (err.name === 'NotFoundError') {
        msg = 'دوربینی روی این دستگاه یافت نشد.';
      }
      setCameraError(msg);
    }
  }

  function stopCamera() {
    if (scanIntervalRef.current) {
      clearInterval(scanIntervalRef.current);
      scanIntervalRef.current = null;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
    setIsVideoPlaying(false);
  }

  // Detection loop using both BarcodeDetector AND pure JS QR decoder
  function startDetectionLoop() {
    if (scanIntervalRef.current) clearInterval(scanIntervalRef.current);

    scanIntervalRef.current = setInterval(async () => {
      if (!videoRef.current || videoRef.current.readyState < 2) return;
      if (isSearching) return;

      const video = videoRef.current;
      const canvas = canvasRef.current;
      if (!canvas) return;

      const width = video.videoWidth || 640;
      const height = video.videoHeight || 480;
      if (width < 20 || height < 20) return;

      canvas.width = width;
      canvas.height = height;

      const ctx = canvas.getContext('2d', { willReadFrequently: true });
      if (!ctx) return;

      ctx.drawImage(video, 0, 0, width, height);

      // Method 1: Browser native BarcodeDetector if available
      if ('BarcodeDetector' in window) {
        try {
          const detector = new (window as any).BarcodeDetector({ formats: ['qr_code'] });
          const barcodes = await detector.detect(canvas);
          if (barcodes && barcodes.length > 0 && barcodes[0].rawValue) {
            handleRawCodeDetected(barcodes[0].rawValue);
            return;
          }
        } catch {
          // Fall through to software decoder
        }
      }

      // Method 2: Pure TypeScript client-side decoder (100% iOS Safari compatible)
      try {
        const imgData = ctx.getImageData(0, 0, width, height);
        const decoded = decodeQrFromImageData(imgData);
        if (decoded) {
          handleRawCodeDetected(decoded);
        }
      } catch {
        // Frame skipped
      }
    }, 220);
  }

  // Handle scanned image file or snapshot taken by mobile camera
  async function handleImageFile(file: File) {
    if (!file) return;
    setIsSearching(true);

    try {
      showToast('در حال پردازش تصویر بارکد...', 'info');

      // Create an image element and draw to canvas
      const img = new Image();
      const reader = new FileReader();

      reader.onload = (e) => {
        img.onload = async () => {
          const canvas = document.createElement('canvas');
          canvas.width = img.width;
          canvas.height = img.height;
          const ctx = canvas.getContext('2d', { willReadFrequently: true });
          if (!ctx) {
            setIsSearching(false);
            return;
          }
          ctx.drawImage(img, 0, 0);

          // 1. Try native BarcodeDetector
          if ('BarcodeDetector' in window) {
            try {
              const detector = new (window as any).BarcodeDetector({ formats: ['qr_code'] });
              const barcodes = await detector.detect(canvas);
              if (barcodes && barcodes.length > 0 && barcodes[0].rawValue) {
                await handleRawCodeDetected(barcodes[0].rawValue);
                return;
              }
            } catch {}
          }

          // 2. Try pure JS QR decoder
          const imgData = ctx.getImageData(0, 0, canvas.width, canvas.height);
          const decoded = decodeQrFromImageData(imgData);
          if (decoded) {
            await handleRawCodeDetected(decoded);
          } else {
            showToast('کد QR واضحی در این تصویر یافت نشد. لطفاً از زاویه نزدیک‌تر عکاسی فرمایید.', 'error');
            setIsSearching(false);
          }
        };
        img.src = e.target?.result as string;
      };

      reader.readAsDataURL(file);
    } catch (err: any) {
      showToast('خطا در پردازش تصویر: ' + (err.message || 'فایل نامعتبر است'), 'error');
      setIsSearching(false);
    }
  }

  // Normalize detected string (e.g. "BG-0048", "48", "http://.../BG-0048")
  function normalizeQrString(raw: string): string {
    const trimmed = raw.trim();
    // 1. Check for standard BG-XXXX pattern
    const bgMatch = trimmed.match(/BG-\d+/i);
    if (bgMatch) {
      return bgMatch[0].toUpperCase();
    }
    // 2. Check for numeric ID (e.g. "48" -> "BG-0048")
    if (/^\d+$/.test(trimmed)) {
      const num = parseInt(trimmed, 10);
      return `BG-${String(num).padStart(4, '0')}`;
    }
    return trimmed;
  }

  // Process detected code
  async function handleRawCodeDetected(rawCode: string) {
    if (!rawCode || isSearching) return;
    setIsSearching(true);
    playBeep();

    const normalized = normalizeQrString(rawCode);

    try {
      // 1. Search in preloaded available games list first
      let matchedGame: Boardgame | undefined = availableGames.find(
        (g) =>
          g.qr_code_identifier.toUpperCase() === normalized ||
          g.id.toString() === rawCode.trim() ||
          g.name.toLowerCase() === rawCode.trim().toLowerCase()
      );

      // 2. If not found locally, fetch from backend API
      if (!matchedGame) {
        try {
          matchedGame = await api.boardgames.getByQr(normalized);
        } catch {
          const searchList = await api.boardgames.list({ search: normalized });
          if (searchList && searchList.length > 0) {
            matchedGame = searchList[0];
          }
        }
      }

      if (!matchedGame) {
        showToast(`بردگیم با کد "${normalized}" در سیستم یافت نشد`, 'error');
        setIsSearching(false);
        return;
      }

      // 3. Check game availability status
      if (matchedGame.status !== 'Available') {
        showToast(
          `بازی "${matchedGame.persian_name}" در حال حاضر در دسترس نیست (وضعیت: ${matchedGame.status})`,
          'error'
        );
        setIsSearching(false);
        return;
      }

      // 4. Success!
      showToast(`✅ بردگیم "${matchedGame.persian_name}" با اسکن QR انتخاب شد`, 'success');
      onScanSuccess(matchedGame);
      onClose();
    } catch (err: any) {
      showToast(err.message || 'خطا در اعتبارسنجی کد اسکن‌شده', 'error');
    } finally {
      setIsSearching(false);
    }
  }

  function handleManualSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!manualCode.trim()) {
      showToast('لطفاً کد QR یا شناسه بردگیم را وارد کنید', 'error');
      return;
    }
    handleRawCodeDetected(manualCode.trim());
  }

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-[100] flex items-center justify-center p-3 sm:p-4 bg-slate-950/85 backdrop-blur-sm animate-fadeIn" style={{ zIndex: 9999 }}>
      <div className="bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 rounded-3xl shadow-2xl max-w-md w-full overflow-hidden border border-slate-200 dark:border-slate-800">
        {/* Header */}
        <div className="bg-slate-900 text-white p-4 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <span className="text-xl">📷</span>
            <div>
              <h3 className="font-extrabold text-sm">{title}</h3>
              <p className="text-[11px] text-slate-400">اسکن دوربین موبایل (آیفون/اندروید) و بارکدخوان</p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="w-8 h-8 rounded-full bg-slate-800 hover:bg-slate-700 text-slate-300 flex items-center justify-center text-sm font-bold transition-colors"
          >
            ✕
          </button>
        </div>

        {/* Mode Selector Tabs */}
        <div className="flex border-b border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-800/50 text-xs font-bold">
          <button
            type="button"
            onClick={() => setActiveTab('camera')}
            className={`flex-1 py-3 text-center transition-colors flex items-center justify-center gap-1.5 ${
              activeTab === 'camera'
                ? 'bg-white dark:bg-slate-900 text-amber-600 dark:text-amber-400 border-b-2 border-amber-600 dark:border-amber-400'
                : 'text-slate-500 hover:text-slate-800 dark:hover:text-slate-200'
            }`}
          >
            <span>📹</span> دوربین زنده
          </button>
          <button
            type="button"
            onClick={() => setActiveTab('upload')}
            className={`flex-1 py-3 text-center transition-colors flex items-center justify-center gap-1.5 ${
              activeTab === 'upload'
                ? 'bg-white dark:bg-slate-900 text-amber-600 dark:text-amber-400 border-b-2 border-amber-600 dark:border-amber-400'
                : 'text-slate-500 hover:text-slate-800 dark:hover:text-slate-200'
            }`}
          >
            <span>📸</span> عکاسی مستقیم
          </button>
          <button
            type="button"
            onClick={() => setActiveTab('manual')}
            className={`flex-1 py-3 text-center transition-colors flex items-center justify-center gap-1.5 ${
              activeTab === 'manual'
                ? 'bg-white dark:bg-slate-900 text-amber-600 dark:text-amber-400 border-b-2 border-amber-600 dark:border-amber-400'
                : 'text-slate-500 hover:text-slate-800 dark:hover:text-slate-200'
            }`}
          >
            <span>⌨️</span> اسکنر تفنگی / دستی
          </button>
        </div>

        {/* Tab 1: Live Camera (With iOS Safari Optimizations) */}
        {activeTab === 'camera' && (
          <div className="p-4 space-y-3">
            <div className="relative bg-black rounded-2xl overflow-hidden aspect-square flex items-center justify-center shadow-inner">
              <video
                ref={videoRef}
                className="w-full h-full object-cover"
                autoPlay
                muted
                playsInline
              />
              <canvas ref={canvasRef} className="hidden" />

              {/* Viewfinder Target Graphic */}
              <div className="absolute inset-0 pointer-events-none flex items-center justify-center p-8">
                <div className="relative w-48 h-48 border-2 border-white/60 rounded-2xl">
                  {/* Corner brackets */}
                  <div className="absolute -top-1 -left-1 w-6 h-6 border-t-4 border-l-4 border-amber-400 rounded-tl-lg" />
                  <div className="absolute -top-1 -right-1 w-6 h-6 border-t-4 border-r-4 border-amber-400 rounded-tr-lg" />
                  <div className="absolute -bottom-1 -left-1 w-6 h-6 border-b-4 border-l-4 border-amber-400 rounded-bl-lg" />
                  <div className="absolute -bottom-1 -right-1 w-6 h-6 border-b-4 border-r-4 border-amber-400 rounded-br-lg" />

                  {/* Scanning Laser Beam */}
                  <div className="absolute left-0 right-0 h-0.5 bg-amber-400 shadow-[0_0_8px_#f59e0b] animate-bounce" />
                </div>
              </div>

              {/* Searching overlay */}
              {isSearching && (
                <div className="absolute inset-0 bg-black/75 backdrop-blur-xs flex flex-col items-center justify-center text-white space-y-2">
                  <div className="animate-spin text-3xl">🎲</div>
                  <div className="text-xs font-bold text-amber-400">در حال شناسایی و پردازش کد بردگیم...</div>
                </div>
              )}

              {/* Camera Error / Permission Fallback */}
              {cameraError && (
                <div className="absolute inset-0 bg-slate-950/95 p-5 flex flex-col items-center justify-center text-center text-white space-y-3">
                  <span className="text-3xl">📱</span>
                  <div className="text-xs font-bold text-amber-300">راهکار سریع برای آیفون و موبایل:</div>
                  <p className="text-[11px] font-medium text-slate-300 leading-relaxed max-w-xs">
                    {cameraError}
                  </p>
                  <label className="py-2.5 px-5 bg-amber-600 hover:bg-amber-700 text-white rounded-xl text-xs font-bold cursor-pointer shadow-md flex items-center gap-2">
                    <span>📸</span> عکاسی مستقیم با دوربین آیفون
                    <input
                      type="file"
                      accept="image/*"
                      capture="environment"
                      onChange={(e) => e.target.files?.[0] && handleImageFile(e.target.files[0])}
                      className="hidden"
                    />
                  </label>
                  <button
                    type="button"
                    onClick={() => setActiveTab('manual')}
                    className="text-[11px] text-slate-400 hover:text-white underline pt-1"
                  >
                    یا ورود دستی کد بردگیم
                  </button>
                </div>
              )}
            </div>

            {/* Quick Mobile Snapshot Button Bar (Always available as instant option on iPhone) */}
            <div className="flex items-center justify-between gap-2 text-xs pt-1">
              <label className="flex-1 py-2 px-3 bg-amber-500 hover:bg-amber-600 text-white rounded-xl font-bold text-center cursor-pointer flex items-center justify-center gap-1.5 shadow-xs transition-all">
                <span>📸</span> {isIOS ? 'عکاسی با دوربین آیفون' : 'عکاسی مستقیم با دوربین'}
                <input
                  type="file"
                  accept="image/*"
                  capture="environment"
                  onChange={(e) => e.target.files?.[0] && handleImageFile(e.target.files[0])}
                  className="hidden"
                />
              </label>

              <button
                type="button"
                onClick={() => setFacingMode((m) => (m === 'environment' ? 'user' : 'environment'))}
                className="py-2 px-3 bg-slate-100 hover:bg-slate-200 dark:bg-slate-800 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 rounded-xl font-bold flex items-center gap-1 transition-all shrink-0"
                title="تغییر دوربین جلو و پشت"
              >
                <span>🔄</span> تغییر دوربین
              </button>
            </div>
          </div>
        )}

        {/* Tab 2: Upload / Snapshot (Mobile native camera trigger) */}
        {activeTab === 'upload' && (
          <div className="p-6 space-y-4 text-center">
            <div className="p-6 border-2 border-dashed border-slate-300 dark:border-slate-700 rounded-2xl bg-slate-50 dark:bg-slate-800/40 hover:bg-amber-50/50 dark:hover:bg-amber-950/20 transition-colors flex flex-col items-center justify-center space-y-3">
              <span className="text-4xl">📸</span>
              <div className="space-y-1">
                <h4 className="font-extrabold text-sm text-slate-800 dark:text-slate-200">
                  {isIOS ? 'اسکن مستقیم با دوربین آیفون' : 'ثبت عکس با دوربین موبایل'}
                </h4>
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  روی دکمه زیر ضربه بزنید تا دوربین موبایل فعال شده و عکس برچسب QR را دریافت کند.
                </p>
              </div>

              <label className="mt-2 py-3 px-6 bg-amber-600 hover:bg-amber-700 text-white rounded-xl text-xs font-bold cursor-pointer shadow-md transition-all inline-flex items-center gap-2">
                <span>📷</span> {isSearching ? 'در حال اسکن و پردازش...' : 'باز کردن دوربین و ثبت عکس QR'}
                <input
                  ref={fileInputRef}
                  type="file"
                  accept="image/*"
                  capture="environment"
                  onChange={(e) => e.target.files?.[0] && handleImageFile(e.target.files[0])}
                  disabled={isSearching}
                  className="hidden"
                />
              </label>
            </div>
          </div>
        )}

        {/* Tab 3: Hardware Scanner / Manual Input */}
        {activeTab === 'manual' && (
          <form onSubmit={handleManualSubmit} className="p-6 space-y-4">
            <div className="bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-800 p-3 rounded-xl text-xs text-amber-900 dark:text-amber-200 space-y-1">
              <div className="font-bold flex items-center gap-1">
                <span>🔫</span> اسکن با بارکدخوان فیزیکی (تفنگی) یا ورودی دستی:
              </div>
              <p className="text-[11px] leading-relaxed text-amber-800 dark:text-amber-300">
                اگر بارکدخوان تفنگی دارید، کادر زیر را انتخاب و شلیک کنید؛ یا شناسه بردگیم (مانند BG-0048 یا 48) را وارد نمایید.
              </p>
            </div>

            <div>
              <label className="block text-xs font-bold text-slate-700 dark:text-slate-300 mb-1.5">
                کد شناسایی یا بارکد بردگیم:
              </label>
              <input
                ref={manualInputRef}
                type="text"
                value={manualCode}
                onChange={(e) => setManualCode(e.target.value)}
                placeholder="مثال: BG-0048 یا 48"
                className="w-full px-4 py-3 text-sm bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-xl focus:bg-white dark:focus:bg-slate-900 focus:outline-hidden focus:ring-2 focus:ring-amber-500 font-mono text-center font-bold tracking-wider"
                dir="ltr"
              />
              <span className="text-[11px] text-slate-400 mt-1 block text-right">
                نمونه: <code className="text-amber-800 dark:text-amber-400 font-bold">BG-0001</code> تا <code className="text-amber-800 dark:text-amber-400 font-bold">BG-0098</code>
              </span>
            </div>

            <button
              type="submit"
              disabled={isSearching || !manualCode.trim()}
              className="w-full py-3 bg-amber-600 hover:bg-amber-700 text-white rounded-xl text-xs font-bold shadow-md transition-all disabled:opacity-50 flex items-center justify-center gap-2"
            >
              <span>{isSearching ? '⏳' : '🔍'}</span>
              {isSearching ? 'در حال جستجو...' : 'تایید و انتخاب بردگیم'}
            </button>
          </form>
        )}

        {/* Footer */}
        <div className="p-3 bg-slate-50 dark:bg-slate-800/60 border-t border-slate-100 dark:border-slate-800 flex items-center justify-between text-[11px] text-slate-500 dark:text-slate-400 px-5">
          <span>
            تعداد بازی‌های آماده: <strong>{toPersianDigits(availableGames.length)}</strong>
          </span>
          <button
            type="button"
            onClick={onClose}
            className="font-bold text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white"
          >
            بستن
          </button>
        </div>
      </div>
    </div>
  );
}
